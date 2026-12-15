#!/bin/bash
# fixtures/jobs/overlap-b.test.sh: the second stand-in for kit/run-jobs.test.sh; see overlap-a.test.sh.
JOBS_ME=b exec bash "$(dirname "$(readlink -f "$0")")/overlap-a.test.sh" "$@"
