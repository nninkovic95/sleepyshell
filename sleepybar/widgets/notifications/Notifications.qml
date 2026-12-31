import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.components
import qs.services
import qs.sleepybar.components

// Bell with the number of waiting notifications; click: dropdown with the list (the bar is the
// notification daemon, see services/Notifs.qml). Only on the bar while something is waiting
// (the rule for right-island widgets that matter sometimes, like the updater), or while a program is muted, so
// that the mute can be seen and ended.
BarButton {
    id: root
    required property var bar
    readonly property bool shown: Notifs.count > 0 || Notifs.mutedList.length > 0 // qmllint disable unqualified
    inset: true

    glyph: Notifs.dnd ? 0xF009B : 0xF009A
    text: String(Notifs.count)
    fg: Notifs.dnd ? Theme.fgMuted : Theme.fg
    bg: pop.open ? Theme.hoverBg : "transparent"
    onClicked: pop.toggle()

    // the button leaves the bar at zero; do not leave the dropdown hanging
    Connections {
        target: Notifs
        function onCountChanged() {
            if (!root.shown)
                pop.open = false; // qmllint disable missing-property
        }
        function onMutedListChanged() {
            if (!root.shown)
                pop.open = false; // qmllint disable missing-property
        }
    }

    // Clear all's beat: every tick (30 ms) the next card from the top is offered its turn (Notifs.swipeOne);
    // it takes it only when it is in view, else the beat waits for the list to move it up. Sent on a
    // fixed beat regardless, cards came up out of view: some slid in late, the last few were dropped
    // unseen at once. If nothing takes a turn for about 2.5 s, the rest go. Notifications that arrive while
// it runs are not part of it and stay in the list.
    property var swept: []
    property int idleBeats: 0
    // a card starts 100 ms after the one before it, every card alike: on a quick beat the cards
    // already on screen left as a group before the list moved up, and only the later ones went one
    // by one
    property real lastStart: 0
    readonly property var listOrder: Settings.notifOrder === "oldest" ? Notifs.groupedList.slice().reverse() : Notifs.groupedList
    // with the list scrolled down, the cards above the view go at once before the sweep starts: swiped
    // in turn they slid out unseen while the visible cards waited, so Clear all looked dead
    function dropAbove() {
        const gone = [];
        for (let i = 0; i < root.listOrder.length; i++) {
            const card = notifList.itemAtIndex(i);
            if (card && card.y + card.height > notifList.contentY + 4)
                break;
            if (Notifs.inClear(root.listOrder[i]))
                gone.push(root.listOrder[i]);
        }
        root.swept = gone;
        for (const n of gone)
            Notifs.dismissSwiped(n); // qmllint disable unqualified
    }
    Timer {
        id: sweep
        running: Notifs.clearing
        repeat: true
        triggeredOnStart: true
        interval: 30
        onRunningChanged: {
            if (running) {
                root.swept = [];
                root.idleBeats = 0;
                root.dropAbove();
            }
        }
        onTriggered: {
            if (Date.now() - root.lastStart < 100)
                return;
            // only what was listed at the click (Notifs.clearSet): a newer arrival stays
            const next = root.listOrder.find(n => !root.swept.includes(n) && Notifs.inClear(n));
            if (!next) {
                // no card of it left: what remains is older repeats under one that came after the click
                if (Notifs.clearing && !root.listOrder.some(n => Notifs.inClear(n))) // qmllint disable unqualified
                    Notifs.clearAll(); // qmllint disable unqualified
                return;
            }
            Notifs.swipeOne(next);
            if (Notifs.swipeWasTaken(next.id)) {
                root.swept = root.swept.concat([next]);
                root.idleBeats = 0;
                root.lastStart = Date.now();
            } else if (++root.idleBeats * sweep.interval > 2500) {
                Notifs.clearAll();
            }
        }
    }

    // closed in the middle of a Clear all: the cards are gone, so clear the rest at once
    Connections {
        target: pop
        function onOpenChanged() {
            if (!pop.open && Notifs.clearing)
                Notifs.clearAll();
            // the keyboard starts on the list, with no card picked
            if (pop.open) {
                notifList.currentIndex = -1;
                Qt.callLater(notifList.forceActiveFocus);
            }
        }
    }

    IslandDropdown {
        id: pop
        name: "notifications"
        fixedWidth: 420
        anchorItem: root
        bar: root.bar

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Layout.rightMargin: 4
            spacing: 8

            Text {
                Layout.fillWidth: true
                text: "Notifications"
                font.family: Theme.font
                font.pixelSize: Theme.fontSize + 2
                font.bold: true
                color: Theme.fg
            }

            Text {
                text: "Do not disturb"
                font.family: Theme.font
                font.pixelSize: Theme.fontSize - 1
                color: Theme.fgMuted
            }

            Toggle {
                checked: Notifs.dnd
                onClicked: Notifs.toggleDnd()
            }

            BarButton {
                text: "Clear all"
                hpad: 8
                glued: false
                // the cards swipe out one by one, including the ones the list creates as it scrolls
                onClicked: Notifs.startClear()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.margins: 4
            implicitHeight: 1
            color: Theme.containerHighest
        }

        // the muted programs (Notifs.mute)
        Repeater {
            model: Notifs.mutedList // qmllint disable unqualified

            RowLayout {
                id: mutedRow
                required property var modelData
                Layout.fillWidth: true
                Layout.leftMargin: 8
                Layout.rightMargin: 4
                spacing: 8

                Text {
                    Layout.fillWidth: true
                    text: mutedRow.modelData.name + " muted until " + (isFinite(mutedRow.modelData.until) ? Qt.formatTime(new Date(mutedRow.modelData.until), "HH:mm") : "restart")
                    // app text, never markup
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    font.family: Theme.font // qmllint disable unqualified
                    font.pixelSize: Theme.fontSize - 1 // qmllint disable unqualified
                    color: Theme.fgMuted // qmllint disable unqualified
                }

                BarButton {
                    text: "Unmute"
                    hpad: 8
                    glued: false
                    onClicked: Notifs.unmute(mutedRow.modelData.program) // qmllint disable unqualified
                }
            }
        }

        // room around the cards for their hover lift and tilt: the list clips, and a card scaled to
        // its full width lost its rounded corners at the clip edge
        ListView {
            id: notifList
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight + topMargin + bottomMargin, 460)
            visible: Notifs.count > 0
            clip: true
            spacing: 6
            leftMargin: Theme.liftMaxPx
            rightMargin: Theme.liftMaxPx
            topMargin: Theme.liftMaxPx
            bottomMargin: Theme.liftMaxPx
            // walked like the Power menu: arrows or Tab move, Enter and Space do what a click does, Delete what the x does
            activeFocusOnTab: true
            // The Notification the user marked. The list moves the mark to a neighbour when a card leaves, and a sender
            // can take its card away at any moment: then nothing is marked, so Enter never runs a card nobody chose.
            property var walkedTo: null
            onCurrentItemChanged: if (currentItem && currentItem.notif !== walkedTo) // qmllint disable missing-property
                currentIndex = -1
            // a repeat takes the place of the marked card: the mark goes with it
            readonly property Connections repeats: Connections {
                target: root
                function onListOrderChanged() {
                    const was = notifList.walkedTo;
                    if (!was || root.listOrder.includes(was))
                        return;
                    const now = root.listOrder.find(n => Notifs.sameGroup(n, was)); // qmllint disable unqualified
                    if (now)
                        Qt.callLater(() => {
                            notifList.walkedTo = now;
                            notifList.currentIndex = root.listOrder.indexOf(now);
                        });
                }
            }
            Keys.onPressed: event => {
                const k = event.key;
                const down = k === Qt.Key_Down || k === Qt.Key_Tab;
                if (down || k === Qt.Key_Up || k === Qt.Key_Backtab) {
                    const to = Math.max(0, Math.min(notifList.count - 1, notifList.currentIndex + (down ? 1 : -1)));
                    notifList.walkedTo = root.listOrder[to] ?? null;
                    notifList.currentIndex = to;
                } else if (!notifList.currentItem?.picked) {
                    // also for the moment in which a card is gone and the list has not moved on yet
                    return;
                } else if (k === Qt.Key_Delete && event.isAutoRepeat) {
                    // a held key does not take card after card
                } else if (k === Qt.Key_Delete) {
                    const at = notifList.currentIndex, gone = notifList.walkedTo;
                    // the user's own removal: the mark goes on to the next card
                    notifList.walkedTo = root.listOrder[at + 1] ?? root.listOrder[at - 1] ?? null;
                    Notifs.dismiss(gone); // qmllint disable unqualified
                } else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) {
                    if (!event.isAutoRepeat)
                        notifList.currentItem.activate(); // qmllint disable missing-property
                } else {
                    return;
                }
                event.accepted = true;
            }
            // Settings' "List order"
            // a ScriptModel, not the array itself: a new array rebuilt every card on each change,
            // which cut the Clear all swipes short and skipped the displaced transition
            model: ScriptModel {
                values: root.listOrder
            }

            // the cards below close the gap smoothly as one leaves (Clear all, a dismissed card)
            displaced: Transition {
                NumberAnimation {
                    property: "y"
                    duration: 220
                    easing.type: Easing.OutCubic
                }
            }

            delegate: NotifCard {
                required property var modelData
                required property int index
                width: ListView.view.width - ListView.view.leftMargin - ListView.view.rightMargin
                swipeIndex: index
                notif: modelData
                picked: ListView.isCurrentItem && modelData !== null && modelData === notifList.walkedTo
                onActivated: pop.open = false
            }
        }

        Text {
            visible: Notifs.count === 0
            Layout.leftMargin: 10
            text: "No notifications"
            font.family: Theme.font
            font.pixelSize: Theme.fontSize
            color: Theme.fgMuted
        }
    }
}
