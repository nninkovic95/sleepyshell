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
from pathlib import Path
from ui import Shell, Input, check, done


def notify(summary, body="body", timeout="8000", replaces=0, critical=False):
    """The notification's id, or 0 when the call failed."""
    hints = "{'urgency': <byte 2>}" if critical else "{}"
    r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                        "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
                        "Sleepytest", str(replaces), "", summary, body, "[]", hints, timeout], capture_output=True, text=True)
    m = re.search(r"uint32 (\d+)", r.stdout)
    return int(m.group(1)) if r.returncode == 0 and m else 0


def observe_holder(tree):
    """Keep the timer and transition events on the sandbox's toast window, even after its card is gone."""
    service = Path(tree) / "services/Notifs.qml"
    source = service.read_text()
    marker = "Singleton {\n    id: root"
    if source.count(marker) != 1:
        raise RuntimeError("cannot expose the sandbox's notification server")
    service.write_text(source.replace(marker, marker + "\n    readonly property alias testServer: server"))

    path = Path(tree) / "sleepybar/widgets/notifications/NotifPopups.qml"
    source = path.read_text()
    for marker, probe in [
        ("id: root", """
    property var testStarts: []
    property var testExpiries: []
    property int testEntrances: 0
    Connections {
        target: stack.add
        function onRunningChanged() {
            if (!stack.add.running)
                root.testEntrances++;
        }
    }"""),
        ("id: expiry", """
                    onRunningChanged: {
                        if (running)
                            root.testStarts = root.testStarts.concat([{id: card.notif.id, at: Date.now()}]);
                    }"""),
    ]:
        if source.count(marker) != 1:
            raise RuntimeError(f"cannot locate {marker} in the toast holder")
        source = source.replace(marker, marker + probe)
    # unpop removes the card and its timer before a second triggered listener can run.
    action = "Notifs.unpop(card.notif)"
    marker = "onTriggered: " + action
    if source.count(marker) != 1:
        raise RuntimeError("cannot locate the toast expiry handler")
    source = source.replace(marker, """onTriggered: {
                        root.testExpiries = root.testExpiries.concat([{id: card.notif.id, at: Date.now()}]);
                        """ + action + """;
                    }""")
    path.write_text(source)


DROPDOWN = "(Popouts.byName['notifications'] || [])[0]"
HOLDER = "SleepytestRegistry.wins.find(w => w && w.testStarts !== undefined && w.active)"
SHOWN = f"{HOLDER}.shownList.map(n => n.id)"

observe_holder(sys.argv[1])
s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
Input.move(1280, 1000)
check(s.until(f"!!{HOLDER}"), "the active toast holder is ready")

# ---- replaces_id ----
ids = []
shown = s.seen(f"{HOLDER}.wanted && {SHOWN}.length === 1 && find({{ text: 'Download 10%' }}).length > 0",
               lambda: ids.append(notify("Download 10%", timeout="1500")))
nid = ids[0]
check(bool(nid), "the bar answers on the notification bus")
check(shown is not None, "the first notification shows as a toast")
starts = f"{HOLDER}.testStarts.filter(e => e.id === {nid})"
expiries = f"{HOLDER}.testExpiries.filter(e => e.id === {nid})"
check(s.until(f"{expiries}.length === 1 && !{SHOWN}.includes({nid}) && Notifs.count === 1", 6),
      "the timer expires and the holder releases the toast into the list")
check(s.wait_gone(timeout=3, text="Download 10%"), "the first toast leaves the screen")

# Wait for the holder's real entry transition before replacing the card mid-countdown.
entered = s.js(f"{HOLDER}.testEntrances")
replaced = s.told("Notifs", "replaced", f"Notifs.list.some(n => n.id === {nid})",
                  lambda: notify("Download 50%", timeout="2500", replaces=nid))
check(replaced and s.until(f"{HOLDER}.testEntrances > {entered} && {SHOWN}.includes({nid})", 5)
      and s.visible(text="Download 50%"), "the app's update to it (replaces_id) shows as a toast again")
