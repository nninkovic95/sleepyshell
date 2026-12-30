import QtQuick
import Quickshell
import qs.sleepysettings

// The harness of tests/config_versions.py, which copies it as shell.qml into a throwaway shell folder: the real
// Sleepysettings window. It prints what the Config tab says about the running versions.
ShellRoot {
    id: t

    function all(item, out) {
        out.push(item);
        for (const c of item.children)
            t.all(c, out);
        return out;
    }

    Sleepysettings {
        id: win
        open: true
    }

    Component.onCompleted: Qt.callLater(() => {
        console.log("CONFIG pid " + Quickshell.processId);
        win.tab = "files";
        const section = t.all(win.current, []).find(i => i.objectName === "versions");
        const report = () => {
            for (const i of t.all(section, [])) {
                if ((i.label === "Hyprland" || i.label === "Quickshell") && i.value !== undefined)
                    console.log("CONFIG " + i.label + ": " + i.value);
                if (i.objectName === "versionsNote" && i.visible)
                    console.log("CONFIG note: " + i.text);
            }
            Qt.quit();
        };
        if (!section) {
            console.log("CONFIG no versions section");
            Qt.quit();
            return;
        }
        // the rows follow the script's answer
        section.foundChanged.connect(() => Qt.callLater(report));
    })
}
