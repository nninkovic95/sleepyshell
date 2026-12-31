import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import qs
import qs.components
import qs.services

// The on-screen keyboard for the desktop, opened from the control centre's Keyboard tool (or
// `qs ipc call sleepybar toggle keyboard`), for using the desktop with the pointer alone: a US keyboard without a numpad.
// It floats and never takes keyboard focus, so a click on a key leaves the focus on the window being typed into, and the
// key reaches it through Osk (wtype). A drag between the keys moves it. The lock has its own keyboard
// (sleepylock/LockKeyboard.qml): the Shell must not import the lock's files.
PanelWindow {
    id: root
    required property var bar
    readonly property string name: "keyboard"
    property bool open: false

    // the modifiers that are on: each acts on the next key only (a second click lets go). They are never held down for
    // real: Hyprland then takes every click on the keyboard as Super+click, and the keyboard is stuck.
    property var mods: []
    readonly property bool shifted: mods.includes("shift")
    // stays until clicked again
    property bool caps: false

    // one key's width and height; smaller on a screen that is too narrow for it. With its gap a multiple of 4, as the
    // widths below go in quarters: every row then ends on the same pixel.
    readonly property int unit: 4 * Math.max(8, Math.min(17, Math.floor((width - 2 * Theme.panelPad + Theme.gap) / columns / 4))) - Theme.gap
    readonly property real columns: 18.5

    // [name, units]; a name that is one character types it, with its shifted sign in `shiftOf`; "" is a gap
    readonly property var layout: [
        [["esc", 1], ["", 1], ["F1", 1], ["F2", 1], ["F3", 1], ["F4", 1], ["", 0.5], ["F5", 1], ["F6", 1], ["F7", 1], ["F8", 1],
            ["", 0.5], ["F9", 1], ["F10", 1], ["F11", 1], ["F12", 1], ["", 0.5], ["print", 1], ["", 1], ["close", 1]],
        [["`", 1], ["1", 1], ["2", 1], ["3", 1], ["4", 1], ["5", 1], ["6", 1], ["7", 1], ["8", 1], ["9", 1], ["0", 1], ["-", 1],
            ["=", 1], ["backspace", 2], ["", 0.5], ["insert", 1], ["home", 1], ["pgup", 1]],
        [["tab", 1.5], ["q", 1], ["w", 1], ["e", 1], ["r", 1], ["t", 1], ["y", 1], ["u", 1], ["i", 1], ["o", 1], ["p", 1],
            ["[", 1], ["]", 1], ["\\", 1.5], ["", 0.5], ["delete", 1], ["end", 1], ["pgdn", 1]],
        [["caps", 1.75], ["a", 1], ["s", 1], ["d", 1], ["f", 1], ["g", 1], ["h", 1], ["j", 1], ["k", 1], ["l", 1], [";", 1],
            ["'", 1], ["enter", 2.25]],
        [["shift", 2.25], ["z", 1], ["x", 1], ["c", 1], ["v", 1], ["b", 1], ["n", 1], ["m", 1], [",", 1], [".", 1], ["/", 1],
            ["shift", 2.75], ["", 1.5], ["up", 1]],
        [["ctrl", 1.25], ["logo", 1.25], ["alt", 1.25], ["space", 7.5], ["alt", 1.25], ["menu", 1.25], ["ctrl", 1.25], ["", 0.5],
            ["left", 1], ["down", 1], ["right", 1]]
    ]
    readonly property var shiftOf: ({
            "`": "~", "1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&", "8": "*", "9": "(", "0": ")",
            "-": "_", "=": "+", "[": "{", "]": "}", "\\": "|", ";": ":", "'": "\"", ",": "<", ".": ">", "/": "?"
        })
    // the other keys: [label, XKB name]; an F key is both by its own name
    readonly property var named: ({
            esc: ["Esc", "Escape"], tab: ["Tab", "Tab"], enter: ["Enter", "Return"], space: [""], print: ["Print", "Print"],
            insert: ["Ins", "Insert"], delete: ["Del", "Delete"], home: ["Home", "Home"], end: ["End", "End"],
            pgup: ["PgUp", "Page_Up"], pgdn: ["PgDn", "Page_Down"], backspace: ["", "BackSpace"],
            left: ["", "Left"], up: ["", "Up"], down: ["", "Down"], right: ["", "Right"],
            caps: ["Caps"], shift: ["Shift"], ctrl: ["Ctrl"], alt: ["Alt"], logo: ["Super"]
        })
    // md-backspace_outline, arrow_left, arrow_up, arrow_down, arrow_right, menu, close
    readonly property var icons: ({
            backspace: 0xF006E, left: 0xF004D, up: 0xF005D, down: 0xF0045, right: 0xF0054, menu: 0xF035C, close: 0xF0156
        })
    // held down, these repeat as on a real keyboard
    readonly property var repeating: ["backspace", "delete", "space", "left", "up", "down", "right"]

    // A layer surface shows on every workspace of its monitor. To follow a move to another monitor, the open state is one
    // for all screens (Osk.shown), shown by the focused monitor's panel only.
    readonly property bool here: !Hyprland.focusedMonitor || Hyprland.focusedMonitor.name === bar.screen.name
    Connections {
        target: Osk
        function onShownChanged() {
            root.open = Osk.shown;
        }
    }

    // The surface covers the whole screen and never moves; the keyboard moves inside it and is its only input region, the
    // rest is click-through. Moving the surface by its margins lags: pointer positions stay relative to the old place
    // until the compositor has moved it.
    screen: bar.screen
    visible: open && here
    color: "transparent"
    anchors {
        top: true
        bottom: true
        left: true
        right: true
    }
    exclusionMode: ExclusionMode.Ignore
    mask: Region {
        item: kb
    }
    WlrLayershell.namespace: "sleepyshell-osk"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Component.onCompleted: Popouts.register(name, root)
    Component.onDestruction: Popouts.unregister(name, root)
    // a closed keyboard comes back with no modifier and no Caps on
    onOpenChanged: {
        // also asked here: a keybind opens it past the greyed-out tool
        if (open && !Osk.usable()) {
            open = false;
            return;
        }
        Osk.shown = open;
        mods = [];
        caps = false;
        if (!open)
            Osk.drop(); // qmllint disable unqualified
    }

    // a smaller screen keeps a dragged keyboard, and its Close key, on it
    onWidthChanged: keepOn()
    onHeightChanged: keepOn()
    function keepOn() {
        if (!drag.moved)
            return;
        kb.x = Math.max(0, Math.min(kb.x, width - kb.width));
        kb.y = Math.max(0, Math.min(kb.y, height - kb.height));
    }

    // the character a click types, or the key's name
    function label(k, withShift) {
        const shift = withShift || shifted;
        if (k.length !== 1)
            return named[k]?.[0] ?? k;
        if (shiftOf[k])
            return shift ? shiftOf[k] : k;
        return shift !== caps ? k.toUpperCase() : k;
    }
    // what a right click types, where that is another character than a click types
    function other(k) {
        const sign = k.length === 1 ? label(k, true) : "";
        return sign === label(k) ? "" : sign;
    }

    // withShift: a right click, which types the key as Shift and the key would
    function press(k, withShift) {
        if (k === "close") {
            open = false;
        } else if (k === "caps") {
            caps = !caps;
        } else if (["shift", "ctrl", "alt", "logo"].includes(k)) {
            mods = mods.includes(k) ? mods.filter(m => m !== k) : mods.concat([k]);
        } else {
            if (withShift && !shifted)
                mods = mods.concat(["shift"]);
            // a character is already the shifted one
            if (k.length === 1)
                Osk.text(label(k), mods.filter(m => m !== "shift"));
            else if (k === "space")
                Osk.text(" ", mods); // qmllint disable unqualified
            else
                Osk.key(named[k]?.[1] ?? k, mods);
            mods = [];
        }
    }

    // it first opens centred near the bottom, then stays where it was dragged
    Rectangle {
        id: kb
        width: Math.round(root.columns * (root.unit + Theme.gap)) - Theme.gap + 2 * Theme.panelPad
        height: root.layout.length * (root.unit + Theme.gap) - Theme.gap + 2 * Theme.panelPad
        x: Math.round((root.width - width) / 2)
        y: root.height - height - 48
        radius: Theme.radiusXl
        color: Theme.popupBg

        MouseArea {
            id: drag
            objectName: "osk-drag"
            // dragged at least once: until then it follows the middle of the screen by itself
            property bool moved: false
            onPositionChanged: moved = true
            anchors.fill: parent
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            drag.target: kb
            drag.threshold: 0
            drag.minimumX: 0
            drag.minimumY: 0
            drag.maximumX: root.width - kb.width
            drag.maximumY: root.height - kb.height
        }

        // every monitor has a keyboard, and most are closed most of the time: the keys exist only while they show
        Loader {
            x: Theme.panelPad
            y: Theme.panelPad
            active: root.open && root.here
            sourceComponent: Column {
                spacing: Theme.gap
                Repeater {
                    model: root.layout
                    Row {
                        id: line
                        required property var modelData
                        spacing: Theme.gap
                        Repeater {
                            model: line.modelData
                            Key {
                                required property var modelData
                                name: modelData[0]
                                units: modelData[1]
                            }
                        }
                    }
                }
            }
        }
    }

    component Key: Item {
        id: key
        property string name
        property real units: 1
        readonly property int cp: root.icons[name] ?? 0
        readonly property bool on: root.mods.includes(name) || (name === "caps" && root.caps) || area.pressed
        readonly property bool repeats: root.repeating.includes(name)

        objectName: name ? "osk-key-" + name : ""
        width: Math.round(units * (root.unit + Theme.gap)) - Theme.gap
        height: root.unit
        // a gap draws nothing, and a drag there moves the keyboard
        opacity: name ? 1 : 0
        enabled: name !== ""

        Rectangle {
            id: face
            anchors.fill: parent
            radius: Theme.radiusSm
            color: key.on ? Theme.accent : Theme.tileBg
            // a snap without a shadow, as on the lock's keyboard: the pointer crosses many keys
            Lift {
                radius: face.radius
                eased: false
                shadow: false
            }
        }

        // what a right click types, small in the corner
        Text {
            id: corner
            objectName: "osk-other"
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.topMargin: 2
            anchors.rightMargin: 5
            z: face.z
            textFormat: Text.PlainText
            text: root.other(key.name)
            font.family: Theme.font
            font.pixelSize: Math.round(Theme.fontSize * 0.85)
            color: key.on ? Theme.accentFg : Theme.fgMuted
        }

        Text {
            objectName: "osk-label"
            anchors.fill: parent
            anchors.margins: 4
            // beside the corner's sign, not under it
            anchors.rightMargin: corner.text ? 4 + Math.round(corner.font.pixelSize * 0.8) : 4
            anchors.topMargin: corner.text ? 4 + Math.round(corner.font.pixelSize * 0.4) : 4
            z: face.z   // the Lift raises the face while hovered
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            // a word wider than its key is drawn smaller
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 6
            textFormat: Text.PlainText
            text: key.cp ? String.fromCodePoint(key.cp) : root.label(key.name)
            font.family: key.cp ? Theme.iconFont : Theme.font
            font.pixelSize: Theme.fontSize + 2
            color: key.on ? Theme.accentFg : Theme.fg
        }

        // A repeating key acts on the press, the others on the click. Menu is really held down while the button is
        // (push-to-talk).
        function down(withShift) {
            if (name === "menu")
                Osk.hold("Menu", true);
            else if (repeats)
                root.press(name, withShift);
        }
        function up() {
            if (name === "menu")
                Osk.hold("Menu", false);
        }
        function click(withShift) {
            if (name !== "menu" && !repeats)
                root.press(name, withShift);
        }

        MouseArea {
            id: area
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            property bool withShift: false
            onPressed: mouse => {
                withShift = mouse.button === Qt.RightButton;
                key.down(withShift);
            }
            onReleased: key.up()
            onCanceled: key.up()
            onClicked: key.click(withShift)
        }

        // closed from elsewhere while Menu is down: the key must not stay down in the focused window
        Component.onDestruction: if (area.pressed)
            up()

        // the first repeat after a pause, then quick ones
        Timer {
            interval: 400
            running: key.repeats && area.pressed
            repeat: true
            onTriggered: {
                interval = 50;
                // not faster than wtype runs, or it goes on after the key is let go
                if (!Osk.busy) // qmllint disable unqualified
                    root.press(key.name, area.withShift);
            }
            onRunningChanged: if (!running)
                interval = 400
        }
    }
}
