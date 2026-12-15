"""Tier 1 (a button that fails silently): without uwsm the session menu's Log out is dimmed, and a hold, a click and its
key run nothing and say that uwsm is missing; the other buttons still work. uwsm is made missing through Deps' test hook."""
# kit: alone
import sys
from ui import Shell, Input, check, done, commands, hypr_event

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
MENU = "Popouts.byName['session'][0]"
s.js("Deps.fakeMissing = ['uwsm']")


def ran(word):
    return [c for c in commands() if c.startswith("RUN ") and word in c]


hypr_event("custom>>sleepyshell:toggle:session")
check(s.wait(lambda: s.visible(text="Log out")), "the session menu opens")
check(s.wait(lambda: s.js("Deps.needs(['uwsm'])") == "Needs uwsm (not installed)"), "Deps reports uwsm missing", "")

item = s.settled(text="Log out")
Input.move(*s.centre(item))
# the line appears at the press and leaves after 1.8 s (SessionMenu.qml, hintTimer), so the shell itself looks for it
said = s.seen("find({contains: 'uwsm'}).length", lambda: Input.send("press"))
idle = s.js(MENU + ".held") == -1 and s.js(MENU + ".open") is True  # still pressed: no ring runs, nothing ran
Input.send("release")
check(said is not None, "a hold on Log out says uwsm is missing")
check(idle and not ran("uwsm"), "and runs nothing", f"{ran('uwsm')}")

Input.key("escape")
s.wait(lambda: s.js(MENU + ".open") is False)
hypr_event("custom>>sleepyshell:toggle:session")
check(s.wait(lambda: s.visible(text="Log out")), "the menu opens again")
said = s.seen("find({contains: 'uwsm'}).length", lambda: Input.key("e"))
check(said is not None and s.js(MENU + ".open") is True and not ran("uwsm"), "the Log out key says so too and runs nothing", f"{ran('uwsm')}")

s.click(text="Sleep")
check(s.wait(lambda: ran("suspend")), "Sleep still runs at a click")
check(not ran("uwsm"), "and no Log out came late", f"{ran('uwsm')}")
errs = [e for e in s.errors() if not any(x in e for x in ("pipewire", "quickshell.network", "Network will not work"))]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
