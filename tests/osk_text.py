#!/usr/bin/env python3
"""What is typed on the on-screen keyboard is not readable in the list of running programs, and arrives in order.

Every user of the machine can read the arguments of a running program. Runs tests/osk_text.qml headless in a throwaway
copy of the shell (tests/_headless.py), with a stand-in for wtype that notes its arguments and its input. Needs qs.

    python3 tests/osk_text.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors

# one line for each run: the arguments, then what came in
FAKE = '#!/bin/sh\ncase " $* " in *" - "*) typed=$(cat) ;; *) typed= ;; esac\nprintf "%s|%s|\\n" "$*" "$typed" >>"$SEEN"\n'
# in place of the sandbox, which hides the stand-ins: it runs what comes after "--"
BWRAP = '#!/bin/sh\nwhile [ "$1" != -- ]; do shift; done\nshift\nexec "$@"\n'
WANTED = ["-|p|", "-|é|", "-|-|", "-| |", "-k Return||", "-M shift -k Tab -m shift||", "-P Menu||", "-p Menu||", "-|z|"]

if __name__ == "__main__":
    with Shell("osk_text.qml", "sleepybar") as shell:
        shell.stand_in("wtype", FAKE)
        shell.stand_in("bwrap", BWRAP)
        out = shell.run(env={"SEEN": str(shell.dir / "seen")}, late="OSKTEST timed out")
        seen = (shell.dir / "seen").read_text().splitlines() if (shell.dir / "seen").exists() else []
    good = seen == WANTED and "OSKTEST DONE" in out and not script_errors(out)
    if not good:
        print(f"ran    {seen}\nwanted {WANTED}\n--- full output ---\n{out}")
    print("osk_text:", "ok" if good else "failed")
    sys.exit(0 if good else 1)
