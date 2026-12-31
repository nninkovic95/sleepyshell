import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/privacy_names.py, which copies it as shell.qml into a throwaway shell folder. Each stream is a
// stand-in with the properties PipeWire gives a node.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property bool failed: false
    property bool started: false

    function stream(properties) {
        return {
            name: "node",
            properties: properties
        };
    }

    // an app whose .desktop file comes only while the Shell runs
    readonly property string late: Privacy.appLabel(t.stream({
        "application.name": "late stream",
        "application.process.binary": "late"
    }))

    function check(properties, expected) {
        const got = Privacy.appLabel(t.stream(properties));
        if (got !== expected) {
            t.failed = true;
            console.log("NAMES FAIL " + JSON.stringify(properties) + " gave " + JSON.stringify(got));
        }
    }

    function run() {
        if (t.started || DesktopEntries.applications.values.length === 0)
            return;
        t.started = true;
        // the process is named apart from the .desktop file, which starts a program of that name
        t.check({"application.name": "WEBRTC VoiceEngine", "application.process.binary": "Discord"}, "Chat App");
        // the .desktop file is named as the process
        t.check({"application.name": "ALSA capture", "application.process.binary": "rec"}, "Recorder Pro");
        t.check({"application.name": "x", "application.id": "org.example.Call"}, "Example Call");
        t.check({"application.name": "x", "pipewire.access.portal.app_id": "org.example.Cam"}, "Example Camera");
        // not sure which app: what the list showed before
        t.check({"application.name": "Browser", "application.process.binary": "browser"}, "Browser");
        t.check({"application.name": "Script", "application.process.binary": "python9"}, "Script");
        t.check({"application.name": "Either", "application.process.binary": "dual"}, "Either");
        t.check({"application.name": "Unknown", "application.process.binary": "nothing"}, "Unknown");
        t.check({"application.name": "Chromium input", "application.process.binary": "nothing"}, "nothing");
        t.check({"application.name": "No binary"}, "No binary");
        t.check({"application.process.binary": "long"}, "a".repeat(100));
        if (t.late !== "late stream") {
            t.failed = true;
            console.log("NAMES FAIL before its file: " + t.late);
        }
        add.running = true;
    }

    function finish() {
        console.log(t.failed ? "NAMES FAIL" : "NAMES PASS");
        Qt.quit();
    }

    onLateChanged: {
        if (t.late === "Late App")
            t.finish();
    }

    Process {
        id: add
        command: ["sh", "-c", "printf %s \"$LATE\" > \"$APPS/late.desktop\""]
    }

    Connections {
        target: DesktopEntries
        function onApplicationsChanged() {
            t.run();
        }
    }

    Component.onCompleted: Qt.callLater(t.run)
}
