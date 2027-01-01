// A mute across a restart (tests/mute_restart.py runs this twice): MUTE_STEP "mute" mutes three programs,
// "look" checks what came back.
import QtQuick
import Quickshell
import qs.services

ShellRoot {
    function ping(name) {
        return { appName: name, desktopEntry: "", urgency: 1 };
    }
    Timer {
        interval: 1
        running: true
        onTriggered: {
            const names = () => Notifs.mutedList.map(m => m.name).sort().join(",");
            let wrong = "";
            if (Quickshell.env("MUTE_STEP") === "mute") {
                Notifs.mute(ping("Ten"), 10);
                Notifs.mute(ping("Hour"), 60);
                Notifs.mute(ping("Restart"), 0);
                if (names() !== "Hour,Restart,Ten")
                    wrong = "muted: " + names();
            } else if (names() !== "Hour,Ten" || !Notifs.isMuted(ping("Hour")) || Notifs.isMuted(ping("Restart"))) {
                wrong = "after the restart: " + names();
            }
            console.log(wrong === "" ? "MUTETEST PASS" : "MUTETEST FAIL " + wrong);
            Qt.quit();
        }
    }
}
