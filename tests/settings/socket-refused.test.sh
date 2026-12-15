#!/bin/bash
# settings/socket-refused.test.sh [TREE]: the settings socket is never opened outside a private runtime folder.
#
# Tier 1 (security): the code cannot check who connects to the settings socket (Quickshell exposes no peer
# credentials), so its folder is its only protection. With XDG_RUNTIME_DIR unset the socket used to fall back to
# /tmp, which every user shares. The bar's end (the real SettingsServer) and the window's end (the real BarLink) of
# one copy of the tree (default: the live shell) run offscreen with XDG_RUNTIME_DIR unset, under /tmp, under /tmp
# through "..", and under /dev/shm through "..": neither end may open or look for a socket, the bar must log its one
# line, and the window must know it is refused (Sleepysettings then shows why). The sandbox's own runtime folder with
# a "/." added must still link. /var/tmp is checked by name only (Settings.privateRuntimeDir), as qs cannot run there.
# Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=socket-refused-$$
D=$RUN/$NAME
mkdir -p "$D"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT

python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
copy_tree "$TREE" "$D/tree"
rm -f "$D/tree"/sleepysettings.toml* "$D/tree"/settings.json*
cp "$KIT/settings/bar-harness.qml" "$KIT/settings/link-harness.qml" "$D/tree/"

timeout 90 bash "$KIT/common/sandbox.sh" "$D" bash "$KIT/settings/socket-refused-inner.sh" "$D"

python3 -I - "$D" <<'CHECK_REFUSED_PY'
import json, sys
from pathlib import Path
D = Path(sys.argv[1])
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1
def text(name):
    return (D / name).read_text(errors="replace") if (D / name).exists() else ""
def result(name):
    line = next((l for l in text(name).splitlines() if "RESULT {" in l), None)
    return json.loads(line[line.index("RESULT {") + 7:]) if line else None
for case, what in (("unset", "XDG_RUNTIME_DIR unset"), ("tmp", "XDG_RUNTIME_DIR under /tmp"),
                   ("dotdot", "XDG_RUNTIME_DIR reaching /tmp through \"..\""),
                   ("shm", "XDG_RUNTIME_DIR reaching /dev/shm through \"..\"")):
    bar, win = text(f"bar-{case}.log"), result(f"win-{case}.log")
    check("SOCK " not in bar and "NOSOCK" in bar and "no live link to the settings window" in bar,
          f"{what}: the bar opens no socket and logs why", bar.strip()[-300:])
    check(win is not None and win["sock"] == "" and win["refused"] and not win["linked"],
          f"{what}: the window looks for no socket and knows it is refused", str(win))
win = result("win-private.log")
check(win is not None and not win["refused"] and win["linked"] and "/./" not in win["sock"],
      "a private runtime folder (written with \"/.\") still links bar and window", str(win))
# /var/tmp by name: qs cannot run with its runtime folder there in the sandbox, so the rule is checked on its own
names = dict(win["names"]) if win and "names" in win else {}
check(names.get("/var/tmp/rt") == "" and names.get("/run/../var/tmp/rt") == "" and names.get("/dev/shm/rt") == ""
      and names.get("/tmp") == "", "/var/tmp, /dev/shm and /tmp are refused by name, \"..\" resolved first", str(names))
check(names.get("/var/tmpx/rt") == "/var/tmpx/rt" and names.get("/run/user/1000/.") == "/run/user/1000",
      "a folder that only starts with the same letters, and a private one, are kept", str(names))
tmp = text("tmp.txt").split()
check(not any(n.startswith("sleepyshell-settings") for n in tmp), "nothing was created in /tmp", f"/tmp: {tmp}")
sys.exit(1 if fails else 0)
CHECK_REFUSED_PY
rc=$?

if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed:"
    python3 -I "$KIT/common/guard.py" verify "$NAME" | sed 's/^/    /'
    rc=1
fi
trap - EXIT
bash "$KIT/common/cleanup.sh" "$D" >/dev/null && echo "PASS nothing left running, run folder deleted" || { echo "FAIL processes, windows or files left"; rc=1; }
exit $rc
