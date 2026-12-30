#!/usr/bin/env python3
"""The System tab has a row for the sleepyshell version, which says Unknown when there is no telling.

Runs tests/system_version.qml headless in a throwaway copy of the shell, with a stand-in for scripts/sysinfo.py
(tests/shell_version.py tests the script). Needs qs.

    python3 tests/system_version.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged


def main():
    failed = 0
    for told, shown in (("v1.2.3", "v1.2.3"), ("", "Unknown")):
        with Shell("system_version.qml", *SETTINGS_WINDOW) as shell:
            (shell.root / "scripts" / "sysinfo.py").write_text(f"print({json.dumps(json.dumps({'sleepyshell': told}))})\n")
            out = shell.run(late="VERSION timed out")
        ok = tagged(out, "VERSION") == [f"VERSION {shown}"] and not script_errors(out)
        print(f"system_version: {shown}: {'ok' if ok else 'failed'}")
        if not ok:
            print(out)
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
