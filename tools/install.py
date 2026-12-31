#!/usr/bin/env -S python3 -I
"""The parts of install.sh that need more than bash: reading the user's config files and writing files safely.

  install.py plan [--theming] [--screenshots]
                                  what the installer would do with the user's files, as one JSON object (reads only)
  install.py write PATH --was SHA|none --backup-dir DIR
                                  write stdin to PATH (atomic; a symlink is written through to its target) only when
                                  PATH is still what the user was shown: SHA is the sha256 of its content then, "none"
                                  that it did not exist. An existing file is first copied into DIR (its path below DIR is
                                  its path below /). Prints {"ok", "path", "backup", "created", "message"}; exit 0 when ok,
                                  6 when PATH changed since it was shown (nothing written), 1 on any other refusal.
  install.py backup DIR PATH...   copy each PATH that exists into DIR the same way (for the files a theme run rewrites);
                                  prints {"ok", "backups": [{"path", "backup"}], "missing": [path]}
  install.py sha PATH             the sha256 of PATH's content, or "none" when it does not exist
  install.py notes PLAN           the sentences the final report gives for what plan found and left alone: programs the
                                  config starts that do the shell's jobs, keys that were already bound, a
                                  keybinds file that is not loaded

`plan` reads (never writes): the Hyprland Lua config through scripts/hyprconf.py discover (whether the installer's module
is loaded, which of its keys are already bound, what the config already starts; when it cannot be read, plan says so on
stderr and exits 1), the matugen config (whether it has a
template that writes the shell's colors.json, every output path a theme run would rewrite), and the shell's settings file
(the colours and keybinds paths). When the theme is wanted and the colours path is not a full path, plan says so on stderr
and exits 1. The module's text and the matugen lines are built here, so the installer shows exactly what it writes. Paths: the shell is this file's parent's parent; HOME and XDG_CONFIG_HOME as the session has them (an empty or
relative XDG_CONFIG_HOME counts as unset: scripts/xdgdirs.py).

Python standard library only.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tomllib
from pathlib import Path

# hyprconf.py and theme.py are loaded as modules; a --dry-run must leave no bytecode in the clone
sys.dont_write_bytecode = True

SHELL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SHELL / "scripts"))
import settingsfile  # noqa: E402
import theme  # noqa: E402  (how a theme run reads a path, and its cache file)
import userfile  # noqa: E402
import xdgdirs  # noqa: E402

HOME = Path.home()
CONFIG = xdgdirs.config_home()
HYPR = CONFIG / "hypr"
LINK = CONFIG / "quickshell" / "sleepyshell"
MODULE = HYPR / "modules" / "sleepyshell.lua"
MODULE_NAME = "modules.sleepyshell"
# where matugen and theme.py read it
MATUGEN = CONFIG / "matugen" / "config.toml"
MARK = "-- Sleepy Shell: written by its installer"
# the module's second line: the sha256 of everything after it, so an edit by hand is noticed
SUM = "-- sha256 of the rest: "

# programs that do a job the shell does itself: two of them fight over it (only reported, never stopped or removed)
CONFLICTS = {
    "waybar": "another bar", "hyprpanel": "another bar", "nwg-panel": "another bar", "ags": "another shell",
    "eww": "another bar", "quickshell": "another Quickshell config", "swaync": "another notification daemon",
    "mako": "another notification daemon", "dunst": "another notification daemon", "fnott": "another notification daemon",
    "hyprpolkitagent": "another polkit agent", "polkit-gnome-authentication-agent-1": "another polkit agent",
    "lxpolkit": "another polkit agent", "polkit-kde-authentication-agent-1": "another polkit agent",
    "lxqt-policykit-agent": "another polkit agent", "polkit-mate-authentication-agent-1": "another polkit agent",
    "xfce-polkit": "another polkit agent", "soteria": "another polkit agent",
    "hyprpaper": "another wallpaper program", "swaybg": "another wallpaper program",
}

# the keys the module binds: (mods, key, the line, what it does); one that is already bound is left out
# the lock screen's command: the short name, unless XDG_CONFIG_HOME has moved the folder it stands for
LOCK = "qs -n -p " + ("~/.config/quickshell/sleepyshell/sleepylock.qml" if CONFIG == Path.home() / ".config"
                      else shlex.quote(str(CONFIG / "quickshell" / "sleepyshell" / "sleepylock.qml")))
BINDS = [
    (["SUPER"], "ESCAPE", 'hl.bind("SUPER + ESCAPE", hl.dsp.event("sleepyshell:toggle:session"))', "the session menu"),
    ([], "Caps_Lock", 'hl.bind("Caps_Lock", hl.dsp.event("sleepyshell:capslock"), { non_consuming = true, ignore_mods = true, locked = true })',
     "the Caps Lock indicator (the key still reaches the app)"),
    (["SUPER"], "L", f'hl.bind("SUPER + L", hl.dsp.exec_cmd({json.dumps(LOCK, ensure_ascii=False)}), {{ locked = true }})',
     "the lock screen"),
    # the Bar takes the lid over from logind only when the first of these is there (services/PowerPolicy.qml)
    ([], "switch:on:Lid Switch", 'hl.bind("switch:on:Lid Switch", hl.dsp.event("sleepyshell:lid:closed"), { locked = true })',
     "closing a laptop's lid (what it does is in Sleepysettings, Power tab)"),
    ([], "switch:off:Lid Switch", 'hl.bind("switch:off:Lid Switch", hl.dsp.event("sleepyshell:lid:open"), { locked = true })',
     "opening a laptop's lid"),
]
# with the Screenshots part: Print takes a screenshot of an area (the shell previews Hyprshot's notifications)
SCREENSHOT_BIND = ([], "Print", 'hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m region"))', "a screenshot of an area (Hyprshot)")
# the Keybinds window's key lives in the Keybinds tab's own file, so the tab can change it later
KEYS_WINDOW = (["SUPER"], "slash", 'hl.bind("SUPER + slash", hl.dsp.event("sleepyshell:keybinds"))', "the Keybinds window")


def sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return "none"


def tilde(p):
    p = Path(p)
    try:
        return "~/" + str(p.relative_to(HOME))
    except ValueError:
        return str(p)


def discover():
    """hyprconf.py discover, as the shell itself reads the config. Stops the run when the config, or a file it loads,
    cannot be read: an empty answer would say that no key is bound and nothing is started."""
    import subprocess
    said = "Your Hyprland config could not be read, so the keys and programs in it are not known: "
    try:
        r = subprocess.run([sys.executable, "-I", "-B", str(SHELL / "scripts" / "hyprconf.py"), "discover", "--root", str(HYPR)],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        sys.exit(said + "reading it took longer than 60 seconds")
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        sys.exit(said + (r.stderr.strip().splitlines() or ["scripts/hyprconf.py gave no answer"])[-1])
    # line 0 is a whole file; a single keybind that is not understood has its line and is no reason to stop
    lost = [f"{u['file']} ({u['reason']})" for u in d.get("unreadable", []) if u["line"] == 0]
    if lost:
        sys.exit(said + ", ".join(lost))
    return d


def settings():
    """The settings file's values (the defaults when it does not parse: the theme and idle scripts then refuse to run)."""
    try:
        return settingsfile.read(SHELL / "sleepysettings.toml")
    except settingsfile.SettingsBroken:
        return settingsfile.DEFAULTS


