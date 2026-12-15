#!/bin/bash
# Portable checks for pull requests. These need no desktop or user services.
set -euo pipefail
cd "$(dirname "$0")/../.."
git ls-files -z '*.sh' | xargs -0 -n1 bash -n
git ls-files -z 'tests/*.py' 'scripts/*.py' | python3 -I -c '
import os, pathlib, sys
for name in sys.stdin.buffer.read().split(b"\0"):
    if name:
        path = pathlib.Path(os.fsdecode(name))
        compile(path.read_bytes(), str(path), "exec")
'
python3 -I -B .github/scripts/check-waits.py
bash tests/settings/palette-roles.test.sh .
python3 -I -B .github/scripts/test-guard.py
python3 -I -B .github/scripts/test-order.py
python3 -I -B .github/scripts/test-kit-check.py
