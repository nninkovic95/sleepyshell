#!/bin/bash
# fixtures/jobs/span-b.test.sh: the second ordinary stand-in of the spans check; see span-a.test.sh.
JOBS_ME=b exec bash "$(dirname "$(readlink -f "$0")")/span-a.test.sh" "$@"
