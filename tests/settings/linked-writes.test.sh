#!/bin/bash
# settings/linked-writes.test.sh [TREE]: an atomic write to a path that is a link replaces the file the link points to.
#
# Tier 2 (a user's file changed in a way they did not ask for): a temporary file and a rename over a link replaced the
# link with a plain file, so a config kept as a link into a dotfiles repository came loose from it. In the sandbox, on
# scratch files under the sandbox's home: theme.write_atomic, appearance.write_atomic_text, defaultapps.py's web mail
# .desktop file and idle.py each write through a link: the link stays a link, the file it points to gets the new
# text, the rename is atomic (a new inode, the temporary file made in the target's folder, none left behind) and the
# file's mode is kept where the writer kept it before. A link that leads nowhere is refused with a plain message and
# its file is not made (theme.LinkNowhere; idle.py --create exits 7). hyprconf.py's writers are checked by
# ask-first-writers and keyreport-writer. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=linked-writes-$$
D=$RUN/$NAME
mkdir -p "$D"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
mkdir -p "$D/s/scripts"
cp "$TREE/scripts/theme.py" "$TREE/scripts/appearance.py" "$TREE/scripts/defaultapps.py" "$TREE/scripts/idle.py" \
    "$TREE/scripts/hyprconf.py" "$TREE/scripts/xdgdirs.py" "$D/s/scripts/"

timeout 60 bash "$KIT/common/sandbox.sh" "$D" python3 -I - "$D" <<'LINKED_WRITES_PY'
import os, subprocess, sys, tempfile
from pathlib import Path
D = Path(sys.argv[1])
S = D / "s/scripts"
sys.path.insert(0, str(S))
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1

# every folder a temporary file is made in
made_in = []
_mkstemp = tempfile.mkstemp
def mkstemp(*a, **k):
    made_in.append(Path(k.get("dir") or "").resolve())
    return _mkstemp(*a, **k)
tempfile.mkstemp = mkstemp

W = Path.home() / ".config/linked-writes"
def fixture(name, text="old\n", mode=0o640):
    """W/<name>/repo/file (the dotfiles repository) and W/<name>/conf/file, a link to it."""
    repo, conf = W / name / "repo", W / name / "conf"
    repo.mkdir(parents=True, mode=0o755)
    conf.mkdir(parents=True, mode=0o755)
    real = repo / "file"
    real.write_text(text)
    real.chmod(mode)
    link = conf / "file"
    link.symlink_to(real)
    return link, real
def dangling(name):
    conf = W / name / "conf"
    conf.mkdir(parents=True, mode=0o755)
    link = conf / "file"
    link.symlink_to(W / name / "repo" / "file")  # the repo folder does not exist
    return link, W / name / "repo" / "file"
def leftovers(*folders):
    return [p.name for f in folders for p in f.iterdir() if p.name not in ("file",)]
def through(what, link, real, ino, want, mode=None):
    check(link.is_symlink() and os.readlink(link) == str(real), f"{what}: the link stays a link to its file")
    check(real.read_text() == want, f"{what}: the file the link points to has the new text", repr(real.read_text()))
    check(real.stat().st_ino != ino, f"{what}: the file was replaced by a rename, not rewritten in place")
    check(not leftovers(link.parent, real.parent), f"{what}: no temporary file left", leftovers(link.parent, real.parent))
    if mode is not None:
        check(real.stat().st_mode & 0o777 == mode, f"{what}: the file keeps its mode", oct(real.stat().st_mode & 0o777))

import theme, appearance
link, real = fixture("theme")
ino = real.stat().st_ino
made_in.clear()
theme.write_atomic(link, "new\n")
through("theme.write_atomic", link, real, ino, "new\n", 0o640)
check(made_in == [real.parent.resolve()], "theme.write_atomic: the temporary file is made beside the target", made_in)

link, real = dangling("theme-nowhere")
try:
    theme.write_atomic(link, "new\n")
    check(False, "theme.write_atomic refuses a link that leads nowhere", "it wrote")
