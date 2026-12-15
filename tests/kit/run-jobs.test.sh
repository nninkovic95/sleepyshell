#!/bin/bash
# kit: alone
# kit/run-jobs.test.sh [TREE]: run.sh --jobs N runs N tests at a time and keeps each test's lines together; a cleanup
# stops only its own run (#112).
#
# Runs run.sh itself on the two stand-ins in fixtures/jobs/, which pass only when they run at the same time and print
# with a pause between their lines. Checks: with --jobs 2 both pass and no line lands under the other test's header;
# by default they overlap and with -j 1 they run one after another. Counts and summary keep their order. --twice
# falls back to one test at a time; a test gets SIGINT, in a process group apart from run.sh (#118); a TERM ends the
# run at once and leaves no test running. Then it starts a stand-in process for each of two run folders, RUN/jobsprobe-PID-1
# and RUN/jobsprobe-PID-12 (one name starts with the other), cleans up the first and checks that the second lives on.
# Only this test's own PASS/FAIL lines are printed. Exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
A=fixtures/jobs/overlap-a.test.sh
B=fixtures/jobs/overlap-b.test.sh
rc=0
check() {   # check DESCRIPTION CONDITION...
    local what=$1
    shift
    if "$@"; then echo "PASS $what"; else echo "FAIL $what"; rc=1; fi
}
lines() { printf '%s\n' "$out" | grep -nE "$1" | cut -d: -f1 | head -1; }
P=$(mktemp -d "${TMPDIR:-/tmp}/run-jobs.XXXXXX")
trap 'rm -rf -- "$P"' EXIT

