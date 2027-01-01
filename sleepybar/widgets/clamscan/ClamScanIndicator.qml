import QtQuick
import qs
import qs.components
import qs.services
import qs.sleepybar.components

// A ClamAV scan runs (services/ClamScan.qml): shown only then. A click opens its log in the terminal; the scan prints
// infected files and the summary only, so the log stays quiet while all is well.
BarButton {
    objectName: "clamScanIndicator"
    // read by the island's Loader, which hides itself while this is false
    readonly property bool shown: ClamScan.running
    visible: shown
    glyph: 0xF0D9A
    fg: Theme.accent
    hoverFg: Theme.accent
    inset: true
    onClicked: DefaultApps.runInTerminal(["journalctl", "-fu", ClamScan.unit], {
        title: "ClamAV scan"
    })
}