def combo(mods, key):
    return (frozenset(m.upper() for m in mods), key.lower())


def plan(theming, screenshots=False):
    d = discover()
    st = settings()
    colors = theme.shell_path(st["pathColors"] or settingsfile.DEFAULTS["pathColors"])
    # matugen and theme.py would each take such a path from another folder; install.sh handles the paths as lines
    if theming and (not colors.is_absolute() or any(ord(c) < 32 or ord(c) == 127 for c in str(colors))):
        sys.exit(f"pathColors in your settings file is {str(colors)!r}, which is not a full path (one that starts with / or "
                 "~/), so it is not known which file the theme would rewrite. Correct it, or leave the theme part out.")
    # the default names ~/.config, and means the folder that Hyprland reads (Settings.placeOf)
    chosen = st["pathCustombinds"] not in ("", settingsfile.DEFAULTS["pathCustombinds"])
    binds_path = theme.shell_path(st["pathCustombinds"]) if chosen else HYPR / "modules" / "sleepybinds.lua"
    own = {str(MODULE.resolve()) if MODULE.exists() else str(MODULE)}
    files = [f for f in d.get("files", []) if not f.get("missing")]
    loaded = {str(Path(f["path"]).resolve()) for f in files}
    # files the user's own config loads (not only through the installer's module, which is rewritten from this plan)
    loaded_elsewhere = {str(Path(f["path"]).resolve()) for f in files if not f.get("from") or str(Path(f["from"]).resolve()) not in own}

    # what the config already starts, outside the installer's own module
    execs = [e for e in d.get("execs", []) if str(Path(e["file"]).resolve()) not in own]
    hyprconf = hyprconf_module()
    without_launcher = hyprconf.without_launcher
    commands = [(e, without_launcher(e.get("command", "").split())) for e in execs]
    def launched(*names):
        return [e for e, words in commands if words and os.path.basename(words[0]) in names]
    def is_shell(words):
        rest = [w for w in words[1:] if w not in ("-d", "--daemonize", "-n", "--no-duplicate")]
        return bool(words) and os.path.basename(words[0]) in ("qs", "quickshell") and rest in (["-c", "sleepyshell"], ["--config", "sleepyshell"])
    def parts(command):
        """The words of each command in a line, without where its output goes and the shell's own words."""
        for part in re.split(r"&&|\|\||[;&|]", re.sub(r"&?\d*>>?\s*&?\s*[^\s;&|]+", " ", command)):
            words = part.split()
            while words and words[0] in ("if", "then", "elif", "else", "while", "do", "!", "{", "("):
                words = words[1:]
            yield without_launcher([w for w in words if w not in ("}", ")")])
    # also in a line that chooses how to start it, as the module's own does (autostart): each command of the line counts
    shell_started = [e for e, _ in commands if any(map(is_shell, parts(e.get("command", ""))))]
    conflicts = []
    for e, words in commands:
        if not words:
            continue
        name = os.path.basename(words[0])
        if name in ("qs", "quickshell") and not is_shell(next(parts(e.get("command", "")))):
            conflicts.append({"name": " ".join(words), "why": "another Quickshell config", "file": e["file"], "line": e["line"]})
        elif name in CONFLICTS and name != "quickshell":
            conflicts.append({"name": name, "why": CONFLICTS[name], "file": e["file"], "line": e["line"]})

    # keys already bound outside the installer's module: those are left out of it
    bound = {}
    for b in d.get("binds", []):
        if str(Path(b["file"]).resolve()) in own:
            continue
        bound.setdefault(combo(b.get("mods", []), b.get("key", "")), b)
    # a bind without "on:" or "off:" fires both ways: the user's closing of the lid already does something
    both = bound.get(combo([], "switch:Lid Switch"))
    if both:
        bound.setdefault(combo([], "switch:on:Lid Switch"), both)
    # the "open" line only says that the lid opened, so it goes beside a bind of the user's: without it the shell
    # does not take the lid over
    if combo([], "switch:on:Lid Switch") not in bound:
        bound.pop(combo([], "switch:off:Lid Switch"), None)
    keys, taken = [], []
    for mods, key, line, what in BINDS + ([SCREENSHOT_BIND] if screenshots else []):
        hit = bound.get(combo(mods, key))
        event = line.split("hl.dsp.event(", 1)[1].split(")", 1)[0] if "hl.dsp.event(" in line else None
        if hit and (event and event in hit.get("raw", "") or "sleepylock.qml" in line and "sleepylock.qml" in hit.get("raw", "")
                    or "hyprshot" in line and "hyprshot" in hit.get("raw", "")):
            continue  # the user's config already binds this key to the same thing
        if hit:
            taken.append({"combo": " + ".join(mods + [key]), "what": what, "bind": line, "action": hit.get("action", ""),
                          "file": hit["file"], "line": hit["line"]})
        else:
            keys.append({"combo": " + ".join(mods + [key]), "what": what, "line": line})

    # the Keybinds tab's file: made with the Keybinds window's key when it does not exist yet
    # the name goes into Lua code: only one that the Keybinds tab's own rule allows (letters, digits, _ and -)
    require, binds_why = hyprconf.new_line_for(binds_path, HYPR, HYPR, "lua")
    binds_req = ".".join(binds_path.relative_to(HYPR).with_suffix("").parts) if require else None
    kw_hit = bound.get(combo(KEYS_WINDOW[0], KEYS_WINDOW[1]))
    # any key that already opens the Keybinds window (the Keybinds tab's own, or one of the user's) is enough
    kw_set = any('"sleepyshell:keybinds"' in b.get("raw", "") for b in d.get("binds", []))
    if kw_set:
        kw_hit = None
    # a new file gets the header the Keybinds tab writes, so the tab knows the file as its own
    header = hyprconf.BINDS_HEADER
    binds = {"path": str(binds_path), "exists": binds_path.exists(), "require": binds_req, "why": binds_why,
             "text": header + (KEYS_WINDOW[2] + "\n" if not kw_hit and not kw_set else ""),
             "loaded": str(binds_path.resolve()) in loaded_elsewhere if binds_path.exists() else False,
             "keysWindow": None if kw_hit or kw_set else {"combo": "SUPER + slash", "line": KEYS_WINDOW[2]},
             "keysWindowTaken": {"action": kw_hit.get("action", ""), "file": kw_hit["file"], "line": kw_hit["line"]} if kw_hit else None}

    wall = theming and not launched("awww-daemon", "swww-daemon")
    text = module_text(keys, start_shell=not shell_started, start_wallpaper=wall,
                       binds_require=binds_req if binds_req and not binds["loaded"] else None)
    # the same module without the Keybinds tab's require, for when that file could not be made
    text_no_binds = module_text(keys, start_shell=not shell_started, start_wallpaper=wall, binds_require=None)
    mod_exists = MODULE.exists() or MODULE.is_symlink()
    old = ""
    if mod_exists:
        try:
            old = MODULE.read_text(errors="replace")
        except OSError:
            old = ""
    module = {"path": str(MODULE), "exists": mod_exists, "ours": old.startswith(MARK), "intact": module_intact(old),
              "sha": sha(MODULE), "same": mod_exists and old == text, "text": text, "textNoBinds": text_no_binds,
              "keys": keys, "taken": taken, "startsShell": not shell_started, "startsWallpaper": wall}

    main = d.get("main") or str(HYPR / "hyprland.lua")
    # a require of the module counts even while the module file is missing (a config copied from another machine)
    required = any(str(Path(f["path"]).resolve()) == str(MODULE.resolve()) for f in d.get("files", []))
    hypr = {"main": main, "format": d.get("format", ""), "requireLine": f'require("{MODULE_NAME}")',
            "required": required, "mainSha": sha(main), "conflicts": conflicts,
            "startsHypridle": bool(launched("hypridle")),
            "shellStartedBy": [{"file": e["file"], "line": e["line"]} for e in shell_started]}

    return {"shell": str(SHELL), "link": str(LINK), "colors": str(colors), "hypr": hypr, "module": module,
            "binds": binds, "matugen": matugen_plan(colors, st["themePreset"]), "settings": settings_plan(),
            "themeCache": str(theme.LAST)}


