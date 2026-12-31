#!/usr/bin/env python3
"""scripts/startlock.sh, the one entry point that starts Sleepylock: it starts one lock, never refuses to, and says so
when the lock did not start.

Runs the script with stand-in programs for qs, flock and notify-send, alone on PATH: nothing is locked. Needs flock.

    python3 tests/lock_start.py
"""
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "scripts" / "startlock.sh"


def main():
    bad = 0

    def check(what, ok, said=""):
        nonlocal bad
        print(f"lock_start: {what}: {'PASS' if ok else 'FAIL ' + said}")
        bad |= not ok

    with tempfile.TemporaryDirectory(prefix="lockstart-") as tmp:
        tmp = Path(tmp)
        bin_, run, log = tmp / "bin", tmp / "run", tmp / "log"
        bin_.mkdir()
        run.mkdir(mode=0o700)

        def stand_in(name, body):
            (bin_ / name).write_text("#!/bin/sh\n" + body + "\n")
            (bin_ / name).chmod(0o755)

        real_flock = shutil.which("flock")
        stand_in("notify-send", 'echo "notice $*" >>"$LOG"')
        base = {"PATH": str(bin_), "HOME": str(tmp), "LOG": str(log)}

        def start(runtime=run, env=None):
            log.unlink(missing_ok=True)
            env = base | ({} if runtime is None else {"XDG_RUNTIME_DIR": str(runtime)}) | (env or {})
            done = subprocess.run(["/bin/bash", str(ENTRY)], env=env, capture_output=True, text=True, timeout=30)
            lines = log.read_text().splitlines() if log.exists() else []
            return done, lines

        def flock_stand_in():
            stand_in("flock", f'echo flock >>"$LOG"\nexec {real_flock} "$@"')

        def started(lines):
            return [x for x in lines if x.startswith("qs ")]

        def notices(lines):
            return [x for x in lines if x.startswith("notice ")]

        lock = f"qs -n -p {ROOT}/sleepylock.qml"
        flock_stand_in()
        stand_in("qs", 'echo "qs $*" >>"$LOG"')
        done, lines = start()
        check("starts Sleepylock behind the guard", lines == ["flock", lock] and done.returncode == 0,
              f"{lines} {done.returncode} {done.stderr}")

        (bin_ / "flock").unlink()
        _, lines = start()
        check("starts without flock", lines == [lock], str(lines))
        flock_stand_in()

        for what, runtime in (("no runtime folder", None), ("a missing runtime folder", tmp / "gone"),
                              ("a runtime folder of another user", Path("/"))):
            _, lines = start(runtime)
            check(f"{what}: starts unguarded", lines == [lock], str(lines))

        guard = run / "sleepylock.lock"
        guard.unlink(missing_ok=True)
        guard.mkdir(mode=0)
        _, lines = start()
        check("starts when the guard cannot be opened", started(lines) == [lock] and not notices(lines), str(lines))
        guard.rmdir()

        stand_in("qs", 'echo "qs $*" >>"$LOG"\nexit 255')
        done, lines = start()
        check("a failed start gives one Notification", len(started(lines)) == 1 and len(notices(lines)) == 1
              and "The lock screen did not start" in notices(lines)[0] and done.returncode == 0,
              f"{lines} {done.returncode}")

        # two at the same moment: the first lock stays up until the second start has ended
        held, release = tmp / "held", tmp / "release"
        os.mkfifo(held)
        os.mkfifo(release)
        stand_in("qs", 'echo "qs $*" >>"$LOG"\necho up >"$HELD"\nread -r _ <"$RELEASE"')
        log.unlink(missing_ok=True)
        env = base | {"XDG_RUNTIME_DIR": str(run), "HELD": str(held), "RELEASE": str(release)}
        first = subprocess.Popen(["/bin/bash", str(ENTRY)], env=env, start_new_session=True)
        try:
            # opened without waiting, so that a lock that never starts fails here instead of hanging the test
            reader = os.open(held, os.O_RDONLY | os.O_NONBLOCK)
            try:
                if not select.select([reader], [], [], 30)[0]:
                    raise AssertionError("the first lock did not start")
                second = subprocess.run(["/bin/bash", str(ENTRY)], env=env, timeout=30)
                lines = log.read_text().splitlines()
                check("two starts at once give one lock",
                      started(lines) == [lock] and not notices(lines) and second.returncode == 0, str(lines))
            finally:
                os.close(reader)
            release.write_text("done\n")
            first.wait(timeout=30)
        finally:
            if first.poll() is None:
                os.killpg(first.pid, signal.SIGKILL)
    return bad


if __name__ == "__main__":
    sys.exit(main())
