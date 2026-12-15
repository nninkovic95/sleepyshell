#!/bin/bash
# fixtures/jobs/span-a.test.sh: a stand-in test for kit/run-jobs.test.sh, not part of any area.
#
# Writes "start NAME" to JOBS_PROBE/spans, waits until another one has started too (1 s at most: the
# marked ones must never meet another), writes "end NAME": the file shows which tests ran at the
# same time. JOBS_ME names this copy (default a); span-b, alone-a and alone-b run this file under their own names.
set -u
me=${JOBS_ME:-a}
[ -d "${JOBS_PROBE:-}" ] || { echo "FAIL JOBS_PROBE is not a folder"; exit 1; }
echo "start $me" >>"$JOBS_PROBE/spans"
# another stand-in that runs now: one start more than there were before this one and its own
started=$(grep -c "^start " "$JOBS_PROBE/spans")
ended=$(grep -c "^end " "$JOBS_PROBE/spans")
[ $((started - ended)) -ge 2 ] ||
    python3 -I "$(dirname "$(readlink -f "$0")")/../../common/wait_for.py" --timeout 1 line "$JOBS_PROBE/spans" "^start " $((started + 1))
echo "end $me" >>"$JOBS_PROBE/spans"
echo "PASS $me ran"
