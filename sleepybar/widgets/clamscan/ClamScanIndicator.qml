import QtQuick
import qs
import qs.components
import qs.services
import qs.sleepybar.components

// A ClamAV scan runs (services/ClamScan.qml): shown only then. A click opens a live view of it in the terminal. A right
// click opens the list: the same view with the file being read, and the pauses. The icon is muted while the scan is paused.
BarButton {
    id: root
    required property var bar
    objectName: "clamScanIndicator"
    // read by the island's Loader, which hides itself while this is false
    readonly property bool shown: ClamScan.running
    visible: shown
    glyph: 0xF0D9A
    fg: ClamScan.paused ? Theme.fgMuted : Theme.accent
    hoverFg: fg
    inset: true
    bg: pop.open ? Theme.hoverBg : "transparent"
    onVisibleChanged: {
        if (!visible)
            pop.open = false;
    }
    onClicked: button => {
        if (button === Qt.RightButton)
            pop.toggle();
        else if (button === Qt.LeftButton)
            ClamScan.watch(false);
    }

    IslandDropdown {
        id: pop
        name: "clamscan"
        fixedWidth: 220
        anchorItem: root
        bar: root.bar

        MenuItem {
            icon: 0xF0214
            label: "Show scanned file"
            onClicked: {
                pop.open = false;
                ClamScan.watch(true);
            }
        }

        Repeater {
            model: ClamScan.paused ? [] : [
                {
                    label: "Pause 30 minutes",
                    minutes: 30
                },
                {
                    label: "Pause 1 hour",
                    minutes: 60
                },
                {
                    label: "Pause 3 hours",
                    minutes: 180
                }
            ]

            MenuItem {
                required property var modelData
                icon: 0xF03E4
                label: modelData.label
                onClicked: {
                    pop.open = false;
                    ClamScan.pause(modelData.minutes);
                }
            }
        }

        MenuItem {
            visible: ClamScan.paused
            icon: 0xF040A
            label: "Resume now"
            onClicked: {
                pop.open = false;
                ClamScan.resume();
            }
        }
    }
}
