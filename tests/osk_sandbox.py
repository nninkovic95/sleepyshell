#!/usr/bin/env python3
"""The on-screen keyboard types only from its sandbox, and does not open without the programs it needs.

Runs tests/osk_sandbox.qml headless in throwaway copies of the shell (tests/_headless.py), with a wtype that must never
run and a bwrap that fails, does not start, hangs or prints without end. Then the real programs: a probe in the sandbox
looks for the home folder, the network and the bus, and wtype types to a small Wayland server of the test's own. Those two
need bwrap, wtype and a kernel that allows it, and are shown as skipped where they cannot run. Needs qs.

    python3 tests/osk_sandbox.py
"""
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged
from osk_panel import PANEL, WANTED, stand_in

NOTE = '#!/bin/sh\nprintf "%s|" "$@" >>"$SAID"\necho >>"$SAID"\n'
# kind: the stand-in for bwrap, what the user is told, and the keyboard after the keys
KINDS = {
    "bwrap fails": ("#!/bin/sh\nexit 1\n", "ended with an error", "open"),
    "bwrap does not start": ("#!/no/such/program\n", "did not start", "closed"),
    "wtype hangs": ("#!/bin/sh\nexec sleep 60\n", "took too long", "open"),
    # 60 MB on each output, then the memory of the Shell that started it
    "wtype prints without end": ("#!/bin/sh\nhead -c 60000000 /dev/zero\nhead -c 60000000 /dev/zero >&2\n"
                                 'grep VmRSS "/proc/$PPID/status" >>"$MEMORY"\n', None, "open"),
}
# each of them, or the sandbox is weaker. Read from the command, so it also counts where bwrap may not run
OPTIONS = ["--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent", "--new-session", "--clearenv",
           "--cap-drop ALL", "--ro-bind /usr /usr", "--size 1048576 --tmpfs /tmp", "--remount-ro /",
           "--setenv LC_ALL C.UTF-8", "--setenv XDG_RUNTIME_DIR /run", "--setenv WAYLAND_DISPLAY wayland-0"]
# what a program in the sandbox finds: each line is a thing it must not reach, or must
PROBE = r"""
[ -e "$1" ] && echo "FAIL the home folder is there"
[ "$(ls /run)" = wayland-0 ] || echo "FAIL more than the Wayland socket is in the runtime folder"
[ -S /run/wayland-0 ] || echo "FAIL the Wayland socket is missing"
[ -z "$DBUS_SESSION_BUS_ADDRESS$SECRET" ] || echo "FAIL it has the environment of the Shell"
echo x >/tmp/keymap || echo "FAIL wtype cannot write its keymap"
# there is no /dev/null here
(exec 3<>"/dev/tcp/127.0.0.1/$2") 2>/tmp/error && echo "FAIL it reaches the network"
grep -q "Network is unreachable\|Connection refused" /tmp/error || echo "FAIL the network was not tried: $(cat /tmp/error)"
for file in /usr/bin/x /x /run/x; do
    (echo x >$file) 2>/tmp/error && echo "FAIL it writes to $file"
    grep -q "Read-only file system" /tmp/error || echo "FAIL writing to $file was not tried: $(cat /tmp/error)"
done
unshare -U true 2>/tmp/error && echo "FAIL it makes a sandbox of its own"
head -c 2000000 /usr/bin/bash 2>/tmp/error >/tmp/big && echo "FAIL /tmp has no limit"
echo PROBED
"""


