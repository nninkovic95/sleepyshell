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


def starts(secs):
    """how many watched helpers started in `secs` seconds, by name (polled every 10 ms; each run takes far longer)"""
    seen = {}
    end = time.time() + secs
    while time.time() < end:
        seen.update(scripts())
        time.sleep(0.01)
    counts = {}
    for n in seen.values():
        counts[n] = counts.get(n, 0) + 1
    return counts


s = Shell.launch(sys.argv[1], "sleepysettings.qml")
s.wait(lambda: s.js("win.pages.length") > 0)
Input.move(5, 1400)
# the first answers come in, then nothing should run
check(s.wait(lambda: s.js("FileChecks.ready") is True and s.js("FileChecks.idleFound !== null") is True
             and s.js("FileChecks.keyreport !== null") is True, 15), "the file checks get their first answers",
      f"ready={s.js('FileChecks.ready')} idleFound={s.js('JSON.stringify(FileChecks.idleFound)')}")
time.sleep(2)
c = starts(5)
# a loop starts each script many times a second; a stray single run (a refresh someone asked for) is allowed
check(sum(c.values()) <= 3, "the untouched window starts no helper scripts in a loop", c)

for p in s.js("win.pages.map(p => ({ key: p.key, label: p.label }))") or []:
    entry = [e for e in s.find(text=p["label"]) if e["x"] < 200]
    if entry:
        Input.click(*s.centre(entry[0]))
        s.wait(lambda: s.js("win.tab") == p["key"], 5)
Input.move(5, 1400)
time.sleep(3)
c = starts(5)
check(sum(c.values()) <= 3, "nor after every tab has been shown", c)
errs = s.errors()
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
