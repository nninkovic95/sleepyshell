#!/usr/bin/env python3
"""The on-screen keyboard types only from its sandbox, and does not open without the programs it needs.

Runs tests/osk_sandbox.qml headless in a throwaway copy of the shell (tests/_headless.py), with a wtype that must never
run and a bwrap that fails or does not even start. Then the sandbox itself: a program in it looks for the home folder, the network and the bus.
That part needs bwrap and a kernel that allows it, and says so when it cannot run (a container on GitHub). Needs qs.

    python3 tests/osk_sandbox.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged
from osk_panel import PANEL, stand_in

NOTE = '#!/bin/sh\nprintf "%s|" "$@" >>"$SAID"\necho >>"$SAID"\n'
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
(echo x >/usr/bin/x) 2>/tmp/error && echo "FAIL it writes to /usr"
grep -q "Read-only file system" /tmp/error || echo "FAIL writing to /usr was not tried: $(cat /tmp/error)"
echo PROBED
"""


def from_the_shell(kind, bwrap):
    with Shell("osk_sandbox.qml", "sleepybar") as shell:
        panel = shell.root / PANEL
        panel.write_text(stand_in(panel.read_text()))
        shell.stand_in("wtype", '#!/bin/sh\necho ran >>"$SEEN"\n')
        shell.stand_in("bwrap", bwrap)
        shell.stand_in("notify-send", NOTE)
        seen, said = shell.dir / "seen", shell.dir / "said"
        out = shell.run(env={"SEEN": str(seen), "SAID": str(said)}, late="OSKBOX FAIL timed out")
        lines = tagged(out, "OSKBOX")
        told = said.read_text() if said.exists() else ""
        checks = {
            "it opens when both programs are there": "OSKBOX both there: open" in lines,
            "it stays closed without bwrap": "OSKBOX without bwrap: closed" in lines,
            "it stays closed without wtype": "OSKBOX without wtype: closed" in lines,
            "a missing bwrap is named": "Needs bwrap (not installed)" in told,
            "a sandbox that fails is told once": told.count("could not type") == 1,
            "nothing is typed without the sandbox": not seen.exists(),
            "no script broke": "OSKBOX DONE" in lines and not script_errors(out),
        }
    command = next((json.loads(line.split("COMMAND ", 1)[1]) for line in lines if "COMMAND " in line), [])
    for name, good in checks.items():
        print("PASS " if good else "FAIL ", f"{kind}: {name}")
    if not all(checks.values()):
        print(f"told {told!r}\n--- full output ---\n{out}")
    return all(checks.values()), command


def inside(command):
    if not shutil.which("bwrap") or subprocess.run(["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"],
                                                   capture_output=True).returncode:
        print("NOT TESTED  the sandbox itself: bwrap is missing or may not run here")
        return True
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as wayland, socket.socket() as port:
        wayland.bind(f"{folder}/wayland")
        port.bind(("127.0.0.1", 0))
        port.listen()
        at = command.index("/run/wayland-0") - 1
        command = [*command[:at], f"{folder}/wayland", *command[at + 1:]]
        run = subprocess.run([*command, "bash", "-c", PROBE, "probe", str(Path.home()), str(port.getsockname()[1])],
                             env=os.environ | {"SECRET": "x"}, capture_output=True, text=True, timeout=30)
    good = run.returncode == 0 and run.stdout == "PROBED\n"
    print("PASS " if good else "FAIL ", "the sandbox has the Wayland socket and no home folder, network or bus")
    if not good:
        print(run.stdout, run.stderr)
    return good


if __name__ == "__main__":
    ok, sandbox = from_the_shell("bwrap fails", "#!/bin/sh\nexit 1\n")
    ok = from_the_shell("bwrap does not start", "#!/no/such/program\n")[0] and ok
    ok = bool(sandbox) and inside(sandbox) and ok
    sys.exit(0 if ok else 1)
