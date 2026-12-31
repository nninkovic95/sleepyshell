pragma ComponentBehavior: Bound
import QtQuick
import qs
import qs.components
import qs.services

// The buttons of a notification's actions (model: Notifs.buttonsOf), on the card and on the one-line toast. Only a
// click runs one. A Repeater, so the buttons sit in the caller's own Flow.
Repeater {
    id: root
    // +1 and -1 as the pointer comes and goes: a button takes the hover from the toast under it
    signal hoverCounted(int step)

    delegate: BarButton { // qmllint disable required
        required property var modelData
        objectName: "action"
        text: Notifs.actionLabel(modelData) // qmllint disable unqualified
        glued: false
        hpad: 10
        bg: Theme.tileBg // qmllint disable unqualified
        onHoveredChanged: root.hoverCounted(hovered ? 1 : -1) // qmllint disable unqualified
        // a hovered button destroyed by a rebuild must give its count back
        Component.onDestruction: if (hovered) // qmllint disable unqualified
            root.hoverCounted(-1)
        // invoking closes a non-resident notification by itself; a dismiss on top logged a warning
        onClicked: modelData.invoke()
    }
}
