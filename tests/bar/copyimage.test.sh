#!/bin/bash
# bar/copyimage.test.sh [TREE]: the screenshot click copies a file only when its content is an image.
#
# Tier 1 (a path an app names reaches the clipboard): scripts/copyimage.sh, in the sandbox, with a stand-in wl-copy
# that records the type and the bytes it was given. A real PNG, JPEG, GIF and WebP are copied with their own type;
# a .png file holding a script, an empty .png, a .png that is a JPEG (typed by content, not name), a folder and a
# missing file copy nothing and exit 1. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=copyimage-$$
D=$RUN/$NAME
mkdir -p "$D"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
mkdir -p "$D/s/scripts" "$D/bin" "$D/files"
cp "$TREE/scripts/copyimage.sh" "$D/s/scripts/"
cat > "$D/bin/wl-copy" <<'STUB'
#!/bin/sh
printf '%s' "$2" > "$OUT.type"
cat > "$OUT.data"
STUB
chmod +x "$D/bin/wl-copy"

timeout 60 bash "$KIT/common/sandbox.sh" "$D" python3 -I - "$D" <<'COPYIMAGE_PY'
import os, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1])
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 20
GIF = b"GIF89a" + b"\0" * 20
WEBP = b"RIFF\x10\0\0\0WEBPVP8 " + b"\0" * 10
def run(name, data, as_dir=False):
    f = D / "files" / name
    if as_dir:
        f.mkdir()
    elif data is not None:
        f.write_bytes(data)
    out = D / ("out-" + name)
    env = dict(os.environ, PATH=f"{D}/bin:" + os.environ["PATH"], OUT=str(out))
    r = subprocess.run(["sh", str(D / "s/scripts/copyimage.sh"), str(f)], env=env, capture_output=True)
    typ = Path(str(out) + ".type")
    got = (typ.read_text(), Path(str(out) + ".data").read_bytes()) if typ.exists() else None
    return r.returncode, got
for name, data, mime in (("real.png", PNG, "image/png"), ("real.jpg", JPG, "image/jpeg"),
                         ("real.gif", GIF, "image/gif"), ("real.webp", WEBP, "image/webp")):
    code, got = run(name, data)
    check(code == 0 and got == (mime, data), f"a real {mime} is copied with its type", f"{code} {got}")
for name, data in (("script.png", b"#!/bin/sh\necho hi\n"), ("empty.png", b""), ("text.png", b"PNG not really")):
    code, got = run(name, data)
    check(code == 1 and got is None, f"{name}: not an image, nothing copied", f"{code} {got}")
code, got = run("really-jpeg.png", JPG)
check(code == 0 and got and got[0] == "image/jpeg", "a .png holding a JPEG is typed by its content", f"{code} {got}")
code, got = run("dir.png", None, as_dir=True)
check(code == 1 and got is None, "a folder is not copied", f"{code} {got}")
code, got = run("missing.png", None)
check(code == 1 and got is None, "a missing file is not copied", f"{code} {got}")
sys.exit(1 if fails else 0)
COPYIMAGE_PY
rc=$?
if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed"
    rc=1
fi
exit $rc
