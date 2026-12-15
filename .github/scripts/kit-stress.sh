#!/bin/bash
# kit-stress.sh ROUNDS TEST...: run the tests again and again while 16 busy loops fight for the processor.
# TRIAL, only for the branch kit-stress, and only inside the kit's throw-away machine on GitHub.
set -u
[ "${CI:-}" = true ] || { echo "kit-stress: only on GitHub"; exit 2; }
rounds=$1
shift
load=()
for _ in $(seq 16); do
    (while :; do :; done) &
    load+=("$!")
done
trap 'kill "${load[@]}" 2>/dev/null' EXIT
bad=0
for n in $(seq "$rounds"); do
    echo "== round $n of $rounds"
    bash tests/run.sh --no-selftest --jobs 8 --tree . "$@" || bad=$((bad + 1))
done
echo "stress: $bad of $rounds rounds failed"
[ "$bad" = 0 ]
