"""The order in which run.sh --jobs N starts its tests, and the times that order comes from.

  order.py order TIMES    test names on stdin, one per line; prints their places (from 0) in the order to start them
  order.py record TIMES   "SECONDS NAME" lines on stdin; keeps them in TIMES for the next run

The look tests (screenshots against references) start first: they are short, and a machine that draws differently shows
at once. Then longest first by the last recorded time, so a long test does not start last and keep one worker busy while the others
have nothing left. Tests with no time yet follow, one from each area in turn. TIMES is per machine (tests/jobs/ is
git-ignored); without it, or with a damaged one, only the areas take turns. Python standard library only.
"""
import os
from pathlib import Path
import sys
import tempfile


def load(path):
    times = {}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return times
    for line in text.splitlines():
        secs, _, name = line.partition(" ")
        if name and secs.isascii() and secs.isdigit():
            times[name] = int(secs)
    return times


def order(names, times):
    seen = {}
    turns = []
    for i, name in enumerate(names):
        area = name.split("/")[0]
        turns.append((seen.get(area, 0), i))
        seen[area] = seen.get(area, 0) + 1
    places = [i for _, i in sorted(turns)]
    # the sort is stable: tests without a time keep their turns
    return sorted(places, key=lambda i: (not names[i].endswith("look.test.py"), -times.get(names[i], -1)))


def record(path, lines):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    times = load(path)
    for line in lines:
        secs, name = line.split(" ", 1)
        times[name] = int(secs)
    # replaced whole: two runs at once may lose each other's times, never leave half a file
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".times-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.writelines(f"{secs} {name}\n" for name, secs in sorted(times.items()))
    os.replace(tmp, path)


if __name__ == "__main__":
    command, times_file = sys.argv[1:]
    given = sys.stdin.read().splitlines()
    if command == "order":
        print(*order(given, load(times_file)))
    elif command == "record":
        record(times_file, given)
    else:
        sys.exit(f"order.py: no command {command}")
