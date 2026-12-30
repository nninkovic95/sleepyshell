import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.components

// The harness of tests/island_plane.py, which copies it as shell.qml into a throwaway shell folder: a side island glued
// to the right edge of a window that stands in for the Bar, with real Dropdowns. Each step waits until what it asks for
// is there; the runner holds the only timeout.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var step: null
    property var a: null
    property var b: null

    function until(what, done, next) {
        console.log("PLANETEST waiting: " + what);
        step = {
            done: done,
            next: next
        };
    }
    function check(what, ok) {
        console.log("PLANETEST " + (ok ? "ok " : "FAIL ") + what);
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
        readonly property var screen: ({ width: 800, height: 800, name: "x" })
        readonly property Item dropLayer: layer
        function dropShown(d) {}
        function dropHidden(d) {}
    }
    property alias bar: bar

    Component {
        id: dropdown
        IslandDropdown {
            anchorItem: widget
            bar: t.bar

            property int tall: 100
            Item {
                implicitWidth: 1
                implicitHeight: tall
            }
        }
    }

    FloatingWindow {
        implicitWidth: 800
        implicitHeight: 800

        SideIsland {
            id: island
            attach: "topRight"
            anchors.right: parent.right

            Item {
                id: widget
                implicitWidth: 40
                implicitHeight: 20
            }
        }
        Item {
            id: layer
            anchors.fill: parent
        }
    }

    function find(item, name) {
        if (item.objectName === name)
            return item;
        for (const c of item.children) {
            const hit = find(c, name);
            if (hit)
                return hit;
        }
        return null;
    }
    // what paints a plane of its own under the island's content
    function planes(item) {
        let n = item.visible && item.color !== undefined && item.color.a > 0 && item.text === undefined ? 1 : 0;
        for (const c of item.children)
            n += planes(c);
        return n;
    }
    // the deepest the island's one outline reaches
    function depth() {
        return Math.max(...find(island, "islandOutline").cols.map(c => c.d));
    }
    // the outline has a part exactly where the Dropdown's panel is
    function covers(d) {
        const col = find(island, "islandOutline").cols[1], p = d.panel;
        return col.x0 === p.x - island.x && col.x1 === p.x + p.width - island.x && col.d === 30 + p.height;
    }
    // open and at rest
    function settled(d) {
        return d.progress === 1 && covers(d) && island.width - island.extendLeft === t.closedW && d.panel.width === d.panelW;
    }
    // the most any Dropdown's content lies outside the outline's part, in pixels
    function spill() {
        const col = find(island, "islandOutline").cols[1];
        let most = 0;
        for (const d of [t.a, t.b]) {
            if (!d.shown)
                continue;
            const c = find(d.panel, "dropdownClip"), p = c.mapToItem(island, 0, 0);
            if (c.width > 0 && c.height > 0)
                most = Math.max(most, col.x0 - p.x, p.x + c.width - col.x1, p.y + c.height - col.d);
        }
        return most;
    }
    property real worst: 0
    property int looks: 0
    function ownFill(d) {
        return find(d.panel, "dropdownFill").visible;
    }
    property real closedW: 0

    function make(name, width, tall) {
        return dropdown.createObject(widget, {
            name: name,
            fixedWidth: width,
            tall: tall
        });
    }

    Component.onCompleted: Qt.callLater(() => {
        t.closedW = island.width;
        t.check("closed: one outline, as high as the bar", t.depth() === 30);
        t.a = t.make("a", 300, 200);
        t.b = t.make("b", 420, 60);
        t.a.open = true;
        t.until("the first Dropdown is open", () => t.settled(t.a), () => {
            t.check("the island's outline covers the Dropdown", t.covers(t.a));
            t.check("the Dropdown draws no fill of its own", !t.ownFill(t.a));
            t.check("and nothing else paints a plane under the island", t.planes(island) === 1 && t.planes(t.a.panel) === 0);
            const before = t.depth();
            t.b.open = true;
            t.check("another Dropdown takes over from the shape on screen, without a jump", t.depth() === before);
            t.check("still without a second fill", !t.ownFill(t.a) && !t.ownFill(t.b));
            t.until("the second Dropdown is open", () => t.settled(t.b) && !t.a.shown, () => {
                t.check("the outline covers the second one alone", t.covers(t.b));
                t.a.open = true;
                t.until("the narrower one takes over", () => {
                    if (t.b.shown && t.a.shown)
                        t.looks += 1;
                    t.worst = Math.max(t.worst, t.spill());
                    return t.settled(t.a) && !t.b.shown;
                }, () => {
                    t.check("looked at while both are shown, " + t.looks + " times", t.looks > 0);
                    t.check("no content outside the outline meanwhile, at most " + t.worst + " px", t.worst <= 1);
                    t.a.open = false;
                    t.until("closing ends at the bar's height", () => !t.a.shown && t.depth() === 30, t.gone);
                });
            });
        });
    })

    function gone() {
        t.a.open = true;
        t.until("open again", () => t.settled(t.a), () => {
            t.a.destroy();
            t.until("a destroyed Dropdown leaves no part behind", () => t.depth() === 30, t.floating);
        });
    }

    // the user's "float" setting keeps the Dropdown a card of its own
    function floating() {
        Settings.commitValues({
            dropdownFit: "float"
        });
        t.until("the setting", () => !island.canExtend, () => {
            t.b.open = true;
            t.until("the floating card is open", () => t.b.progress === 1, t.floated);
        });
    }

    function floated() {
        t.check("a floating card draws its own fill", t.ownFill(t.b));
        t.check("and the island stays as high as the bar", t.depth() === 30);
        console.log("PLANETEST done");
        Qt.quit();
    }
}