check(s.js("Notifs.count") == 1, "as the same notification, not a second one", str(s.js("Notifs.count")))
before = s.js(starts)
up = s.told("Notifs", "replaced", f"({{ shown: {SHOWN}, starts: {starts}, expired: {expiries}.length }})",
            lambda: notify("Download 90%", timeout="2500", replaces=nid)) or {}
restarted = (up.get("shown") == [nid] and up["expired"] == 1 and len(up["starts"]) == len(before) + 1)
check(restarted and s.visible(text="Download 90%"), "the update restarts the timer on the displayed toast", str(up))
gone = s.until(f"{expiries}.length === 2 && !{SHOWN}.includes({nid}) && {expiries}[1].at", 6)
check(restarted and gone and gone - up["starts"][-1]["at"] >= 2400,
      "the restarted timer gets its full time before the holder releases the toast", str([up, gone]))
check(s.wait_gone(timeout=3, text="Download 90%"), "and leaves the screen")

# ---- the open list takes the toasts ----
read_id = notify("Read in the list")
check(s.wait_visible(text="Read in the list"), "a new notification shows as a toast")
released = s.told(HOLDER, "wantedChanged", f"!{HOLDER}.wanted", lambda: s.js(f"{DROPDOWN}.open = true"))
check(s.wait_visible(text="Clear all"), "the bell's list opens")
check(released and s.until(f"!{HOLDER}.admitted.some(n => n.id === {read_id})", 3), "opening the list sends the toast into it")
normal = notify("Arrived while open")
urgent = notify("Urgent while open", critical=True)
check(s.until(f"Notifs.count === 4 && {SHOWN}.includes({urgent})"), "two more arrive while it is open")
check(normal and s.js(f"!{HOLDER}.admitted.concat({HOLDER}.waiting).some(n => n.id === {normal})"),
      "a normal one that arrives while the list is open gets no toast")
returned = s.told(HOLDER, "wantedChanged", f"{HOLDER}.wanted && {SHOWN}.includes({urgent})",
                  lambda: s.js(f"{DROPDOWN}.open = false"))
check(s.wait_gone(text="Clear all"), "the list closes")
check(returned and s.wait_visible(text="Urgent while open"), "an urgent one comes back: it stays until dismissed")
check(s.js(SHOWN) == [urgent], "only the urgent toast is in the holder")
check(not s.visible(text="Read in the list"), "the toast the list showed does not come back when it closes")
check(not s.visible(text="Arrived while open"), "nor the one that arrived while it was open")

# a toast dismissed while it is up (the card's notif turns null before the card goes)
dismissed = s.told(HOLDER, "admittedChanged", f"!{SHOWN}.includes({urgent})",
                   lambda: s.js(f"Notifs.list.find(n => n.id === {urgent}).dismiss(), 0"))
check(dismissed and s.wait_gone(timeout=3, text="Urgent while open"), "a dismissed toast goes")

# ---- Clear all and a late arrival ----
for i in range(1, 6):
    notify(f"Old {i}")
check(s.until("Notifs.count === 8"), "eight notifications wait in the list", str(s.js("Notifs.count")))
s.js(f"{DROPDOWN}.open = true")
check(s.wait_visible(text="Clear all"), "the list opens again")
s.still()   # the list has opened
check(s.told("Notifs", "clearingChanged", "Notifs.clearing", lambda: s.click(text="Clear all", top=True, rest=False)),
      "Clear all starts to clear")
check(s.told("Notifs.testServer", "notification", "Notifs.clearing && Notifs.list.some(n => n.summary === 'Late arrival')",
             lambda: notify("Late arrival")), "the new notification arrives during the sweep")
check(s.until("!Notifs.clearing && Notifs.count === 1", 10),
      "Clear all ends with one notification left", str(s.js("Notifs.count")))
check(s.js("Notifs.list.map(n => n.summary)") == ["Late arrival"], "the one that arrived while it ran",
      str(s.js("Notifs.list.map(n => n.summary)")))
check(s.js(f"{DROPDOWN}.open") is True, "the list stays open with it")
check(s.visible(text="Late arrival"), "and shows it")

errs = [e for e in s.errors() if not any(x in e for x in ("pipewire", "quickshell.network", "Network will not work"))]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
