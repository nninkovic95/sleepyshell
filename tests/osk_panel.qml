import QtQuick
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

    OskPanel {
        id: osk
        bar: QtObject {
            readonly property var screen: Quickshell.screens[0]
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

    function measure(state) {
        const keys = t.keys();
        t.check(keys.length === 85, state + ": " + keys.length + " keys");
        for (const key of keys) {
            for (const i of t.all(key, []).filter(i => i.contentWidth !== undefined))
                t.check(i.contentWidth <= i.width + 0.5 && i.contentHeight <= key.height,
                    state + ": " + key.objectName.slice(8) + " \"" + i.text + "\" is larger than its key");
        }
        console.log("OSKPANEL " + state + ": measured, font " + Theme.fontSize);
    }

    function click(name, rightButton) {
        const key = t.keys().find(k => k.objectName === "osk-key-" + name);
        key.down(!!rightButton);
        key.up();
        key.click(!!rightButton);
    }

    Component.onCompleted: Qt.callLater(() => {
        t.check(t.keys().length === 0, "a closed keyboard has keys");
        osk.open = true;
        for (const width of [1920, 1080]) {
            osk.width = width;
            for (const shift of [false, true]) {
                osk.mods = shift ? ["shift"] : [];
                t.measure("width " + width + (shift ? " with Shift" : ""));
            }
        }
        osk.mods = [];

        t.click("a");
        t.click("shift");
        t.click("a");
        t.click("a");   // Shift was for one key
        t.click("1", true);
        t.click("caps");
        t.click("a");
        t.click("caps");
        t.click("ctrl");
        t.click("c");
        t.click("ctrl");
        t.click("shift");
        t.click("tab");
        t.click("shift");
        t.click("shift");   // a second click lets go
        t.click("F5");
        t.click("backspace");
        t.click("menu");
        t.click("alt");
        t.click("close");
        t.check(!osk.open && !Osk.shown && osk.mods.length === 0, "Close leaves something on");
        ended.running = true;
    })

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
