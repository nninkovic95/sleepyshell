#!/bin/bash
# bar/checkupdates-timeout.test.sh [TREE]: the update check gives up on a hung mirror or AUR.
#
# Tier 1 (the Updates Widget): a mirror or the AUR that never answered left the Widget on "checking" for good.
# scripts/checkupdates.sh runs in the sandbox against stand-ins for fakeroot, pacman and paru on PATH, never the real
# ones, so nothing is synced and no network is used. Its limit is shortened to 2 s for the run; the tree's own value
# must be 120 s. A hung sync and a hung AUR query each end in exit 124 with nothing printed; the sync is stopped
# with SIGINT (pacman's own handler drops its database lock on that); one that ignores SIGINT is killed and its lock
# removed; a failed sync is still exit 1, not a timeout;
# a normal run still lists the updates. The Widget's message on exit 124 is checked by bar/islands.test.py.
# Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=checkupdates-timeout-$$
D=$RUN/$NAME
mkdir -p "$D/s/scripts"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
cp "$TREE/scripts/checkupdates.sh" "$D/s/scripts/"

timeout 120 bash "$KIT/common/sandbox.sh" "$D" python3 -I - "$D" <<'CHECKUPDATES_TIMEOUT_PY'
import os, re, subprocess, sys, time
from pathlib import Path
D = Path(sys.argv[1])
S = D / "s/scripts/checkupdates.sh"
B = D / "bin"
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1

src = S.read_text()
m = re.search(r"^limit=(\d+)$", src, re.M)
check(m is not None and m.group(1) == "120", "the tree's limit is 120 s", m.group(0) if m else "no limit= line")
S.write_text(re.sub(r"^limit=\d+$", "limit=2", src, count=1, flags=re.M))

# stand-ins: MODE_SYNC and MODE_AUR say what each does (ok, hang, fail); a hung sync notes the SIGINT it gets
B.mkdir()
stubs = {
    "fakeroot": '#!/bin/sh\n[ "$1" = -- ] && shift\nexec "$@"\n',
    "pacman": f'''#!/bin/sh
case "$1" in
-Sy)
    case "$MODE_SYNC" in
    hang) exec python3 -I -c 'import signal
def stop(*_):
    open("{D}/sync-signal", "w").write("INT\\n")
    raise SystemExit(130)
signal.signal(signal.SIGINT, stop)
signal.pause()'  ;;
    stuck) trap '' INT; : >"$3/db.lck"; exec python3 -I -c "import signal; signal.pause()" ;;
    fail) exit 1 ;;
    *) exit 0 ;;
    esac ;;
-Qu) echo "one 1-1 -> 1-2"; echo "held 1-1 -> 1-2 [ignored]" ;;
esac
''',
    "paru": '''#!/bin/sh
case "$MODE_AUR" in
hang) exec python3 -I -c "import signal; signal.pause()" ;;
*) echo "aurpkg 2-1 -> 2-2" ;;
esac
''',
}
for name, text in stubs.items():
    (B / name).write_text(text)
    (B / name).chmod(0o755)

def run(sync="ok", aur="ok"):
    env = dict(os.environ, PATH=f"{B}:{os.environ['PATH']}", MODE_SYNC=sync, MODE_AUR=aur)
    t = time.monotonic()
    try:
        r = subprocess.run(["sh", str(S)], env=env, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return None, "", time.monotonic() - t   # (a script without a limit: still hanging after 20 s)
    return r.returncode, r.stdout, time.monotonic() - t

code, out, took = run()
# (the stand-in pacman knows no package for -Si, so the repository package's place is "-")
check(code == 0 and out == "REPO 1\nAUR 1\nPKG - one 1-1 -> 1-2\nPKG @aur aurpkg 2-1 -> 2-2\n",
      "a normal run lists the repo and AUR updates", repr((code, out)))

code, out, took = run(sync="hang")
check(code == 124 and out == "" and took < 10, "a hung sync ends in exit 124 with nothing printed",
      repr((code, out, round(took, 1))))
check((D / "sync-signal").exists(), "the hung sync is stopped with SIGINT, so pacman drops its lock")

lock = Path(os.environ["XDG_RUNTIME_DIR"]) / "sleepyshell-checkupdates/db.lck"
code, out, took = run(sync="stuck")
check(code == 124 and out == "" and took < 20, "a sync that ignores SIGINT is killed and still ends in exit 124",
      repr((code, out, round(took, 1))))
check(not lock.exists(), "the lock the killed sync left is removed, so the next check can run")

code, out, took = run(aur="hang")
check(code == 124 and out == "" and took < 10, "a hung AUR query ends in exit 124 with nothing printed",
      repr((code, out, round(took, 1))))

code, out, took = run(sync="fail")
check(code == 1 and out == "", "a failed sync is still exit 1, not a timeout", repr((code, out)))
sys.exit(1 if fails else 0)
CHECKUPDATES_TIMEOUT_PY
rc=$?
if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed"
    rc=1
fi
exit $rc
