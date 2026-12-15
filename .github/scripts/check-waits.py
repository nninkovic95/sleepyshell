#!/usr/bin/env python3
"""Ratchet: no new fixed wait in the test kit.

  check-waits.py            fail on a fixed wait that is not in tests/fixed-waits.txt, and on a line there that is gone
  check-waits.py --shrink   take the lines that are gone out of the list (it never adds one)

A test waits for the shell's own signal (told, until, still, seen in tests/common/ui/ui.py), never for a guessed time.
The old fixed waits are listed in tests/fixed-waits.txt, as "file: the line"; the list only gets shorter. tests/demo/
(it records videos) and tests/fixtures/ are left out."""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

LIST = Path("tests/fixed-waits.txt")
WAIT = re.compile(r"""\btime\.sleep\(|\.after\(|\bsleep\s+["'$0-9.]""")
SKIP = ("tests/demo/", "tests/fixtures/")


def waits():
    names = subprocess.run(["git", "ls-files", "-z", "tests/*.py", "tests/*.sh", "tests/*.qml"],
                           capture_output=True, text=True, check=True).stdout.split("\0")
    found = Counter()
    for name in names:
        if not name or name.startswith(SKIP) or not Path(name).exists():
            continue
        for line in Path(name).read_text().splitlines():
            line = line.strip()
            # a comment, or ui.py's own help for after()
            if line.startswith(("#", "//", "s.after(ms) ")) or not WAIT.search(line):
                continue
            found[f"{name}: {line}"] += 1
    return found


def main():
    head = [l for l in LIST.read_text().splitlines() if l.startswith("#")]
    allowed = Counter(l for l in LIST.read_text().splitlines() if l and not l.startswith("#"))
    found = waits()
    new, gone = found - allowed, allowed - found
    if "--shrink" in sys.argv[1:]:
        LIST.write_text("\n".join(head + sorted((allowed & found).elements())) + "\n")
        gone = Counter()
    for line in new.elements():
        print(f"new fixed wait: {line}\n  wait for the shell's signal instead (told, until, still in tests/common/ui/ui.py)")
    for line in gone.elements():
        print(f"no longer there, run check-waits.py --shrink: {line}")
    print(f"fixed waits in the kit: {found.total()}, allowed: {(allowed & found).total()}")
    return 1 if new or gone else 0


if __name__ == "__main__":
    sys.exit(main())
