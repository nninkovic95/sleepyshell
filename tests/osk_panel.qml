import QtQuick
import QtTest
import Quickshell
import qs
import qs.services
import qs.sleepybar.popups.keyboard

// The harness of tests/osk_panel.py, which copies it as shell.qml into a throwaway shell folder: the real on-screen
// keyboard, measured on a wide and a narrow screen, and then clicked.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    // a window, so that the mouse events of TestEvent reach the keys
    FloatingWindow {
        implicitWidth: 1920
        implicitHeight: 1080

        OskPanel {
            id: osk
            bar: QtObject {
                readonly property var screen: Quickshell.screens[0]
            }
        }
    }
    TestEvent {
        id: mouse
    }
    function at(name) {
        return t.keys().find(k => k.objectName === "osk-key-" + name);
    }
    function mouseClick(name, button) {
        const key = t.at(name);
        t.check(mouse.mouseClick(key, key.width / 2, key.height / 2, button, Qt.NoModifier, -1), "no mouse click on " + name);
    }

    // presses made while the mouse holds a key
    property int held: -1
    Connections {
        target: Osk
        function onBusyChanged() {
            if (!Osk.busy || t.held < 0)
                return;
            if (++t.held === 4) {
                const key = t.at("delete");
                mouse.mouseRelease(key, key.width / 2, key.height / 2, Qt.LeftButton, Qt.NoModifier, -1);
                t.held = -1;
                Qt.callLater(() => typed.running = true);
            }
        }
    }

    function all(item, out) {
        out.push(item);
        for (const c of item.children)
            t.all(c, out);
        return out;
    }
    function keys() {
        return t.all(osk, []).filter(i => i.objectName.startsWith("osk-key-"));
    }
    function check(good, what) {
        if (!good)
            console.log("OSKPANEL FAIL " + what);
    }

    function part(key, name) {
        return t.all(key, []).find(i => i.objectName === name);
    }
    // the signs in the corners of these keys, as one text
    function corners() {
        return ["a", "1", "/", "tab", "space", "esc"].map(n => t.part(t.keys().find(k => k.objectName === "osk-key-" + n), "osk-other").text || ".").join("");
    }

    function measure(state) {
        const keys = t.keys();
        t.check(keys.length === 65, state + ": " + keys.length + " keys");
        for (const key of keys) {
            for (const i of t.all(key, []).filter(i => i.contentWidth !== undefined))
                t.check(i.contentWidth <= i.width + 0.5 && i.contentHeight <= key.height,
                    state + ": " + key.objectName.slice(8) + " \"" + i.text + "\" is larger than its key");
            const label = t.part(key, "osk-label"), corner = t.part(key, "osk-other");
            t.check(corner.text === "" || label.x + (label.width + label.contentWidth) / 2 <= corner.x + 1,
                state + ": " + corner.text + " lies on " + label.text);
        }
        console.log("OSKPANEL " + state + ": measured, font " + Theme.fontSize);
    }

    function click(name, rightButton) {
        const key = t.keys().find(k => k.objectName === "osk-key-" + name);
        key.down(!!rightButton);
        key.click(!!rightButton);
    }

    // the settings file is read beside the start: before that, the keys have the default text size
    readonly property bool settingsRead: Settings.onDisk !== ""
    onSettingsReadChanged: Qt.callLater(t.start)

    function start() {
        t.check(t.keys().length === 0, "a closed keyboard has keys");
        osk.open = true;
        for (const width of [1920, 1080]) {
            osk.width = width;
            for (const shift of [false, true]) {
                osk.shifted = shift;
                t.measure("width " + width + (shift ? " with Shift" : ""));
            }
        }
        t.check(t.corners() === "......", "with Shift on a right click types nothing else: " + t.corners());
        osk.shifted = false;
        t.check(t.corners() === "A!?...", "the corners show what a right click types: " + t.corners());
        osk.caps = true;
        t.check(t.corners() === "a!?...", "the corners follow Caps: " + t.corners());
        osk.caps = false;

        // dragged into the corner of a large screen that then gets smaller
        const drag = t.all(osk, []).find(i => i.objectName === "osk-drag"), kb = drag.parent;
        osk.width = 1920;
        t.check(Math.abs(kb.x - (osk.width - kb.width) / 2) <= 1, "it does not open in the middle");
        drag.moved = true;
        kb.x = osk.width - kb.width;
        kb.y = osk.height - kb.height;
        osk.width = 1280;
        osk.height = 720;
        t.check(kb.x >= 0 && kb.y >= 0 && kb.x + kb.width <= 1280 && kb.y + kb.height <= 720, "a smaller screen loses it");

        t.click("a");
        t.click("shift");
        t.click("a");
        t.click("a");   // Shift was for one key
        t.click("1", true);
        t.click("caps");
        t.click("a");
        t.click("caps");
        t.click("shift");
        t.click("tab");
        t.click("left", true);
        t.click("shift");
        t.click("shift");   // a second click lets go
        t.click("space");
        t.click("shift");
        t.click("space");
        t.click("backspace");
        mouseStep.running = true;
    }

    // the real mouse: both buttons, and a key that is held repeats
    Timer {
        id: mouseStep
        interval: 20
        repeat: true
        onTriggered: if (!Osk.busy) {
            running = false;
            t.mouseClick("a", Qt.RightButton);
            t.mouseClick("b", Qt.LeftButton);
            t.held = 0;
            const key = t.at("delete");
            mouse.mousePress(key, key.width / 2, key.height / 2, Qt.LeftButton, Qt.NoModifier, -1);
        }
    }

    // closed with presses waiting: only the one that already runs is typed
    Timer {
        id: typed
        interval: 20
        repeat: true
        onTriggered: if (!Osk.busy) {
            running = false;
            t.click("x");
            for (let i = 0; i < 80; i++)
                t.click("y");
            t.check(Osk.queue.length === 64, "the presses that wait are not capped: " + Osk.queue.length);
            t.click("shift");
            t.click("caps");
            t.click("close");
            Osk.told = true;
            Osk.shown = true;
            t.check(!Osk.told, "the next opening does not tell a failure again");
            Osk.shown = false;
            t.check(!osk.open && !Osk.shown && !osk.shifted && !osk.caps, "Close leaves something on");
            ended.running = true;
        }
    }

    // the last program has run, and the closed keyboard's keys are gone
    Timer {
        id: ended
        interval: 20
        repeat: true
        onTriggered: if (!Osk.busy && t.keys().length === 0) {
            console.log("OSKPANEL DONE");
            Qt.quit();
        }
    }
}
