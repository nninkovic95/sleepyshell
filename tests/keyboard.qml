import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.services
import qs.sleepybar
import qs.sleepybar.components
import qs.sleepybar.widgets.network

// The harness of tests/keyboard.py, which copies it as shell.qml into a throwaway shell folder: the whole Bar of one
// monitor, its layer surfaces stood in by plain windows that only say which keyboard focus they ask for (`keysAsked`),
// the Notification server of a private bus, and key presses sent into the windows. Each step waits until what it asks
// for is there; the runner holds the only timeout, and the last line says which step it was.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var steps: null
    property var waiting: null
    property bool stepping: false

    function check(ok, what) {
        console.log("KEYTEST " + (ok ? "ok " : "FAIL ") + what);
    }
    // for `yield`: go on once done() holds
    function until(what, done) {
        console.log("KEYTEST waiting: " + what);
        return done;
    }
    Timer {
        running: true
        repeat: true
        interval: 10
        onTriggered: {
            // sending a key handles events meanwhile, this timer's too: no step starts inside another
            if (t.stepping || t.waiting && !t.waiting())
                return;
            t.stepping = true;
            const step = t.steps.next();
            t.stepping = false;
            if (step.done) {
                running = false;
                console.log("KEYTEST done");
                Qt.quit();
            } else
                t.waiting = step.value;
        }
    }

    Sleepybar {
        id: bar
        modelData: Quickshell.screens[0]
    }
    // a tile with a chevron and a password prompt, which the offscreen run has no devices to show
    FloatingWindow {
        implicitWidth: 400
        implicitHeight: 200

        property int closed: 0
        property int expanded: 0
        property int cancelled: 0
        id: spare

        Shortcut {
            sequence: "Escape"
            onActivated: spare.closed++
        }
        Tile {
            id: chevronTile
            width: 300
            expandable: true
            onExpand: spare.expanded++
        }
        WifiPassword {
            id: prompt
            y: 60
            width: 300
            onCancelled: spare.cancelled++
        }
    }
    Component {
        id: keyboard
        TestEvent {}
    }
    property var keyboards: []
    // what types and points in the window `item` is in
    function events(item) {
        const w = item.Window.window;
        let entry = t.keyboards.find(e => e.window === w);
        if (!entry) {
            entry = {
                window: w,
                events: keyboard.createObject(w.contentItem)
            };
            t.keyboards.push(entry);
        }
        return entry.events;
    }
    // for `yield`: the keys go to the window `item` is in, as the compositor would hand them over
    function typeInto(item) {
        const w = item.Window.window;
        w.requestActivate();
        return until("the window has the keyboard", () => item.Window.active);
    }
    // a key press and release
    function key(item, k) {
        events(item).keyClick(k, Qt.NoModifier, -1);
    }

    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children) {
            const hit = find(c, test);
            if (hit)
                return hit;
        }
        return null;
    }
    // the item with the keyboard, and whether its focus mark shows
    function focused(item) {
        return item.Window.activeFocusItem;
    }
    function marked(item) {
        return item !== null && t.find(item, i => i.objectName === "focusMark" && i.visible) !== null;
    }

    Process {
        id: caller
    }
    function send(summary) {
        caller.command = ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
            "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify", summary, "0", "",
            summary, "text", "['default', 'Open']", "@a{sv} {}", "0"];
        caller.running = true;
    }
    // the sender takes its Notification back
    function withdraw(notif) {
        caller.command = ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
            "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.CloseNotification", String(notif.id)];
        caller.running = true;
    }
    Process {
        id: server
        command: ["gdbus", "wait", "--session", "--timeout", "30", "org.freedesktop.Notifications"]
        running: true
    }

    function* run() {
        yield until("the Notification server", () => !server.running);
        const registry = Popouts.byName;
        const centre = registry["clock"][0];
        const sysinfo = registry["sysinfo"][0];
        const network = registry["network"][0];
        const bell = () => registry["notifications"]?.[0];
        const inBar = bar.dropLayer;
        const none = WlrKeyboardFocus.None;
        const mine = WlrKeyboardFocus.Exclusive;

        // ---- Escape closes a Dropdown; keys are taken only while it is open ----
        check(bar.keysAsked === none, "the closed Bar asks for no keys");
        Popouts.toggle("network");
        check(network.open && bar.keysAsked === mine, "an open Dropdown takes the keys");
        yield typeInto(inBar);
        key(inBar, Qt.Key_Escape);
        check(!network.open, "Escape closes it");
        check(bar.keysAsked === none, "and the keys are given back");

        sysinfo.hover = true;
        sysinfo.open = true;
        check(bar.keysAsked === none, "a hover panel takes no keys");
        sysinfo.open = false;
        sysinfo.hover = false;

        Popouts.toggle("sysinfo");
        check(centre.keysAsked === mine, "a card under the Centre island takes the keys");
        yield typeInto(centre.contentItem);
        key(centre.contentItem, Qt.Key_Escape);
        check(!sysinfo.open && centre.keysAsked === none, "and Escape closes it");

        // ---- the Control centre ----
        check(centre.keysAsked === none, "the closed Centre island asks for no keys");
        Popouts.toggle("clock");
        check(centre.keysAsked === mine, "the Control centre opened by name takes the keys");
        const grown = () => until("the Control centre is there", () => centre.progress === 1);
        yield grown();
        const reach = test => {
            for (let i = 0; i < 40; i++) {
                key(centre.contentItem, Qt.Key_Tab);
                const f = focused(centre.contentItem);
                if (f && test(f))
                    return f;
            }
            return null;
        };
        const tile = label => reach(f => f.label === label && f.sub !== undefined);
        let f = tile("Do not disturb");
        check(marked(f), "Tab reaches a tile, which shows that it has the keys");
        const dnd = Notifs.dnd;
        key(centre.contentItem, Qt.Key_Space);
        check(Notifs.dnd !== dnd, "Space does what a click on it does");
        key(centre.contentItem, Qt.Key_Return);
        check(Notifs.dnd === dnd, "Enter does too");
        const first = f;
        f = tile("Keep awake");
        key(centre.contentItem, Qt.Key_Enter);
        check(Caffeine.on, "the keypad's Enter too");
        check(marked(f) && !marked(first), "the mark goes with the focus");
        f = reach(x => x.label === "Wallpapers" && x.requires !== undefined);
        check(marked(f), "Tab reaches a tool");
        key(centre.contentItem, Qt.Key_Return);
        yield until("Enter on a tool runs it", () => registry["wallpaper"][0].open);
        check(!centre.open && centre.keysAsked === none, "and the Control centre has given the keys back");
        registry["wallpaper"][0].open = false;

        Popouts.toggle("clock");
        yield grown();
        check(!marked(focused(centre.contentItem)), "no mark left over when it opens again");
        yield typeInto(centre.contentItem);
        key(centre.contentItem, Qt.Key_Escape);
        check(!centre.open && centre.keysAsked === none, "Escape closes the Control centre");

        // ---- hover takes no keys ----
        const point = y => events(centre.contentItem).mouseMove(centre.contentItem, centre.width / 2, y, -1, Qt.NoButton, Qt.NoModifier);
        point(-10);
        yield until("the pointer is away", () => !centre.pointerOn);
        point(8);
        yield until("hover opens the Control centre", () => centre.open);
        check(centre.keysAsked === none, "opened by hover it takes no keys");
        const clock = find(centre.contentItem, i => i.clockClicked !== undefined);
        clock.clockClicked();
        check(centre.keysAsked === mine, "a click on the clock then takes them");
        centre.open = false;

        // ---- the Notification list ----
        for (const s of ["one", "two", "three"]) {
            const before = Notifs.count;
            send(s);
            yield until("Notification " + s, () => !caller.running && Notifs.count > before);
        }
        yield until("the bell", () => bell() !== undefined);
        Popouts.toggle("notifications");
        const list = () => find(bell().panel, i => i.itemAtIndex !== undefined);
        const picked = () => [0, 1, 2].filter(i => list().itemAtIndex(i) && marked(list().itemAtIndex(i)));
        yield until("the list", () => list().count === 3 && list().itemAtIndex(2) !== null);
        yield typeInto(inBar);
        check(picked().length === 0, "nothing is marked before a key");
        key(inBar, Qt.Key_Down);
        check(String(picked()) === "0", "Down marks the first: " + picked());
        key(inBar, Qt.Key_Down);
        check(String(picked()) === "1", "and then the next: " + picked());
        key(inBar, Qt.Key_Tab);
        check(String(picked()) === "2", "Tab walks on: " + picked());
        key(inBar, Qt.Key_Down);
        check(String(picked()) === "2", "and stops at the end: " + picked());
        key(inBar, Qt.Key_Up);
        check(String(picked()) === "1", "Up goes back: " + picked());
        t.withdraw(list().itemAtIndex(1).notif);
        yield until("the sender takes the marked one back", () => !caller.running && Notifs.count === 2 && list().count === 2);
        check(picked().length === 0, "no other card gets the mark: " + picked());
        key(inBar, Qt.Key_Return);
        check(Notifs.count === 2 && bell().open, "and Enter runs nothing");
        send("four");
        yield until("Notification four", () => !caller.running && Notifs.count === 3 && list().count === 3 && list().itemAtIndex(2) !== null);
        key(inBar, Qt.Key_Down);
        key(inBar, Qt.Key_Down);
        const second = list().itemAtIndex(1).notif.summary;
        send(second);
        yield until("a repeat of the marked one", () => !caller.running && Notifs.count === 4 && list().count === 3);
        yield until("the mark on the repeat", () => picked().length === 1 && list().itemAtIndex(picked()[0]).notif.summary === second);
        key(inBar, Qt.Key_Delete);
        yield until("Delete dismisses the marked one", () => Notifs.count === 2 && list().count === 2);
        check(!Notifs.groupedList.some(n => n.summary === second), "the marked one is gone");
        const marked2 = list().itemAtIndex(picked()[0] ?? 0).notif.summary;
        key(inBar, Qt.Key_Return);
        yield until("Enter activates the marked one", () => Notifs.count === 1);
        check(!Notifs.groupedList.some(n => n.summary === marked2), "the one that was marked");
        check(!bell().open && bar.keysAsked === none, "and the list closes, as after a click");

        Popouts.toggle("notifications");
        key(inBar, Qt.Key_Escape);
        check(!bell().open, "Escape closes the list");

        // ---- the chevron, and a field that uses Escape itself ----
        yield typeInto(chevronTile);
        key(chevronTile, Qt.Key_Tab);
        key(chevronTile, Qt.Key_Tab);
        check(marked(focused(chevronTile)) && focused(chevronTile) !== chevronTile, "Tab reaches the chevron after its tile");
        key(chevronTile, Qt.Key_Space);
        check(spare.expanded === 1, "Space on it opens the list");
        prompt.open = true;
        yield until("the password field has the keyboard", () => focused(chevronTile)?.echoMode !== undefined);
        key(chevronTile, Qt.Key_Escape);
        check(spare.cancelled === 1 && spare.closed === 0, "Escape in the password field cancels the prompt only");
    }

    Component.onCompleted: {
        Settings.commitValues({
            hoverOpen: true
        });
        steps = run();
    }
}
