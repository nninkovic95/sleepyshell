"""Tier 2 (the bar keeps the machine busy while nothing happens): at rest the islands draw no frames, also after
each island has been hovered and left. A window that draws on every frame while nothing moves (a running animation,
a timer that changes a drawn value, a binding that keeps flipping) spins the GPU and fans for as long as the bar is up.

Every window's frames are counted through its backing Qt Quick window's frameSwapped signal. A clock that shows
seconds may draw once a second, so up to two frames a second per window are allowed; a running animation draws
about sixty."""
import sys
from ui import Shell, Input, check, done

SECS = 5
PER_SEC = 2

COUNT = """(function () {
    const c = {};
    sleepytestDriver.scan().wins.forEach((w, i) => {
        // the Qt Quick window behind a Quickshell window is reached from inside it: an empty item's Window.window
        const probe = w.obj.contentItem ? Qt.createQmlObject("import QtQuick; Item { readonly property var qw: Window.window }", w.obj.contentItem, "sleepytestFrames" + i) : null;
        const bw = probe ? probe.qw : null;
        c[i] = { type: w.info.type, visible: w.info.visible, w: w.info.width, h: w.info.height, n: 0, counted: !!bw };
        if (bw)
            bw.frameSwapped.connect(() => c[i].n++);
    });
    sleepytestDriver.recProbe = () => c;
    return Object.keys(c).length;
})()"""


def frames(label):
    """frames each visible window draws in SECS seconds, then a check that none of them keeps drawing"""
    s.js("(function () { const c = sleepytestDriver.recProbe(); for (const k in c) c[k].n = 0; })()")
    s.after(SECS * 1000)
    c = s.js("sleepytestDriver.recProbe()") or {}
    shown = {k: v for k, v in c.items() if v["visible"]}
    busy = {k: v for k, v in shown.items() if v["n"] > PER_SEC * SECS}
    print(f"  {label}: " + ", ".join(f"{v['type']} {v['w']}x{v['h']}: {v['n']}" for v in shown.values()))
    check(not busy, f"{label}: no island keeps drawing ({SECS} s)",
          "; ".join(f"{v['type']} {v['w']}x{v['h']} drew {v['n']} frames" for v in busy.values()))
    return shown


s = Shell.launch(sys.argv[1], "shell.qml")
Input.move(5, 700)
s.until("OsdState.armed", 10)   # the last of the start's own timers (2 s)
s.still()
n = s.js(COUNT)
check(isinstance(n, int) and n > 0, "the bar's windows are found", n)
# a hidden window may have no Qt Quick window yet; every shown one must be counted, or its zero means nothing
counted = s.js("(function () { const c = sleepytestDriver.recProbe(); return Object.values(c).every(v => v.counted || !v.visible); })()")
check(counted is True, "every shown window's frames can be counted", s.js("JSON.stringify(sleepytestDriver.recProbe())"))

frames("after start")

# hover every visible panel island, leave it, and let it settle
for w in s.windows():
    if w["kind"] == "panel" and w["visible"] and "x" in w:
        Input.move(int(w["x"] + w["width"] / 2), int(w["y"] + min(w["height"] / 2, 10)))
        s.still()
        Input.move(5, 700)
        s.until("Popouts.current === null", 5)
        s.still()
frames("after each island was hovered and left")

env_errors = ("pipewire", "quickshell.network", "Network will not work")
errs = [e for e in s.errors() if not any(x in e for x in env_errors)]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