def hyprconf_module():
    """scripts/hyprconf.py as a module: the installer shares its rules and its header with the Keybinds tab."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("hyprconf", SHELL / "scripts" / "hyprconf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def autostart(command):
    """The module's line for a program that starts with Hyprland. In a UWSM session a plain start runs inside Hyprland's
    own systemd unit, which UWSM advises against, so `uwsm app` gives the program its own; any other session starts it
    directly. The unit is read from the cgroup, because uwsm can be installed and not used."""
    return f'hl.exec_cmd("grep -q /wayland-wm@ /proc/self/cgroup && exec uwsm app -- {command}; exec {command}")'


def notes(plan_path):
    d = json.loads(Path(plan_path).read_text())
    out = []
    for c in d["hypr"]["conflicts"]:
        if c["why"] == "another polkit agent":
            continue  # asked about on its own, with the shell's prompt
        out.append(f"Your Hyprland config starts {c['name']} ({c['why']}) in {c['file']}, line {c['line']}. Sleepy Shell does "
                   "that job itself; remove that line so the two do not clash.")
    for t in d["module"]["taken"]:
        if t["combo"].startswith("switch:"):
            out.append(f"Your own bind on the lid switch ({t['file']} line {t['line']}) was kept, so Sleepy Shell leaves the "
                       f"lid to the system. To let it handle the lid, add this line to your config yourself: {t['bind']}")
            continue
        out.append(f"{t['combo']} is already bound ({t['action'] or 'your bind'}, {t['file']} line {t['line']}), so "
                   f"{t['what']} got no key. Change your bind, or add a key for it in your own config.")
    b = d["binds"]
    if not b["require"] and not b["loaded"]:
        out.append(f"The shell's module does not load your keybinds file {b['path']}: {b['why']}. Give it another name or "
                   "place (Sleepysettings, Config tab), or load it in your own config.")
    t = b["keysWindowTaken"]
    if t:
        out.append(f"SUPER + slash is already bound ({t['action'] or 'your bind'}), so the Keybinds window got no key. "
                   "Set one in Sleepysettings, Keybinds tab, Shell shortcuts.")
    return out


def module_intact(text):
    """Is text the installer's module exactly as it wrote it (its second line holds the sha256 of the rest)?"""
    lines = text.split("\n", 2)
    if len(lines) < 3 or not lines[0].startswith(MARK) or not lines[1].startswith(SUM):
        return False
    return lines[1][len(SUM):].split()[0:1] == [hashlib.sha256(lines[2].encode()).hexdigest()]


