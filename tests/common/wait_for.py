#!/usr/bin/env python3
"""wait_for.py: pause until the system says that something happened; no test sleeps for a guessed time.

    wait_for.py [--timeout S] [--while PID] file PATTERN...    until each pattern (a path or a glob) names something
    wait_for.py [--timeout S] [--while PID] filled PATTERN...  the same, and it is a socket or not empty
    wait_for.py [--timeout S] [--while PID] line FILE REGEX [N]  until N lines (default 1) of FILE match
    wait_for.py [--timeout S] exit PID...                      until every process has ended

The kernel wakes it up: inotify for files, a pidfd for processes. Exit 0 when it happened, 1 after S seconds (default 10),
or at once when the process PID of --while has ended without it. Python standard library only."""
import argparse
import ctypes
import glob
import os
import re
import select
import stat
import sys
import time

LIBC = ctypes.CDLL(None, use_errno=True)
CHANGES = 0x2 | 0x8 | 0x40 | 0x80 | 0x100 | 0x200   # modify, close after a write, moved from, moved to, create, delete


def folder(path):
    """The nearest folder of a path or glob that exists: where the next change towards it shows."""
    d = os.path.dirname(os.path.abspath(path))
    while not os.path.isdir(d) or glob.has_magic(d):
        d = os.path.dirname(d)
    return d


def until(done, paths, timeout=10.0, pid=None):
    """Pause until done() is true; it is asked again on each change in the folders of `paths`. Returns its last value;
    stops early when process `pid` has ended."""
    end = time.monotonic() + timeout
    over = None
    if pid:
        try:
            over = os.pidfd_open(int(pid))
        except ProcessLookupError:
            return done()
    try:
        while True:
            fd = LIBC.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
            if fd < 0:
                raise OSError(ctypes.get_errno(), "inotify_init1")
            try:
                # watched first, then asked: a change between the two is in the queue
                for d in {folder(p) for p in paths}:
                    LIBC.inotify_add_watch(fd, os.fsencode(d), CHANGES)
                v = done()
                left = end - time.monotonic()
                if v or left <= 0:
                    return v
                ready = select.select([fd] + ([over] if over is not None else []), [], [], left)[0]
                if over in ready:
                    return done()
            finally:
                os.close(fd)
    finally:
        if over is not None:
            os.close(over)


def exited(pids, timeout=10.0):
    """Pause until every process has ended; whether they all did in time."""
    end = time.monotonic() + timeout
    for pid in pids:
        try:
            fd = os.pidfd_open(int(pid))
        except ProcessLookupError:
            continue
        try:
            if not select.select([fd], [], [], max(0, end - time.monotonic()))[0]:
                return False
        finally:
            os.close(fd)
    return True


def named(pattern, filled):
    for p in glob.glob(pattern):
        try:
            st = os.stat(p)
        except OSError:
            continue
        if not filled or stat.S_ISSOCK(st.st_mode) or st.st_size > 0:
            return True
    return False


def matches(path, regex):
    try:
        with open(path, errors="replace") as f:
            return sum(1 for line in f if re.search(regex, line))
    except OSError:
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--while", dest="pid", type=int)
    ap.add_argument("what", choices=("file", "filled", "line", "exit"))
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    if a.what == "exit":
        ok = exited(a.args, a.timeout)
    elif a.what == "line":
        want = int(a.args[2]) if len(a.args) > 2 else 1
        ok = until(lambda: matches(a.args[0], a.args[1]) >= want, a.args[:1], a.timeout, a.pid)
    else:
        ok = until(lambda: all(named(p, a.what == "filled") for p in a.args), a.args, a.timeout, a.pid)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
