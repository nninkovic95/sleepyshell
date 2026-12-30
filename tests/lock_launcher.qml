import QtQuick
import Quickshell
import qs.services

// tests/lock_launcher.py runs this as a throwaway shell's shell.qml: the real SleepylockLauncher, asked to lock once.
// The programs it starts are the test's stand-ins.
ShellRoot {
    SleepylockLauncher {
        id: launcher
        Component.onCompleted: launcher.lock()
    }
}
