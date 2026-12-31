#!/usr/bin/env python3
"""A look for hypridle's file that is asked for while one is at work still runs: the one at work may have looked before
the change that the call is about.

Runs tests/find_again.qml headless in a throwaway copy of the services, with a stand-in for scripts/idle.py. Needs qs.

    python3 tests/find_again.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell

# reads the answer, says which it read, and gives it a moment later: after the answer has changed
STANDIN = r'''
import json, os, time
folder = os.environ["FINDAGAIN"]
answer = open(folder + "/answer").read().strip()
with open(folder + "/seen", "a") as f:
    f.write(answer + "\n")
time.sleep(0.5)
# only "how" differs: another "active" would make FileChecks look again by itself
print(json.dumps({"active": "/x", "how": answer, "path": "", "launches": [], "conflict": False, "exists": False,
                  "owned": False, "old": False, "auto": True, "target": ""}))
'''


def main():
    with Shell("find_again.qml") as shell:
        (shell.root / "scripts" / "idle.py").write_text(STANDIN)
        (shell.dir / "answer").write_text("old\n")
        out = shell.run(env={"FINDAGAIN": str(shell.dir)}, timeout=30, late="timed out")
        passed = "FINDTEST PASS" in out
        print("find_again: ok" if passed else "find_again: FAIL the newer answer never came\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
