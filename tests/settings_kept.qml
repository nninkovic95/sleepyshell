import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_kept.py, which copies it as shell.qml into a throwaway shell folder. A limit on
// the size of a file, set on this process, stands in for the full disk.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property string got: ""
    property var then: null
    property string path: ""

    function check(ok, what) {
        console.log("KEPTTEST " + (ok ? "ok   " : "FAIL ") + what);
    }
    function answer(kind) {
        if (t.then === null)
            return;
        const f = t.then;
        t.then = null;
        t.got = kind;
        Qt.callLater(f);
    }
    function done() {
        console.log("KEPTTEST DONE");
        Qt.quit();
    }
    function limit(size, f) {
        t.then = f;
        limiter.command = ["prlimit", "--pid", String(Quickshell.processId), "--fsize=" + size + ":"];
        limiter.running = true;
    }

    Process {
        id: limiter
        onExited: code => t.answer("limit " + code)
    }

    Connections {
        target: Settings
        function onSaved() { t.answer("saved"); }
        function onSaveErrorChanged() {
            if (Settings.saveError !== "")
                t.answer("failed");
        }
    }

    function save(f) {
        t.then = f;
        Settings.stage("barHeight", 39);
        Settings.commit(["barHeight"]);
    }

    function apply() {
        t.limit("4096", () => {
            t.check(t.got === "limit 0", "the disk is full: " + t.got);
            t.save(() => {
                t.check(t.got === "failed", "Apply on a full disk is not saved: " + t.got);
                t.check(Settings.pending.barHeight === 39, "the change is still unapplied");
                t.limit("unlimited", () => {
                    t.check(t.got === "limit 0", "there is room again: " + t.got);
                    t.save(() => {
                        t.check(t.got === "saved", "Apply is saved: " + t.got);
                        t.check(Settings.saveError === "", "the error is gone");
                        t.done();
                    });
                });
            });
        });
    }

    function unreadable() {
        // the look for a settings.json follows the failed load by one turn
        t.path = Settings.path;
        Qt.callLater(() => Qt.callLater(() => {
            t.check(!Settings.migrationTried, "settings.json is not read");
            Settings.answered.connect((keys, why) => {
                t.check(why === "damaged", "Apply is not saved: " + why);
                t.check(Settings.pending.barHeight === 39, "the change is still unapplied");
                t.check(Settings.damagedText.includes("can't be read"), "the window says why: " + Settings.damagedText);
                t.check(Settings.brokenNote("X").includes("can't be read"), "so does a note: " + Settings.brokenNote("X"));
                t.done();
            });
            Settings.stage("barHeight", 39);
            Settings.commit(["barHeight"]);
        }));
    }

    Component.onCompleted: {
        if (Quickshell.env("KEPTTEST") === "apply") {
            t.apply();
            return;
        }
        if (Quickshell.env("KEPTTEST") === "unreadable") {
            t.unreadable();
            return;
        }
        // the first use of Settings starts the move from settings.json
        t.then = () => {
            t.check(t.got === "failed", "the new file is not saved: " + t.got);
            t.done();
        };
        t.path = Settings.path;
    }
}
