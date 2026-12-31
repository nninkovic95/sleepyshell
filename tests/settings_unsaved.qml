import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/settings_unsaved.py, which copies it as shell.qml into a throwaway shell folder: the real
// Sleepysettings window, with a stand-in for the bar that only takes the commits. The steps give the bar's answers.
ShellRoot {
    id: t
    property int failures: 0

    function check(ok, what) {
        if (!ok)
            t.failures++;
        console.log("UNSAVED " + (ok ? "ok   " : "FAIL ") + what);
    }
    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children) {
            const found = t.find(c, test);
            if (found)
                return found;
        }
        return null;
    }

    Sleepysettings {
        id: win
        open: true
    }
    QtObject {
        id: bar
        readonly property bool connected: true
        property int commits: 0
        function commit(values) { commits++; }
        function toggle(name) {}
    }

    // leave the tab with an unapplied change and choose Apply in the question
    function applyAndLeave(next) {
        win.leave(next);
        const dialog = t.find(win.contentItem, i => "askLine" in i);
        t.check(dialog.visible, "leaving asks first");
        dialog.finish(dialog.applyFn);
    }

    Component.onCompleted: Qt.callLater(() => {
        const applyBar = t.find(win.contentItem, i => "idleText" in i && "collapsed" in i);
        const note = () => t.find(win.current, i => i.objectName === "unsavedNote")?.text ?? "";
        Settings.link = bar;
        for (const [tab, key] of [["bar", "barHeight"], ["idle", "idleDimMin"], ["theme", "themeContrast"]]) {
            win.tab = tab;
            const old = Settings.stored(key);
            Settings.stage(key, old + 1);
            t.applyAndLeave(() => win.tab = "left");
            t.check(win.tab === tab, tab + ": the window stays until the bar has answered");
            Settings.refused([key], "", "damaged");
            t.check(win.tab === tab && win.current.dirty, tab + ": not saved: it stays there and unapplied");
            t.check(!win.current.busy, tab + ": and is not busy");
            t.check(note().startsWith("Not saved: ") && note().includes("mistake"), tab + ": it says why: " + note());
            t.check(applyBar.dirtyText.startsWith("Not saved"), tab + ": the Apply bar says so: " + applyBar.dirtyText);
            // a save from elsewhere later does not carry out the leave that was given up
            Settings.committed([key]);
            t.check(win.tab === tab, tab + ": the failed Apply does not leave later");
            Settings.drop([key]);
            t.check(note() === "", tab + ": discarded: the reason goes");
        }
        win.tab = "bar";
        Settings.stage("barHeight", Settings.barHeight + 1);
        t.applyAndLeave(() => win.tab = "left");
        Settings.landed(["barHeight"]);
        t.check(win.tab === "left", "saved: it leaves");
        t.check(bar.commits === 4, "one commit for each Apply: " + bar.commits);
        // every tab that can have something to apply: a refused save shows there and names the setting
        const tabs = [["bar", "barHeight", 41], ["left", "workspaces", 7], ["centre", "centreStep", false],
            ["widgets", "rightPadding", 21], ["apps", "polkitAgent", "other"], ["notifications", "toastMax", 9],
            ["theme", "themeContrast", 0.5], ["idle", "idleDimMin", 9], ["power", "lowBatteryPct", 31],
            ["display", "nightWarmth", 3100], ["keybinds", "keybindNotes", "note"], ["files", "pathColors", "/tmp/c"]];
        const withKeys = win.pages.filter(p => p.keys.length > 0).map(p => p.key).sort().join();
        t.check(withKeys === tabs.map(x => x[0]).sort().join(), "each tab with settings is checked: " + withKeys);
        for (const [tab, key, value] of tabs) {
            win.tab = tab;
            Settings.stage(key, value);
            applyBar.apply();
            Settings.refused([key], key, "kind");
            t.check(note().startsWith("Not saved: ") && note().includes("\u201c" + key + "\u201d"), tab + ": names the setting: " + note());
            t.check(applyBar.dirtyText.startsWith("Not saved"), tab + ": the Apply bar says so: " + applyBar.dirtyText);
            Settings.drop([key]);
        }
        // set back while the bar has not answered the Apply: it stays unapplied, not replaced by the value on its way
        win.tab = "bar";
        const before = Settings.barHeight;
        Settings.stage("barHeight", before + 1);
        applyBar.apply();
        Settings.stage("barHeight", before);
        Settings.landed(["barHeight"]);
        t.check(Settings.get("barHeight") === before && win.current.dirty, "set back meanwhile: it stays, unapplied: " + Settings.get("barHeight"));
        // the bar refused it: the value set back is the stored one, so nothing is left to apply
        Settings.drop(["barHeight"]);
        const stored = Settings.barHeight;
        Settings.stage("barHeight", stored + 1);
        applyBar.apply();
        Settings.stage("barHeight", stored);
        Settings.refused(["barHeight"], "", "damaged");
        t.check(!win.current.dirty, "set back and refused: nothing to apply");
        console.log(t.failures ? "UNSAVED DONE with failures" : "UNSAVED PASS");
        Qt.quit();
    })
}
