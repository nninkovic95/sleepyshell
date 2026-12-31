import QtQuick
import qs

// The mark on the item that has the keyboard: a border in the Theme's primary colour, as on the Power menu's selection.
// It has no fill, so it adds no plane to what it lies on.
Rectangle {
    property color tone: Theme.primary // qmllint disable unqualified
    objectName: "focusMark"
    anchors.fill: parent
    color: "transparent"
    border.width: 2
    border.color: tone
}
