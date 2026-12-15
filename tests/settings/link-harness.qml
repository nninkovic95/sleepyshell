// Harness of tests/settings/*.sh, copied into the root of the tree under test: the settings window's end of the
// socket (the tree's real sleepysettings/BarLink.qml and services/Settings.qml) without the window, run offscreen.
// Logs "SOCK <path>" once the socket's path is known. T3_ACTION:
//   probe   report once the first try to link has its answer: linked, no bar there, or the socket refused
//   apply   once linked, in one go: save barFontSize = 15 at once (Settings.setNow), stage barHeight = 33 and Apply
//           it (Settings.commit, as a tab's Apply does); report once both keys are answered (`committed` or `unsaved`)
//   twice   once linked, in one go: Apply barHeight = 33, Apply barHeight = 34, then stage barHeight = 35 without
//           applying it; report once both Applies are answered
// T3_WAIT ms is the longest wait for an answer; the report then says what there is.
// The report is one line "RESULT <json>": the socket path, whether it is refused (Settings.socketRefused), what
// Settings.privateRuntimeDir makes of a few folder names, whether linked, the staged values, the stored values of
// both keys, the keys of every `committed` and `unsaved` signal, and the reason of each `unsaved`. Then it quits.
import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

Scope {
    id: h
    readonly property string action: Quickshell.env("T3_ACTION") ?? "probe"
    readonly property int wait: Number(Quickshell.env("T3_WAIT") ?? "3000")
    property var committedKeys: []
    property var unsavedKeys: []
    property var unsavedWhy: []
    property bool applied: false
    property bool reported: false

    // what BarLink calls on the window
    QtObject {
        id: fakeWindow
        property bool open: true
        property string tab: ""
        property var pages: []
        function leave(then) {
            then();
        }
    }

    BarLink {
        id: link
        window: fakeWindow
    }

    Connections {
        target: Settings
        function onCommitted(keys) {
            h.committedKeys = h.committedKeys.concat(keys);
            h.answered();
        }
        function onUnsaved(keys, why) {
            h.unsavedKeys = h.unsavedKeys.concat(keys);
            h.unsavedWhy = h.unsavedWhy.concat([why ?? ""]);
            h.answered();
        }
        ignoreUnknownSignals: true
    }

    // after every handler of the answer has run
    function answered() {
        const got = h.committedKeys.concat(h.unsavedKeys);
        const all = h.action === "twice" ? got.filter(k => k === "barHeight").length >= 2 : got.includes("barHeight") && got.includes("barFontSize");
        if (h.applied && all)
            Qt.callLater(h.report);
    }

    function report() {
        if (h.reported)
            return;
        h.reported = true;
        console.log("RESULT " + JSON.stringify({
            sock: Settings.socketPath,
            refused: Settings.socketRefused,
            names: ["/var/tmp/rt", "/run/../var/tmp/rt", "/dev/shm/rt", "/tmp", "/var/tmpx/rt", "/run/user/1000/."]
                .map(d => [d, Settings.privateRuntimeDir(d)]),
            linked: link.connected,
            applied: h.applied,
            pending: Settings.pending,
            storedBarHeight: Settings.stored("barHeight"),
            storedBarFontSize: Settings.stored("barFontSize"),
            committed: h.committedKeys,
            unsaved: h.unsavedKeys,
            unsavedWhy: h.unsavedWhy
        }));
        Qt.callLater(() => Qt.exit(0));
    }

    readonly property string path: Settings.socketPath
    onPathChanged: if (path !== "")
        console.log("SOCK " + path)
    Component.onCompleted: if (h.action === "probe" && Settings.socketRefused)
        Qt.callLater(h.report)

    // probe: the answer to the first try
    Connections {
        target: link.sock
        enabled: h.action === "probe"
        function onConnectionStateChanged() {
            Qt.callLater(h.report);
        }
        function onError(e) {
            Qt.callLater(h.report);
        }
    }
    Timer {
        running: h.action === "probe"
        interval: h.wait
        onTriggered: h.report()
    }

    // apply: once linked, both kinds of save in one go, then the report once they are answered
    readonly property bool go: (h.action === "apply" || h.action === "twice") && link.connected && !h.applied
    onGoChanged: if (go)
        Qt.callLater(h.act)
    function act() {
        if (!h.applied) {
            h.applied = true;
            if (h.action === "twice") {
                Settings.stage("barHeight", 33);
                Settings.commit(["barHeight"]);
                Settings.stage("barHeight", 34);
                Settings.commit(["barHeight"]);
                Settings.stage("barHeight", 35);
            } else {
                // staged first: staging sends a preview, and one sent after setNow's commit can find the fake bar gone
                // already, so the Apply would start unlinked and the window would rightly save it itself
                Settings.stage("barHeight", 33);
                Settings.setNow("barFontSize", 15);
                Settings.commit(["barHeight"]);
            }
            after.start();
        }
    }
    Timer {
        id: after
        interval: h.wait
        onTriggered: h.report()
    }

    // never linked: report what there is
    Timer {
        running: h.action === "apply" || h.action === "twice"
        interval: 20000
        onTriggered: h.report()
    }
}