def module_text(keys, start_shell, start_wallpaper, binds_require):
    out = ["-- Running install.sh again rewrites this file while it is unchanged; an edited one is replaced only after a",
           "-- question, with a copy kept. Your own settings belong in your other files.",
           ""]
    if start_shell or start_wallpaper:
        out.append("hl.on(\"hyprland.start\", function()")
        if start_wallpaper:
            out.append("    " + autostart("awww-daemon") + " -- the wallpaper daemon; it brings back the last wallpaper")
        if start_shell:
            out.append("    " + autostart("qs -c sleepyshell") + " -- the bar, notifications and the polkit prompt")
        out += ["end)", ""]
    out += ["-- a lock screen that stopped while locked is taken over by a new one instead of leaving a red screen",
            "hl.config({ misc = { allow_session_lock_restore = true } })",
            "",
            "-- the settings, Keybinds and calendar windows float, centred; so does the terminal of Update now",
            'hl.window_rule({ name = "sleepyshell-settings-float", match = { class = "^org\\\\.quickshell$", title = "^Sleepysettings$" }, float = true, center = true })',
            'hl.window_rule({ name = "sleepyshell-keybinds-float", match = { class = "^org\\\\.quickshell$", title = "^Keybinds$" }, float = true, center = true })',
            'hl.window_rule({ name = "sleepyshell-calendar-float", match = { class = "^org\\\\.quickshell$", title = "^Calendar$" }, float = true, center = true })',
            'hl.window_rule({ name = "sleepyshell-update-float", match = { class = "^bar-update$" }, float = true, center = true, size = "monitor_w*0.45 monitor_h*0.55" })',
            "",
            "-- blur behind the islands and every popup of the shell (their surfaces are named sleepyshell...)",
            "if hl.layer_rule then",
            '    hl.layer_rule({ name = "sleepyshell-blur", match = { namespace = "^sleepyshell.*$" }, blur = true, blur_popups = true, ignore_alpha = 0.1 })',
            "end"]
    if keys:
        out += ["", "-- keys of the shell (a key your config already bound was left out)"]
        out += [k["line"] + " -- " + k["what"] for k in keys]
    if binds_require:
        out += ["", "-- the keybinds you add in Sleepysettings (Keybinds tab)", f'require("{binds_require}")']
    body = "\n".join(out) + "\n"
    return (MARK + " (install.sh). Loaded by one require line in hyprland.lua.\n"
            + SUM + hashlib.sha256(body.encode()).hexdigest() + "\n" + body)


