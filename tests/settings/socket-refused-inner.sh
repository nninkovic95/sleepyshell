#!/bin/bash
# The sandboxed half of settings/socket-refused.test.sh: runs inside common/sandbox.sh, never on its own.
# socket-refused-inner.sh RUN_FOLDER
# For each case, the bar's end (bar-harness.qml) and then the window's end (link-harness.qml, probe) run with that
# XDG_RUNTIME_DIR: unset, under /tmp, under /tmp through "..", under /dev/shm through "..", and the sandbox's own
# runtime folder with a "/." added (a private folder, which must still work). /var/tmp is left out: the sandbox shows
# the real one read-only, qs cannot make its folder there and stops before the shell loads; the test checks the
# name rule for it through link-harness.qml's report instead. Leaves bar-<case>.log, win-<case>.log and tmp.txt (what /tmp held).
set -uo pipefail
D=$1
export QT_QPA_PLATFORM=offscreen
trap 'kill $(jobs -p) 2>/dev/null' EXIT
RT=$XDG_RUNTIME_DIR
mkdir -m 0700 -p /tmp/rt

# run_case NAME ENV_ARGS...: both ends with env's arguments (-u VAR or VAR=value)
run_case() {
    local name=$1 bar
    shift
    env "$@" qs -p "$D/tree/bar-harness.qml" >"$D/bar-$name.log" 2>&1 &
    bar=$!
    # the bar says which socket it opened, or that it opens none (bar-harness.qml)
    python3 -I "$KIT/common/wait_for.py" line "$D/bar-$name.log" SOCK
    env "$@" T3_ACTION=probe T3_WAIT=3000 qs -p "$D/tree/link-harness.qml" >"$D/win-$name.log" 2>&1
    kill "$bar" 2>/dev/null
    wait "$bar" 2>/dev/null
}

run_case unset -u XDG_RUNTIME_DIR
run_case tmp XDG_RUNTIME_DIR=/tmp/rt
run_case dotdot XDG_RUNTIME_DIR="$RT/../../../tmp/rt"
run_case shm XDG_RUNTIME_DIR="$RT/../../../dev/shm/rt"
run_case private XDG_RUNTIME_DIR="$RT/."
ls -A /tmp >"$D/tmp.txt"
