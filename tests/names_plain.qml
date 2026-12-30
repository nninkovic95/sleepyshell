pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import qs.components
import qs.sleepybar.components
import qs.sleepybar.widgets.clock
import qs.sleepysettings.components

// The harness of tests/names_plain.py, which copies it as shell.qml into a throwaway shell folder. Each case is handed
// the name "<b>x</b>"; every Text that shows it must be plain, or the name is read as markup.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property string hostile: "<b>x</b>"
    property bool failed: false

    function texts(item) {
        let out = item.textFormat !== undefined && item.elide !== undefined ? [item] : [];
        for (let i = 0; i < item.children.length; i++)
            out = out.concat(texts(item.children[i]));
        return out;
    }

    function check(name, item, count) {
        const shown = texts(item).filter(x => x.text.includes(t.hostile));
        const marked = shown.filter(x => x.textFormat !== Text.PlainText);
        if (shown.length !== count || marked.length > 0) {
            t.failed = true;
            console.log("PLAIN FAIL " + name + ": shown " + shown.length + " times, " + marked.length + " as markup");
        }
    }

    function finish() {
        console.log(t.failed ? "PLAIN FAIL" : "PLAIN PASS");
        Qt.quit();
    }

    Item {
        BarButton {
            id: button
            text: t.hostile
        }
        MenuItem {
            id: entry
            label: t.hostile
        }
        DeviceRow {
            id: device
            title: t.hostile
            sub: t.hostile
        }
        Tile {
            id: tile
            label: t.hostile
            sub: t.hostile
        }
        CentreHeader {
            id: header
            leftComponent: Component {
                Item {}
            }
            rightComponent: Component {
                Item {}
            }
            title: t.hostile
            subtitle: t.hostile
            titleFont: "sans"
            titleSize: 12
            closedH: 30
        }
        SmallText {
            id: hint
            text: t.hostile
        }
        FieldLabel {
            id: field
            text: t.hostile
        }
        ControlCentre {
            id: control
            centre: QtObject {
                id: centre
                property bool open: false
            }
        }
    }

    Component.onCompleted: Qt.callLater(() => {
        t.check("BarButton", button, 1);
        t.check("MenuItem", entry, 1);
        t.check("DeviceRow", device, 2);
        t.check("Tile", tile, 2);
        t.check("CentreHeader", header, 2);
        t.check("SmallText", hint, 1);
        t.check("FieldLabel", field, 1);
        // opening the control centre asks `uptime`, whose answer goes into one of these
        for (const x of t.texts(control))
            x.textChanged.connect(() => {
                if (x.text !== t.hostile)
                    return;
                t.check("uptime line", control, 1);
                t.finish();
            });
        centre.open = true;
    })
}
