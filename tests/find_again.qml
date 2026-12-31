import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/find_again.py, which copies it as shell.qml into a throwaway shell folder with a stand-in for
// idle.py. Asks again for hypridle's file while a look at it is still at work.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property bool asked: false

    // the looks of the start are over (they would hide a dropped one): none has begun for a while
    Timer {
        id: quiet
        interval: 1500
        onTriggered: {
            t.asked = true;
            put.running = true;
        }
    }
    Component.onCompleted: {
        FileChecks.findIdle();
        quiet.start();
    }
    Process {
        id: put
        command: ["sh", "-c", "echo second >\"$FINDAGAIN/answer\""]
        onExited: {
            FileChecks.findIdle();
            changed.running = true;
        }
    }
    // the look has read the second answer: now it changes, and is asked for again
    Process {
        id: changed
        command: ["sh", "-c", "until grep -qs second \"$FINDAGAIN/seen\"; do sleep 0.02; done; echo new >\"$FINDAGAIN/answer\""]
        onExited: FileChecks.findIdle()
    }
    Connections {
        target: FileChecks
        function onIdleFoundChanged() {
            if (!t.asked)
                quiet.restart();
            if (FileChecks.idleFound.how === "new") {
                console.log("FINDTEST PASS");
                Qt.quit();
            }
        }
    }
}
