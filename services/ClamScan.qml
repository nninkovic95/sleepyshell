pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

// Whether the system's ClamAV scan (clamscan-weekly.service, a unit the user sets up) runs, for the right island's
// indicator. systemd is asked every few seconds: the unit is a system service and does not tell the shell. Here and not
// in the Widget, so the Bars of all monitors share one check. Without the unit it stays false.
Singleton {
    id: root

    readonly property string unit: "clamscan-weekly.service"
    // a oneshot unit is "activating" for as long as its program runs
    property bool running: false

    Process {
        id: query
        command: ["systemctl", "is-active", root.unit]
        stdout: StdioCollector {
            onStreamFinished: root.running = text.trim() === "activating"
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
