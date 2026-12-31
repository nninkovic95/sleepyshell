import QtQuick
import QtTest
import "../sleepysettings/Customs.js" as Customs

// What another program may not put into Sleepysettings as a draft (the `stage` call): a value that later runs a program.
TestCase {
    name: "StageRefuses"

    function test_starts_data() {
        return [
            { tag: "a lid command", key: "lidAc", value: "cmd:touch /tmp/x", starts: true },
            { tag: "a battery command", key: "criticalAction", value: "cmd:x", starts: true },
            { tag: "the terminal", key: "defaultTerminal", value: "kitty", starts: true },
            { tag: "apps started at login", key: "workspaceApps", value: "[]", starts: true },
            { tag: "a plain lid action", key: "lidAc", value: "lock", starts: false },
            { tag: "a look", key: "corners", value: "round", starts: false }
        ];
    }
    function test_starts(row) {
        compare(Customs.startsProgram(row.key, row.value), row.starts);
    }
}
