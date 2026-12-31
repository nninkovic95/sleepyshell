import QtQuick
import QtTest
import "../components/KeyPress.js" as KeyPress

// Enter and Space do what a click does, once for a held key.
TestCase {
    name: "KeyPress"

    function press(key, isAutoRepeat) {
        let clicks = 0;
        const event = { key: key, isAutoRepeat: isAutoRepeat, accepted: false };
        KeyPress.press(event, () => clicks++);
        return [clicks, event.accepted];
    }

    function test_press() {
        compare(press(Qt.Key_Return, false), [1, true]);
        compare(press(Qt.Key_Space, false), [1, true]);
        compare(press(Qt.Key_Enter, true), [0, true]);
        compare(press(Qt.Key_A, false), [0, false]);
    }
}
