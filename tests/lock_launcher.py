#!/usr/bin/env python3
"""The Shell starts Sleepylock through scripts/startlock.sh, and is not silent when that cannot run.

Runs tests/lock_launcher.qml headless in a throwaway copy of the shell, with stand-ins for qs's lock, notify-send and
gdbus: nothing is locked. Needs qs.

    python3 tests/lock_launcher.py
"""
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell


def run(case):
    """The lines the programs the Shell started wrote, once the last one expected is there."""
    with Shell("lock_launcher.qml", "sleepybar") as shell:
        log = shell.dir / "log"
        entry = shell.root / "scripts" / "startlock.sh"
        if case == "entry":
            entry.write_text('echo entry >>"$LOG"\n')
        else:
            entry.unlink()
        # the harness is started with the real qs by its path, so only the lock finds this one
        shell.stand_in("qs", '#!/bin/sh\necho "qs $*" >>"$LOG"\nexit "${QSRC:-0}"\n')
        shell.stand_in("notify-send", '#!/bin/sh\necho "notice $*" >>"$LOG"\n')
        shell.stand_in("gdbus", "#!/bin/sh\nexit 1\n")
        shell.start(env={"LOG": str(log), "QSRC": "255" if case == "failed" else "0"})
        want = {"entry": "entry", "missing": "qs ", "failed": "notice "}[case]
        end = time.monotonic() + 30
        while True:
            lines = log.read_text().splitlines() if log.exists() else []
            if any(x.startswith(want) for x in lines) or time.monotonic() > end:
                return lines, str(shell.root)
            time.sleep(0.02)


def main():
    bad = 0

    def check(what, ok, lines):
        nonlocal bad
        print(f"lock_launcher: {what}: {'PASS' if ok else 'FAIL ' + str(lines)}")
        bad |= not ok

    lines, _ = run("entry")
    check("the Shell starts Sleepylock through the entry point", lines == ["entry"], lines)
    lines, root = run("missing")
    check("without the entry point the lock still starts", lines == [f"qs -n -p {root}/sleepylock.qml"], lines)
    lines, _ = run("failed")
    check("without the entry point a failed start is told",
          len(lines) == 2 and "The lock screen did not start" in lines[1], lines)
    return bad


if __name__ == "__main__":
    sys.exit(main())
