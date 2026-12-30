import QtQuick
import Quickshell
import qs.services

// The harness of tests/osk_text.py, which copies it as shell.qml into a throwaway shell folder with a stand-in for
// wtype. The presses come faster than the programs run; it ends when the last one has run.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    Connections {
        target: Osk
        function onBusyChanged() {
            if (!Osk.busy) {
                console.log("OSKTEST DONE");
                Qt.quit();
            }
        }
    }
    // Quickshell starts programs only once the whole Shell is loaded
    Component.onCompleted: Qt.callLater(() => {
        Osk.text("p", []);
        Osk.text("é", []);
        Osk.text("-", []);
        Osk.text(" ", []);
        Osk.text("c", ["ctrl"]);
        Osk.key("KP_7", []);
        Osk.key("Return", []);
        Osk.hold("Menu", true);
        Osk.hold("Menu", false);
        Osk.text("z", []);
    })
}
