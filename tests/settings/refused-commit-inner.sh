#!/bin/bash
# The sandboxed half of settings/refused-commit.test.sh: runs inside common/sandbox.sh, never on its own.
# refused-commit-inner.sh RUN_FOLDER BAR_HELPERS
# Case "window" (copy c): the window's end links to a fake bar that refuses every commit and stays linked.
# Case "bar" (copy d): a client sends the tree's real bar end a commit with an unknown key and one with a value of the
# wrong kind, and logs what the bar answers in bar-answers.log.
# Leaves the logs in the run folder; the outer script checks them and the two settings files.
set -uo pipefail
D=$1
B=$2
export QT_QPA_PLATFORM=offscreen
trap 'kill $(jobs -p) 2>/dev/null' EXIT

wait_sock() {
    python3 -I "$KIT/common/wait_for.py" line "$1" 'SOCK '
}

# window: the window first, so the fake bar listens where this tree's window looks
T3_ACTION=apply T3_WAIT=3000 qs -p "$D/c/link-harness.qml" >"$D/win-c.log" 2>&1 &
WC=$!
if wait_sock "$D/win-c.log"; then
    python3 -I "$B/fake_bar.py" "$(grep -o 'SOCK .*' "$D/win-c.log" | tail -1 | cut -c6-)" "$D/fake-bar.log" refuse &
else
    echo "inner: window c named no socket"
fi
wait "$WC"

# bar: the real bar end, then a client with two bad commits
qs -p "$D/d/bar-harness.qml" >"$D/bar-d.log" 2>&1 &
BD=$!
wait_sock "$D/bar-d.log" || echo "inner: bar d named no socket"
python3 -I - "$(grep -o 'SOCK .*' "$D/bar-d.log" | tail -1 | cut -c6-)" "$D/bar-answers.log" <<'REFUSED_CLIENT_PY'
import json, socket, sys
path, log = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(path)
# the good commit comes last: the bar answers in order, so once it is answered the bad ones are handled too
for values in ({"noSuchSetting": 1, "barHeight": 33}, {"barHeight": "tall"}, {"barFontSize": 15}):
    s.sendall((json.dumps({"type": "commit", "values": values}) + "\n").encode())
s.settimeout(10)
buf = b""
while not any(json.loads(l).get("type") == "committed" for l in buf.split(b"\n")[:-1]):
    try:
        data = s.recv(65536)
    except socket.timeout:
        break
    if not data:
        break
    buf += data
s.close()
with open(log, "w", encoding="utf-8") as f:
    f.write(buf.decode(errors="replace"))
REFUSED_CLIENT_PY
kill "$BD" 2>/dev/null
wait 2>/dev/null
