#!/usr/bin/env python3
"""A side Island and its open Dropdown are one filled outline, with no second plane in any state.

Runs tests/island_plane.qml headless in a throwaway copy of the Shell. Needs qs. Exits 0 when every step passes.

    python3 tests/island_plane.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged


def main():
    with Shell("island_plane.qml", "sleepybar") as shell:
        # the timeout only fails the test
        out = shell.run(timeout=30, late="PLANETEST FAIL timed out")
    said = tagged(out, "PLANETEST")
    passed = "PLANETEST done" in said and not any("FAIL" in line for line in said) and not script_errors(out)
    print("island_plane: ok" if passed else "island_plane: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
