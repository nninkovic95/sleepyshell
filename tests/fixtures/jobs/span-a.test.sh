#!/bin/bash
# fixtures/jobs/span-a.test.sh: a stand-in test for kit/run-jobs.test.sh, not part of any area.
#
# Writes "start NAME" to JOBS_PROBE/spans, works for a second, writes "end NAME": the file shows which tests ran at the
# same time. JOBS_ME names this copy (default a); span-b, alone-a and alone-b run this file under their own names.
set -u
me=${JOBS_ME:-a}
[ -d "${JOBS_PROBE:-}" ] || { echo "FAIL JOBS_PROBE is not a folder"; exit 1; }
echo "start $me" >>"$JOBS_PROBE/spans"
sleep 1
echo "end $me" >>"$JOBS_PROBE/spans"
echo "PASS $me ran"
