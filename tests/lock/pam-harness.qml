// Harness of tests/lock/pam-timeout.sh, copied into the root of the tree under test and run offscreen: the tree's
// real sleepylock/Sleepylock.qml (its copy given the aliases testPam and testTimeout by the test), never locked
// (lock() is never called, so no session lock is requested). Its
// PamContext is pointed at test PAM stacks in the run folder (T3_PAM; no pam_unix, no pam_faillock: no real password
// is ever checked), and the check timeout is shortened to 3 s for the run (its own value is reported). In order:
//   permit   pam_permit: a check that succeeds
//   record   pam_exec expose_authtok saves the password PAM got; the field is emptied right after the check
//            starts, as Escape does, and the check must still get "secret1"
//   hang     pam_exec blocks until signalled: the check must be given up and say so
//   retry    pam_permit again: the lock must accept a new check after the one given up
//   freeze   the first start never asks for the password (as a fork of Quickshell that froze): the lock must start the
//            check again by itself and PAM must get the password; runs with the lock's own check timeout
// Prints one line "RESULT <json>" and quits.
import QtQuick
import Quickshell
import qs.sleepylock

Scope {
    id: h
    readonly property string pamDir: Quickshell.env("T3_PAM") ?? ""
    property var pam: null
    property var timeout: null
    property int timeoutWas: 0
    property var results: ({})
    property string step: ""
    property var completions: []

    Sleepylock {
        id: lock
    }

    function state() {
        return {
            inProgress: lock.unlockInProgress,
            failure: lock.showFailure,
            failureText: lock.failureText ?? null,
            field: lock.currentText,
            pamActive: h.pam ? h.pam.active : null,
            completions: h.completions.slice()
        };
    }

    function start(config, text) {
        h.pam.config = config;
        h.completions = [];
        lock.currentText = text;
        lock.tryUnlock();
    }

    Connections {
        target: h.pam
        function onCompleted(result) {
            h.completions = h.completions.concat([result === 0 ? "success" : "failure:" + result]);
        }
        ignoreUnknownSignals: true
    }

    Component.onCompleted: Qt.callLater(begin)
    function begin() {
        h.pam = lock.testPam;
        h.timeout = lock.testTimeout;
        h.pam.configDirectory = h.pamDir;
        h.timeoutWas = h.timeout.interval;
        h.timeout.interval = 3000;
        h.step = "permit";
        h.start("permit", "x");
    }

    // Read the result after both the lock and PAM have finished handling the event.
    Connections {
        target: lock
        function onUnlockInProgressChanged() {
            if (!lock.unlockInProgress)
                Qt.callLater(h.advance);
        }
    }

    function advance() {
        h.results[h.step] = h.state();
        switch (h.step) {
        case "permit":
            h.step = "record";
            h.start("record", "secret1");
            lock.currentText = ""; // Escape while the check is in progress
            break;
        case "record":
            h.step = "hang";
            h.start("hang", "y");
            h.results.hangEarly = h.state();
            break;
        case "hang":
            h.step = "retry";
            h.start("permit", "z");
            break;
        case "retry":
            h.step = "freeze";
            h.timeout.interval = h.timeoutWas;
            h.start("freeze", "secret2");
            break;
        case "freeze":
            h.results.timeoutWas = h.timeoutWas;
            console.log("RESULT " + JSON.stringify(h.results));
            Qt.callLater(() => Qt.exit(0));
            break;
        }
    }
}