# two at a time
mkdir "$P/two"
out=$(JOBS_PROBE=$P/two bash "$KIT/run.sh" --no-selftest --jobs 2 --tree "$TREE" "$A" "$B" 2>&1)
two=$out
check "--jobs 2: the first stand-in ran while the second ran" test -n "$(lines '^PASS a ran while b ran$')"
check "--jobs 2: the second stand-in ran while the first ran" test -n "$(lines '^PASS b ran while a ran$')"
mixed=$(printf '%s\n' "$out" | awk '
    /^== \[[0-9]+\/2\] fixtures\/jobs\/overlap-/ { me = substr($3, length($3) - 8, 1); next }
    /^(PASS|FAIL) [ab] / { if ($2 != me) bad++ }
    END { print bad + 0 }')
check "--jobs 2: every PASS/FAIL line sits under its own test's header" test "$mixed" = 0
c1=$(lines '^-- .* 1 of 2 done: ')
c2=$(lines '^-- .* 2 of 2 done: 2 ok, 0 failed, ')
check "--jobs 2: the counts go 1 of 2, then 2 of 2" test -n "$c1" -a -n "$c2" -a "${c1:-0}" -lt "${c2:-0}"
sa=$(lines "^ok +$A ")
sb=$(lines "^ok +$B ")
check "--jobs 2: the summary lists the tests in run order" test -n "$sa" -a -n "$sb" -a "${sa:-0}" -lt "${sb:-0}"
tot=$(lines '^2 tests, 0 failed$')
check "--jobs 2: the totals stay the last line" test -n "$tot" -a "$tot" = "$(printf '%s\n' "$out" | wc -l)"

mkdir "$P/default"
out=$(JOBS_PROBE=$P/default bash "$KIT/run.sh" --no-selftest --tree "$TREE" "$A" "$B" 2>&1)
check "the default overlaps independent tests" test -n "$(lines '^2 tests, 0 failed$')"

# tests with the line "# kit: alone" run after all others, with nothing beside them, even when named first
mkdir "$P/alone"
J=fixtures/jobs
out=$(JOBS_PROBE=$P/alone bash "$KIT/run.sh" --no-selftest --jobs 4 --tree "$TREE" \
    $J/alone-a.test.sh $J/span-a.test.sh $J/alone-b.test.sh $J/span-b.test.sh 2>&1)
spans=$(cut -d' ' -f1 "$P/alone/spans" 2>/dev/null | tr '\n' ' ')
last=$(tail -n 4 "$P/alone/spans" 2>/dev/null | grep -c ' alone-[ab]$')
check "a test marked alone: all four stand-ins pass" test -n "$(lines '^4 tests, 0 failed$')"
check "a test marked alone: the others overlap, then the marked ones run one after another" \
    test "$spans" = "start start end end start end start end " -a "$last" = 4

# the parts of a run: every test in exactly one of them, the marked ones shared out too
all="$J/alone-a.test.sh $J/span-a.test.sh $J/alone-b.test.sh $J/span-b.test.sh"
mkdir "$P/parts"
parts=$(for k in 1 2; do
    JOBS_PROBE=$P/parts bash "$KIT/run.sh" --no-selftest --jobs 2 --part $k/2 --tree "$TREE" $all 2>&1 |
        sed -nE "s/^ok +([^ ]+) .*/$k \1/p"
done)
check "--part: two parts hold each test once, one marked test in each" test "$parts" = "1 $J/alone-a.test.sh
1 $J/span-a.test.sh
2 $J/alone-b.test.sh
2 $J/span-b.test.sh"
bash "$KIT/run.sh" --no-selftest --part 3/2 $all >/dev/null 2>&1
check "--part 3/2 is refused (exit 2)" test "$?" = 2

# one at a time: the stand-ins do not meet, so the check above means something
mkdir "$P/one"
out=$(JOBS_PROBE=$P/one bash "$KIT/run.sh" --no-selftest -j 1 --tree "$TREE" "$A" "$B" 2>&1)
check "-j 1: the stand-ins run one after another" test -n "$(lines '^FAIL a never saw b running$')"

# refused and fallback
bash "$KIT/run.sh" --no-selftest "$A" --jobs >/dev/null 2>&1
check "a missing job count is refused" test "$?" = 2
out=$(bash "$KIT/run.sh" --no-selftest --jobs 2 --watch kit/no-such.test.sh 2>&1)
check "--watch keeps one viewer" test -n "$(lines '^run: --twice and --watch run one test at a time; --jobs 2 is ignored$')"
out=$(bash "$KIT/run.sh" --no-selftest --jobs 0 "$A" 2>&1)
r=$?
check "--jobs 0 is refused (exit 2)" test "$r" = 2 -a -n "$(lines '^run: --jobs needs a number of 1 or more$')"
out=$(bash "$KIT/run.sh" --no-selftest --jobs 2 --twice kit/no-such.test.sh 2>&1)
check "--jobs 2 with --twice falls back to one test at a time" \
    test -n "$(lines '^run: --twice and --watch run one test at a time; --jobs 2 is ignored$')"

# a stop (TERM, as Ctrl-C) ends the run at once and leaves no test running, one at a time and with --jobs 2
for j in 1 2; do
    mkdir "$P/stop$j"
    JOBS_PROBE=$P/stop$j bash "$KIT/run.sh" --no-selftest --jobs "$j" "$A" >/dev/null 2>&1 &
    p=$!
    python3 -I "$KIT/common/wait_for.py" file "$P/stop$j/a"   # the test runs: fixtures/jobs/overlap-a.test.sh marks itself
    of=$(pgrep -f "$KIT/$A")
    t0=$SECONDS
    kill -TERM "$p"
    wait "$p"
    r=$?
    took=$((SECONDS - t0))
    python3 -I "$KIT/common/wait_for.py" --timeout 2 exit $of
    check "--jobs $j: TERM ends the run within 2 s with exit 130" test "$r" = 130 -a "$took" -le 2
    check "--jobs $j: after TERM no test of the run is left running" test -z "$(pgrep -f "$KIT/$A")"
done

# a test gets SIGINT back, but in a process group of its own, one at a time and with --jobs 2 (#118)
S=fixtures/jobs/signals.test.sh
mine=$(ps -o pgid= -p $$ | tr -d ' ')
for j in 1 2; do
    mkdir "$P/sig$j"
    out=$(JOBS_PROBE=$P/sig$j bash "$KIT/run.sh" --no-selftest --jobs "$j" --tree "$TREE" "$S" 2>&1)
    check "--jobs $j: SIGINT is not ignored in a test" \
        test -n "$(lines '^PASS SIGINT reaches the test$')" -a -z "$(lines '^FAIL SIGINT')"
    g=$(cat "$P/sig$j/pgid" 2>/dev/null)
    check "--jobs $j: a test runs outside run.sh's process group (the terminal's Ctrl-C)" \
        test -n "$g" -a "$g" != "$mine"
done

# a cleanup stops only its own run's processes
D1=$RUN/jobsprobe-$$-1
D2=$RUN/jobsprobe-$$-12
mkdir -p "$D1" "$D2"
hang='import pathlib, signal, sys; pathlib.Path(sys.argv[1]).with_name("up").touch(); signal.pause()'
python3 -I -c "$hang" "$D1/stand-in" &
p1=$!
python3 -I -c "$hang" "$D2/stand-in" &
p2=$!
python3 -I "$KIT/common/wait_for.py" file "$D1/up" "$D2/up"
bash "$KIT/common/cleanup.sh" "$D1" >/dev/null
wait "$p1" 2>/dev/null
check "cleanup of one run stops that run's process" bash -c '! kill -0 "$1" 2>/dev/null' _ "$p1"
check "cleanup of one run leaves the other run's process running" kill -0 "$p2"
check "cleanup of one run leaves the other run's folder" test -d "$D2"
bash "$KIT/common/cleanup.sh" "$D2" >/dev/null
wait "$p2" 2>/dev/null
check "the second run's cleanup stops its process too" bash -c '! kill -0 "$1" 2>/dev/null' _ "$p2"

[ "$rc" = 0 ] || printf '%s\n' "$two" | grep -E '^(==|--|PASS|FAIL|ok|[0-9]+ tests)' | head -20 | sed 's/^/    /'
exit "$rc"
