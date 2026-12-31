import QtQuick
import QtQuick.Layouts
import Quickshell.Widgets
import qs
import qs.services
import "SideGeometry.js" as Geometry

// A side island: a bar island with inverted (concave) corners where it meets a screen edge, so it
// looks carved out of the edge. No drop shadow: the islands are frosted glass (translucent fill +
// Hyprland blur), and a shadow showing through the translucent fillets cancelled their tint.
// `attach` decides which edges it is glued to:
//   "top"      hangs from the top edge: fillets at the top-left and top-right, round bottom corners
//   "topLeft"  sits in the top-left corner: fillet toward the top (top-right) and toward the left edge
//              (below its bottom-left), one round corner at the bottom-right
//   "topRight" mirror of topLeft
//
// Island host contract. A widget's IslandDropdown finds the island it sits in by walking up
// to the first ancestor with `attach`, then talks to it only through these members. SideIsland
// implements them for the side islands; GrowingIsland's island item implements them for the centre:
//   attach       which edges the island is glued to (its presence marks an island host)
//   hostX        left edge of the island's window on screen (0 here: the bar window spans the screen)
//   hostWindow   the island's window when it is not the bar (for the dropdown's focus grab), else null
//   hangY        where a dropdown's top edge sits (the island's bottom edge)
//   canExtend    true when the island widens itself so a dropdown hangs flush under its straight
//                bottom edge; false: the dropdown floats as a card under it
//   drawsFill    true when the dropdown is a part of the island's own outline: the dropdown then draws no fill (here:
//                while canExtend; a floating card is a plane of its own)
//   drawsPanel, dropLayer   true when the island also places and holds the panel in its own window (the centre
//                island); the dropdown's content then goes into dropLayer, in the island's own coordinates (false and
//                null here: the bar holds a side island's dropdowns)
//   straightEdge()           the straight part of the bottom edge on screen, {l, r}, without any extension (asked
//                            only while canExtend is false)
//   fitPanel(panelX, panelW, drop)  widen the island over the dropdown `drop`'s panel at panelX..panelX+panelW;
//                            returns where the panel's sides sit flush with the island while it is not
//                            extended, {edgeL, edgeR}; an island that draws the panel returns where it sits
//   releasePanel(drop)       drop the extension for that dropdown again (a side island ignores `drop`: Popouts keeps
//                            one dropdown open at a time, so the one releasing is the one it widened for)
//   forgetPanel(drop)        `drop` is being destroyed: draw no part for it (side islands only)
// The island owns its geometry: a dropdown never writes extendLeft / extendRight itself.
Item {
    id: root

    // ---- API ----
    default property alias content: row.data
    property int padding: Theme.leftIslandPad
    property string attach: "top"

    // ---- host contract (see the header) ----
    readonly property bool glueLeft: attach === "topLeft"
    readonly property bool glueRight: attach === "topRight"
    readonly property real hostX: 0
    readonly property var hostWindow: null
    readonly property real hangY: Theme.barHeight
    readonly property bool canExtend: Settings.dropdownFit !== "float"
    readonly property bool drawsFill: canExtend
    readonly property bool drawsPanel: false
    readonly property Item dropLayer: null

    function straightEdge() {
        const x = mapToItem(null, 0, 0).x + hostX + extendLeft;
        const w = width - extendLeft - extendRight;
        return {
            l: x + (glueLeft ? 0 : r),
            r: x + w - (glueRight ? 0 : r)
        };
    }

    // A free end grows until its straight bottom edge reaches past the panel by one fillet, so the
    // panel and its fillets sit under the straight part (a panel edge that landed on a
    // round corner left a notch, so the island is extended to fit it). A glued end is
    // the screen edge and never grows.
    function fitPanel(panelX, panelW, panelDrop) {
        if (panelDrop !== drop) {
            const now = drawnPanel;
            handoverAnim.stop();
            startPanel = null;
            handover = 1;
            if (now && now.h > 0) {
                const left = root.x + root.hostX;
                startPanel = { x0: now.x0 + left, x1: now.x1 + left, h: now.h };
                handoverAnim.start();
                handover = 0;
            }
            drop = panelDrop;
        }
        const e = straightEdge();
        extendLeft = glueLeft ? 0 : Math.max(0, e.l + r - panelX);
        extendRight = glueRight ? 0 : Math.max(0, panelX + panelW + r - e.r);
        return {
            edgeL: glueLeft ? panelX : e.l + r,
            edgeR: glueRight ? panelX + panelW : e.r - r
        };
    }

    function forgetPanel(panelDrop) {
        if (panelDrop === drop)
            drop = null;
    }

    function releasePanel() {
        extendLeft = 0;
        extendRight = 0;
    }

    // ---- shape and motion ----
    readonly property int r: Theme.islandRadius
    // Extra width on a free end while a dropdown hangs past it; the content stays put. It moves on
    // the islands' one clock (Theme.islandMs), which the dropdown's growth shares, so the island
    // and its panel open as one shape.
    property int extendLeft: 0
    property int extendRight: 0
    Behavior on extendLeft {
        NumberAnimation {
            duration: Theme.islandMs
            easing.type: Theme.islandEaseSlide
        }
    }
    Behavior on extendRight {
        NumberAnimation {
            duration: Theme.islandMs
            easing.type: Theme.islandEaseSlide
        }
    }

    implicitWidth: row.implicitWidth + padding * 2 + extendLeft + extendRight
    implicitHeight: Theme.barHeight

    // ---- the Dropdown in the outline ----
    // The one hanging under the island (kept while it closes). One that takes over goes from the shape on screen to its
    // own on the islands' clock, so the outline neither jumps nor holds two.
    property var drop: null
    property var startPanel: null
    property real handover: 1
    NumberAnimation {
        id: handoverAnim
        target: root
        property: "handover"
        from: 0
        to: 1
        duration: Theme.islandMs // qmllint disable unqualified
        easing.type: Theme.islandEaseSlide // qmllint disable unqualified
    }
    // {x0, x1, h} in the island's coordinates, or null. The island is a child of the bar window's content, so its x and
    // the panel's are measured from the same edge.
    readonly property var drawnPanel: {
        const left = root.x + root.hostX;
        const to = drawsFill && drop ? { x0: drop.sideL - left, x1: drop.sideR - left, h: drop.panel.height } : null;
        if (!drawsFill || handover >= 1 || !startPanel)
            return to;
        const from = { x0: startPanel.x0 - left, x1: startPanel.x1 - left, h: startPanel.h };
        const mix = (a, b) => Math.round(a + (b - a) * handover);
        return { x0: mix(from.x0, to ? to.x0 : from.x0), x1: mix(from.x1, to ? to.x1 : from.x1), h: mix(from.h, to ? to.h : 0) };
    }

    // ---- drawing: one outline (IslandShape.qml), and the content clipped to the island ----
    IslandShape {
        objectName: "islandOutline"
        width: root.width
        height: root.height
        readonly property var sky: Geometry.outline({
            left: 0,
            right: root.width,
            barH: Theme.barHeight, // qmllint disable unqualified
            radius: root.r,
            glueLeft: root.glueLeft,
            glueRight: root.glueRight,
            panel: root.drawnPanel
        })
        from: sky
        to: sky
        t: 0
        radius: root.r
        glueLeft: root.glueLeft
        glueRight: root.glueRight
        color: Theme.barBg // qmllint disable unqualified
        Behavior on color {
            ColorAnimation {
                duration: 200
            }
        }
    }

    // the content's clip (Quickshell's ClippingRectangle replaced an offscreen layer with a MultiEffect mask)
    // The content is clipped to the island's own shape because a lifted button (Lift.qml) grows and
    // casts a shadow, and in a rounded end of the island its inset highlight, concentric with the
    // island's corner, then poked out past the border.
    ClippingRectangle {
        id: pill
        anchors.fill: parent
        radius: root.r
        topLeftRadius: 0
        topRightRadius: 0
        bottomLeftRadius: root.glueLeft ? 0 : root.r
        bottomRightRadius: root.glueRight ? 0 : root.r
        // the clip only: the outline behind it is the fill
        color: "transparent"

        // where centring with an offset of (extendLeft - extendRight) / 2 would put it, but always on a whole
        // pixel: Qt rounds the centred place and then adds the offset, which stepped by half a pixel as the island
        // stretched one pixel at a time, and the content shimmered between two places
        RowLayout {
            id: row
            anchors.top: parent.top
            x: root.padding + root.extendLeft
            spacing: Theme.gap
        }
    }
}
