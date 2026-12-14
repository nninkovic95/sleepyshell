"""bar/osk-look.test.py: how the desktop's on-screen keyboard looks (sleepybar/popups/keyboard/OskPanel.qml).

Screenshots of the keyboard, compared with tests/refs/osk-*.png: at rest, with K held down (its cap sunk onto its base,
no side showing), and with Fn on (the F keys' media marks filled, the shell tools' icons shown). `tests/run.sh
--update-refs bar/osk-look.test.py` keeps them in tests/jobs/failed/ as candidate references, to look at while the
keycaps are designed after the user's Redragon K557."""
import sys
import time

from ui import Input, check, compare, done, hypr_event, shot
sys.path.insert(0, __import__("pathlib").Path(sys.argv[0]).resolve().parent.as_posix())
from centre_probes import launch

ENV_ERRORS = ("pipewire", "quickshell.network", "Network will not work")
s = launch(sys.argv[1])
hypr_event("custom>>sleepyshell:toggle:keyboard")
check(s.wait(lambda: s.visible(objectName="osk-key-k"), 5), "the keyboard opens")
time.sleep(0.5)
kb = s.one(objectName="osk-panel")
region = (kb["x"], kb["y"], kb["w"], kb["h"])
tmp = __import__("pathlib").Path(sys.argv[1]).parent


def look(name, what):
    time.sleep(0.3)   # the caps' 70 ms move, and a frame
    ok, why = compare(shot(tmp / f"{name}.png", region), name)
    check(ok, what, why)


Input.move(5, 5)
look("osk-rest", "the keyboard at rest looks as its reference")

k = s.one(objectName="osk-key-k")
Input.move(k["x"] + k["w"] / 2, k["y"] + k["h"] / 2)
Input.send("press", "left")
look("osk-k-held", "with K held down, as its reference")
Input.send("release", "left")

s.click(objectName="osk-key-fn")
Input.move(5, 5)
look("osk-fn", "with Fn on, as its reference")

errs = [e for e in s.errors() if not any(x in e for x in ENV_ERRORS)]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
