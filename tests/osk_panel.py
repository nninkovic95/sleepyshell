#!/usr/bin/env python3
"""The on-screen keyboard has keys only while it is open, every label stays on its key, and a click types the right thing.
What still waits when it closes is not typed into the next window.

Runs tests/osk_panel.qml headless in a throwaway copy of the shell (tests/_headless.py), with a stand-in for wtype that
notes its arguments and its input. There is no layer surface without a screen, so the keyboard of that copy is a plain
item. Needs qs.

    python3 tests/osk_panel.py
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged
from osk_text import BWRAP, FAKE
PANEL = "sleepybar/popups/keyboard/OskPanel.qml"
# what the harness clicks, as wtype gets it
WANTED = ["-|a|", "-|A|", "-|a|", "-|!|", "-|A|", "-M shift -k Tab -m shift||",
          "-M shift -k Left -m shift||", "-| |", "-M shift -k space -m shift||", "-k BackSpace||",
          "-|A|", "-|b|", "-k Delete||", "-|x|"]


def stand_in(text):
    """The keyboard without its layer surface: an item of a screen's size, with the same keys."""
    text = re.sub(r"    screen: bar\.screen\n.*?(?=    Component\.onCompleted)", "    width: 1920\n    height: 1080\n\n",
                  text, flags=re.S)
    return text.replace("\nPanelWindow {\n", "\nItem {\n")


def main():
    failed = 0
    # the text size of the settings: the one it ships with, and the largest one
    for size in (13, 16):
        with Shell("osk_panel.qml", "sleepybar") as shell:
            panel = shell.root / PANEL
            text = stand_in(panel.read_text())
            if "PanelWindow {" in text or "WlrLayershell." in text:
                print("osk_panel: FAIL the stand-in no longer fits OskPanel.qml")
                return 1
            panel.write_text(text)
            (shell.root / "sleepysettings.toml").write_text(f"[bar]\nfontSize = {size}\n")
            shell.stand_in("wtype", FAKE)
            shell.stand_in("bwrap", BWRAP)
            out = shell.run(env={"SEEN": str(shell.dir / "seen")}, late="OSKPANEL FAIL timed out")
            seen = (shell.dir / "seen").read_text().splitlines() if (shell.dir / "seen").exists() else []
        # a held key: how often it repeats depends on the machine, that it does is what counts
        repeats = seen.count("-k Delete||")
        seen = [line for i, line in enumerate(seen) if i == 0 or (line, seen[i - 1]) != ("-k Delete||",) * 2]
        lines = tagged(out, "OSKPANEL")
        # a wide and a narrow screen, each with Shift off and on
        measured = sum(f"font {size}" in line for line in lines)
        ok = (measured == 4 and "OSKPANEL DONE" in lines and not any("FAIL" in line for line in lines)
              and seen == WANTED and repeats >= 3 and not script_errors(out))
        print(f"osk_panel: font size {size}: {'ok' if ok else 'failed'}")
        if not ok:
            print(f"typed  {seen}\nwanted {WANTED}\n--- full output ---\n{out}")
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
