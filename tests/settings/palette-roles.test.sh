#!/bin/bash
# settings/palette-roles.test.sh [TREE]: the palette's colour roles are listed once for the scripts and read through
# one map by the theme, and the two sides agree (#74).
#
# Tier 3 (a colour silently not applied): scripts/theme.py lists the roles the palette file carries once (PALETTE_ROLES,
# plus the optional corner_radius), Theme.qml reads its roles through one map (roleMap). Reads the tree only, changes
# nothing: PALETTE_ROLES has no repeats and is the 17 roles; the matugen template templates/quickshell/colors.json has
# exactly those keys; every role in roleMap is in PALETTE_ROLES, once, and Theme.qml has one such map and no second
# mapping of role names. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
rc=0
ok() { echo "PASS $1"; }
bad() { echo "FAIL $1"; rc=1; }

out=$(python3 -I - "$TREE" <<'PY'
import json, re, sys, importlib.util
tree = sys.argv[1]
spec = importlib.util.spec_from_file_location("theme", tree + "/scripts/theme.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
roles = list(m.PALETTE_ROLES)
print("unique" if len(roles) == len(set(roles)) else "dup")
print("n17" if len(roles) == 17 else "n%d" % len(roles))
print("optional-ok" if tuple(m.PALETTE_OPTIONAL) == ("corner_radius",) else "optional-bad")
tpl = re.findall(r'^\s*"([a-z_]+)"\s*:', open(tree + "/templates/quickshell/colors.json").read(), re.M)
print("template-ok" if sorted(tpl) == sorted(roles) else "template-bad %r" % sorted(set(tpl) ^ set(roles)))
q = open(tree + "/Theme.qml").read()
maps = re.findall(r"readonly property var roleMap: \(\{(.*?)\}\)", q, re.S)
print("one-map" if len(maps) == 1 else "maps%d" % len(maps))
keys = re.findall(r"^\s*([a-z_]+):\s*\"", maps[0], re.M) if maps else []
print("map-in-list" if keys and len(keys) == len(set(keys)) and set(keys) <= set(roles) else "map-bad %r" % keys)
# no second place in the QML names a role as a key
others = [r for r in roles if "_" in r and re.search(r"\b%s\s*:\s*\"" % r, q.replace(maps[0], "") if maps else q)]
print("no-second-list" if not others else "second %r" % others)
PY
)
chk() { # LINE WHAT
    if grep -qx "$1" <<<"$out"; then ok "$2"; else bad "$2 ($(tr '\n' ' ' <<<"$out"))"; fi
}
chk unique "PALETTE_ROLES has no repeated role"
chk n17 "PALETTE_ROLES holds the 17 roles"
chk optional-ok "corner_radius is the one optional role"
chk template-ok "the matugen template has exactly the roles of PALETTE_ROLES"
chk one-map "Theme.qml has one roleMap"
chk map-in-list "every role roleMap reads is in PALETTE_ROLES, once"
chk no-second-list "Theme.qml names no role outside roleMap"
exit $rc
