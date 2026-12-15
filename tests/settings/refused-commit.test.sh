#!/bin/bash
# settings/refused-commit.test.sh [TREE]: a commit the bar refuses gets an answer, and the window stops waiting for it.
#
# Tier 2 (data loss): the bar dropped a commit with a key it did not know or a value of the wrong kind without a word,
# so the window kept the change unapplied for good and its tab only said it was still waiting. Two copies of the tree
# (default: the live shell), offscreen in one sandbox.
#   window: the window's end (the real BarLink and Settings) links to a fake bar that answers every commit with
#           `refused` and stays linked, then in one go saves barFontSize = 15 at once (Settings.setNow) and Applies
#           barHeight = 33. barHeight must stay staged, not stored, and the tabs must be told it was not saved, with a
#           reason that names the key.
#   bar:    a client sends the real bar end a commit with an unknown key (beside a good one) and one with a word for
#           barHeight. Each must be answered with `refused` naming the bad key and why, and nothing written.
# Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=refused-commit-$$
D=$RUN/$NAME
mkdir -p "$D"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT

python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
for c in c d; do
    copy_tree "$TREE" "$D/$c"
    rm -f "$D/$c"/sleepysettings.toml* "$D/$c"/settings.json*
    cp "$KIT/settings/bar-harness.qml" "$KIT/settings/link-harness.qml" "$D/$c/"
done

timeout 120 bash "$KIT/common/sandbox.sh" "$D" bash "$KIT/settings/refused-commit-inner.sh" "$D" "$KIT/settings"

python3 -I - "$D" <<'CHECK_REFUSED_COMMIT_PY'
import json, re, sys
from pathlib import Path
D = Path(sys.argv[1])
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1
def result(name):
    t = (D / name).read_text(errors="replace") if (D / name).exists() else ""
    line = next((l for l in t.splitlines() if "RESULT {" in l), None)
    return json.loads(line[line.index("RESULT {") + 7:]) if line else None
def value(copy, key):
    f = D / copy / "sleepysettings.toml"
    if not f.exists():
        return None
    m = re.search(rf"^\s*{key}\s*=\s*(\S+)", f.read_text(), re.M)
    return m.group(1) if m else None

c = result("win-c.log")
fake = (D / "fake-bar.log").read_text() if (D / "fake-bar.log").exists() else ""
check(c is not None and c["applied"] and "refused" in fake, "window: the window linked, applied, and the fake bar refused the commit",
      f"result {c}, fake bar log: {fake[-300:]!r}")
if c:
    check(c["linked"], "window: the link stayed up (the answer, not a dropped link, ended the wait)", f"result {c}")
    check(c["pending"].get("barHeight") == 33, "window: the refused Apply stays unapplied (still staged)", f"staged {c['pending']}")
    check(c["storedBarHeight"] == 30, "window: the refused Apply is not shown as saved", f"stored barHeight {c['storedBarHeight']}")
    check("barHeight" in c["unsaved"] and "barHeight" not in c["committed"], "window: the tabs are told it was not saved",
          f"unsaved {c['unsaved']}, committed {c['committed']}")
    why = c.get("unsavedWhy") or []
    check(any("barHeight" in w and "bar" in w for w in why), "window: the tabs are told why, naming the key", f"reasons {why}")
check(value("c", "barHeight") in (None, "30"), "window: barHeight = 33 is not in the file", f"file has {value('c', 'barHeight')}")

answers = []
t = (D / "bar-answers.log").read_text(errors="replace") if (D / "bar-answers.log").exists() else ""
for line in t.splitlines():
    try:
        answers.append(json.loads(line))
    except ValueError:
        pass
refused = [a for a in answers if a.get("type") == "refused"]
check(len(refused) == 2, "bar: both bad commits are answered with refused", f"answers {answers}")
unknown = next((a for a in refused if a.get("key") == "noSuchSetting"), None)
check(unknown is not None and unknown.get("why") == "unknown" and sorted(unknown.get("keys", [])) == ["barHeight", "noSuchSetting"],
      "bar: the unknown key is named, with all keys of its commit", f"refused {refused}")
kind = next((a for a in refused if a.get("key") == "barHeight"), None)
check(kind is not None and kind.get("why") == "kind" and kind.get("keys") == ["barHeight"],
      "bar: the value of the wrong kind is named", f"refused {refused}")
check([a.get("keys") for a in answers if a.get("type") == "committed"] == [["barFontSize"]],
      "bar: only the good commit sent after them is reported saved", f"answers {answers}")
check(value("d", "barHeight") in (None, "30"), "bar: neither commit reached the file", f"file has barHeight {value('d', 'barHeight')}")
sys.exit(1 if fails else 0)
CHECK_REFUSED_COMMIT_PY
rc=$?

if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed:"
    python3 -I "$KIT/common/guard.py" verify "$NAME" | sed 's/^/    /'
    rc=1
fi
trap - EXIT
bash "$KIT/common/cleanup.sh" "$D" >/dev/null && echo "PASS nothing left running, run folder deleted" || { echo "FAIL processes, windows or files left"; rc=1; }
exit $rc
