import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.popups.keyboard

// The harness of tests/osk_sandbox.py, which copies it as shell.qml into a throwaway shell folder. It opens the keyboard
// with the programs there and, one at a time, missing; then it types one character.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    OskPanel {
        id: osk
        bar: QtObject {
            readonly property var screen: Quickshell.screens[0]
        }
    }

    readonly property bool ready: Deps.ready
    onReadyChanged: Qt.callLater(() => {
        console.log("OSKBOX COMMAND " + JSON.stringify(Osk.sandbox));
        Deps.fakePresent = ["wtype", "bwrap"];
        osk.open = true;
        console.log("OSKBOX both there: " + (osk.open && Osk.shown ? "open" : "closed"));
        osk.open = false;
        for (const name of ["bwrap", "wtype"]) {
            Deps.fakePresent = ["wtype", "bwrap"].filter(n => n !== name);
            Deps.fakeMissing = [name];
            osk.open = true;
            console.log("OSKBOX without " + name + ": " + (osk.open || Osk.shown ? "open" : "closed"));
        }
        Osk.text("a", []);
        Osk.text("b", []);
        ended.running = true;
    })

    Timer {
        id: ended
        interval: 20
        repeat: true
        onTriggered: if (!Osk.busy) {
            console.log("OSKBOX DONE");
            Qt.quit();
        }
    }
}
