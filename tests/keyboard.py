#!/usr/bin/env python3
"""Escape closes any Dropdown, Tab walks the Control centre, and the Notification list is walked with the keyboard.

Runs tests/keyboard.qml headless in a throwaway copy of the Shell: the whole Bar, with the Notification server of a
private bus. Needs qs, gdbus and dbus-run-session. Exits 0 when every step passes.

    python3 tests/keyboard.py
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell, script_errors, tagged


def stand_in_surfaces(folder):
    """A layer surface needs the real session: a plain window instead, which keeps the keyboard focus it would ask for."""
    found = 0
    for file in folder.rglob("*.qml"):
        text = file.read_text()
        if "\nPanelWindow {" not in text:
            continue
        text = text.replace("\nPanelWindow {", "\nFloatingWindow {")
        text = re.sub(r"(?m)^    (anchors \{[^}]*\}|(anchors\.|margins\.|exclusi|WlrLayershell\.(layer|namespace)).*)\n", "", text)
        found += text.count("WlrLayershell.keyboardFocus:")
        # as wide as the screen, as anchored to its sides
        if file.name in ("Sleepybar.qml", "GrowingIsland.qml"):
            text = text.replace("\nFloatingWindow {\n", "\nFloatingWindow {\n    implicitWidth: 800\n")
        file.write_text(text.replace("WlrLayershell.keyboardFocus:", "readonly property int keysAsked:"))
    assert found >= 2, "the stand-in no longer fits the Bar's windows"


def main():
    with Shell("keyboard.qml", "sleepybar") as shell:
        stand_in_surfaces(shell.root / "sleepybar")
        for name in ("pw-play", "awww", "magick", "matugen", "nmcli"):
            shell.stand_in(name, "#!/bin/sh\nexit 0\n")
        # the timeout only fails the test
        out = shell.run(wrap=PRIVATE_BUS, timeout=60, late="KEYTEST FAIL timed out")
    said = tagged(out, "KEYTEST")
    passed = "KEYTEST done" in said and not any("FAIL" in line for line in said) and not script_errors(out)
    print("keyboard: ok" if passed else "keyboard: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
