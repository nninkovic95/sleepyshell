"""Tier 1 (a button that fails silently): without uwsm the session menu's Log out is dimmed, and a hold, a click and its
key run nothing and say that uwsm is missing; the other buttons still work. uwsm is made missing through Deps' test hook."""
import sys
import time
from ui import Shell, Input, check, done, commands, hypr_event

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
time.sleep(1)
s.js("Deps.fakeMissing = ['uwsm']")


def ran(word):
    return [c for c in commands() if c.startswith("RUN ") and word in c]


hypr_event("custom>>sleepyshell:toggle:session")
check(s.wait(lambda: s.visible(text="Log out")), "the session menu opens")
check(s.wait(lambda: s.js("Deps.needs(['uwsm'])") == "Needs uwsm (not installed)"), "Deps reports uwsm missing", "")

item = s.one(text="Log out")
Input.move(*s.centre(item))
Input.send("press")
pressed = time.monotonic()
# looked for during the hold: the line appears at the press and leaves after 1.8 s (SessionMenu.qml, hintTimer)
said = s.wait(lambda: s.visible(contains="uwsm"))
time.sleep(max(0, pressed + 1.5 - time.monotonic()))  # the ring would fill in 600 ms
Input.send("release")
check(said, "a hold on Log out says uwsm is missing")
check(not ran("uwsm"), "and runs nothing", f"{ran('uwsm')}")

Input.key("escape")
hypr_event("custom>>sleepyshell:toggle:session")
check(s.wait(lambda: s.visible(text="Log out")), "the menu opens again")
Input.key("e")
time.sleep(1.5)
check(not ran("uwsm"), "the Log out key runs nothing either", f"{ran('uwsm')}")

s.click(text="Sleep")
check(s.wait(lambda: ran("suspend")), "Sleep still runs at a click")
errs = [e for e in s.errors() if not any(x in e for x in ("pipewire", "quickshell.network", "Network will not work"))]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
