import QtTest
import "../sleepybar/components/CentreGeometry.js" as Geometry

// The centre island's sizes and outline, in a 1000 px window: the header is 300 wide (from x 350), the clock box in it
// 100 wide from 100, the open panel 524 wide (from x 238).
TestCase {
    name: "CentreGeometry"

    function measures(change) {
        return Object.assign({ windowW: 1000, headerW: 300, clockH: 30, bodyW: 500, bodyH: 200, sideDepth: 100, uneven: true,
            stepped: false, pad: 12, barH: 36, radius: 16, stepFillet: 8, stepCorner: 10, clockX: 100, clockW: 100,
            centreW: 120, baseH: 40, left: true, right: true, step: false, middle: null, card: null }, change);
    }
    function lines(change) {
        const m = measures(change);
        return Geometry.skylines(Geometry.sizes(m), m);
    }
    function cols(list) {
        return list.map(c => [c.x0, c.x1, c.d].join(" "));
    }

    function test_sizes() {
        compare(Geometry.sizes(measures({})), { startH: 40, fullW: 524, fullH: 256, sideH: 156, headerX: 350, colX: 250 });
    }

    function test_startH_data() {
        return [
            { tag: "at least the bar", change: { barH: 48 }, startH: 48 },
            { tag: "two lines with 5 px above and below", change: { clockH: 30.2 }, startH: 41 },
            { tag: "stepped: room for corner and fillet", change: { stepped: true }, startH: 54 },
            { tag: "stepped with a tall clock", change: { stepped: true, clockH: 60 }, startH: 70 }
        ];
    }
    function test_startH(row) {
        compare(Geometry.sizes(measures(row.change)).startH, row.startH);
    }

    function test_openSizes() {
        // a wide header, not the body, sets the width
        compare(Geometry.sizes(measures({ headerW: 600 })).fullW, 632);
        compare(Geometry.sizes(measures({ uneven: false })).sideH, 256);
        // sides never hang below the panel
        compare(Geometry.sizes(measures({ sideDepth: 500 })).sideH, 256);
    }

    function test_plain() {
        const got = lines({});
        compare(got.clockMid, 500);
        compare(got.cardY, 40);
        compare(cols(got.closed.cols), ["334 440 40", "440 560 40", "560 666 40"]);
        compare(cols(got.open.cols), ["238 440 156", "440 560 256", "560 762 156"]);
        compare([got.closed.fillet, got.closed.corner, got.open.fillet, got.open.corner], [8, 10, 16, 16]);
    }

    function test_closed_data() {
        const card = (side, width) => ({ side: side, width: width, height: 120 });
        return [
            { tag: "stepped: sides bar-high", change: { step: true }, cols: ["334 440 36", "440 560 40", "560 666 36"] },
            { tag: "no left widget", change: { step: true, left: false }, cols: ["334 334 40", "334 560 40", "560 666 36"] },
            { tag: "no right widget", change: { step: true, right: false }, cols: ["334 440 36", "440 666 40", "666 666 40"] },
            { tag: "peek wider than the header, no widgets", change: { left: false, right: false, centreW: 400 },
                cols: ["300 300 40", "300 700 40", "700 700 40"] },
            { tag: "narrow card inside the island", change: { card: card("left", 80) }, cols: ["334 440 160", "440 560 40", "560 666 40"] },
            { tag: "wide left card", change: { card: card("left", 200) }, cols: ["240 440 160", "440 560 40", "560 666 40"] },
            { tag: "wide right card", change: { card: card("right", 200) }, cols: ["334 440 40", "440 560 40", "560 760 160"] },
            { tag: "stepped with a card", change: { step: true, card: card("right", 80) }, cols: ["334 440 36", "440 560 40", "560 666 156"] }
        ];
    }
    function test_closed(row) {
        compare(cols(lines(row.change).closed.cols), row.cols);
    }

    function test_cardPlace() {
        compare(lines({ card: { side: "left", width: 200, height: 120 } }).cardX, 240);
        compare(lines({ card: { side: "right", width: 200, height: 120 } }).cardX, 560);
    }

    function test_middleColumn() {
        compare(cols(lines({ middle: { x: 150, width: 200 } }).open.cols), ["238 394 156", "394 606 256", "606 762 156"]);
    }
}
