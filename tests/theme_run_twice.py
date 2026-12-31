#!/usr/bin/env python3
"""A theme run asked for while one is at work runs after it: Apply from the leave question, or a second click, would
otherwise save the theme and never make its colours. And the tab stays busy while an Apply waits for the bar.

Runs tests/theme_run_twice.qml headless in a throwaway copy of the shell, with a stand-in for scripts/theme.py. Needs qs.

    python3 tests/theme_run_twice.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors

# notes which run it was, and takes long enough that the next one is asked for meanwhile
STANDIN = r'''#!/usr/bin/env python3
import os, sys, time
# the tab also asks theme.py for lists
if "--preset" not in sys.argv:
    sys.exit(0)
time.sleep(0.5)
with open(os.environ["TWICE"], "a") as f:
    f.write(sys.argv[-1] + "\n")
'''


def main():
    with Shell("theme_run_twice.qml", *SETTINGS_WINDOW) as shell:
        theme = shell.root / "scripts" / "theme.py"
        theme.write_text(STANDIN)
        theme.chmod(0o755)
        log = shell.dir / "runs"
        out = shell.run(env={"TWICE": str(log)}, timeout=30, late="TWICETEST timed out")
        runs = log.read_text().split() if log.exists() else []
        passed = "TWICETEST done, waiting true" in out and runs == ["first", "second", "third"] and not script_errors(out)
        print("theme_run_twice: ok" if passed else f"theme_run_twice: FAIL runs {runs}\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
