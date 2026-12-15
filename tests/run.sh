#!/bin/bash
# run.sh [--jobs N] [--part K/N] [--twice] [--watch] [--update-refs] [--no-selftest] [AREA|TEST...]: run the suite, or some areas or tests.
#
#   bash tests/run.sh                       selftest, then every test of every area
#   bash tests/run.sh settings              one area (a folder: settings, keys, bar, lock, kit, install)
#   bash tests/run.sh settings/export.test.py   one test
#   --twice        run each test twice and fail when the two runs print different results (determinism)
#   --watch        share the private test screen live and view-only in a VNC viewer on the desktop (wayvnc on a Unix
#                  socket in the run folder; the viewer gets no input in and the sandbox no network out)
#   --tree PATH    test that tree (a candidate copy) instead of the live shell
#   --jobs N, -j N run N tests at a time (default: processor threads less two, 2 to 10); each keeps its own sandbox
#                  and run folder, and prints as one block when it ends. --twice and --watch ignore it: one at a time
#   --part K/N     run only the K-th of N parts of the selected tests (CI gives each part a machine of its own); the N
#                  parts together hold every test once, and the "kit: alone" tests are shared out evenly too
#   TEST_TIMEOUT   seconds a shell test (*.test.sh) may run before it is stopped and fails (default 300)
#   --update-refs  keep each screenshot check's image in tests/jobs/failed/ as a candidate reference instead of comparing;
#                  copying a candidate to tests/refs/ is a separate step, done by hand
#
# A test is <area>/<name>.test.sh (a script that prints PASS/FAIL lines and exits 1 on a failure) or <area>/<name>.test.py
# (a whole-window test run through common/ui/run-ui.sh). Every other file in an area folder is a helper. Prints each
# test's PASS/FAIL lines under a header with its place in the run ("== [n/N] area/name"), a progress bar in a terminal or
# one progress line with a bar per test in logs and CI, then one summary line per test in selection order and the
# totals; exits 1 if any test failed. With --jobs above 1 the tests print in the order they end, and a test with the
# line "# kit: alone" (it measures time or drawn frames) runs after all others, with nothing beside it.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/common/env.sh"
AREAS=(settings keys bar lock kit install)
started=$SECONDS
TWICE=0 SELFTEST=1 TREE= JOBS= PART=
args=()
next=
for a in "$@"; do
    case "$next" in
        tree) TREE=$(readlink -f "$a"); next=; continue ;;
        jobs) JOBS=${a:-0}; next=; continue ;;
        part) PART=${a:-0}; next=; continue ;;
    esac
    case "$a" in
        --tree) next=tree ;;
        --jobs|-j) next=jobs ;;
        --part) next=part ;;
        --twice) TWICE=1 ;;
        --watch) export SLEEPYSHELL_WATCH=1 ;;
        --update-refs) export SLEEPYSHELL_UPDATE_REFS=1 ;;
        --no-selftest) SELFTEST=0 ;;
        -h|--help) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) args+=("$a") ;;
    esac
done
if [ -n "$next" ]; then
    echo "run: --$next needs a value"
    exit 2
fi
# Keep the viewer and determinism checks serial without warning about an implicit default.
if [ -z "$JOBS" ] && [ "$TWICE" = 0 ] && [ "${SLEEPYSHELL_WATCH:-}" != 1 ]; then
    JOBS=$(($(nproc) - 2))
    JOBS=$((JOBS < 2 ? 2 : JOBS > 10 ? 10 : JOBS))
fi
JOBS=${JOBS:-1}
if ! [[ $JOBS =~ ^[1-9][0-9]{0,8}$ ]]; then
    echo "run: --jobs needs a number of 1 or more"
    exit 2
fi
if [ "$JOBS" -gt 1 ] && { [ "$TWICE" = 1 ] || [ "${SLEEPYSHELL_WATCH:-}" = 1 ]; }; then
    # --twice compares two runs of one test, --watch has one viewer: both stay one test at a time
    echo "run: --twice and --watch run one test at a time; --jobs $JOBS is ignored"
    JOBS=1
fi
[ "${#args[@]}" -gt 0 ] || args=("${AREAS[@]}")

