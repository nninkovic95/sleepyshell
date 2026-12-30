import QtQuick
import QtTest
import "../sleepybar/components"
import "../sleepybar/components/SideGeometry.js" as Side

// The islands' one outline (IslandShape.qml), read from its path: the Centre island's points, and the side islands'
// (SideGeometry.js), where a Dropdown is a deeper part of the same path.
TestCase {
    name: "islandOutline"

    Item {
        id: fill
    }
    Component {
        id: outline
        IslandShape {
            radius: 14
            to: from
            t: 0
        }
    }

    // every point of the path, an arc with its radius and turn
    function points(shape) {
        const p = shape.data[0];
        const out = [[p.startX, p.startY]];
        for (let i = 0; i < p.pathElements.length; i++) {
            const e = p.pathElements[i];
            out.push(e.radiusX === undefined ? [e.x, e.y] : [e.x, e.y, e.radiusX, e.direction === PathArc.Clockwise ? "cw" : "ccw"]);
        }
        return JSON.stringify(out);
    }

    function side(glued, width, panel) {
        const sky = Side.outline({
            left: 0,
            right: width,
            barH: 30,
            radius: 14,
            glueLeft: glued === "left",
            glueRight: glued === "right",
            panel: panel
        });
        return createTemporaryObject(outline, this, {
            from: sky,
            glueLeft: glued === "left",
            glueRight: glued === "right"
        });
    }

    function test_centreIsUnchanged() {
        const s = createTemporaryObject(outline, this, {
            fillItem: fill,
            from: { fillet: 6, corner: 8, cols: [{ x0: 100, x1: 200, d: 30 }, { x0: 200, x1: 300, d: 50 }, { x0: 300, x1: 400, d: 30 }] }
        });
        s.to = { fillet: 14, corner: 14, cols: [{ x0: 40, x1: 180, d: 200 }, { x0: 180, x1: 420, d: 300 }, { x0: 420, x1: 460, d: 200 }] };
        compare(points(s), JSON.stringify([[86, 0], [414, 0], [400, 14, 14, "ccw"], [400, 16], [386, 30, 14, "cw"], [306, 30],
            [300, 36, 6, "ccw"], [300, 42], [292, 50, 8, "cw"], [208, 50], [200, 42, 8, "cw"], [200, 36], [194, 30, 6, "ccw"],
            [114, 30], [100, 16, 14, "cw"], [100, 14], [86, 0, 14, "ccw"]]));
        s.t = 1;
        compare(points(s), JSON.stringify([[26, 0], [474, 0], [460, 14, 14, "ccw"], [460, 186], [446, 200, 14, "cw"], [434, 200],
            [420, 214, 14, "ccw"], [420, 286], [406, 300, 14, "cw"], [194, 300], [180, 286, 14, "cw"], [180, 214],
            [166, 200, 14, "ccw"], [54, 200], [40, 186, 14, "cw"], [40, 14], [26, 0, 14, "ccw"]]));
    }

    // no corner toward the screen edge it is glued to: a fillet along that edge, below the island
    function test_gluedRightClosed() {
        compare(points(side("right", 200, null)), JSON.stringify([[-14, 0], [200, 0], [200, 0, 0, "ccw"], [200, 44],
            [186, 30, 14, "ccw"], [186, 30], [186, 30, 0, "ccw"], [186, 30], [186, 30, 0, "cw"], [186, 30], [186, 30, 0, "ccw"],
            [186, 30], [186, 30, 0, "cw"], [14, 30], [0, 16, 14, "cw"], [0, 14], [-14, 0, 14, "ccw"]]));
    }

    function test_gluedLeftClosed() {
        compare(points(side("left", 200, null)), JSON.stringify([[0, 0], [214, 0], [200, 14, 14, "ccw"], [200, 16],
            [186, 30, 14, "cw"], [14, 30], [14, 30, 0, "ccw"], [14, 30], [14, 30, 0, "cw"], [14, 30], [14, 30, 0, "ccw"],
            [14, 30], [14, 30, 0, "cw"], [14, 30], [0, 44, 14, "ccw"], [0, 0], [0, 0, 0, "ccw"]]));
    }

    // a Dropdown close to the screen edge: the two fillets between them share the room and do not cross
    function test_dropdownNearTheGluedEdge() {
        compare(points(side("right", 600, { x0: 150, x1: 578, h: 200 })), JSON.stringify([[-14, 0], [600, 0], [600, 0, 0, "ccw"],
            [600, 41], [589, 30, 11, "ccw"], [589, 30], [578, 41, 11, "ccw"], [578, 216], [564, 230, 14, "cw"], [164, 230],
            [150, 216, 14, "cw"], [150, 44], [136, 30, 14, "ccw"], [14, 30], [0, 16, 14, "cw"], [0, 14], [-14, 0, 14, "ccw"]]));
    }

    // flush with the edge, the edge's fillet is below the Dropdown
    function test_dropdownFlushWithTheGluedEdge() {
        compare(points(side("right", 600, { x0: 150, x1: 600, h: 200 })), JSON.stringify([[-14, 0], [600, 0], [600, 0, 0, "ccw"],
            [600, 244], [586, 230, 14, "ccw"], [586, 230], [586, 230, 0, "ccw"], [586, 230], [586, 230, 0, "cw"], [164, 230],
            [150, 216, 14, "cw"], [150, 44], [136, 30, 14, "ccw"], [14, 30], [0, 16, 14, "cw"], [0, 14], [-14, 0, 14, "ccw"]]));
    }

    // an island that hangs from the top edge alone keeps both top fillets
    function test_topWithDropdown() {
        compare(points(side("", 300, { x0: 28, x1: 272, h: 100 })), JSON.stringify([[-14, 0], [314, 0], [300, 14, 14, "ccw"],
            [300, 16], [286, 30, 14, "cw"], [286, 30], [272, 44, 14, "ccw"], [272, 116], [258, 130, 14, "cw"], [42, 130],
            [28, 116, 14, "cw"], [28, 44], [14, 30, 14, "ccw"], [14, 30], [0, 16, 14, "cw"], [0, 14], [-14, 0, 14, "ccw"]]));
    }
}