except theme.LinkNowhere as e:
    check("does not exist" in str(e) and str(link) in str(e), "theme.write_atomic refuses a link that leads nowhere, in words", str(e))
check(link.is_symlink() and not os.path.lexists(real) and not real.parent.exists(), "theme.write_atomic: nothing made at the far end")

link, real = fixture("appearance")
ino = real.stat().st_ino
made_in.clear()
appearance.write_atomic_text(link, "new\n")
through("appearance.write_atomic_text", link, real, ino, "new\n")
check(made_in == [real.parent.resolve()], "appearance.write_atomic_text: the temporary file is made beside the target", made_in)
link, real = dangling("appearance-nowhere")
try:
    appearance.write_atomic_text(link, "new\n")
    check(False, "appearance.write_atomic_text refuses a link that leads nowhere", "it wrote")
except OSError as e:
    check(isinstance(e, theme.LinkNowhere) and not real.parent.exists(), "appearance.write_atomic_text refuses a link that leads nowhere", str(e))

# defaultapps.py: the web mail .desktop file, in $XDG_DATA_HOME/applications
data = W / "data"
apps = data / "applications"
apps.mkdir(parents=True)
os.environ["XDG_DATA_HOME"] = str(data)
import defaultapps
repo = W / "apps-repo"
repo.mkdir()
real = repo / "webmail.desktop"
real.write_text("[Desktop Entry]\n")
link = apps / (defaultapps.WEBMAIL_PREFIX + "gmail.desktop")
link.symlink_to(real)
ino = real.stat().st_ino
defaultapps.write_webmail("gmail")
check(link.is_symlink() and os.readlink(link) == str(real), "defaultapps web mail: the link stays a link")
check("Exec=" in real.read_text() and real.stat().st_ino != ino, "defaultapps web mail: its file is replaced with the new entry")
check(not [p.name for p in list(apps.iterdir()) + list(repo.iterdir()) if p.name.endswith(".tmp")], "defaultapps web mail: no temporary file left")
link2 = apps / (defaultapps.WEBMAIL_PREFIX + "outlook.desktop")
link2.symlink_to(repo / "missing" / "outlook.desktop")
try:
    defaultapps.write_webmail("outlook")
    check(False, "defaultapps web mail refuses a link that leads nowhere", "it wrote")
except OSError as e:
    check(isinstance(e, theme.LinkNowhere) and not (repo / "missing").exists(), "defaultapps web mail refuses a link that leads nowhere", str(e))

# idle.py, run as the Idle tab runs it; no systemctl on PATH, so nothing is restarted
idle_link, idle_real = fixture("idle", "# Written by sleepyshell's scripts/idle.py from the Idle settings; changes here are\nold\n", 0o644)
nowhere, nowhere_real = dangling("idle-nowhere")
nowhere_real.parent.mkdir(mode=0o755)  # the folder is there, only the file is missing: --create would make it
def idle(path, *args):
    st = W / "settings.toml"
    st.write_text(f'[idle]\npathHypridle = "{path}"\n')
    env = dict(os.environ, SLEEPYSHELL_SETTINGS=str(st), PATH="/nonexistent", SLEEPYSHELL_HYPRIDLE_UNIT="sleepyshell-test-none.service")
    r = subprocess.run([sys.executable, "-I", str(S / "idle.py"), "--ac", *args], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr
ino = idle_real.stat().st_ino
code, msg = idle(idle_link)
check(code == 0, "idle.py writes its own file through a link", msg)
through("idle.py", idle_link, idle_real, ino, idle_real.read_text(), 0o644)
check("\nold\n" not in idle_real.read_text() and idle_real.read_text().startswith("# Written by sleepyshell"), "idle.py: the file holds the new config")
code, msg = idle(nowhere, "--create")
check(code == 7 and "does not exist" in msg and not os.path.lexists(nowhere_real) and nowhere.is_symlink(),
      "idle.py --create refuses a link that leads nowhere (exit 7), nothing made", f"exit {code}: {msg}")
sys.exit(1 if fails else 0)
LINKED_WRITES_PY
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
