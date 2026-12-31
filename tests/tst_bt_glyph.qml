import QtTest
import "../sleepybar/widgets/bluetooth/BtGlyph.js" as BtGlyph

// The glyph for a device from BlueZ's icon name.
TestCase {
    name: "BtGlyph"

    function test_of_data() {
        return [
            // "audio-headset" holds "audio" too: headset must win
            { tag: "audio-headset", glyph: 0xF02CB },
            { tag: "audio-headphones", glyph: 0xF02CB },
            { tag: "input-mouse", glyph: 0xF037D },
            { tag: "input-keyboard", glyph: 0xF030C },
            { tag: "phone", glyph: 0xF011C },
            { tag: "audio-card", glyph: 0xF04C3 },
            { tag: "audio-speakers", glyph: 0xF04C3 },
            { tag: "input-gaming", glyph: 0xF0297 },
            { tag: "input-joystick", glyph: 0xF0297 },
            { tag: "computer", glyph: 0xF00AF },
            { tag: "camera-video", glyph: 0xF00AF }
        ];
    }
    function test_of(row) {
        compare(BtGlyph.of({ icon: row.tag }), row.glyph);
    }

    function test_nothingKnown() {
        for (const device of [null, undefined, {}, { icon: "" }, { icon: null }])
            compare(BtGlyph.of(device), 0xF00AF);
    }
}
