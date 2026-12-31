#!/usr/bin/env python3
"""The Config tab shows the running Hyprland and Quickshell beside the tested ones, and says when one is newer.

Runs tests/config_versions.qml headless in a throwaway copy of the shell, with a stand-in for hyprctl. The running
Quickshell is the real one. Needs qs.

    python3 tests/config_versions.py
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged


def run(hyprland, bar_pid="", script=None):
    """What the harness printed. `script`: a stand-in for scripts/sysinfo.py, which may leave a file "asked"."""
    with Shell("config_versions.qml", *SETTINGS_WINDOW) as shell:
        # the window asks hyprctl for other lists too
        shell.stand_in("hyprctl", f"#!/bin/sh\n[ \"$1\" = version ] && echo '{json.dumps({'version': hyprland})}' || echo '[]'\n")
        # a tested version of the test's own for Quickshell, so that a newer package does not change the result
        (shell.root / "data" / "tested-versions.json").write_text('{"hyprland": "0.57", "quickshell": "99.0"}')
        if script:
            (shell.root / "scripts" / "sysinfo.py").write_text(script)
        out = shell.run(env={"SLEEPYSHELL_BAR_PID": bar_pid} if bar_pid else {}, late="CONFIG timed out")
        asked = shell.root / "scripts" / "asked"
        asked = json.loads(asked.read_text()) if asked.exists() else None
    lines = [line.replace("\x1b[0m", "") for line in tagged(out, "CONFIG")]
    return lines, script_errors(out), asked, out


def main():
    mine = re.search(r"Quickshell (\S+?),? ", subprocess.run([shutil.which("qs"), "--version"], capture_output=True,
                                                             text=True, timeout=30).stdout).group(1)
    newer = ("CONFIG note: Your Hyprland is newer than the version Sleepy Shell was tested with. If something looks "
             "wrong, this may be why.")
    failed = 0

    def check(what, ok, out):
        nonlocal failed
        print(f"config_versions: {what}: {'ok' if ok else 'failed'}")
        if not ok:
            print(out)
            failed = 1

    for hyprland, note in (("0.57.2", []), ("0.99.0", [newer])):
        # the Shell's number is one no program has: the window's own Quickshell is asked
        lines, errors, _, out = run(hyprland, bar_pid="999999999")
        wanted = [f"CONFIG Hyprland: {hyprland}  ·  tested with 0.57",
                  f"CONFIG Quickshell: {mine}  ·  tested with 99.0", *note]
        check(f"Hyprland {hyprland}", lines[1:] == wanted and not errors, out)

    record = ("import json, pathlib, sys\n"
              # the window's other cards ask the same script other things
              "if sys.argv[1:2] == ['versions']:\n"
              "    pathlib.Path(__file__).with_name('asked').write_text(json.dumps(sys.argv[1:]))\n"
              "print('{}')\n")
    lines, errors, asked, out = run("", bar_pid="4242", script=record)
    own = lines[0].removeprefix("CONFIG pid ")
    check("the Shell's Quickshell is asked first", asked == ["versions", "/proc/4242/exe", f"/proc/{own}/exe"], out)
    check("no answer is Unknown", lines[1:] == ["CONFIG Hyprland: Unknown", "CONFIG Quickshell: Unknown"], out)
    return failed


if __name__ == "__main__":
    sys.exit(main())
