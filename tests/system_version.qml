import QtQuick
import Quickshell
import qs.sleepysettings

// The harness of tests/system_version.py, which copies it as shell.qml into a throwaway shell folder: the real
// Sleepysettings window, with a stand-in for scripts/sysinfo.py. It prints what the System tab's row shows.
ShellRoot {
    id: t

    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children) {
            const found = t.find(c, test);
            if (found)
                return found;
        }
        return null;
    }

    Sleepysettings {
        id: win
        open: true
    }

    function report() {
        const row = t.find(win.current, i => i.label === "Sleepy Shell" && i.value !== undefined);
        console.log("VERSION " + (row ? row.value : "(no row)"));
        Qt.quit();
    }

    Component.onCompleted: Qt.callLater(() => {
        win.tab = "system";
        const tab = win.current;
        // the rows follow the script's answer
        tab.infoChanged.connect(() => Qt.callLater(t.report));
    })
}
