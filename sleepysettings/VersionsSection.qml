import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.sleepysettings.components

// The Config tab's "Versions" card, read-only: the running Hyprland and Quickshell beside the ones sleepyshell was
// tested with (scripts/sysinfo.py versions), read each time the tab is shown. A newer one is a note, not a problem.
Section {
    id: sec
    objectName: "versions"
    title: "Versions"

    // the script's answer, null until the first one
    property var found: null
    readonly property bool shown: sec.visible
    readonly property var names: ["Hyprland", "Quickshell"]
    readonly property var newer: sec.names.filter(n => sec.found?.[n.toLowerCase()]?.newer === true)

    onShownChanged: if (sec.shown)
        reader.running = true

    function value(name) {
        const v = sec.found?.[name.toLowerCase()];
        if (!sec.found)
            return "Reading…";
        return !v ? "Unknown" : (v.running || "Unknown") + (v.tested ? "  ·  tested with " + v.tested : "");
    }

    Process {
        id: reader
        // the Shell's Quickshell first: it can be older than this window's after an update
        command: ["python3", "-I", Quickshell.shellPath("scripts/sysinfo.py"), "versions"].concat(
            [Quickshell.env("SLEEPYSHELL_BAR_PID"), Quickshell.processId].filter(p => p).map(p => "/proc/" + p + "/exe"))
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    sec.found = JSON.parse(text);
                } catch (e) {
                    sec.found = ({});
                }
            }
        }
    }

    ReadoutRow {
        label: sec.names[0]
        value: sec.value(sec.names[0])
    }

    ReadoutRow {
        label: sec.names[1]
        value: sec.value(sec.names[1])
    }

    SmallText {
        objectName: "versionsNote"
        visible: sec.newer.length > 0
        text: "Your " + sec.newer.join(" and ") + (sec.newer.length > 1 ? " are newer than the versions" : " is newer than the version")
            + " Sleepy Shell was tested with. If something looks wrong, this may be why."
    }
}
