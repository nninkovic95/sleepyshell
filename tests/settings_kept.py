#!/usr/bin/env python3
"""A save that the disk has no room for must be answered "not saved", and settings.json must stay until its values are saved. A
settings file that can't be read is not a missing one: nothing takes its place.

Runs tests/settings_kept.qml headless in a throwaway copy of the shell (tests/_headless.py). A limit on the size
of a file stands in for the full disk. The settings file with the defaults is small enough to wait in Qt's buffer until
the last step of the save, and FileView does not report that step's failure.

    python3 tests/settings_kept.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged

# without --ignore-signal a write past the limit would end the Shell; only the soft limit, so the harness can lift it
KEEP_RUNNING = ("env", "--ignore-signal=XFSZ")
FULL_DISK = (*KEEP_RUNNING, "prlimit", "--fsize=4096:")


MINE = "[bar]\nbarHeight = 33\n"


def run(name, wrap, prepare=lambda shell: None, after=lambda shell: []):
    with Shell("settings_kept.qml") as shell:
        prepare(shell)
        # the timeout only fails the test: every step waits for a signal
        out = shell.run(env={"KEPTTEST": name}, wrap=wrap, late="KEPTTEST FAIL timed out: a step got no answer")
        said = tagged(out, "KEPTTEST") + after(shell)
        failed = "KEPTTEST DONE" not in said or any("FAIL" in line for line in said) or script_errors(out)
        print("\n".join(f"{name}: {line}" for line in said))
        if failed:
            print("--- full output ---\n" + out)
        return not failed


def old_settings(shell):
    (shell.root / "settings.json").write_text(json.dumps({"barHeight": 39}))


def still_there(shell):
    ok = (shell.root / "settings.json").is_file() and not (shell.root / "settings.json.bak").exists()
    return [f"KEPTTEST {'ok  ' if ok else 'FAIL'} settings.json is still there"]


def unreadable(shell):
    old_settings(shell)
    (shell.root / "sleepysettings.toml").write_text(MINE)
    (shell.root / "sleepysettings.toml").chmod(0)


def not_replaced(shell):
    path = shell.root / "sleepysettings.toml"
    path.chmod(0o600)
    ok = path.read_text() == MINE
    return [f"KEPTTEST {'ok  ' if ok else 'FAIL'} sleepysettings.toml is as it was", *still_there(shell)]


if __name__ == "__main__":
    results = [run("apply", KEEP_RUNNING), run("migrate", FULL_DISK, old_settings, still_there),
               run("unreadable", KEEP_RUNNING, unreadable, not_replaced)]
    sys.exit(0 if all(results) else 1)
