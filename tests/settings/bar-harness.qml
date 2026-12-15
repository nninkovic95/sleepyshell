// Harness of tests/settings/*.sh, copied into the root of the tree under test: the bar's end of the settings socket
// (the tree's real services/SettingsServer.qml, which writes sleepysettings.toml for the window's commits) without
// the rest of the bar, run offscreen. Logs "SOCK <path>" once its server listens there, or "NOSOCK" when it
// opens none; runs until stopped.
import QtQuick
import Quickshell
import qs.services

Scope {
    SettingsServer {
        id: end
        // the moment it opens its server, or would have
        onWaitedChanged: Qt.callLater(() => console.log(end.server.active ? "SOCK " + end.server.path : "NOSOCK"))
    }
}
