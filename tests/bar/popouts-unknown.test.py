"""Tier 1 (anything a script can send over IPC or a Hyprland bind): `toggle` with a name that is no popup is refused
cleanly. Names Object already has ("constructor", "__proto__", "hasOwnProperty") used to be found in the name map and throw;
a plain unknown name did nothing and said nothing. Now each call gives one plain log line, throws nothing and opens or
closes nothing, and a real name still works afterwards."""
import sys
from ui import Shell, check, done, hypr_event

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
s.still()

REFUSED = "popouts: no popup named"
STATE = ("({current: Popouts.current === null ? null : String(Popouts.current),"
         " names: Object.keys(Popouts.byName).sort(),"
         " open: Object.keys(Popouts.byName).filter(k => Popouts.byName[k].some(p => p.open))})")


def refusals():
    return [l for l in s.log.read_text(errors="replace").splitlines() if REFUSED in l]


def state():
    return s.js(STATE)


before = state()
check(before["names"] and not before["open"] and before["current"] is None, "the bar registered its popups, none open", f"{before}")
errors_before = len(s.errors())

bad = ["nosuch", "constructor", "toString", "__proto__", "hasOwnProperty"]
for n, name in enumerate(bad, 1):
    s.call("sleepybar", "toggle", name)
    check(s.file_event(s.log, lambda: len(refusals()) >= n, 4), f"IPC toggle {name!r} is refused with a log line", f"{refusals()[-2:]}")
hypr_event("custom>>sleepyshell:toggle:constructor")
check(s.file_event(s.log, lambda: len(refusals()) >= len(bad) + 1, 4), "the same name from a Hyprland bind is refused too")
# one more by each way: a second line for an earlier call would come before theirs
s.call("sleepybar", "toggle", "lastcall")
s.file_event(s.log, lambda: any('"lastcall"' in l for l in refusals()), 4)
hypr_event("custom>>sleepyshell:toggle:lastevent")
s.file_event(s.log, lambda: any('"lastevent"' in l for l in refusals()), 4)

lines = refusals()
asked = bad + ["constructor", "lastcall", "lastevent"]
check(len(lines) == len(asked), "one line per refused call, no more", f"{len(lines)}: {lines[-3:]}")
check(all(f'"{name}"' in l for name, l in zip(asked, lines)), "each line names what was asked", f"{lines}")
check(state() == before, "nothing opened, closed or changed", f"{before} -> {state()}")
env_errors = ("pipewire", "quickshell.network", "Network will not work")
errs = [e for e in s.errors()[errors_before:] if not any(x in e for x in env_errors)]
check(not errs, "no exception or QML error from the refused calls", "; ".join(errs[:3]))

s.call("sleepybar", "toggle", "session")
check(s.wait_visible(text="Shut down"), "a real popup still opens afterwards")
check(len(refusals()) == len(lines), "a real name is not refused")
done()
