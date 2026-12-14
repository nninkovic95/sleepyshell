#!/bin/bash
# settings/defaultapps-types.test.sh [TREE]: defaultapps.py apply makes an app the default only for the types it
# declares (#36).
#
# Tier 2 (a user's file changed in a way they did not ask for): Apply wrote every type of a category, the image
# category's every cached image/* type, to the chosen app, so an image viewer that opens PNG and JPEG became the
# default for SVG or RAW files it cannot open. In the sandbox, with a fake applications folder (XDG_DATA_DIRS,
# XDG_DATA_HOME, a mimeinfo.cache and .desktop files) and a stand-in xdg-mime and xdg-settings on PATH that only log
# their arguments: an app is set for the category's types its MimeType line or the cache gives it, and no other; a
# web mail service's file declares mailto; an app that declares none of the category's types is refused and xdg-mime
# is not run. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=defaultapps-types-$$
D=$RUN/$NAME
mkdir -p "$D/bin" "$D/share/applications" "$D/home/applications" "$D/config"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
cp "$TREE/scripts/defaultapps.py" "$TREE/scripts/theme.py" "$TREE/scripts/xdgdirs.py" "$D/"

for t in xdg-mime xdg-settings; do
    printf '#!/bin/sh\necho "%s $*" >>"%s/calls"\n' "$t" "$D" >"$D/bin/$t"
    chmod +x "$D/bin/$t"
done
# desktop ID MIMETYPES: an application file
desktop() { printf '[Desktop Entry]\nType=Application\nName=%s\nExec=%s %%U\nMimeType=%s\n' "$1" "$1" "$2" >"$D/share/applications/$1.desktop"; }
desktop viewer "image/png;image/jpeg;"
desktop allimages "image/png;image/jpeg;image/gif;image/webp;image/bmp;image/svg+xml;image/tiff;image/x-canon-cr2;"
desktop browser "x-scheme-handler/http;x-scheme-handler/https;"
desktop notes "text/markdown;"
# the cache lists one more type for the viewer (as update-desktop-database would after an added file)
printf '[MIME Cache]\nimage/png=viewer.desktop;allimages.desktop;\nimage/jpeg=viewer.desktop;allimages.desktop;\nimage/heic=viewer.desktop;\nimage/x-canon-cr2=allimages.desktop;\nx-scheme-handler/https=browser.desktop;\n' \
    >"$D/share/applications/mimeinfo.cache"

# run NAME PAIR...: one apply, its JSON in NAME.out, the stand-ins' calls in NAME.calls
run() {
    local n=$1
    shift
    : >"$D/calls"
    timeout 30 bash "$KIT/common/sandbox.sh" "$D" env PATH="$D/bin:$PATH" XDG_DATA_DIRS="$D/share" XDG_DATA_HOME="$D/home" \
        XDG_CONFIG_HOME="$D/config" python3 -I -B "$D/defaultapps.py" apply "$@" >"$D/$n.out" 2>&1
    cp "$D/calls" "$D/$n.calls"
}
run viewer image=viewer.desktop
run allimages image=allimages.desktop
run browser browser=browser.desktop
run webmail mail=sleepyshell-webmail-gmail.desktop
run notes editor=notes.desktop
rc=0

# expect NAME WHAT LINE...: NAME's stand-in calls are exactly these lines, in order
expect() {
    local n=$1 what=$2 want got
    shift 2
    want=$(printf '%s\n' "$@" | sed '/^$/d')
    got=$(cat "$D/$n.calls")
    if [ "$want" = "$got" ]; then
        echo "PASS $what"
    else
        echo "FAIL $what (got: $(printf '%s' "$got" | tr '\n' '|'); $(head -c 300 "$D/$n.out"))"
        rc=1
    fi
}
ok() { grep -q '"ok": true' "$D/$1.out"; }

expect viewer "an image viewer is set for the types it declares or the cache gives it, not every image type" \
    "xdg-mime default viewer.desktop image/png image/jpeg image/heic"
ok viewer && echo "PASS the viewer's apply reports ok" || { echo "FAIL the viewer's apply reports ok: $(cat "$D/viewer.out")"; rc=1; }
expect allimages "an app that declares more image types gets all of them" \
    "xdg-mime default allimages.desktop image/png image/jpeg image/gif image/webp image/bmp image/svg+xml image/tiff image/x-canon-cr2"
expect browser "a browser without text/html is not made the default for it; xdg-settings still runs" \
    "xdg-mime default browser.desktop x-scheme-handler/http x-scheme-handler/https" \
    "xdg-settings set default-web-browser browser.desktop"
expect webmail "a web mail service's own file declares mailto, and is set for it" \
    "xdg-mime default sleepyshell-webmail-gmail.desktop x-scheme-handler/mailto"
expect notes "an app that declares none of the category's types: xdg-mime is not run" ""
if ! ok notes && grep -q "notes.desktop" "$D/notes.out"; then
    echo "PASS it is refused with a message that names the app"
else
    echo "FAIL it is refused with a message that names the app: $(cat "$D/notes.out")"
    rc=1
fi

if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed"
    rc=1
fi
exit $rc
