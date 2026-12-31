import QtQuick
import Quickshell
import qs.services

// The harness of tests/default_paths.py, which copies it as shell.qml into a throwaway shell folder: the files the Shell uses.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t
    // every settings file of the test has this height: once it is here, the file is read
    readonly property bool read: Settings.barHeight === 33
    onReadChanged: Qt.callLater(() => {
        console.log("PATHTEST " + JSON.stringify({ monitors: Settings.pathMonitors, staged: FileChecks.stagedPathOf("monitors"),
            binds: Settings.pathCustombinds, voxtype: Settings.pathVoxtype, colors: Settings.pathColors }));
        Qt.quit();
    })
}
