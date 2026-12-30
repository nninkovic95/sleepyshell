import QtQuick
import Quickshell
import qs
import qs.sleepybar.popups.keyboard

// The harness of tests/osk_labels.py, which copies it as shell.qml into a throwaway shell folder: the real on-screen
// keyboard, never shown, measured in each of its three sizes.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    OskPanel {
        id: osk
        bar: QtObject {
            readonly property var screen: Quickshell.screens[0]
        }
    }

    function all(item, out) {
        out.push(item);
        for (const c of item.children)
            t.all(c, out);
        return out;
    }

    // what is drawn: a text or a mark's box, on a key that shows it
    function measure(state) {
        const keys = t.all(osk, []).filter(i => i.objectName.startsWith("osk-key-"));
        let texts = 0;
        for (const key of keys) {
            const items = t.all(key, []);
            // rows and columns place their items when a frame is drawn, and none is here
            for (const i of items)
                i.forceLayout?.();
            for (const i of items) {
                if (i.text === undefined || i.text === "" || !i.visible)
                    continue;
                texts++;
                const at = i.mapToItem(key, 0, 0);
                // the cap stands `depth` right of and above the key's base
                const past = Math.max(osk.depth - at.x, at.x + i.width - key.width, -at.y, at.y + i.height - (key.height - osk.depth));
                if (past > 0.5)
                    console.log("OSKLABEL PAST " + state + " " + key.objectName.slice(8) + " \"" + i.text + "\" by " + past.toFixed(1));
            }
        }
        console.log("OSKLABEL " + state + ": " + keys.length + " keys, " + texts + " texts, font " + Theme.fontSize);
    }

    function run() {
        for (let size = 0; size < 3; size++) {
            osk.sizeIndex = size;
            osk.fn = false;
            t.measure("size" + size);
            osk.fn = true;   // the tools' icons show too
            t.measure("size" + size + "-fn");
        }
        console.log("OSKLABEL DONE");
        Qt.quit();
    }

    // the legends' own font loads from its file; measured before that, the words would be in another font
    Timer {
        interval: 20
        running: true
        repeat: true
        onTriggered: {
            if (!osk.capFontReady)
                return;
            running = false;
            t.run();
        }
    }
}
