#!/bin/bash
# fixtures/jobs/signals.test.sh: a stand-in test for kit/run-jobs.test.sh, not part of any area.
#
# Passes only when SIGINT reaches it: run.sh starts each test as a bash job, and bash starts jobs with SIGINT ignored,
# so a test that sends itself Ctrl-C (install/installer.test.sh "interrupted") saw exit 0, not 130 (#118). Writes its
# process group to JOBS_PROBE/pgid, so the kit test can check that a Ctrl-C from the terminal does not reach it.
set -u
[ -d "${JOBS_PROBE:-}" ] && ps -o pgid= -p $$ | tr -d ' ' >"$JOBS_PROBE/pgid"
ign=$(awk '/^SigIgn:/ { print $2 }' /proc/$$/status)
if (( 16#$ign & 2 )); then
    echo "FAIL SIGINT is ignored in the test"
    exit 1
fi
echo "PASS SIGINT reaches the test"
