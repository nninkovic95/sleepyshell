import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.services

// What the shell does for the power source and the lid. Instantiated once
// in shell.qml, next to LowBattery.
//  - Source: when the machine goes from the charger to the battery or back (Battery.onBattery), switch
//    the power profile to the source's choice (profileAc / profileBat, "keep" leaves it) and rewrite
//    hypridle.conf for that source (scripts/idle.py --background --battery / --ac: only the shell's own file; a
//    missing one waits for Create in Sleepysettings, one the user wrote for the Idle tab's Apply, both ask first).
//    The profile is not touched at
//    start-up, only on a change, so a hot reload does not undo a profile picked by hand. A commit of a
//    profile key from the settings window applies it at once. Laptops only (Battery.present).
//  - Lid: logind would suspend on its own, so the shell holds a handle-lid-switch inhibitor
//    (PowerActions.inhibitCommand) and does what lidAc / lidBat says when Hyprland reports the lid
//    (`switch:on:Lid Switch` bound to the custom event "sleepyshell:lid:closed", shell.qml hands it to
//    lid()). Without such a bind in the config and in the running Hyprland the shell never hears of the lid, so it takes no inhibitor and logind stays in
//    charge (Battery.lidControl says "unbound"). If the inhibitor cannot be taken, logind stays in charge: lid() then does nothing
//    (or both would act). With another monitor connected nothing happens until that one has been gone for a moment (holdOff). Battery.lidControl says "logind", which the Power tab shows.
QtObject {
    id: root

    // "off" | "unbound" | "starting" | "active" | "failed"
    property string inhibitor: "off"
    // the source the last set was applied for ("ac" | "battery" | "")
    property string applied: ""
    property string lidState: "open"
    // the names of the monitors that are connected now
    property var monitors: Quickshell.screens.map(s => s.name)
    // is there another one than the laptop's own? HEADLESS and FALLBACK are Hyprland's, with no screen to look at
    readonly property bool docked: root.monitors.some(n => n !== "" && !/^(eDP|LVDS|DSI|HEADLESS|FALLBACK)/i.test(n))
    // unplugged with the lid still closed: nobody may be there, so the lid counts. Only once the monitor stays gone: a
    // loose cable or a monitor's power saving drops it for a moment, many times
    property int holdOff: 3000
    onDockedChanged: {
        if (root.docked)
            root.undocked.stop();
        else
            root.undocked.restart();
    }
    readonly property Timer undocked: Timer {
        interval: root.holdOff
        onTriggered: root.lidClosed()
    }

    readonly property string source: Battery.onBattery ? "battery" : "ac"
    readonly property string sourceWatch: Battery.present ? root.source : ""
    onSourceWatchChanged: {
        if (root.sourceWatch === "")
            return;
        // a change, not the first reading: that only refreshes the idle config (a boot on battery)
        root.applySource(root.applied !== "" && root.applied !== root.sourceWatch);
        root.applied = root.sourceWatch;
    }
    Component.onCompleted: {
        root.askLid();
        if (root.sourceWatch !== "") {
            root.applySource(false);
            root.applied = root.sourceWatch;
        }
    }

    function applySource(withProfile) {
        if (withProfile)
            root.applyProfile();
        idleSoon.restart();
    }

    // once the source holds: a loose plug changes it many times, and each rewrite restarts hypridle, which holds the
    // lock before sleep. Without a battery nothing rewrites the file; an old one is only reported.
    readonly property Timer idleSoon: Timer {
        interval: 2000
        running: true
        onTriggered: PowerActions.runIdle(root.sourceWatch)
    }

    function applyProfile() {
        const want = Battery.onBattery ? Settings.profileBat : Settings.profileAc;
        if (want !== "keep" && Battery.profilesAvailable)
            Battery.setProfile(want);
    }

    // a profile key was saved from the settings window: apply the one of the current source
    readonly property Connections committed: Connections {
        target: Settings
        function onCommitted(keys) {
            if (Battery.present && keys.some(k => k === "profileAc" || k === "profileBat"))
                root.applyProfile();
        }
    }

    // ---- lid ----
    // arg: "closed" | "open"
    function lid(arg) {
        root.lidState = arg;
        root.lidClosed();
    }

    // logind does the same: with another monitor the laptop stays in use while its lid is closed
    function lidClosed() {
        if (root.lidState !== "closed" || root.docked || root.inhibitor !== "active")
            return;
        root.lidAction(Battery.onBattery ? Settings.lidBat : Settings.lidAc);
    }

    // action: "suspend" | "lock" | "hibernate" | "nothing"
    function lidAction(action) {
        // ---- BEGIN toml custom ---- "cmd:<command line>" is the pickers' Custom… (run through the shell, only now, when the lid closes)
        if (typeof action === "string" && action.startsWith("cmd:") && action.length > 4)
            PowerActions.custom(action.slice(4));
        else if (action === "suspend" || action === "hibernate")
        // ---- END toml custom ----
            PowerActions.systemctl(action);
        else if (action === "lock")
            PowerActions.lockSession();
    }

    // Is the lid bound? Asked when a battery is there and again when Hyprland has read its config again; the old answer
    // counts until the new one is there.
    property bool lidBound: false
    property bool askAgain: false
    readonly property bool laptop: Battery.present
    onLaptopChanged: root.askLid()
    function askLid() {
        // the first change can come before the check below exists: onCompleted asks then
        if (!root.laptop || !root.bindCheck)
            return;
        if (root.bindCheck.running)
            root.askAgain = true;
        else
            root.bindCheck.running = true;
    }
    readonly property Process bindCheck: Process {
        command: PowerActions.lidBoundCommand
        onExited: code => {
            root.lidBound = code === 0;
            if (!root.lidBound)
                root.inhibitor = root.laptop ? "unbound" : "off";
            if (root.askAgain) {
                root.askAgain = false;
                Qt.callLater(root.askLid);
            }
        }
    }
    readonly property Connections configRead: Connections {
        target: Hyprland
        function onRawEvent(e) {
            if (e.name === "configreloaded")
                root.askLid();
        }
    }

    // the inhibitor lives as long as the process does; it is taken only on a machine with a battery
    // (a laptop), so a desktop never holds a lid inhibitor
    readonly property Process hold: Process {
        command: PowerActions.inhibitCommand
        stdinEnabled: true
        running: root.laptop && root.lidBound
        onRunningChanged: {
            if (running) {
                root.inhibitor = "starting";
                root.settle.restart();
            } else {
                // gone while wanted: refused or killed, logind decides again; gone because the battery or the bind went
                root.settle.stop();
                root.inhibitor = !root.laptop ? "off" : root.lidBound ? "failed" : "unbound";
            }
        }
    }

    // still running a moment after the start: the inhibitor was granted
    readonly property Timer settle: Timer {
        interval: 1200
        onTriggered: if (root.hold.running)
            root.inhibitor = "active"
    }

    readonly property string control: root.inhibitor === "active" ? "shell" : root.inhibitor === "failed" ? "logind" : root.inhibitor === "unbound" ? "unbound" : ""
    onControlChanged: Battery.lidControl = root.control
}
