"""Tier 2 (a change shows as applied but is not saved, or the preview never reaches the bar): the real bar and the real
settings window on the same test screen, linked over their socket.
  - the window links to the bar (its "Bar not running" note goes away);
  - a change in the window shows on the bar at once (live preview) and is not written yet;
  - Apply is saved by the bar (the bar is the writer while linked), and the window then shows nothing unapplied;
  - Discard takes the preview back off the bar."""
import sys
import tomllib
from pathlib import Path
from ui import Shell, Input, check, done, RUN

TOML = RUN / "s/sleepysettings.toml"


def written(key):
    try:
        data = tomllib.loads(TOML.read_text())
    except (OSError, ValueError):
        return None
    return next((v[key] for v in data.values() if isinstance(v, dict) and key in v), None)


bar = Shell.launch(sys.argv[1], "shell.qml", name="bar")
socket_path = Path(bar.until("Settings.socketPath"))
check(bar.file_event(socket_path, socket_path.is_socket), "the bar opens its settings socket")  # the bar opens it a moment after it starts
win = Shell.launch(sys.argv[1], "sleepysettings.qml", name="window")
check(win.until("Settings.linked", 10), "the window links to the bar")
check(win.wait_gone(objectName="linkNote"), "the 'Bar not running' note is gone")

dot_h = lambda: (bar.find(props={"wsId": 1}) or [{"h": None}])[0]["h"]
start = dot_h()
check(start == 30, "the bar starts at the default height", f"{start}")


def plus():
    win.reveal(props={"key": "barHeight"})
    steps = win.find(type="StepButton", inside={"props": {"key": "barHeight"}})
    Input.click(*win.centre(max(steps, key=lambda e: e["x"])))
    win.still()


win.tab("Sleepybar")
plus()
check(bar.until("find({props:{wsId:1}})[0].h === 31"), "a + in the window shows on the bar at once", f"bar height {dot_h()}")
check(written("barHeight") is None, "nothing is written before Apply")
win.apply()
check(win.file_event(TOML, lambda: written("barHeight") == 31), "Apply saves the value", f"file has {written('barHeight')!r}")
check(win.until("!('barHeight' in Settings.pending)"), "the window shows nothing unapplied after the bar saved it")
check(bar.js("Settings.stored('barHeight')") == 31, "the bar holds the saved value")

plus()
check(bar.until("find({props:{wsId:1}})[0].h === 32"), "a second + previews on the bar")
win.button("Discard")
check(bar.until("find({props:{wsId:1}})[0].h === 31"), "Discard takes the preview back off the bar", f"bar height {dot_h()}")
check(written("barHeight") == 31, "and leaves the saved value")

# Play of the urgent sound: the bar plays it, with the window's staged volume, and the window never connects to the
# audio server itself
from ui import commands
win.tab("Notifications")
win.reveal(props={"key": "urgentSoundVolume"})
steps = win.find(type="StepButton", inside={"props": {"key": "urgentSoundVolume"}})
if steps:  # a slider row has no step buttons; then the staged value is set the way the slider would
    Input.click(*win.centre(min(steps, key=lambda e: e["x"])))
else:
    win.js("Settings.stage('urgentSoundVolume', 50)")
check(win.until("Settings.pending.urgentSoundVolume != null && Settings.pending.urgentSoundVolume !== 100"), "a volume is staged in the window",
      f"{win.staged()}")
staged = win.staged().get("urgentSoundVolume")
before = len([c for c in commands() if c.startswith("RUN pw-play ")])
win.click(objectName="urgentPlay")
plays = lambda: [c for c in commands() if c.startswith("RUN pw-play ")][before:]
check(win.command_event(lambda: len(plays()) == 1), "Play in the window plays the urgent sound once", f"{plays()}")
want = f"{(staged / 100) ** 3:.5f}"
check(plays() and f'"--volume", "{want}"' in plays()[0], f"with the staged volume ({staged} %)", f"{plays()}")
check(not [e for e in win.log.read_text(errors="replace").splitlines() if "pipewire" in e.lower()],
      "played by the bar: the window did not connect to the audio server")

env_errors = ("pipewire", "quickshell.network", "Network will not work")
errs = [e for e in bar.errors() + win.errors() if not any(x in e for x in env_errors)]
check(not errs, "no QML errors in the bar or the window", "; ".join(errs[:3]))
done()
