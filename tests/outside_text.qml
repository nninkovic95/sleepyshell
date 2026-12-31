import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.widgets.tray

// The harness of tests/outside_text.py, which copies it as shell.qml into a throwaway shell folder: what others send to
// the calendar and the tray is cut before it is shown.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    function check(what, ok) {
        console.log("OUTSIDETEST " + (ok ? "ok " : "FAIL ") + what);
    }

    QtObject {
        id: bar
        readonly property var screen: Quickshell.screens[0]
    }

    FloatingWindow {
        implicitWidth: 800
        implicitHeight: 100

        Tray {
            id: tray
            bar: bar
        }
        TrayMenu {
            id: menu
            anchorItem: tray
            bar: bar
        }
    }

    Component.onCompleted: Qt.callLater(() => {
        // an invitation: anyone can write its title and place
        const sent = "one\ntwo\u202Eeerht" + "x".repeat(5000);
        Calendar.ingest(JSON.stringify([{ title: sent, location: sent }]), Calendar.day(2026, 0, 1));
        const e = Calendar.byDay["2026-01-01"][0];
        for (const [what, text] of [["title", e.title], ["location", e.location]])
            t.check("a calendar " + what + " is one line, in reading order and cut: " + text.length,
                    text.startsWith("one") && !/[\n\u202E]/.test(text) && text.length < 1000);

        const icons = Array.from(tray.children).filter(c => c.modelData !== undefined).length;
        t.check("40 tray items give 30 icons: " + icons, icons === 30);
        t.check("300 menu entries give 200 rows: " + menu.entries.length, menu.entries.length === 200);
        console.log("OUTSIDETEST done");
        Qt.quit();
    })
}
