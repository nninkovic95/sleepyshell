#!/usr/bin/env python3
"""The live scan view: what it shows while the scan runs, is paused and has ended, that only --files asks sudo, and that
a file name cannot drive the terminal.

systemctl, journalctl and sudo are fakes first on PATH, so nothing reaches the system.

    python3 tests/clamscan_status.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "clamscan_status.py"
FAKES = {
    "systemctl": """case $1 in
    show) printf 'ActiveState=%s\\nMainPID=42\\nExecMainStartTimestamp=@1000\\nCPUUsageNSec=61000000000\\nMemoryCurrent=[not set]\\n' "$STATE" ;;
    is-active) echo "$PAUSE" ;;
esac""",
    "journalctl": "echo 'Infected files: 0'",
    "sudo": """echo "$*" >>"$SUDO_LOG"
[ "$1" = -v ] || printf '/dev/null\\0/home/x/a\\033]0;b\\0'""",
}


def main():
    failures = 0

    def check(name, good, detail):
        nonlocal failures
        failures += not good
        print(("PASS  " if good else "FAIL  ") + name + ("" if good else f": {detail!r}"))

    with tempfile.TemporaryDirectory() as folder:
        for name, body in FAKES.items():
            fake = Path(folder, name)
            fake.write_text("#!/bin/sh\n" + body + "\n")
            fake.chmod(0o755)
        sudo_log = Path(folder, "sudo.log")

        def view(state, pause, *extra):
            env = dict(os.environ, PATH=folder + ":" + os.environ["PATH"], STATE=state, PAUSE=pause,
                       SUDO_LOG=str(sudo_log))
            return subprocess.run([sys.executable, "-I", str(SCRIPT), "a.service", "b.service", "--once", *extra],
                                  env=env, capture_output=True, text=True, timeout=30).stdout

        out = view("activating", "inactive")
        check("running", "ClamAV scan: running" in out and "CPU time:    0:01:01" in out, out)
        check("an unknown figure is left out", "Memory:" not in out, out)
        check("the log shows", "Infected files: 0" in out, out)
        check("no sudo without --files", not sudo_log.exists(), out)
        out = view("activating", "active")
        check("paused", "ClamAV scan: PAUSED" in out, out)
        out = view("inactive", "inactive", "--files")
        check("ended", "ClamAV scan: not running" in out and "Reading:" not in out, out)
        out = view("activating", "inactive", "--files")
        check("the open file shows, /dev does not", "Reading:     /home/x/a?]0;b" in out and "/dev/null" not in out, out)
        check("no control character reaches the terminal", "\033" not in out, out)
        asked = sudo_log.read_text().splitlines()
        check("sudo gets only -v and the fixed find",
              set(asked) == {"-v", "find /proc/42/fd -type l -printf %l\\0"}, asked)

    print(f"clamscan_status: {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