def matugen_outputs(value):
    """The files one template's output_path names, as matugen reads it: a text or a list of texts, "~" as the home folder
    and any other relative path, "~NAME/" too, from the folder of the config file itself (a link is followed). Raises
    ValueError."""
    values = value if isinstance(value, list) else [value]
    for v in values:
        if not isinstance(v, str):
            raise ValueError("output_path is neither a text nor a list of texts")
        # install.sh handles the paths as lines
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            raise ValueError("output_path has a control character")
    folder = MATUGEN.resolve().parent
    return [folder / theme.shell_path(v) for v in values]


def matugen_plan(colors, preset=""):
    """Does matugen's config write the shell's colours, and which files would a theme run rewrite?"""
    out = {"path": str(MATUGEN), "exists": MATUGEN.exists(), "parses": True, "error": "", "hasColors": False,
           "name": "sleepyshell", "snippet": "", "outputs": [], "sha": sha(MATUGEN), "hooks": [], "preset": bool(preset)}
    conf = {}
    if MATUGEN.exists():
        try:
            conf = tomllib.loads(MATUGEN.read_text())
        except (OSError, ValueError) as e:
            out.update(parses=False, error=str(e))
            return out
    templates = conf.get("templates", {}) if isinstance(conf.get("templates", {}), dict) else {}
    outputs = []
    for name, t in templates.items():
        # commands of the user's own config that matugen runs around a template (named in the question)
        if isinstance(t, dict) and any("hook" in k for k in t):
            out["hooks"].append(name)
        if isinstance(t, dict) and "output_path" in t:
            try:
                paths = matugen_outputs(t["output_path"])
            except ValueError as e:
                out.update(parses=False, error=f"template {name}: {e}", hasColors=False, outputs=[])
                return out
            for p in paths:
                outputs.append(p)
                if p == colors or (p.exists() and colors.exists() and p.resolve() == colors.resolve()):
                    out["hasColors"] = True
    name = "sleepyshell"
    n = 2
    while name in templates:
        name = f"sleepyshell-{n}"
        n += 1
    out["name"] = name
    template = tilde(LINK / "templates" / "quickshell" / "colors.json")
    if not out["hasColors"]:
        out["snippet"] = ("\n# Sleepy Shell: the bar's colours, from the same palette as your other templates (added by its installer)\n"
                          f"[templates.{name}]\ninput_path = \"{template}\"\noutput_path = \"{tilde(colors)}\"\n")
        outputs.append(colors)
    seen = []
    for p in outputs:
        if p not in seen:
            seen.append(p)
    out["outputs"] = [{"path": str(p), "exists": p.exists()} for p in seen]
    return out


