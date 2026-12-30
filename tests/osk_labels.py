#!/usr/bin/env python3
"""Every label on the on-screen keyboard stays on its key, also with the largest text size the settings allow.

Runs tests/osk_labels.qml headless in a throwaway copy of the shell (tests/_headless.py). There is no layer surface
without a screen, so the keyboard of that copy is a plain item. Needs qs.

    python3 tests/osk_labels.py
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged
PANEL = "sleepybar/popups/keyboard/OskPanel.qml"


def stand_in(text):
    """The keyboard without its layer surface: an item of a screen's size, with the same keys."""
    text = re.sub(r"    screen: bar\.screen\n.*?(?=    Component\.onCompleted)", "    width: 1920\n    height: 1080\n\n",
                  text, flags=re.S)
    return text.replace("\nPanelWindow {\n", "\nItem {\n")


def main():
    failed = 0
    # the text size of the settings: the one it ships with, and the largest one
    for size in (13, 16):
        with Shell("osk_labels.qml", "sleepybar") as shell:
            panel = shell.root / PANEL
            text = stand_in(panel.read_text())
            if "PanelWindow {" in text or "WlrLayershell." in text:
                print("osk_labels: FAIL the stand-in no longer fits OskPanel.qml")
                return 1
            panel.write_text(text)
            (shell.root / "sleepysettings.toml").write_text(f"[bar]\nfontSize = {size}\n")
            out = shell.run(late="OSKLABEL timed out")
        lines = tagged(out, "OSKLABEL")
        past = [line for line in lines if "PAST" in line]
        # three sizes, each with Fn off and on
        measured = sum(f"font {size}" in line for line in lines)
        ok = not past and measured == 6 and "OSKLABEL DONE" in lines and not script_errors(out)
        print(f"osk_labels: font size {size}: {'ok' if ok else 'failed'}")
        if not ok:
            print("\n".join(past) or out)
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
