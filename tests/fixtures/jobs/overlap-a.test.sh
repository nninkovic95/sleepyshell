#!/bin/bash
# fixtures/jobs/overlap-a.test.sh: a stand-in test for kit/run-jobs.test.sh, not part of any area.
#
# Marks itself as running in the folder JOBS_PROBE, prints a line, waits up to 4 s for the other stand-in's mark,
# prints a second line, then passes only if it saw the other one running. Two of them pass only when run.sh runs them
# at the same time. The pause between the lines lets mixed output from two tests show. JOBS_ME names this copy
# (default a); overlap-b.test.sh runs this file with JOBS_ME=b.
set -u
me=${JOBS_ME:-a}
case "$me" in a) other=b ;; *) other=a ;; esac
[ -d "${JOBS_PROBE:-}" ] || { echo "FAIL JOBS_PROBE is not a folder"; exit 1; }
touch "$JOBS_PROBE/$me"
echo "PASS $me started"
python3 -I "$(dirname "$(readlink -f "$0")")/../../common/wait_for.py" --timeout 4 file "$JOBS_PROBE/$other"
echo "PASS $me waited"
if [ -e "$JOBS_PROBE/$other" ]; then
    echo "PASS $me ran while $other ran"
else
    echo "FAIL $me never saw $other running"
    exit 1
fi
