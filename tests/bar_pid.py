#!/usr/bin/env python3
"""The settings window the Shell starts is told which process the Shell is, to ask it for its Quickshell version.

Runs tests/bar_pid.qml headless in a throwaway copy of the shell, with a stand-in for qs that notes what it was
given. Needs qs.

    python3 tests/bar_pid.py
"""
import os
import select
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("bar_pid.qml") as shell:
        fifo = shell.dir / "started"
        os.mkfifo(fifo)
        shell.stand_in("qs", f'#!/bin/sh\necho "$SLEEPYSHELL_BAR_PID $1 $2" >"{fifo}"\n')
        # open before the Shell starts, so the stand-in never waits for a reader
        end = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        try:
            running = shell.start()
            # the timeout only fails the test
            told = os.read(end, 4096).decode().split() if select.select([end], [], [], 30)[0] else []
            running.terminate()
            out = running.communicate(timeout=30)[0].decode(errors="replace")
        finally:
            os.close(end)
    pid = [line.split()[1].replace("\x1b[0m", "") for line in tagged(out, "BARPID")]
    ok = told == [*pid, "-n", "-p"] and len(pid) == 1
    print("bar_pid:", "ok" if ok else f"failed: told {told}, the Shell is {pid}\n{out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
