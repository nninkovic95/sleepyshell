"""Tier 3 (a notification missed, or shown again long after it was read): toasts, their timers and Clear all.
  - an app that updates its notification (replaces_id) gets a toast again, the same entry in the list, not a second;
  - a toast still up when its app updates it gets a full time again instead of timing out on its first timer;
  - opening the bell's list sends the normal toasts into it: they do not come back when it closes, and one that
    arrives while it is open shows in the list only; an urgent one still comes back;
  - a toast dismissed while it is up goes without a script error (its notification turns null first);
  - Clear all removes what was listed when it was clicked, and leaves one that arrives while the cards swipe out."""
import re
import subprocess
import sys
import time
from ui import Shell, Input, check, done


def notify(summary, body="body", timeout="8000", replaces=0, critical=False):
    """The notification's id, or 0 when the call failed."""
    hints = "{'urgency': <byte 2>}" if critical else "{}"
    r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                        "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
                        "Sleepytest", str(replaces), "", summary, body, "[]", hints, timeout], capture_output=True, text=True)
    m = re.search(r"uint32 (\d+)", r.stdout)
    return int(m.group(1)) if r.returncode == 0 and m else 0


def popups():
    return s.js("Notifs.popups.map(n => n.summary)") or []


DROPDOWN = "(Popouts.byName['notifications'] || [])[0]"

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
Input.move(1280, 1000)

# ---- replaces_id ----
nid = s.wait(lambda: notify("Download 10%", timeout="1500"))
check(bool(nid), "the bar answers on the notification bus")
check(s.wait(lambda: s.visible(text="Download 10%")), "the first notification shows as a toast")
check(s.wait_gone(timeout=6, text="Download 10%"), "and times out into the list")
notify("Download 50%", timeout="3000", replaces=nid)
check(s.wait(lambda: s.visible(text="Download 50%"), timeout=3), "the app's update to it (replaces_id) shows as a toast again")
check(s.js("Notifs.count") == 1, "as the same notification, not a second one", str(s.js("Notifs.count")))
time.sleep(2.0)
notify("Download 90%", timeout="3000", replaces=nid)
time.sleep(2.0)
# 4 s after the toast came up, past its first 3 s timer: the second update gave it a full time again
check(s.visible(text="Download 90%"), "a toast updated while it is up gets its full time again")
check(s.wait_gone(timeout=5, text="Download 90%"), "and then times out")

# ---- the open list takes the toasts ----
notify("Read in the list")
check(s.wait(lambda: s.visible(text="Read in the list")), "a new notification shows as a toast")
s.js(f"{DROPDOWN}.open = true")
check(s.wait(lambda: s.visible(text="Clear all")), "the bell's list opens")
check(s.wait(lambda: "Read in the list" not in popups(), timeout=3), "opening the list sends the toast into it", str(popups()))
notify("Arrived while open")
notify("Urgent while open", critical=True)
check(s.wait(lambda: s.js("Notifs.count") == 4), "two more arrive while it is open")
time.sleep(0.5)
check("Arrived while open" not in popups(), "a normal one that arrives while the list is open gets no toast", str(popups()))
s.js(f"{DROPDOWN}.open = false")
check(s.wait(lambda: not s.visible(text="Clear all")), "the list closes")
time.sleep(1.0)
check(not s.visible(text="Read in the list"), "the toast the list showed does not come back when it closes")
check(not s.visible(text="Arrived while open"), "nor the one that arrived while it was open")
check(s.wait(lambda: s.visible(text="Urgent while open")), "an urgent one comes back: it stays until dismissed")

# a toast dismissed while it is up (the card's notif turns null before the card goes)
s.js("Notifs.list.find(n => n.summary === 'Urgent while open').dismiss(), 0")
check(s.wait_gone(timeout=3, text="Urgent while open"), "a dismissed toast goes")

# ---- Clear all and a late arrival ----
for i in range(1, 6):
    notify(f"Old {i}")
check(s.wait(lambda: s.js("Notifs.count") == 8), "eight notifications wait in the list", str(s.js("Notifs.count")))
s.js(f"{DROPDOWN}.open = true")
check(s.wait(lambda: s.visible(text="Clear all")), "the list opens again")
time.sleep(0.8)
s.click(text="Clear all", top=True)
# the sweep takes at least 100 ms a card, so this one arrives while it runs
notify("Late arrival")
check(s.wait(lambda: s.js("Notifs.clearing") is False and s.js("Notifs.count") == 1, timeout=10),
      "Clear all ends with one notification left", str(s.js("Notifs.count")))
check(s.js("Notifs.list.map(n => n.summary)") == ["Late arrival"], "the one that arrived while it ran",
      str(s.js("Notifs.list.map(n => n.summary)")))
check(s.js(f"{DROPDOWN}.open") is True, "the list stays open with it")
check(s.visible(text="Late arrival"), "and shows it")

errs = [e for e in s.errors() if not any(x in e for x in ("pipewire", "quickshell.network", "Network will not work"))]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
