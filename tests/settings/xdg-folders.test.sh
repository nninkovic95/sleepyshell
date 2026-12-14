#!/bin/bash
# settings/xdg-folders.test.sh [TREE]: the scripts take the XDG folders from the environment, and name the shell
# folder through the config folder's link in the files they write (#29).
#
# Tier 2 (a file the shell writes lands in the wrong place, or stops working when the clone moves): in the sandbox,
# with a fresh home. XDG_CONFIG_HOME, XDG_DATA_HOME and XDG_CACHE_HOME are followed when absolute; an empty or
# relative value counts as unset (the spec's fallbacks under the home folder), and a relative XDG_DATA_DIRS entry
# is dropped (scripts/xdgdirs.py, through idle.py, theme.py, appearance.py and defaultapps.py). With the shell
# folder reached through a link in $XDG_CONFIG_HOME/quickshell, the lock command idle.py writes, the key reporter's
# line (hyprconf.py), the folder icons' matugen lines (appearance.py) and the web mail .desktop file
# (defaultapps.py) name the link, not the clone, whether the script is started through the link or the clone; a
# link to another folder is passed over; without a link the clone's own path is used. A matugen config written
# with the clone's path still counts as set up. Prints PASS or FAIL per check; exits 1 on any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=xdg-folders-$$
D=$RUN/$NAME
mkdir -p "$D/s/scripts" "$D/s/data" "$D/s/templates/folders"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
cp "$TREE/scripts/xdgdirs.py" "$TREE/scripts/idle.py" "$TREE/scripts/hyprconf.py" "$TREE/scripts/theme.py" \
    "$TREE/scripts/appearance.py" "$TREE/scripts/defaultapps.py" "$D/s/scripts/"
cp "$TREE/data/keyreport.lua" "$D/s/data/"
printf '<svg xmlns="http://www.w3.org/2000/svg"/>\n' >"$D/s/templates/folders/folder.svg"

timeout 60 bash "$KIT/common/sandbox.sh" "$D" python3 -I -B - "$D" <<'XDG_FOLDERS_PY'
import json, os, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1])
S = D / "s"                       # the clone
HOME = Path(os.environ["HOME"])
CFG = HOME / ".config"
fails = 0
def check(ok, what, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or not detail else f": {detail}"))
    fails += 0 if ok else 1

(D / "s.toml").write_text("[idle]\n")
(D / "noproc").mkdir()
BASE = {"PATH": os.environ["PATH"], "HOME": str(HOME), "SLEEPYSHELL_SETTINGS": str(D / "s.toml"),
        "SLEEPYSHELL_HYPRIDLE_SERVICE": "none", "SLEEPYSHELL_HYPRIDLE_PROC": str(D / "noproc")}
def run(script, *args, **env):
    e = dict(BASE, **env)
    r = subprocess.run([sys.executable, "-I", "-B", str(script), *args], capture_output=True, text=True, env=e, cwd=D)
    return r.returncode, r.stdout, r.stderr
def py(code, script_dir, **env):
    """One line of Python run with the scripts in script_dir importable; its stdout."""
    e = dict(BASE, **env)
    r = subprocess.run([sys.executable, "-I", "-B", "-c", f"import sys; sys.path.insert(0, {str(script_dir)!r}); {code}"],
                       capture_output=True, text=True, env=e, cwd=D)
    return r.stdout.strip() or r.stderr.strip()[-300:]
def lock_of(text):
    """The sleepylock.qml path in idle.py's lock command."""
    for w in text.replace(";", " ").split():
        if w.endswith("sleepylock.qml"):
            return w.strip("'\"")
    return None

# ---- the base folders come from the environment, a relative or empty value counts as unset
code, out, err = run(S / "scripts/idle.py", "--path", XDG_CONFIG_HOME=str(D / "xc"))
check(code == 0 and out.strip() == str(D / "xc/hypr/hypridle.conf"), "idle.py: an absolute XDG_CONFIG_HOME is followed", out + err)
code, out, err = run(S / "scripts/idle.py", "--path", XDG_CONFIG_HOME="rel")
check(code == 0 and out.strip() == str(CFG / "hypr/hypridle.conf"), "idle.py: a relative XDG_CONFIG_HOME counts as unset", out + err)
code, out, err = run(S / "scripts/idle.py", "--path", XDG_CONFIG_HOME="")
check(code == 0 and out.strip() == str(CFG / "hypr/hypridle.conf"), "idle.py: an empty XDG_CONFIG_HOME counts as unset", out + err)
got = py("import theme; print(theme.LAST)", S / "scripts", XDG_CACHE_HOME="")
check(got == str(HOME / ".cache/theme-last-source"), "theme.py: an empty XDG_CACHE_HOME counts as unset", got)
got = py("import theme; print(theme.LAST)", S / "scripts", XDG_CACHE_HOME=str(D / "ca"))
check(got == str(D / "ca/theme-last-source"), "theme.py: an absolute XDG_CACHE_HOME is followed", got)
got = py("import appearance; print(appearance.cache_dir())", S / "scripts", XDG_CACHE_HOME="ca")
check(got == str(HOME / ".cache/sleepyshell"), "appearance.py: a relative XDG_CACHE_HOME counts as unset", got)
got = py("import appearance; print(appearance.icon_dirs()[1])", S / "scripts", XDG_DATA_HOME=str(D / "da"))
check(got == str(D / "da/icons"), "appearance.py: the user's icon folder is under XDG_DATA_HOME", got)
got = py("import defaultapps, json; print(json.dumps([defaultapps.data_dirs(), defaultapps.mimeapps_path()]))", S / "scripts",
         XDG_DATA_HOME="da", XDG_DATA_DIRS="rel:/usr/share", XDG_CONFIG_HOME=str(D / "xc"))
