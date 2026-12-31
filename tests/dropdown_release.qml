import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.components
import qs.sleepybar.widgets.sysinfo
import qs.sleepybar.widgets.updates as UpdatesWidget

// The harness of tests/dropdown_release.py, which copies it as shell.qml into a throwaway shell folder: real Dropdowns
// on a real side island, in a window that stands in for the Bar. Each step waits until what it asks for is there; the
// runner holds the only timeout, and the last line says which step it was.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var made: null
    property var menu: null
    property var step: null

    function until(what, done, next) {
        console.log("DROPTEST waiting: " + what);
        step = {
            done: done,
            next: next
        };
    }
    function check(what, ok) {
        console.log("DROPTEST " + (ok ? "ok " : "FAIL ") + what);
    }
    Timer {
        running: true
        repeat: true
        interval: 10
        onTriggered: {
            if (t.step && t.step.done()) {
                const next = t.step.next;
                t.step = null;
                next();
            }
        }
    }

    QtObject {
        id: bar
        readonly property var screen: Quickshell.screens[0]
        readonly property Item dropLayer: layer
        property var drops: []
        function dropShown(d) {
            drops = drops.concat([d]);
        }
        function dropHidden(d) {
            drops = drops.filter(x => x !== d);
        }
    }

    Component {
        id: dropdown
        IslandDropdown {
            anchorItem: widget
            bar: t.bar
            fixedWidth: 500
        }
    }

    property alias bar: bar

    FloatingWindow {
        implicitWidth: 800
        implicitHeight: 800

        SideIsland {
            id: island
            attach: "top"
            x: 300

            Item {
                id: widget
                implicitWidth: 40
                implicitHeight: 20
            }
            UpdatesWidget.Updates {
                bar: t.bar
            }
            SysInfo {
                id: sysinfo
                bar: t.bar
            }
        }
        Item {
            id: layer
            anchors.fill: parent
        }
    }

    function widened() {
        return island.implicitWidth >= 500;   // the panel's width
    }
    function back() {
        return island.extendLeft === 0 && island.extendRight === 0;
    }
    function open(name) {
        const d = dropdown.createObject(widget, {
            name: name
        });
        d.open = true;
        return d;
    }

    Component.onCompleted: Qt.callLater(() => {
        t.made = t.open("made");
        t.until("the island widens", t.widened, () => {
            t.made.destroy();
            t.until("destroyed while open: the island gives the room back", () => t.back() && bar.drops.length === 0, t.unnamed);
        });
    })

    // a tray menu has no name
    function unnamed() {
        t.menu = t.open("");
        t.until("the island widens", t.widened, () => {
            t.menu.destroy();
            t.until("destroyed while open, without a name: released and forgotten", () => t.back() && Popouts.current === null, t.hides);
        });
    }

    function hides() {
        t.made = t.open("hides");
        t.until("the island widens", t.widened, () => {
            widget.visible = false;
            t.check("the widget hides: its dropdown closes", !t.made.open && Popouts.current === null);
            t.until("the widget hides: the island gives the room back", () => t.back() && bar.drops.length === 0, t.toggleHidden);
        });
    }

    function toggleHidden() {
        const other = Popouts.byName["sysinfo"][0];
        Popouts.toggle("sysinfo");
        Popouts.toggle("hides");
        t.check("toggle of a hidden widget's dropdown is refused", !t.made.open);
        t.check("and leaves the open one open", other.open && Popouts.current === other);
        other.open = false;
        t.until("the island is back", t.back, t.byName);
    }

    // sysinfo opens on hover only where a widget asks for that; by name it has to close like any other
    function byName() {
        const d = Popouts.byName["sysinfo"][0];
        const grab = Array.from(d.data).find(o => o && o.isStandInGrab);
        Popouts.toggle("sysinfo");
        t.until("opened by name, sysinfo watches for a click outside", () => grab.active, () => {
            grab.cleared();
            t.check("a click outside closes sysinfo", !d.open && Popouts.current === null);
            t.until("the island gives the room back", () => t.back() && bar.drops.length === 0, t.link);
        });
    }

    function find(item, name) {
        if (item.objectName === name)
            return item;
        for (const c of item.children) {
            const hit = t.find(c, name);
            if (hit)
                return hit;
        }
        return null;
    }

    // the page opens in a browser, which gets no keys while a dropdown keeps the keyboard
    function link() {
        Updates.packages = [{ where: "@aur", name: "one", text: "one 1-1 -> 2-1" }];
        Updates.aur = 1;
        const d = Popouts.byName["updates"][0];
        Popouts.toggle("updates");
        t.until("the changes link is there", () => d.open && t.find(layer, "changesLink") !== null, () => {
            Array.from(t.find(layer, "changesLink").children).find(c => c.cursorShape !== undefined).clicked(null);
            t.check("the changes link closes the dropdown", !d.open && Popouts.current === null);
            console.log("DROPTEST done");
            Qt.quit();
        });
    }
}