def from_the_shell(kind):
    """(checks by name, output, the sandbox's command) of one run with that stand-in for bwrap."""
    bwrap, why, after = KINDS[kind]
    with Shell("osk_sandbox.qml", "sleepybar") as shell:
        panel = shell.root / PANEL
        panel.write_text(stand_in(panel.read_text()))
        shell.stand_in("wtype", '#!/bin/sh\necho ran >>"$SEEN"\n')
        shell.stand_in("bwrap", bwrap)
        shell.stand_in("notify-send", NOTE)
        seen, said, memory = (shell.dir / name for name in ("seen", "said", "memory"))
        # a name for one run, the whole path for another: both are allowed
        display = "/a b/wayland" if kind == "bwrap fails" else "wayland-7"
        out = shell.run(env={"SEEN": str(seen), "SAID": str(said), "MEMORY": str(memory), "WAYLAND_DISPLAY": display},
                        late="OSKBOX FAIL timed out")
        lines = tagged(out, "OSKBOX")
        told = said.read_text() if said.exists() else ""
        grown = [int(n) // 1024 for n in re.findall(r"\d+", memory.read_text())] if memory.exists() else []
        command = next((json.loads(line.split("COMMAND ", 1)[1]) for line in lines if "COMMAND " in line), [])
        wanted = display if display.startswith("/") else f"{shell.dir}/run/{display}"
        checks = {
            "the Shell looks for both programs": "OSKBOX looked for: wtype bwrap" in lines,
            "it stays closed without wtype": "OSKBOX without wtype: closed" in lines,
            "it stays closed without bwrap": "OSKBOX without bwrap: closed" in lines,
            "each missing program is named once": all(told.count(f"Needs {n} (not installed)") == 1 for n in ("wtype", "bwrap")),
            "it opens when both programs are there": "OSKBOX both there: open" in lines,
            "no key is typed outside the sandbox": not seen.exists(),
            f"it is {after} after the keys": f"OSKBOX after the keys: {after}" in lines,
            "it is given the Wayland socket": ["--ro-bind", wanted, "/run/wayland-0"] in [command[i:i + 3] for i in range(len(command))],
            "no script broke": "OSKBOX DONE" in lines and not script_errors(out),
        }
        if why:
            checks["the user is told why, once"] = told.count("could not type") == 1 and why in told
        else:
            checks["what it prints is not kept"] = bool(grown) and max(grown) - grown[0] < 40 and max(grown) < 220
    return checks, f"told {told!r}\nmemory {grown} MB\n--- full output ---\n{out}", command


def options(command):
    text = " ".join(command) + " "
    lost = [option for option in OPTIONS if f"{option} " not in text]
    # nothing else of the computer is let in
    extra = [a for a in command if re.fullmatch(r"--(share-net|(dev-|ro-|file-|ro-bind-)?bind.*|dev|proc|file)", a)]
    if lost or extra != ["--ro-bind", "--ro-bind"] or command[-1:] != ["--"]:
        return f"missing: {lost}, lets in: {extra}"
    return ""


def with_socket(command, path):
    at = command.index("/run/wayland-0") - 1
    return [*command[:at], str(path), *command[at + 1:]]


def inside(command):
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as wayland, socket.socket() as port:
        wayland.bind(f"{folder}/wayland")
        port.bind(("127.0.0.1", 0))
        port.listen()
        run = subprocess.run([*with_socket(command, f"{folder}/wayland"), "bash", "-c", PROBE, "probe", str(Path.home()),
                              str(port.getsockname()[1])], env=os.environ | {"SECRET": "x"}, capture_output=True, text=True, timeout=30)
    return "" if run.returncode == 0 and run.stdout == "PROBED\n" else run.stdout + run.stderr


def serve(listener, seen):
    """As much of a Wayland compositor as wtype needs; notes the keys of each keymap, "mods N" and "down"."""
    conn = listener.accept()[0]
    kinds, data, fds = {1: "display"}, b"", []

    def event(target, code, body):
        conn.sendall(struct.pack("II", target, (8 + len(body)) << 16 | code) + body)

    with conn:
        while True:
            more, got, _, _ = socket.recv_fds(conn, 65536, 16)
            if not more:
                return
            data, fds = data + more, fds + got
            while len(data) >= 8 and len(data) >= (size := struct.unpack("I", data[4:8])[0] >> 16):
                target, code = struct.unpack("I", data[:4])[0], data[4]
                body, data = data[8:size], data[size:]
                kind = kinds.get(target)
                if kind == "display" and code == 1:    # get_registry
                    registry = struct.unpack("I", body)[0]
                    kinds[registry] = "registry"
                    for number, name in enumerate((b"wl_seat\0", b"zwp_virtual_keyboard_manager_v1\0"), 1):
                        event(registry, 0, struct.pack("II", number, len(name)) + name + struct.pack("I", 1))
                elif kind == "display":                # sync
                    event(struct.unpack("I", body)[0], 0, struct.pack("I", 0))
                elif kind == "registry":               # bind
                    kinds[struct.unpack("I", body[-4:])[0]] = "seat" if body[0] == 1 else "manager"
                elif kind == "manager":                # create_virtual_keyboard
                    kinds[struct.unpack("I", body[-4:])[0]] = "keyboard"
                elif kind == "keyboard" and code == 0:  # keymap
                    with os.fdopen(fds.pop(0), "rb") as file:
                        text = os.pread(file.fileno(), struct.unpack("II", body)[1], 0).decode(errors="replace")
                    seen += re.findall(r"key <\w+> *\{ *\[ *([^\],\s]+)", text)
                elif kind == "keyboard" and code == 1 and struct.unpack("III", body)[2]:
                    seen.append("down")
                elif kind == "keyboard" and code == 2:
                    seen.append(f"mods {struct.unpack('I', body[:4])[0]}")


def typed(command, args, text):
    """What the real wtype sends from the sandbox to the test's own compositor."""
    seen = []
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as listener:
        listener.bind(f"{folder}/wayland")
        listener.listen()
        listener.settimeout(20)
        server = threading.Thread(target=serve, args=(listener, seen), daemon=True)
        server.start()
        run = subprocess.run([*with_socket(command, f"{folder}/wayland"), "wtype", *args], input=text, capture_output=True,
                             text=True, timeout=20)
        server.join(20)
    return seen if run.returncode == 0 else [run.stderr]


def types(command):
    seen = typed(command, ["-"], "aé€")
    keys = [s for s in seen if s != "down"]
    return "" if keys[-3:] == ["a", "eacute", "EuroSign"] else f"typed {seen}"


def shifted(command):
    # Shift+Tab as osk_panel gets it. A keymap after "mods 1" would let go of Shift
    args = next(w for w in WANTED if "-k Tab" in w).split("|")[0].split()
    seen = typed(command, args, "")
    return "" if seen == ["Tab", "mods 1", "down", "mods 0"] else f"sent {seen}"


def main():
    failed, command = False, []

    def say(good, name, more=""):
        nonlocal failed
        print("PASS " if good else "FAIL ", name)
        if not good:
            failed = True
            print(more)

    with ThreadPoolExecutor() as pool:
        for kind, (checks, more, command) in zip(KINDS, pool.map(from_the_shell, KINDS)):
            for name, good in checks.items():
                say(good, f"{kind}: {name}")
            if not all(checks.values()):
                print(more)
    problem = options(command)
    say(not problem, "the command has every option of the sandbox", problem)
    works = shutil.which("bwrap") and not subprocess.run(["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"],
                                                         capture_output=True).returncode
    for name, check, able in (("a program in the sandbox has no home folder, network or bus", inside, works),
                              ("the real wtype types from the sandbox", types, works and shutil.which("wtype")),
                              ("Shift is still down when the real wtype presses Tab", shifted, works and shutil.which("wtype"))):
        if not able:
            # on GitHub the programs are installed: a skip there would leave the check green and prove nothing
            if os.environ.get("GITHUB_ACTIONS"):
                say(False, name, "not run: bwrap or wtype does not work here")
            else:
                print("SKIP :", name)
        else:
            problem = check(command)
            say(not problem, name, problem)
    return failed


if __name__ == "__main__":
    sys.exit(main())
