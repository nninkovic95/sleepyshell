import QtQuick
import Quickshell
import qs.services

// The harness of tests/uwsm_start.py, which copies it as shell.qml into a throwaway shell folder: once it knows the
// session, it starts a program the three ways the shell does and says what the workspace app's line is.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property bool session: Quickshell.env("UWSMTEST_SESSION") === "1"
    property int ticks: 0
    readonly property var tool: ({ id: "x", label: "x", kind: "command", value: "record tool '$HOME' \"$((1+1))\"", terminal: false })

    function go() {
        const args = ["$HOME", "${HOME}", "$$", "a b", "100%"];
        DefaultApps.start(["record", "start"].concat(args));
        DefaultApps.start(["record", "folder"], Quickshell.env("HOME"));
        ToolRun.run(t.tool);
        console.log("UWSMTEST " + JSON.stringify(WorkspaceApps.commandLine({ kind: "command", value: "record line \"$((2+3))\"" })));
    }

    // a tool's program is looked for before it counts as installed
    Component.onCompleted: ToolRun.want([t.tool])

    Timer {
        interval: 100
        running: true
        repeat: true
        onTriggered: {
            t.ticks++;
            // without a session there is nothing to wait for: long enough for the answer to have come
            if (t.ticks >= 20 && (!t.session || DefaultApps.uwsm !== "")) {
                stop();
                t.go();
                quit.start();
            }
        }
    }
    Timer {
        id: quit
        interval: 500
        onTriggered: Qt.quit()
    }
}
