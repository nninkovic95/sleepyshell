#!/bin/bash
# run.sh [--twice] [--watch] [--update-refs] [--no-selftest] [AREA|TEST...]: run the suite, or some areas or tests.
#
#   bash tests/run.sh                       selftest, then every test of every area
#   bash tests/run.sh settings              one area (a folder: settings, keys, bar, lock, kit, install)
#   bash tests/run.sh settings/export.test.py   one test
#   --twice        run each test twice and fail when the two runs print different results (determinism)
#   --watch        share the private test screen live and view-only in a VNC viewer on the desktop (wayvnc on a Unix
#                  socket in the run folder; the viewer gets no input in and the sandbox no network out)
#   --tree PATH    test that tree (a candidate copy) instead of the live shell
#   TEST_TIMEOUT   seconds a shell test (*.test.sh) may run before it is stopped and fails (default 300)
#   --update-refs  keep each screenshot check's image in tests/jobs/failed/ as a candidate reference instead of comparing;
#                  copying a candidate to tests/refs/ is a separate step, done by hand
#
# A test is <area>/<name>.test.sh (a script that prints PASS/FAIL lines and exits 1 on a failure) or <area>/<name>.test.py
# (a whole-window test run through common/ui/run-ui.sh). Every other file in an area folder is a helper. Prints each
# test's PASS/FAIL lines under a header with its place in the run ("== [n/N] area/name"), a line after each test with
# the tests done so far ("-- n of N done: k ok, f failed"), then one summary line per test and the totals; exits 1 if
# any test failed.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/common/env.sh"
AREAS=(settings keys bar lock kit install)
TWICE=0 SELFTEST=1 TREE=
args=()
next_is_tree=0
for a in "$@"; do
    if [ "$next_is_tree" = 1 ]; then
        TREE=$(readlink -f "$a")
        next_is_tree=0
        continue
    fi
    case "$a" in
        --tree) next_is_tree=1 ;;
        --twice) TWICE=1 ;;
        --watch) export SLEEPYSHELL_WATCH=1 ;;
        --update-refs) export SLEEPYSHELL_UPDATE_REFS=1 ;;
        --no-selftest) SELFTEST=0 ;;
        -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) args+=("$a") ;;
    esac
done
[ "${#args[@]}" -gt 0 ] || args=("${AREAS[@]}")

tests=()
for a in "${args[@]}"; do
    a=${a#tests/}
    if [ -f "$KIT/$a" ]; then
        tests+=("$a")
    elif [ -d "$KIT/$a" ]; then
        while IFS= read -r t; do tests+=("${t#"$KIT"/}"); done < <(find "$KIT/$a" -maxdepth 1 -name '*.test.sh' -o -maxdepth 1 -name '*.test.py' | sort)
    else
        echo "run: no test or area $a"
        exit 2
    fi
done

# Preflight. Ratchet (retro 2026-12-14): next session, check that a sandboxed run stops here with these two lines,
# not with a FAIL for every test. The kit needs a writable run folder and user namespaces for bwrap; an agent's
# sandbox gives neither.
if ! mkdir -p "$RUN" 2>/dev/null || [ ! -w "$RUN" ] || ! bwrap --unshare-user --ro-bind / / true 2>/dev/null; then
    echo "run: the kit cannot run here: no writable $RUN, or no user namespaces for bwrap"
    echo "run: an agent's sandbox blocks both; run the kit in a normal terminal"
    exit 2
fi

if [ "$SELFTEST" = 1 ]; then
    echo "== selftest"
    if ! bash "$KIT/common/selftest.sh"; then
        echo "selftest failed: no test was run"
        exit 1
    fi
fi

one() {
    local t=$1 name
    # No test reads the terminal: install.sh opens its interactive screen when its input is one, and waits for keys (#114).
    exec </dev/null
    name=$(basename "$t")
    name=${name%.test.*}
    case "$t" in
        *.test.py) bash "$KIT/common/ui/run-ui.sh" "$(dirname "$t")-$name" "$KIT/$t" ${TREE:+"$TREE"} ;;
        *)
            # A time limit, so one hung test does not block the run (#114). Window tests have UI_TIMEOUT in run-ui.sh.
            local rc lim=${TEST_TIMEOUT:-300}
            timeout --kill-after=10 "$lim" bash "$KIT/$t" ${TREE:+"$TREE"}
            rc=$?
            if [ "$rc" = 124 ] || [ "$rc" = 137 ]; then echo "FAIL timed out after ${lim}s (TEST_TIMEOUT)"; fi
            return "$rc" ;;
    esac
}

summary=()
failed=0
passed=0
i=0
for t in "${tests[@]}"; do
    # where a long run is: the test's place in the run, and after it the tests done so far
    i=$((i + 1))
    echo "== [$i/${#tests[@]}] $t"
    start=$SECONDS
    out=$(one "$t" 2>&1)
    rc=$?
    echo "$out"
    if [ "$TWICE" = 1 ]; then
        echo "== [$i/${#tests[@]}] $t (second run)"
        out2=$(one "$t" 2>&1)
        rc2=$?
        echo "$out2"
        a=$(echo "$out" | grep -E '^(PASS|FAIL) ' | sed 's/: .*//')
        b=$(echo "$out2" | grep -E '^(PASS|FAIL) ' | sed 's/: .*//')
        [ "$a" = "$b" ] || { echo "FAIL $t gave different results on the second run"; rc=1; }
        [ "$rc2" = 0 ] || rc=1
    fi
    n_pass=$(echo "$out" | grep -c '^PASS ')
    n_fail=$(echo "$out" | grep -c '^FAIL ')
    secs=$((SECONDS - start))
    if [ "$rc" = 0 ] && [ "$n_fail" = 0 ] && [ "$n_pass" -gt 0 ]; then
        summary+=("ok      $t ($n_pass checks, ${secs}s)")
        passed=$((passed + 1))
    else
        summary+=("FAILED  $t ($n_pass passed, $n_fail failed, ${secs}s)")
        failed=$((failed + 1))
    fi
    echo "-- $i of ${#tests[@]} done: $passed ok, $failed failed"
done

echo "== summary"
printf '%s\n' "${summary[@]}"
echo "${#tests[@]} tests, $failed failed"
[ "$failed" = 0 ]
