#!/usr/bin/env python3
"""A calendar entry's title and place are one cleaned line, and the tray shows at most 30 icons and 200 menu entries:
others decide what they send.

Runs tests/outside_text.qml headless in a throwaway copy of the Shell, where the tray's items and a menu's entries are
made up. Needs qs.

    python3 tests/outside_text.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged


def swap(path, old, new):
    code = path.read_text()
    assert old in code, f"the stand-in no longer fits {path.name}: {old}"
    path.write_text(code.replace(old, new))


def main():
    with Shell("outside_text.qml", "sleepybar") as shell:
        tray = shell.root / "sleepybar" / "widgets" / "tray"
        swap(tray / "Tray.qml", "readonly property var items: SystemTray.items.values",
             'readonly property var items: Array.from({ length: 40 }, (_, i) => ({ id: "a" + i, icon: "" }))')
        swap(tray / "Tray.qml", "required property SystemTrayItem modelData", "required property var modelData")
        swap(tray / "TrayMenu.qml", "mainOpener.children.values",
             'Array.from({ length: 300 }, () => ({ text: "x", isSeparator: false }))')
        out = shell.run(timeout=30, late="OUTSIDETEST FAIL timed out")
    said = tagged(out, "OUTSIDETEST")
    passed = "OUTSIDETEST done" in said and not any("FAIL" in line for line in said)
    print("\n".join(said))
    print("outside_text: ok" if passed else "outside_text: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
