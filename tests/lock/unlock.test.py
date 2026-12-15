"""Tier 1-2 (a lock that can be passed without the password, or that cannot be unlocked): the real Sleepylock on the
test screen, checked against a test PAM stack that knows one test password (the account's own PAM and pam_faillock are
never asked; ui.pam_stack, prepare.py --pam).
  - it takes the session lock and covers the screen;
  - Enter and Escape on an empty field never reach PAM, and the lock stays;
  - a wrong test password is refused with "Wrong password", the lock stays;
  - the right test password unlocks, and the lock's process ends with 0."""
import json
import subprocess
import sys
from pathlib import Path
from ui import Shell, Input, check, done, pam_stack

pam = pam_stack("sleepytest-pass")
calls = lambda: len((pam / "calls").read_text().splitlines()) if (pam / "calls").exists() else 0
s = Shell.launch(sys.argv[1], "sleepylock.qml", name="lock", pam=pam)
surface = s.until("scan().wins.some(w => w.info.kind === 'lock' && w.info.visible"
                  " && w.info.width === 2560 && w.info.height === 1440)")
check(surface, "the lock takes the session and covers the screen", str(s.windows()))


def stuck():
    """Where a lock that did not open stands: what it says itself, and its child processes (Quickshell runs each password
    check in one) with their state, what the kernel has them waiting for, and their threads."""
    said = s.js(f"({{checking: {LOCK}.unlockInProgress, failed: {LOCK}.showFailure, typed: {FIELD}.text.length,"
                f" starts: {LOCK}.checkStarts, pamSpoke: {LOCK}.pamSpoke}})")
    rows = []
    for d in Path("/proc").glob("[0-9]*"):
        try:
            name, rest = (d / "stat").read_text().split("(", 1)[1].rsplit(")", 1)
            state, parent = rest.split()[:2]
            if int(parent) == s.proc.pid:
                rows.append(f"{name} {state} waits in {(d / 'wchan').read_text() or '?'}, {len(list((d / 'task').iterdir()))} thread(s)")
        except (OSError, ValueError, IndexError):
            continue
    # TRIAL: what the frozen check waits for, and what every thread of the lock does
    frozen = [d.name for d in Path("/proc").glob("[0-9]*") if f"PPid:\t{s.proc.pid}\n" in text(d / "status") and "Name:\tqs\n" in text(d / "status")]
    for pid in frozen + [str(s.proc.pid)]:
        print(f"GDB process {pid} ({'the frozen check' if pid in frozen else 'the lock'})", flush=True)
        r = subprocess.run(["gdb", "-nx", "-batch", "-p", pid, "-ex", "set pagination off", "-ex", "info sharedlibrary",
                            "-ex", "thread apply all bt 30", "-ex", "x/6wx $rdi", "-ex", "info registers rdi rip"],
                           capture_output=True, text=True, timeout=60)
        for line in (r.stdout + r.stderr).splitlines():
            print("GDB " + line[:300], flush=True)
    return f"{json.dumps(said)}, children: {rows}"


def text(p):
    try:
        return p.read_text()
    except OSError:
        return ""


# the password field on the lock's screen, read in the shell
FIELD = "scan().items.map(i => i.obj).find(o => String(o).startsWith('QQuickTextInput'))"
LOCK = "scan().items.map(i => i.obj).find(o => o.context && o.context.unlockInProgress !== undefined).context"
check(s.until(f"{FIELD}.activeFocus"), "the password field has the keyboard focus",
      f"{s.js(f'(o => [o.focus, o.activeFocus, o.Window.active])({FIELD})')}")

Input.key("enter")
Input.key("escape")
# keys arrive in order: when the x is in the field, the Enter and the Escape before it were handled
Input.type("x")
check(s.until(f"{FIELD}.text === 'x'"), "typed text arrives in the field")
Input.key("escape")
check(s.until(f"{FIELD}.text === ''"), "Escape empties the field")
check(calls() == 0, "Enter and Escape on an empty field never reach PAM", f"{calls()} checks")
check(s.proc.poll() is None, "the lock stays")

Input.type("not-the-password")
check(s.until(f"{FIELD}.text === 'not-the-password'"), "the wrong test password reaches the field")
refused = s.told(LOCK, "showFailureChanged", f"{LOCK}.showFailure && !{LOCK}.unlockInProgress",
                 lambda: Input.key("enter"))
check(refused, "the lock reports a failed check",
      s.js(f"'still checking: ' + {LOCK}.unlockInProgress + ', typed in the field: ' + {FIELD}.text.length") + f", PAM ran {calls()} times")
check(s.wait_visible(text="Wrong password"), "a wrong password is refused with a message")
check(calls() == 1 and s.proc.poll() is None, "one check, and the lock stays", f"{calls()} checks")

check(s.until(f"{FIELD}.activeFocus && !{FIELD}.readOnly && {FIELD}.text === ''"), "the field is ready for another attempt")
Input.type("sleepytest-pass")
check(s.until(f"{FIELD}.text === 'sleepytest-pass'"), "the correct test password reaches the field")
Input.key("enter")
check(s.exited(10) and s.proc.returncode == 0, "the right password unlocks and the lock ends with 0",
      f"exit {s.proc.poll()}" + ("" if s.proc.poll() is not None else f", {stuck()}"))
check(calls() == 2, "exactly one more check", f"{calls()} checks")
errs = [e for e in s.errors() if "dbus" not in e.lower()]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