try:
    dirs, mime = json.loads(got)
except ValueError:
    dirs, mime = None, None
check(dirs == [str(HOME / ".local/share"), "/usr/share"] and mime == str(D / "xc/mimeapps.list"),
      "defaultapps.py: a relative XDG_DATA_HOME and XDG_DATA_DIRS entry are ignored, XDG_CONFIG_HOME followed", got)
code, out, err = run(S / "scripts/appearance.py", "folders-snippet", XDG_DATA_HOME=str(D / "da"))
check(f'output_path = "{D}/da/icons/Sleepytheme-Folders/scalable/places/folder.svg"' in out,
      "appearance.py: the folder icons are rendered under XDG_DATA_HOME", out + err)
code, out, err = run(S / "scripts/appearance.py", "folders-snippet")
check('output_path = "~/.local/share/icons/Sleepytheme-Folders/scalable/places/folder.svg"' in out,
      "appearance.py: without XDG_DATA_HOME the folder icons go under ~/.local/share, written with ~", out + err)

# ---- the shell folder reached through a link in $XDG_CONFIG_HOME/quickshell
(CFG / "quickshell").mkdir(parents=True)
link = CFG / "quickshell/sleepyshell"
link.symlink_to(S)
for how, script in (("the clone", S / "scripts/idle.py"), ("the link", link / "scripts/idle.py")):
    code, out, err = run(script, "--print")
    check(code == 0 and lock_of(out) == str(link / "sleepylock.qml"),
          f"idle.py started through {how}: the lock command names the link", lock_of(out) or out + err)

# another config folder: a link to another folder is passed over, one to this shell is used whatever its name
xc = D / "xc"
(xc / "quickshell").mkdir(parents=True)
(D / "other").mkdir()
(xc / "quickshell/aaa").symlink_to(D / "other")
(xc / "quickshell/mine").symlink_to(S)
code, out, err = run(S / "scripts/idle.py", "--print", XDG_CONFIG_HOME=str(xc))
check(code == 0 and lock_of(out) == str(xc / "quickshell/mine/sleepylock.qml"),
      "idle.py: the link under XDG_CONFIG_HOME that leads to this shell is used, another is passed over", lock_of(out) or out + err)
code, out, err = run(S / "scripts/idle.py", "--print", XDG_CONFIG_HOME=str(D / "nolink"))
check(code == 0 and lock_of(out) == str(S / "sleepylock.qml"), "idle.py: without a link the clone's own path is used",
      lock_of(out) or out + err)

# hyprconf.py: the key reporter's line names the link, with $HOME as os.getenv("HOME")
hypr = D / "hypr"
hypr.mkdir()
(hypr / "hyprland.lua").write_text("-- mine\n")
code, out, err = run(S / "scripts/hyprconf.py", "keyreport-state", "--root", str(hypr))
try:
    line = json.loads(out).get("line")
except ValueError:
    line = out + err
check(line == 'pcall(dofile, os.getenv("HOME") .. "/.config/quickshell/sleepyshell/data/keyreport.lua")',
      "hyprconf.py: the key reporter's line names the link", line)

# appearance.py: the folder icons' templates are named through the link; a config naming the clone still counts
code, out, err = run(S / "scripts/appearance.py", "folders-snippet")
check('input_path = "~/.config/quickshell/sleepyshell/templates/folders/folder.svg"' in out,
      "appearance.py: the matugen lines name the templates through the link", out + err)
mconf = D / "matugen.toml"
mconf.write_text(f'[templates.f]\ninput_path = "{S}/templates/folders/folder.svg"\noutput_path = "/x/folder.svg"\n')
code, out, err = run(S / "scripts/appearance.py", "folders-state", THEME_MATUGEN_CONFIG=str(mconf))
try:
    st = json.loads(out)
except ValueError:
    st = {"raw": out + err}
check(st.get("configured") is True and st.get("missing") == [], "appearance.py: a matugen config naming the clone still counts as set up", st)

# defaultapps.py: the web mail handler's Exec line names the link
got = py("import defaultapps; defaultapps.write_webmail('gmail')", S / "scripts", XDG_DATA_HOME=str(D / "da"))
desk = D / "da/applications/sleepyshell-webmail-gmail.desktop"
text = desk.read_text() if desk.exists() else got
check(f"Exec=python3 {link}/scripts/defaultapps.py webmail gmail %u" in text, "defaultapps.py: the web mail Exec line names the link", text)
sys.exit(1 if fails else 0)
XDG_FOLDERS_PY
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
