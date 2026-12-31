#!/usr/bin/env bash
# Runs every test in tests/: the tst_*.qml files, then each *.py file. A new test needs no line anywhere.
# A *.py file whose name starts with "_" is a module that tests import, not a test.
#
#     tests/run.sh
#     tests/run.sh save_failure toast_slots ...
#     tests/run.sh --repeat 40 tests/save_failure.py ...
#
# A test is named by its path, or by a short name: save_failure is tests/save_failure.py, toast_slots is
# tests/tst_toast_slots.qml. A harness (x.qml beside x.py) counts as its x.py. A name that fits no test stops the run.
# --repeat runs only the named tests, 40 times each and 4 at once, and fails when a single run fails: a test that
# depends on timing passes most of the time. It leaves out paths that are no test, because checks.yml hands it every
# file below tests/ that a pull request changes.
# Without a name it runs all of them, one per processor and at most 6 at once, also after a failure, and exits 1 when one failed or when a kind of test is missing.
# Each file gets a line with its result and time as soon as it ends, and under it a line for every single test in it
# (tests/_cases.py). TEST_REPORT names a file that gets the same as a table
# (Markdown): checks.yml shows it on the page of the run.
# A file that ends well but ran nothing (it printed nothing, or unittest found no test) fails, as does, on GitHub,
# one whose tests are all skipped.
# Not as root: some tests take rights away from a folder, which does not stop root.
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s nullglob

if ((EUID == 0)); then
    echo "tests/run.sh: run this as a normal user, not as root" >&2
    exit 1
fi

one() {
    case $1 in
        *.qml) QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input "$1" ;;
        *) python3 -I "$1" ;;
    esac
}

# one line on the screen and one in the table: result, test, note. A name is quoted: a new line in it could give GitHub a command
say() {
    local name mark=✓ colour=32
    printf -v name '%q' "$2"
    [[ $1 == passed ]] || { mark=✗ colour=31; }
    if [[ -t 1 || -n ${GITHUB_ACTIONS:-} ]]; then
        printf '\e[%sm%s\e[0m %-44s %s\n' "$colour" "$mark" "$name" "$3"
    else
        printf '%s %-44s %s\n' "$mark" "$name" "$3"
    fi
    [[ -z ${TEST_REPORT:-} ]] || printf '| %s | %s | %s |\n' "$mark" "\`${name//[|\`]/_}\`" "$3" >>"$TEST_REPORT"
}
heading() {
    [[ -z ${TEST_REPORT:-} ]] || printf '\n### %s\n\n| | Test | |\n|---|---|---|\n' "$1" >>"$TEST_REPORT"
}

# the single tests of a file, from the log of one run or of several
cases() { python3 -I -B tests/_cases.py "$@"; }

# why the log of a run that ended well is still no pass; nothing when it is one. $1: the log, $2: the test
empty() {
    local ran count skipped
    ran=$(cases "$1")
    # unittest says it itself: what a test writes to stderr can split the line that names it
    count=$(sed -n 's/^Ran \([0-9]*\) tests\? in .*/\1/p' "$1" | tail -n 1)
    skipped=$(sed -n 's/^OK (.*skipped=\([0-9]*\).*/\1/p' "$1" | tail -n 1)
    if [[ ! -s $1 || $count == 0 ]]; then
        echo "no test ran"
    elif [[ -n $count ]]; then
        [[ -z ${GITHUB_ACTIONS:-} || $skipped != "$count" ]] || echo "every test skipped"
    elif [[ $2 == *.qml && -z $ran ]]; then
        # a skip() in initTestCase ends the file before its tests: only that line says so
        if ! grep -q 'SKIP .*::initTestCase()' "$1"; then
            echo "no test ran"
        elif [[ -n ${GITHUB_ACTIONS:-} ]]; then
            echo "every test skipped"
        fi
    elif [[ -n ${GITHUB_ACTIONS:-} && -n $ran && $ran != *✓* && $ran != *✗* ]]; then
        echo "every test skipped"
    fi
}

