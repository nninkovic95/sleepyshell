"""Tier 2 (the window keeps the machine busy while nothing happens): an open, untouched settings window starts no
helper scripts in a loop, before and after every tab has been shown, and the file checks still get their first
answers (FileChecks: filecheck.py, idle.py --find, hyprconf.py keyreport-state)."""
import os
import sys
import time
from ui import Shell, Input, check, done

WATCHED = ("idle.py", "filecheck.py", "hyprconf.py")


def scripts():
    """pid -> script name of every watched helper running now (the sandbox sees only its own processes)"""
    out = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            argv = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
        except OSError:
            continue
        for a in argv[:3]:
            n = os.path.basename(a.decode(errors="replace"))
            if n in WATCHED:
                out[pid] = n
    return out


def quiet(frames=90, timeout=15):
    """Pause until no watched helper ran on `frames` frames in a row of the window's own clock (each run lasts several
    frames). Returns the helpers seen, by name, and whether it came to rest: a loop, which starts each script many times a
    second, never does."""
    seen, left, end = {}, frames, time.monotonic() + timeout
    while left and time.monotonic() < end:
        now = scripts()
        seen.update(now)
        left = frames if now else left - 1
        s.frames(1)
    counts = {}
    for n in seen.values():
        counts[n] = counts.get(n, 0) + 1
    return left == 0, counts


s = Shell.launch(sys.argv[1], "sleepysettings.qml")
s.until("win.pages.length > 0")
Input.move(5, 1400)
# the first answers come in, then nothing should run
check(s.until("FileChecks.ready && FileChecks.idleFound !== null && FileChecks.keyreport !== null", 15), "the file checks get their first answers",
      f"ready={s.js('FileChecks.ready')} idleFound={s.js('JSON.stringify(FileChecks.idleFound)')}")
rest, c = quiet()
check(rest, "the untouched window starts no helper scripts in a loop", c)

for p in s.js("win.pages.map(p => ({ key: p.key, label: p.label }))") or []:
    entry = [e for e in s.find(text=p["label"]) if e["x"] < 200]
    if entry:
        Input.click(*s.centre(entry[0]))
        s.equals("win.tab", p["key"], 5)
Input.move(5, 1400)
rest, c = quiet()
check(rest, "nor after every tab has been shown", c)
errs = s.errors()
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
