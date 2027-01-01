#!/usr/bin/env python3
"""A timed mute must still be there after a restart of the Shell; "Until Restart" must not.

Runs tests/mute_restart.qml headless twice in one throwaway copy of the Shell: the first run mutes, the second looks.

    python3 tests/mute_restart.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged


def main():
    with Shell("mute_restart.qml") as shell:
        first = shell.run(env={"MUTE_STEP": "mute"}, timeout=60)
        second = shell.run(env={"MUTE_STEP": "look"}, timeout=60)
    out = first + second
    said = tagged(out, "MUTETEST")
    passed = len([line for line in said if "MUTETEST PASS" in line]) == 2 and not script_errors(out)
    print("\n".join(said))
    print("mute_restart: " + ("ok" if passed else "FAIL\n" + out))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
