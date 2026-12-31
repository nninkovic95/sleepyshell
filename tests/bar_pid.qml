import QtQuick
import Quickshell
import qs.services

// The harness of tests/bar_pid.py, which copies it as shell.qml into a throwaway shell folder: the bar's end of the
// settings window's socket starts the window, with a stand-in for qs.
ShellRoot {
    SettingsServer {
        id: server
    }
    // Quickshell starts programs only once the whole Shell is loaded
    Component.onCompleted: Qt.callLater(() => {
        console.log("BARPID " + Quickshell.processId);
        server.launch();
    })
}
