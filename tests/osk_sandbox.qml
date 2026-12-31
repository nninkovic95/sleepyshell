import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.popups.keyboard

// The harness of tests/osk_sandbox.py, which copies it as shell.qml into a throwaway shell folder. It opens the keyboard
// with the programs missing, one at a time, and with both there; then it presses one key of each kind, and one more while
// bwrap is missing. The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    OskPanel {
        id: osk
        bar: QtObject {
            readonly property var screen: Quickshell.screens[0]
        }
    }

    function programs(missing) {
        Deps.fakePresent = ["wtype", "bwrap"].filter(n => n !== missing);
        Deps.fakeMissing = [missing];
    }

    readonly property bool ready: Deps.ready
    onReadyChanged: Qt.callLater(() => {
        console.log("OSKBOX COMMAND " + JSON.stringify(Osk.sandbox));
        console.log("OSKBOX looked for: " + ["wtype", "bwrap"].filter(n => Deps.builtin.includes(n)).join(" "));
        for (const name of ["wtype", "bwrap"]) {
            t.programs(name);
            osk.open = true;
            console.log("OSKBOX without " + name + ": " + (osk.open || Osk.shown ? "open" : "closed"));
        }
        t.programs("");
        osk.open = true;
        console.log("OSKBOX both there: " + (osk.open && Osk.shown ? "open" : "closed"));
        Osk.text("é", []);
        Osk.text("c", ["ctrl"]);
        Osk.key("F5", []);
        Osk.hold("Menu", true);
        Osk.hold("Menu", false);
        pressed.running = true;
    })

    Timer {
        id: pressed
        interval: 20
        repeat: true
        onTriggered: if (!Osk.busy) {
            running = false;
            console.log("OSKBOX after the keys: " + (osk.open || Osk.shown ? "open" : "closed"));
            t.programs("bwrap");
            Osk.key("F6", ["shift"]);
            ended.running = true;
        }
    }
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
