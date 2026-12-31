import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepybar.widgets.notifications

// The harness of tests/notif_actions.py, which copies it as shell.qml into a throwaway shell folder: the real Notifs,
// card and one-line toast, sent to over the runner's own bus, and a watcher of the signals the sender would get.
// Every step waits for a command to end or a signal to come; the runner holds the only timeout.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var failures: []
    property var run: null
    property bool watching: false
    property bool awaiting: false
    property var invoked: []

    function check(ok, what) {
        if (!ok)
            failures.push(what);
    }
    function finish() {
        watcher.running = false;
        console.log("NOTIFTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.quit();
    }
    function call(command) {
        caller.command = command;
        caller.running = true;
        return true;
    }
    function send(summary, actions) {
        return call(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
            "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify", "Agent",
            "0", "", summary, "body", actions, "@a{sv} {}", "0"]);
    }
    function next() {
        try {
            if (run.next().done)
                finish();
        } catch (e) {
            failures.push("error: " + e);
            finish();
        }
    }
    // every item under `item` with this objectName, in order
    function findAll(item, name, out) {
        out = out ?? [];
        if (item.objectName === name)
            out.push(item);
        for (const c of item.children)
            findAll(c, name, out);
        return out;
    }
    function labels(item) {
        return findAll(item, "action").map(b => b.text);
    }

    Process {
        id: caller
        onExited: code => {
            t.check(code === 0, "a command failed: " + caller.command.join(" "));
            Qt.callLater(t.next);
        }
    }

    // what the sender hears: its ActionInvoked signals
    Process {
        id: watcher
        command: ["gdbus", "monitor", "--session", "--dest", "org.freedesktop.Notifications"]
        stdout: SplitParser {
            onRead: line => {
                const hit = /ActionInvoked \(uint32 \d+, '([^']*)'\)/.exec(line);
                if (hit) {
                    t.invoked = t.invoked.concat([hit[1]]);
                    if (t.awaiting) {
                        t.awaiting = false;
                        Qt.callLater(t.next);
                    }
                } else if (!t.watching && line.includes("is owned by")) {
                    t.watching = true;
                    Qt.callLater(t.next);
                }
            }
        }
    }

    FloatingWindow {
        Loader {
            id: row
            property var notif: null
            property bool pill: false
            active: false
            sourceComponent: CompactToast {
                width: 420
                notif: row.notif
                pill: row.pill
            }
        }

        Loader {
            id: card
            property var notif: null
            active: false
            sourceComponent: NotifCard {
                width: 420
                notif: card.notif
            }
        }
    }

    function* steps() {
        yield call(["gdbus", "wait", "--session", "--timeout", "30", "org.freedesktop.Notifications"]);
        watcher.running = true;
        yield true;

        // ---- a sender with more and longer actions than are shown ----
        const many = ["default", "Open", "a0", "<b>Approve</b>", "a1", "x".repeat(500)];
        for (let i = 2; i < 9; i++)
            many.push("a" + i, "Choice " + i);
        yield send("Many", "[" + many.map(s => "'" + s + "'").join(", ") + "]");
        row.notif = Notifs.list[0];
        row.active = true;
        const shown = labels(row.item);
        check(shown.length === 6, "the one-line toast shows " + shown.length + " actions, not 6");
        check(shown[0] === "<b>Approve</b>", "markup is not shown as sent: " + shown[0]);
        check(shown[1] === "x".repeat(60), "a long label is not cut to 60");
        check(!shown.includes("Open"), "the default action has a button");
        card.notif = Notifs.list[0];
        card.active = true;
        check(JSON.stringify(labels(card.item)) === JSON.stringify(shown), "the card shows other actions");
        card.active = false;
        // a pill has room for its icon and title only
        row.active = false;
        row.pill = true;
        row.active = true;
        check(labels(row.item).length === 0, "a pill shows actions");
        row.active = false;
        row.pill = false;
        check(Notifs.count === 1, "showing it used it up: " + Notifs.count);
        Notifs.clearAll();

        // ---- a click on a button runs that action, and nothing runs before ----
        yield send("Approve?", "['default', 'Open', 'approve', 'Approve', 'deny', 'Deny']");
        row.notif = Notifs.list[0];
        row.active = true;
        check(labels(row.item).join() === "Approve,Deny", "buttons: " + labels(row.item).join());
        const approve = findAll(row.item, "action")[0];
        if (approve) {
            awaiting = true;
            approve.clicked(Qt.LeftButton);
            row.active = false;
            yield true;
        }
        check(invoked.join() === "approve", "the sender heard: " + invoked.join());
        check(Notifs.count === 0, "answered and still listed: " + Notifs.count);
    }

    Component.onCompleted: {
        // made here, so that the server is on the bus before the first step waits for it
        check(Notifs.count === 0, "not empty at the start");
        run = steps();
        next();
    }
}
