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
# the shell watches every frame from before the call: on a slow machine a 1.5 s toast can be over when the call returns
ids = []
shown = s.seen("find({ text: 'Download 10%' }).length > 0",
               lambda: ids.append(notify('Download 10%', timeout='1500')))
nid = ids[0]
check(bool(nid), "the bar answers on the notification bus")
check(shown is not None, "the first notification shows as a toast")
check(s.wait_gone(timeout=6, text="Download 10%"), "and times out into the list")
notify("Download 50%", timeout="2500", replaces=nid)
check(s.wait_visible(text="Download 50%"), "the app's update to it (replaces_id) shows as a toast again")
check(s.js("Notifs.count") == 1, "as the same notification, not a second one", str(s.js("Notifs.count")))
s.still()   # the toast has come in, so part of its first time is gone
first = s.js(f"Notifs.times[{nid}]")
up = s.told("Notifs", "replaced", f"({{ at: Notifs.times[{nid}], up: Notifs.popups.some(n => n.id === {nid}) }})",
            lambda: notify("Download 90%", timeout="2500", replaces=nid)) or {}
check(up.get("up") and up["at"] - first >= 300 and s.visible(text="Download 90%"), "a second update comes while the toast is up", str([first, up]))
# the shell's own clock: on its first timer the toast would go at least 300 ms earlier
gone = s.until(f"!Notifs.popups.some(n => n.id === {nid}) && Date.now()", 6)
check(gone and up and gone - up["at"] >= 2400, "it gets its full time again, and then times out", str([up, gone]))
check(s.wait_gone(timeout=3, text="Download 90%"), "and leaves the screen")

# ---- the open list takes the toasts ----
notify("Read in the list")
check(s.wait_visible(text="Read in the list"), "a new notification shows as a toast")
s.js(f"{DROPDOWN}.open = true")
check(s.wait_visible(text="Clear all"), "the bell's list opens")
check(s.until("!Notifs.popups.some(n => n.summary === 'Read in the list')", 3), "opening the list sends the toast into it", str(popups()))
notify("Arrived while open")
notify("Urgent while open", critical=True)
# the shell pops a toast in the same step that counts the notification, so its answer is final
check(s.until("Notifs.count === 4 && Notifs.popups.some(n => n.summary === 'Urgent while open')"), "two more arrive while it is open")
check("Arrived while open" not in popups(), "a normal one that arrives while the list is open gets no toast", str(popups()))
s.js(f"{DROPDOWN}.open = false")
check(s.wait_gone(text="Clear all"), "the list closes")
check(s.wait_visible(text="Urgent while open"), "an urgent one comes back: it stays until dismissed")
s.still()   # every toast that comes back is in place
check(not s.visible(text="Read in the list"), "the toast the list showed does not come back when it closes")
check(not s.visible(text="Arrived while open"), "nor the one that arrived while it was open")

# a toast dismissed while it is up (the card's notif turns null before the card goes)
s.js("Notifs.list.find(n => n.summary === 'Urgent while open').dismiss(), 0")
check(s.wait_gone(timeout=3, text="Urgent while open"), "a dismissed toast goes")

# ---- Clear all and a late arrival ----
for i in range(1, 6):
    notify(f"Old {i}")
check(s.until("Notifs.count === 8"), "eight notifications wait in the list", str(s.js("Notifs.count")))
s.js(f"{DROPDOWN}.open = true")
check(s.wait_visible(text="Clear all"), "the list opens again")
s.still()   # the list has opened
s.click(text="Clear all", top=True, rest=False)
check(s.until("Notifs.clearing"), "Clear all starts to clear")
# the sweep takes at least 100 ms a card, so this one arrives while it runs
notify("Late arrival")
check(s.until("!Notifs.clearing && Notifs.count === 1", 10),
      "Clear all ends with one notification left", str(s.js("Notifs.count")))
check(s.js("Notifs.list.map(n => n.summary)") == ["Late arrival"], "the one that arrived while it ran",
      str(s.js("Notifs.list.map(n => n.summary)")))
check(s.js(f"{DROPDOWN}.open") is True, "the list stays open with it")
check(s.visible(text="Late arrival"), "and shows it")

errs = [e for e in s.errors() if not any(x in e for x in ("pipewire", "quickshell.network", "Network will not work"))]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
