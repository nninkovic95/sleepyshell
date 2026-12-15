#!/bin/bash
# kit: alone
# fixtures/jobs/alone-a.test.sh: a stand-in with the mark "kit: alone"; see span-a.test.sh.
JOBS_ME=alone-a exec bash "$(dirname "$(readlink -f "$0")")/span-a.test.sh" "$@"