tests=()
for a in "${args[@]}"; do
    a=${a#tests/}
    if [ -f "$KIT/$a" ]; then
        tests+=("$a")
    elif [ -d "$KIT/$a" ]; then
        while IFS= read -r t; do tests+=("${t#"$KIT"/}"); done < <(find "$KIT/$a" -maxdepth 1 \( -name '*.test.sh' -o -name '*.test.py' \) | sort)
    else
        echo "run: no test or area $a"
        exit 2
    fi
done

if [ -n "$PART" ]; then
    if ! [[ $PART =~ ^([1-9][0-9]?)/([1-9][0-9]?)$ ]] || ((BASH_REMATCH[1] > BASH_REMATCH[2])); then
        echo "run: --part needs K/N, with K from 1 to N"
        exit 2
    fi
    part_k=${BASH_REMATCH[1]} part_n=${BASH_REMATCH[2]}
    # dealt out like cards, the marked tests and the others each on their own
    mine=() dealt_alone=0 dealt=0
    for t in "${tests[@]}"; do
        if grep -qx '# kit: alone' "$KIT/$t"; then
            ((dealt_alone++ % part_n + 1 == part_k)) && mine+=("$t")
        else
            ((dealt++ % part_n + 1 == part_k)) && mine+=("$t")
        fi
    done
    if [ "${#mine[@]}" = 0 ]; then
        echo "run: part $PART holds no test"
        exit 2
    fi
    tests=("${mine[@]}")
fi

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
            # bash starts each run_test job with SIGINT ignored, and the test would inherit that: a test that sends
            # itself Ctrl-C (install/installer.test.sh "interrupted") got exit 0, not 130 (#118). env gives SIGINT back
            # to the test only. timeout runs it in a process group of its own, so the terminal's Ctrl-C still goes
            # to run.sh alone, and stop_run stops the tests.
            timeout --kill-after=10 "$lim" env --default-signal=INT bash "$KIT/$t" ${TREE:+"$TREE"}
            rc=$?
            if [ "$rc" = 124 ] || [ "$rc" = 137 ]; then echo "FAIL timed out after ${lim}s (TEST_TIMEOUT)"; fi
            return "$rc" ;;
    esac
}

# each test's results go to files in OUT, so a test that runs beside others prints as one block when it ends
OUT=$(mktemp -d "${TMPDIR:-/tmp}/sleepyshell-run.XXXXXX") || exit 1
trap 'rm -rf -- "$OUT"' EXIT

# run_test I TEST: run TEST (twice with --twice) and keep OUT/I.out (its lines), OUT/I.first (the first run's lines,
# which the counts use), OUT/I.rc (its exit status) and OUT/I.secs (its seconds)
run_test() {
    local i=$1 t=$2 start=$SECONDS out out2 rc rc2 a b
    out=$(one "$t" 2>&1)
    rc=$?
    printf '%s\n' "$out" >"$OUT/$i.first"
    {
        printf '%s\n' "$out"
        if [ "$TWICE" = 1 ]; then
            echo "== [$i/${#tests[@]}] $t (second run)"
            out2=$(one "$t" 2>&1)
            rc2=$?
            printf '%s\n' "$out2"
            a=$(echo "$out" | grep -E '^(PASS|FAIL) ' | sed 's/: .*//')
            b=$(echo "$out2" | grep -E '^(PASS|FAIL) ' | sed 's/: .*//')
            [ "$a" = "$b" ] || { echo "FAIL $t gave different results on the second run"; rc=1; }
            [ "$rc2" = 0 ] || rc=1
        fi
    } >"$OUT/$i.out"
    echo "$rc" >"$OUT/$i.rc"
    echo $((SECONDS - start)) >"$OUT/$i.secs"
}

TIMES=$KIT/jobs/times
took=()   # "SECONDS TEST" of each test that passed: a failure may have stopped early or hung
summary=()
failed=0
passed=0
done_n=0
# Only the parent writes the status line, at worker dispatch and completion.
# Keep the existing line-oriented output for pipes, CI and basic terminals.
interactive=0
if [[ -t 1 && -z ${CI:-} && ${TERM:-dumb} != dumb ]]; then
    interactive=1
    shopt -s checkwinsize
