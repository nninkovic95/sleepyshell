#!/usr/bin/env python3
"""A Dropdown that is destroyed, or whose widget is hidden, leaves its Island as it found it.

Runs tests/dropdown_release.qml headless in a throwaway copy of the Shell. Needs qs. Exits 0 when every step passes.

    python3 tests/dropdown_release.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged

# the compositor's focus grab is what hears a click outside; there is none here
GRAB = """import QtQuick

QtObject {
    readonly property bool isStandInGrab: true
    property var windows
    property bool active: false
    signal cleared()
}
"""


def main():
    with Shell("dropdown_release.qml", "sleepybar") as shell:
        # no real check, and no real browser
        (shell.root / "scripts" / "checkupdates.sh").write_text("#!/bin/sh\nexit 1\n")
        shell.stand_in("xdg-open", "#!/bin/sh\nexit 0\n")
        components = shell.root / "sleepybar" / "components"
        (components / "StandInGrab.qml").write_text(GRAB)
        dropdown = components / "IslandDropdown.qml"
        code = dropdown.read_text()
        assert "HyprlandFocusGrab {" in code, "the stand-in no longer fits IslandDropdown.qml"
        dropdown.write_text(code.replace("HyprlandFocusGrab {", "StandInGrab {"))
        # the timeout only fails the test
        out = shell.run(timeout=30, late="DROPTEST FAIL timed out")
    said = tagged(out, "DROPTEST")
    passed = "DROPTEST done" in said and not any("FAIL" in line for line in said) and not script_errors(out)
    print("dropdown_release: ok" if passed else "dropdown_release: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
