#!/usr/bin/env python3
"""In a UWSM session the shell starts the user's programs with `uwsm app`, and their arguments arrive unchanged.

`uwsm app` hands them to systemd-run, which replaces variables and halves `$$`: the stand-in does the same. Runs
tests/uwsm_start.qml headless in a throwaway copy of the shell, with and without such a session. Nothing is really
started in one. Needs qs. Exits 0 when every step passes.

    python3 tests/uwsm_start.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell

failures = []

UWSM = r'''#!/usr/bin/env python3
import os, re, sys
def systemd(a):
    return "$".join(os.path.expandvars(re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: os.environ.get(m[1] or m[2], ""), part))
                    for part in a.split("$$"))
args = [systemd(a) for a in sys.argv[3:]]
if args[0] == "printf":
    print(args[2], end="")
else:
    os.environ["OWN_UNIT"] = "1"
    os.execvp(args[0], args)
'''
RECORD = '''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["UWSMTEST_LOG"], "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "own": os.environ.get("OWN_UNIT", ""), "cwd": os.getcwd()}) + "\\n")
'''


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def main():
    for session in (True, False):
        with Shell("uwsm_start.qml") as shell:
            log = shell.dir / "started"
            shell.stand_in("uwsm", UWSM)
            shell.stand_in("record", RECORD)
            shell.stand_in("systemctl", f"#!/bin/sh\nexit {0 if session else 3}\n")
            extra = {"UWSMTEST_LOG": str(log), "UWSMTEST_SESSION": "1" if session else "0"}
            env = shell.env(extra)
            out = shell.run(env=extra, wrap=PRIVATE_BUS, timeout=30)
            said = [line.split("UWSMTEST ", 1)[1] for line in out.splitlines() if "UWSMTEST " in line]
            where = "in a UWSM session" if session else "without one"
            if not said:
                check(False, f"{where}: the harness said nothing\n{out}")
                continue
            # as Hyprland runs it
            subprocess.run(["/bin/sh", "-c", json.loads(said[0])], env=env, check=True, timeout=30)
            end = time.monotonic() + 20
            while (not log.exists() or len(log.read_text().splitlines()) < 4) and time.monotonic() < end:
                time.sleep(0.1)
            got = {}
            for line in log.read_text().splitlines() if log.exists() else []:
                entry = json.loads(line)
                got[entry["args"][0]] = entry
            args = ["$HOME", "${HOME}", "$$", "a b", "100%"]
            check(got.get("start", {}).get("args") == ["start", *args], f"{where}: the arguments arrive as given: {got.get('start')}")
            check(got.get("folder", {}).get("cwd") == env["HOME"], f"{where}: the program starts in its folder")
            check(got.get("tool", {}).get("args") == ["tool", "$HOME", "2"], f"{where}: a command tool reads its line: {got.get('tool')}")
            check(got.get("line", {}).get("args") == ["line", "5"], f"{where}: a workspace command reads its line: {got.get('line')}")
            own = {name: entry["own"] for name, entry in got.items()}
            check(set(own.values()) == {"1" if session else ""}, f"{where}: a unit of its own only in the session: {own}")
    print(f"uwsm_start: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
