import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/theme_run_twice.py, which copies it as shell.qml into a throwaway shell folder with a stand-in for
// theme.py: a second theme run is asked for while the first is at work. Then a run ends while an Apply still waits for
// the bar to save: the tab stays busy, so that a hidden window does not quit before its run.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property bool asked: false
    property bool applied: false

    Sleepysettings {
        id: win
        open: true
    }
    // long after the third run ended, and long before the tab gives the bar up
    Timer {
        id: after
        interval: 2000
        onTriggered: {
            console.log("TWICETEST done, waiting " + win.current.busy);
            Qt.quit();
        }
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
            } else if (t.asked && !t.applied && !win.current.busy) {
                t.applied = true;
                win.current.runPreset("third");
                win.current.afterSave(["themePreset"], "late", () => {});
                after.start();
            }
        }
    }
}
