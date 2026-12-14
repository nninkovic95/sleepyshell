#!/bin/bash
# settings/idle-values.test.sh [TREE]: idle.py reads the Idle settings the way the settings window does (#36).
#
# Tier 2 (the screen locks or suspends at once, or never): a hand-edited sleepysettings.toml can hold a minute of 0 or
# 0.5, a number in quotes, the string "false", or a value of the wrong kind. idle.py --print (in the sandbox, on
# settings files in the run folder) must write what Settings.qml would use: minutes clamped to the schema's limits
# (never timeout = 0), "true"/"false" read as switches, a numeric string as its number, and a value of the wrong kind
# replaced by its default. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=idle-values-$$
D=$RUN/$NAME
mkdir -p "$D/s/scripts"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
cp "$TREE/scripts/idle.py" "$TREE/scripts/hyprconf.py" "$TREE/scripts/xdgdirs.py" "$D/s/scripts/"

# case NAME TOML: a settings file for one run
case_() { printf '%s\n' "$2" >"$D/$1.toml"; }
case_ zero '[idle]
idleDimMin = 0
idleLockMin = 0.5
idleSuspend = true
idleSuspendMin = 1'
case_ high '[idle]
idleDimMin = 999
idleLockMin = 500
idleSuspend = true
idleSuspendMin = 10000'
case_ strings '[idle]
idleDim = "false"
idleLock = "true"
idleLockMin = "7"
lockBeforeSleep = "false"'
case_ wrongkind '[idle]
idleDim = "maybe"
idleDimMin = "soon"
idleLockMin = [3]
idleSuspend = 1
lockBeforeSleep = {}'
case_ battery '[idle]
idleBatDimMin = 0
idleBatLock = "false"'

cases="zero high strings wrongkind battery"
timeout 30 bash "$KIT/common/sandbox.sh" "$D" sh -c '
for c in '"$cases"'; do
    b=--ac; [ "$c" = battery ] && b=--battery
    SLEEPYSHELL_SETTINGS="$1/$c.toml" python3 -I -B "$1/s/scripts/idle.py" --print $b >"$1/$c.out" 2>"$1/$c.err"
    echo $? >"$1/$c.rc"
done' sh "$D"
rc=0

# listeners CASE: "on-timeout command:seconds" for each listener, in order
listeners() {
    awk '/^listener/ {t = ""; o = ""} /timeout = / && !/on-timeout/ {t = $3} /on-timeout = / {sub(/.*on-timeout = /, ""); o = $0}
         /^}/ && t != "" {print o ":" t; t = ""}' "$D/$1.out" | sed 's/^hyprctl.*sleepyshell:\([a-z]*\).*:/\1:/; s/^loginctl lock-session:/lock:/; s/^systemctl suspend:/suspend:/' | tr '\n' ' '
}
# expect CASE WHAT WANT: CASE exited 0 and its listeners are WANT
expect() {
    local got
    got=$(listeners "$1")
    if [ "$(cat "$D/$1.rc" 2>/dev/null)" = 0 ] && [ "$got" = "$3" ]; then
        echo "PASS $2"
    else
        echo "FAIL $2 (rc $(cat "$D/$1.rc" 2>/dev/null), got: $got; $(head -c 300 "$D/$1.err" 2>/dev/null))"
        rc=1
    fi
}
# sleep_hook CASE WHAT yes|no: CASE exited 0, wrote its output, and before_sleep_cmd is (not) in it
sleep_hook() {
    local has=no
    grep -q 'before_sleep_cmd' "$D/$1.out" 2>/dev/null && has=yes
    if [ "$(cat "$D/$1.rc" 2>/dev/null)" = 0 ] && [ -s "$D/$1.out" ] && [ "$has" = "$3" ]; then
        echo "PASS $2"
    else
        echo "FAIL $2 (rc $(cat "$D/$1.rc" 2>/dev/null), before_sleep_cmd: $has; $(head -c 300 "$D/$1.err" 2>/dev/null))"
        rc=1
    fi
}

expect zero "minutes of 0 and 0.5 are raised to the schema's minimum, never timeout = 0" "dim:60 lock:60 suspend:300 "
expect high "minutes above the schema's maximum are lowered to it" "dim:3600 lock:7200 suspend:14400 "
expect strings '"false" turns a step off, "true" on, "7" is 7 minutes' "lock:420 "
sleep_hook strings '"false" turns the lock before sleep off' no
expect wrongkind "values of the wrong kind fall back to their defaults" "dim:300 lock:600 "
sleep_hook wrongkind "a table for lockBeforeSleep falls back to its default (on)" yes
expect battery "the battery set is read the same way" "dim:60 suspend:900 "

if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed"
    rc=1
fi
exit $rc