def settings_plan():
    toml = SHELL / "sleepysettings.toml"
    legacy = SHELL / "settings.json"
    return {"path": str(toml), "exists": toml.exists(), "legacy": legacy.exists(),
            "defaults": str(SHELL / "data" / "default-settings.toml")}


def backup_into(base, path):
    """Copy path (its target when it is a link) to base/<path below />; returns the copy's path."""
    path = Path(path)
    dest = Path(base) / str(path.absolute()).lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    copy, n = dest, 1
    while True:
        try:
            userfile.copy_new(path, copy)
            return copy
        except FileExistsError:
            copy = dest.with_name(f"{dest.name}.{n}")
            n += 1


def write(path, was, backup_dir, text):
    path = Path(path)
    real = Path(os.path.realpath(path))
    if path.is_symlink() and not real.exists():
        return {"ok": False, "path": str(path), "message": f"{path} is a link to a file that does not exist; nothing was written."}, 1
    now = sha(real)
    if now != was:
        return {"ok": False, "path": str(path), "message": f"{path} changed after it was shown; nothing was written."}, 6
    if real.exists() and not real.is_file():
        return {"ok": False, "path": str(path), "message": f"{path} is not a regular file; nothing was written."}, 1
    backup = None
    if real.exists():
        backup = str(backup_into(backup_dir, real))
    real.parent.mkdir(parents=True, exist_ok=True)
    try:
        userfile.replace(real, text)
    except BaseException as e:
        return {"ok": False, "path": str(path), "message": f"could not write {path}: {e}"}, 1
    return {"ok": True, "path": str(path), "backup": backup, "created": backup is None, "message": ""}, 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    cmd = argv[0]
    if cmd == "plan":
        print(json.dumps(plan("--theming" in argv[1:], "--screenshots" in argv[1:]), indent=1))
        return 0
    if cmd == "notes" and len(argv) == 2:
        for line in notes(argv[1]):
            print(line)
        return 0
    if cmd == "sha" and len(argv) == 2:
        print(sha(argv[1]))
        return 0
    if cmd == "write" and len(argv) == 6 and argv[2] == "--was" and argv[4] == "--backup-dir":
        res, code = write(argv[1], argv[3], argv[5], sys.stdin.read())
        print(json.dumps(res))
        return code
    if cmd == "backup" and len(argv) >= 2:
        done, missing = [], []
        for p in argv[2:]:
            if os.path.isfile(p):
                done.append({"path": p, "backup": str(backup_into(argv[1], os.path.realpath(p)))})
            else:
                missing.append(p)
        print(json.dumps({"ok": True, "backups": done, "missing": missing}))
        return 0
    print("install.py: unknown command; see --help", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