# only tests/ itself is searched: a test further down would never run, and nothing would say so
deeper=(tests/*/{,*/}tst_*.qml tests/*/{,*/}*.py)
if ((${#deeper[@]})); then
    printf 'tests/run.sh: a test in a folder below tests/ does not run: %q\n' "${deeper[@]}" >&2
    exit 1
fi

# the test file a path or a short name means; nothing when it fits none
find_test() {
    local f=${1#"$PWD"/} c
    local tries=("$f")
    [[ $f == */* ]] || tries=("tests/$f" "tests/$f.py" "tests/$f.qml" "tests/tst_$f.qml")
    for c in "${tries[@]}"; do
        [[ $c == tests/tst_*.qml || $c != *.qml ]] || c=${c%.qml}.py
        if [[ -f $c && ${c##*/} != _* && ($c == tests/tst_*.qml || $c == tests/*.py) ]]; then
            echo "$c"
            return
        fi
    done
}

times=0
if [[ ${1:-} == --repeat ]]; then
    times=${2:-}
    [[ $times =~ ^[1-9][0-9]*$ ]] || { echo "tests/run.sh: --repeat needs a number" >&2; exit 1; }
    shift 2
fi

declare -A picked=()
named=()
for a in "$@"; do
    t=$(find_test "$a")
    if [[ -z $t ]]; then
        ((times)) && [[ $a == */* ]] && continue
        echo "tests/run.sh: no test named $a" >&2
        exit 1
    fi
    [[ -n ${picked[$t]:-} ]] || named+=("$t")
    picked[$t]=1
done

if ((times)); then
    logs=$(mktemp -d)
    trap 'rm -rf -- "$logs"' EXIT
    bad=0 parts=
    ((${#named[@]} == 0)) || heading "Changed tests, $times times each"
    for t in "${named[@]}"; do
        rm -f -- "${logs:?}"/*
        for ((i = 1; i <= times; i++)); do
            while (($(jobs -rp | wc -l) >= 4)); do wait -n || true; done
            # a run passed only when it said so: one that was killed has no .passed file
            { if one "$t" >"$logs/$i.log" 2>&1 && [[ -z $(empty "$logs/$i.log" "$t") ]]; then : >"$logs/$i.passed"; fi; } &
        done
        wait
        lost=()
        for ((i = 1; i <= times; i++)); do [[ -f $logs/$i.passed ]] || lost+=("$logs/$i.log"); done
        if ((${#lost[@]})); then result=failed; else result=passed; fi
        say "$result" "$t" "${#lost[@]} of $times runs failed"
        cases "$logs"/*.log
        [[ -z ${TEST_REPORT:-} ]] || parts+=$(cases --markdown "$t" "$logs"/*.log)$'\n'
        if ((${#lost[@]})); then
            bad=1
            echo "--- the first failed run ---"
            cat -- "${lost[0]}"
        fi
    done
    ((${#named[@]})) || echo "no test to repeat"
    [[ -z $parts ]] || printf '%s' "$parts" >>"$TEST_REPORT"
    exit "$bad"
fi

if ((${#named[@]})); then
    qml=() py=()
    for t in "${named[@]}"; do
        if [[ $t == *.qml ]]; then qml+=("$t"); else py+=("$t"); fi
    done
else
    qml=(tests/tst_*.qml)
    py=(tests/[!_]*.py)
    if ((${#qml[@]} == 0 || ${#py[@]} == 0)); then
        echo "tests/run.sh: no tst_*.qml or no *.py found in tests/" >&2
        exit 1
    fi
fi

# more at once would starve the tests that start Quickshell
most=$(nproc)
((most <= 6)) || most=6
logs=$(mktemp -d)
trap 'rm -rf -- "$logs"' EXIT
tests=("${qml[@]}" "${py[@]}")
heading "All tests"
for t in "${tests[@]}"; do
    while (($(jobs -rp | wc -l) >= most)); do wait -n || true; done
    {
        began=${EPOCHREALTIME/[.,]/}
        result=failed
        why=
        if one "$t" >"$logs/${t##*/}.log" 2>&1; then
            why=$(empty "$logs/${t##*/}.log" "$t")
            if [[ -z $why ]]; then
                : >"$logs/${t##*/}.passed"
                result=passed
            fi
        fi
        ms=$(((${EPOCHREALTIME/[.,]/} - began) / 1000))
        # in one piece: other files end at the same time
        lines=$(say "$result" "$t" "$((ms / 1000)).$((ms % 1000 / 100)) s${why:+, $why}"; cases "$logs/${t##*/}.log")
        flock "$logs" cat <<<"$lines"
    } &
done
wait

# a test passed only when it said so: one that was killed has no .passed file
failed=()
for t in "${tests[@]}"; do
    # on GitHub the log of a test that passed is folded away, that of a failed one is open
    fold=${GITHUB_ACTIONS:+::group::}
    [[ -f $logs/${t##*/}.passed ]] || { failed+=("$t"); fold=; }
    printf '\n%s== %q\n' "$fold" "$t"
    cat -- "$logs/${t##*/}.log"
    [[ -z $fold ]] || echo "::endgroup::"
    [[ -z ${TEST_REPORT:-} ]] || cases --markdown "$t" "$logs/${t##*/}.log" >>"$TEST_REPORT"
done

echo
if ((${#failed[@]})); then
    printf 'FAILED: %s\n' "${failed[@]}"
    exit 1
fi
echo "all passed: ${#qml[@]} QML files, ${#py[@]} Python tests"
