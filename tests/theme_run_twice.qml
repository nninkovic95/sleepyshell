import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/theme_run_twice.py, which copies it as shell.qml into a throwaway shell folder with a stand-in for
// theme.py: a second theme run is asked for while the first is at work.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property bool asked: false

    Sleepysettings {
        id: win
        open: true
    }
    Timer {
        interval: 50
        running: true
        repeat: true
        onTriggered: {
            if (!t.asked && Deps.has("python3")) {
                t.asked = true;
                win.tab = "theme";
                win.current.runPreset("first");
                win.current.runPreset("second");
            } else if (t.asked && !win.current.busy) {
                console.log("TWICETEST done");
                Qt.quit();
            }
        }
    }
}
