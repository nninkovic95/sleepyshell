.pragma library

// A side island's outline (IslandShape.qml) as plain arithmetic, in the island's coordinates: three columns, bar-high,
// with an open Dropdown as the deeper one between the two others.
//   m: left / right (the island's edges), barH, radius, glueLeft / glueRight (a side that is the screen's edge), panel
//      ({ x0, x1, h } of the Dropdown under the island, or null)
// A column is never split at an edge of the island: the corner or fillet there needs the column beside it to reach in.
function outline(m) {
    const panel = m.panel && m.panel.h > 0 ? m.panel : null;
    let cols;
    if (!panel) {
        const at = m.glueRight ? Math.max(m.left, m.right - m.radius) : m.glueLeft ? Math.min(m.right, m.left + m.radius) : (m.left + m.right) / 2;
        cols = [{ x0: m.left, x1: at, d: m.barH }, { x0: at, x1: at, d: m.barH }, { x0: at, x1: m.right, d: m.barH }];
    } else {
        // the screen edge stops the panel; a free end goes along with a panel the island has moved away from
        const x0 = m.glueLeft ? Math.max(m.left, panel.x0) : panel.x0;
        const x1 = m.glueRight ? Math.min(m.right, panel.x1) : panel.x1;
        const left = Math.min(m.left, x0), right = Math.max(m.right, x1), deep = m.barH + panel.h;
        const a = x0 > left ? x0 : Math.min(left + m.radius, x1);
        const b = x1 < right ? x1 : Math.max(right - m.radius, a);
        cols = [{ x0: left, x1: a, d: x0 > left ? m.barH : deep }, { x0: a, x1: b, d: deep }, { x0: b, x1: right, d: x1 < right ? m.barH : deep }];
    }
    return { fillet: m.radius, corner: m.radius, cols: cols };
}