fi
draw_bar() {   # draw_bar WIDTH: set bar to the share of the tests done, "[####    ]"
    local filled
    printf -v filled '%*s' "$(($1 * done_n / ${#tests[@]}))" ''
    printf -v bar '[%-*s]' "$1" "${filled// /#}"
}
progress() {
    (( interactive )) || return 0
    local active=$1 total=${#tests[@]} elapsed=$((SECONDS - started))
    local width=20 columns=${COLUMNS:-80} bar stats
    printf -v stats '%3d%% %d/%d  %d ok  %d failed  %d running  %d:%02d' \
        "$((100 * done_n / total))" "$done_n" "$total" "$passed" "$failed" "$active" "$((elapsed / 60))" "$((elapsed % 60))"
    if (( columns < ${#stats} + 14 )); then
        stats="$done_n/$total  $failed failed"
    fi
    (( width + ${#stats} + 4 <= columns )) || width=$((columns - ${#stats} - 4))
    if (( width >= 5 )); then
        draw_bar "$width"
        printf '%s %s' "$bar" "$stats"
    else
        printf '%.*s' "$((columns - 1))" "$stats"
    fi
}
clear_progress() {
    (( ! interactive )) || printf '\r\033[K'
}
# report I: print test I's lines (and its header, which one-at-a-time runs print before the test starts), then count it
report() {
    local i=$1 t=${tests[$(($1 - 1))]} rc secs n_pass n_fail bar elapsed
    clear_progress
    [ "$JOBS" = 1 ] || echo "== [$i/${#tests[@]}] $t"
    cat "$OUT/$i.out" 2>/dev/null
    rc=$(cat "$OUT/$i.rc" 2>/dev/null)
    secs=$(cat "$OUT/$i.secs" 2>/dev/null)
    n_pass=$(grep -c '^PASS ' "$OUT/$i.first" 2>/dev/null)
    n_fail=$(grep -c '^FAIL ' "$OUT/$i.first" 2>/dev/null)
    if [ "${rc:-1}" = 0 ] && [ "${n_fail:-0}" = 0 ] && [ "${n_pass:-0}" -gt 0 ]; then
        summary[i]="ok      $t ($n_pass checks, ${secs:-?}s)"
        passed=$((passed + 1))
        if [ "$TWICE" = 0 ] && [ -n "$secs" ]; then took+=("$secs $t"); fi
    else
        summary[i]="FAILED  $t (${n_pass:-0} passed, ${n_fail:-0} failed, ${secs:-?}s)"
        failed=$((failed + 1))
    fi
    done_n=$((done_n + 1))
    if (( interactive )); then
        if (( done_n == ${#tests[@]} )); then progress 0; echo; fi
        return 0
    fi
    # .github/scripts/kit-check.py reads this line
    draw_bar 20
    elapsed=$((SECONDS - started))
    printf -- '-- %s %3d%%  %d of %d done: %d ok, %d failed, %d:%02d\n' "$bar" "$((100 * done_n / ${#tests[@]}))" \
        "$done_n" "${#tests[@]}" "$passed" "$failed" "$((elapsed / 60))" "$((elapsed % 60))"
}

# On Ctrl-C or TERM: stop every process this run started, found by PID from run.sh down. A process group would not
# do: background jobs ignore Ctrl-C, and timeout (shell tests) puts each test in a group of its own. The tests run
# their EXIT traps and clean up their run folders; the run waits for them and ends.
descendants() {   # descendants PID: every process below PID
    local c
    for c in $(pgrep -P "$1"); do
        echo "$c"
        descendants "$c"
    done
}
stop_run() {
    trap '' INT TERM
    clear_progress
    local _
    local all
    for _ in 1 2; do   # twice: a test may start a process while the first TERM goes round
        all=$(descendants $$)
        [ -n "$all" ] || break
        kill -TERM $all 2>/dev/null
        python3 -I "$KIT/common/wait_for.py" --timeout 0.2 exit $all
    done
    wait
    exit 130
}
trap stop_run INT TERM

if [ "$JOBS" = 1 ]; then
    i=0
    for t in "${tests[@]}"; do
        # where a long run is: the test's place in the run, and after it the tests done so far
        i=$((i + 1))
        echo "== [$i/${#tests[@]}] $t"
        run_test "$i" "$t" &   # a job, so a stop does not wait for the test to end
        progress 1
        wait $!
        report "$i"
    done
else
    declare -A running=()   # PID of a test's job -> its place in the run
    reap() {   # wait for one job to end and report it
        local pid=
        progress "${#running[@]}"
        wait -n -p pid "${!running[@]}"
        [ -n "${pid:-}" ] || { echo "run: lost track of a worker" >&2; exit 1; }
        report "${running[$pid]}"
        unset "running[$pid]"
    }
    # Look tests first, then longest first by the last run's times, then tests without a time, one from each area in turn (common/order.py).
    # Only numeric indices enter the queue. Names and summary order stay in tests[].
    read -r -a order < <(printf '%s\n' "${tests[@]}" | python3 -I "$KIT/common/order.py" order "$TIMES")
    [ "${#order[@]}" = "${#tests[@]}" ] || { echo "run: could not order the tests" >&2; exit 1; }
    # A test with the line "# kit: alone" measures time or drawn frames, so load from other tests would fail it: those
    # run after all others, one at a time.
    together=() alone=()
    for index in "${order[@]}"; do
        if grep -qx '# kit: alone' "$KIT/${tests[index]}"; then alone+=("$index"); else together+=("$index"); fi
    done
    start_tests() {   # start_tests N INDEX...: start each test once fewer than N are running
        local most=$1 index
        shift
        for index in "$@"; do
            while [ "${#running[@]}" -ge "$most" ]; do reap; done
            run_test "$((index + 1))" "${tests[index]}" &
            running[$!]=$((index + 1))
        done
    }
    start_tests "$JOBS" "${together[@]}"
    start_tests 1 "${alone[@]}"
    while [ "${#running[@]}" -gt 0 ]; do reap; done
fi
# for the next run's order; a run that cannot keep them is no worse off
[ "${#took[@]}" = 0 ] || printf '%s\n' "${took[@]}" | python3 -I "$KIT/common/order.py" record "$TIMES" 2>/dev/null

echo "== summary"
printf '%s\n' "${summary[@]}"
echo "${#tests[@]} tests, $failed failed"
[ "$failed" = 0 ]
