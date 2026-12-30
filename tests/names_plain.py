#!/usr/bin/env python3
"""A name from outside that looks like markup is shown as written: by the shared components that draw device, app and
file names, and by the control centre's line with another program's output.

Runs tests/names_plain.qml headless in a throwaway copy of the Shell, with a stand-in `uptime`. Needs qs. Exits 0 when
every step passes.

    python3 tests/names_plain.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged


def main():
    with Shell("names_plain.qml", "sleepybar", *SETTINGS_WINDOW) as shell:
        shell.stand_in("uptime", "#!/bin/sh\necho '<b>x</b>'\n")
        out = shell.run(late="PLAIN FAIL timed out")

    lines = tagged(out, "PLAIN")
    errors = script_errors(out)
    passed = "PLAIN PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
