import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_kept.py, which copies it as shell.qml into a throwaway shell folder. A limit on
// the size of a file, set on this process, stands in for the full disk.
ShellRoot {
    id: t

    property string got: ""
    property var then: null

    function check(ok, what) {
        console.log("KEPTTEST " + (ok ? "ok   " : "FAIL ") + what);
    }
    function answer(kind) {
        if (then === null)
            return;
        const f = then;
        then = null;
        got = kind;
        Qt.callLater(f);
    }
    function done() {
        console.log("KEPTTEST DONE");
        Qt.quit();
    }
    function limit(size, f) {
        then = f;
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
        then = f;
        Settings.stage("barHeight", 39);
        Settings.commit(["barHeight"]);
    }

    function apply() {
        limit("4096", () => {
            check(got === "limit 0", "the disk is full: " + got);
            save(() => {
                check(got === "failed", "Apply on a full disk is not saved: " + got);
                check(Settings.pending.barHeight === 39, "the change is still unapplied");
                limit("unlimited", () => {
                    check(got === "limit 0", "there is room again: " + got);
                    save(() => {
                        check(got === "saved", "Apply is saved: " + got);
                        check(Settings.saveError === "", "the error is gone");
                        done();
                    });
                });
            });
        });
    }

    Component.onCompleted: {
        if (Quickshell.env("KEPTTEST") === "apply") {
            apply();
            return;
        }
        // the first use of Settings starts the move from settings.json
        then = () => {
            check(got === "failed", "the new file is not saved: " + got);
            done();
        };
        Settings.path;
    }
}
