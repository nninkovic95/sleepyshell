pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

// Whether the system's ClamAV scan (clamscan-weekly.service, a unit the user sets up) runs, for the right island's
// indicator. systemd is asked every few seconds: the unit is a system service and does not tell the shell. Here and not
// in the Widget, so the Bars of all monitors share one check. Without the unit it stays false.
// A pause is a second, temporary unit: it stops the scan's processes, sleeps, and continues them when it ends or is
// stopped, so the scan goes on by itself even if the shell is gone. It needs root: sudo asks in a terminal, and the
// shell never sees the password. (systemctl freeze is refused for a oneshot unit that still runs.)
Singleton {
    id: root

    readonly property string unit: "clamscan-weekly.service"
    // a oneshot unit is "activating" for as long as its program runs
    property bool running: false
    property bool paused: false
    readonly property string pauseUnit: "clamscan-snooze.service"

    // the live view (scripts/clamscan_status.py); `files` adds the file being read, for which sudo asks in that terminal
    function watch(files) {
        const argv = ["python3", "-I", Quickshell.shellPath("scripts/clamscan_status.py"), root.unit, root.pauseUnit];
        DefaultApps.runInTerminal(files ? argv.concat(["--files"]) : argv, {
            title: "ClamAV scan"
        });
    }
    function pause(minutes) {
        const signal = name => "/usr/bin/systemctl kill --signal=" + name + " " + root.unit;
        DefaultApps.runInTerminal(["sudo", "systemd-run", "--collect", "--unit=" + root.pauseUnit, "--property=ExecStartPre=" + signal("STOP"), "--property=ExecStopPost=" + signal("CONT"), "/usr/bin/sleep", String(minutes * 60)], {
            title: "Pause the ClamAV scan"
        });
    }
    function resume() {
        DefaultApps.runInTerminal(["sudo", "systemctl", "stop", root.pauseUnit], {
            title: "Resume the ClamAV scan"
        });
    }

    Process {
        id: query
        command: ["systemctl", "is-active", root.unit, root.pauseUnit]
        stdout: StdioCollector {
            // one line per unit, in the order asked
            onStreamFinished: {
                const state = text.split("\n");
                root.running = state[0] === "activating";
                root.paused = state[1] === "active";
            }
        }
    }

    Timer {
        interval: 5000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: query.running = true
    }
}
