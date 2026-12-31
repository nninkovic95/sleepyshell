#!/usr/bin/env python3
"""A one-line toast shows its Notification's actions, bounded like the card's, and only a click runs one.

Runs tests/notif_actions.qml headless in a throwaway copy of the Shell, the Notification server of a private bus, and
sends it Notifications with gdbus. Needs qs, gdbus and dbus-run-session.

    python3 tests/notif_actions.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell, script_errors, tagged


def main():
    with Shell("notif_actions.qml", "sleepybar") as shell:
        # the timeout only fails the test: the harness waits for its sender and its signals
        out = shell.run(wrap=PRIVATE_BUS, timeout=60)
    passed = any("NOTIFTEST PASS" in line for line in tagged(out, "NOTIFTEST")) and not script_errors(out)
    print("notif_actions: " + ("ok" if passed else "FAIL\n" + out))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
