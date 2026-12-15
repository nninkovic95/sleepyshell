#!/bin/bash
# The sandboxed half of bar/voxtype-tray.test.sh: runs inside common/sandbox.sh, never on its own.
# voxtype-tray-inner.sh RUN_FOLDER BAR_FOLDER
# The private test desktop and its session bus, the harness (offscreen, the tree's real tray), and two stand-in tray
# items: one named like Voxtype's and one of another app. The script plays the outside world phase by phase (a config
# file rewritten, Voxtype's item registering again after a restart) and tells the harness each phase through a file; the
# harness answers with one "SNAP <phase> <json>" line in qs.log, which the outer script checks.
set -uo pipefail
D=$1
B=$2
# the private test desktop (common/ui/session.sh: a headless compositor and a private session bus at $D/bus); nothing
# is drawn on the user's screen
. "$KIT/common/ui/session.sh"
ui_start "$D" || { echo "inner: the private test desktop did not start"; exit 1; }
export QT_QPA_PLATFORMTHEME=gtk3
trap 'kill $(jobs -p) 2>/dev/null; ui_stop' EXIT

# Voxtype's own config, where the setting's default points: no settings file, so the switches are at their defaults
mkdir -p "$HOME/.config/voxtype"
CONF=$HOME/.config/voxtype/config.toml
config() { printf '[hotkey]\nkey = "SCROLLLOCK"\n\n[whisper]\nlanguage = "%s"\n\n[output.notification]\non_recording_start = false\n' "$1" >"$CONF"; }
config_nolang() { printf '[hotkey]\nkey = "SCROLLLOCK"\n\n[whisper]\nmodel = "base"\n' >"$CONF"; }
config sr
# the switch script the language rows need, in the config's folder (a stand-in: the test never runs it)
echo "# stand-in" >"$HOME/.config/voxtype/ptt.py"

echo -1 >"$D/phase"
export T5_PHASE=$D/phase
export SLEEPYSHELL_APPS_LOG=$D/apps.log
qs -p "$D/shell/voxtype-tray-harness.qml" >"$D/qs.log" 2>&1 &
QS=$!

WAIT=$KIT/common/wait_for.py
# reach STATE COMMAND...: run the command, then wait until the harness says that the tray has reached the state
reach() {
    local state=$1 seen
    shift
    seen=$(grep -c "STATE $state;" "$D/qs.log")
    "$@"
    python3 -I "$WAIT" --timeout 15 --while "$QS" line "$D/qs.log" "STATE $state;" "$((seen + 1))" ||
        echo "inner: the tray did not reach $state" >>"$D/inner.log"
}

# start_item ID LOG: a stand-in tray item; it registers as soon as the harness's tray is on the bus
start_item() {
    python3 -I "$B/sni_item.py" "$1" sleepyshell-test-no-such-icon "" >"$2" 2>&1 &
    ITEM_PID=$!
}
stop_item() {
    kill "$1"
    wait "$1" 2>/dev/null
}

# phase N: tell the harness, wait for its answer
phase() {
    echo "$1" >"$D/phase"
    python3 -I "$WAIT" --timeout 15 --while "$QS" line "$D/qs.log" "SNAP $1 " ||
        echo "inner: no answer for phase $1" >>"$D/inner.log"
}

both() { start_item voxtype "$D/sni-voxtype-1.log"; VOX=$ITEM_PID; start_item other-app "$D/sni-other.log"; }
reach "items=other-app,voxtype lang=sr script=true" both
phase 0 # both switches off, as shipped: the file says sr and nothing shows
phase 1 # the badge switched on: SR
reach "items=other-app,voxtype lang=en script=true" config en
phase 2 # the file rewritten: EN
# Voxtype restarts after `voxtype config set`: its item goes and a new one registers, the file says sr again
reach "items=other-app lang=en script=false" stop_item "$VOX"
reach "items=other-app lang=sr script=false" config sr
reach "items=other-app,voxtype lang=sr script=true" start_item voxtype "$D/sni-voxtype-2.log"
phase 3 # the item registered again keeps its badge: SR
phase 4 # the tint switched on
phase 5 # both off again
phase 6 # picking the language already set runs nothing, the other one runs the switch script once
reach "items=other-app,voxtype lang=sr script=false" rm "$HOME/.config/voxtype/ptt.py"
phase 7 # the switch script gone: no language rows
script_back() { echo "# stand-in" >"$HOME/.config/voxtype/ptt.py"; }
reach "items=other-app,voxtype lang=sr script=true" script_back
phase 8 # the script back: the rows are back
reach "items=other-app,voxtype lang= script=true" config_nolang
phase 9 # the language cannot be read: no rows
echo 99 >"$D/phase"
wait "$QS"
