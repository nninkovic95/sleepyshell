import QtQuick
import Quickshell
import Quickshell.Io

// Starts the lock screen, which is its own Quickshell instance (sleepylock.qml, run
// as `qs -n -p ~/.config/quickshell/sleepyshell/sleepylock.qml`; it ends when the session is unlocked).
// Instantiated once in shell.qml: `qs -c sleepyshell ipc call sleepybar sleepylock` calls lock(), and logind's
// Session.Lock signal launches it too (the session menu's Lock runs `loginctl lock-session`;
// `gdbus monitor` prints the signal as
//   /org/freedesktop/login1/session/_33: org.freedesktop.login1.Session.Lock ()
// PrepareForSleep is not watched here: hypridle's before_sleep_cmd runs `loginctl lock-session`, which arrives as Lock.
// The SUPER+L bind launches sleepylock.qml directly (binds.lua), so it works without the bar.
QtObject {
    id: root

    // scripts/startlock.sh holds the rules of a safe start. Should it not run at all (missing or broken after a half
    // done update), the lock starts directly: without the guard, but never refused. Detached, so that a reload or a
    // crash of the bar leaves a running lock alone.
    function lock() {
        Quickshell.execDetached(["sh", "-c",
            'bash "$1" || qs -n -p "$2" || notify-send -u critical -a Sleepylock "The lock screen did not start" "See: qs -p $2 log"',
            "sh", Quickshell.shellPath("scripts/startlock.sh"), Quickshell.shellPath("sleepylock.qml")]);
    }

    // only this session's Lock signal starts the lock (logind sends one per session on the machine; security
    // review): the session's object path is asked of logind first, as Sleepylock.qml does
    property string sessionPath: ""

    readonly property Process sessionQuery: Process {
        command: ["gdbus", "call", "--system", "--dest", "org.freedesktop.login1", "--object-path", "/org/freedesktop/login1",
            "--method", "org.freedesktop.login1.Manager.GetSession", Quickshell.env("XDG_SESSION_ID") || "auto"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: {
                const m = text.match(/'(\/org\/freedesktop\/login1\/session\/[A-Za-z0-9_]+)'/);
                root.sessionPath = m ? m[1] : "";
            }
        }
        onExited: if (root.sessionPath === "") restart.start()
    }

    readonly property Process logind: Process {
        command: ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1", "--object-path", root.sessionPath]
        running: root.sessionPath !== ""
        stdout: SplitParser {
            onRead: line => {
                if (line.startsWith(root.sessionPath + ": ") && line.endsWith(": org.freedesktop.login1.Session.Lock ()"))
                    root.lock();
            }
        }
        onExited: restart.start()
    }

    readonly property Timer restart: Timer {
        interval: 2000
        onTriggered: root.sessionPath === "" ? (root.sessionQuery.running = true) : (root.logind.running = true)
    }
}
