#!/usr/bin/env python3
"""The whole Installer, run as a person runs it: install.sh in a terminal of its own, every question answered by a key.

    python3 -I tests/installer_run.py

It works on a copy of the shell in a throwaway home, with stand-ins for pacman, sudo, makepkg, systemctl and the other
programs that change a system (tests/installer_security.py). Nothing is installed and no network is used.
"""
import fcntl
import hashlib
import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from installer_security import GIT, REPO, Box  # noqa: E402

UP, DOWN, RIGHT, HOME, END, PGUP, PGDN = "\x1b[A", "\x1bOB", "\x1b[C", "\x1b[H", "\x1b[F", "\x1b[5~", "\x1b[6~"
# a drawn screen that waits for a key; its title is in the first line
SCREEN = re.compile(r"installer: ([^\x1b]+?) *\x1b\[0m(?:(?!installer: ).)*?(?:Up/Down scroll|q closes|always installed\.)[^\x1b]*\x1b\[0m", re.S)
# a plain question that waits for a line
QUESTION = re.compile(r"== ([^\r\n]+?) ==\r?\n(?:(?!\n== ).)*?(?:\[(?:y/N|Y/n)\] |q quits: )", re.S)
PAGES = ("Stopped", "Cancelled", "Dry run", "Finished", "paru's build files")
AUR = "walker elephant elephant-clipboard paru"
FONTS = ("3270-Regular.ttf", "3270SemiCondensed-Regular.ttf", "3270Condensed-Regular.ttf")
# programs of this computer that the Installer looks for: the test decides which of them exist
HIDDEN = ("paru", "yay", "kitty", "foot", "alacritty", "wezterm", "ghostty", "konsole", "gnome-terminal", "xterm", "fc-list",
          "fc-cache", "matugen", "magick", "awww", "swww", "qs", "quickshell")

FAKES = {
    # $T/installed: one package per line
    "pacman": 'op=$1; shift; [ "${1:-}" != --needed ] || shift\n'
              'case $op in\n'
              '-T) r=0; for p; do grep -qxF -- "$p" "$T/installed" || { echo "$p"; r=127; }; done; exit $r ;;\n'
              '-Si) case " ' + AUR + ' " in *" $1 "*) exit 1 ;; esac ;;\n'
              '-Qq) cat "$T/installed" ;;\n'
              '-Qqm) case " ' + AUR + ' " in *" $1 "*) ;; *) exit 1 ;; esac ;;\n'
              '-S) printf "%s\\n" "$@" >>"$T/installed" ;;\n'
              'esac',
    "sudo": 'echo "sudo $*" >>"$T/calls"; [ ! -e "$T/no-sudo" ] || exit 1\ncase $1 in pacman | sh) exec "$@" ;; esac',
    "makepkg": 'cp "$T/paru" "$T/bin/paru"; echo paru >>"$T/installed"',
    "systemctl": 'case "$*" in\n'
                 '"--user is-enabled --quiet hyprpolkitagent.service") [ -e "$T/agent" ] ;;\n'
                 '*is-*) exit 1 ;;\n'
                 '*) echo "systemctl $*" >>"$T/calls" ;;\n'
                 'esac',
    "pgrep": 'case "$*" in *"^qs -c sleepyshell"*) [ -e "$T/started" ] ;; *) grep -qxF -- "$5" "$T/running" ;; esac',
    "qs": 'echo "$*" >"$T/started"',
    "matugen": "exit 1", "magick": "exit 1", "awww": "exit 1", "awww-daemon": 'echo daemon >>"$T/calls"',
    "foot": "exit 1",
}


class Installer(Box):
    def setUp(self):
        super().setUp()
        for name, body in FAKES.items():
            self.fake(name, body)
        (self.t / "bin/paru").unlink()
        for name in ("installed", "running"):
            (self.t / name).write_text("")
        paru = self.t / "paru"
        paru.write_text('#!/bin/sh\necho "paru $*" >>"$T/calls"; shift 2; printf "%s\\n" "$@" >>"$T/installed"\n')
        paru.chmod(0o755)
        tools = self.t / "tools"
        tools.mkdir()
        for f in os.listdir("/usr/bin"):
            if f not in HIDDEN:
                (tools / f).symlink_to(f"/usr/bin/{f}")
        self.tools = tools
        self.src = self.t / "src"
        shutil.copytree(REPO, self.src, ignore=shutil.ignore_patterns(".git", ".github", "tests", "docs", "sleepysettings.toml*"))
        # it keeps its functions, which install.py uses; run as a program it writes the palette
        theme = self.src / "scripts/theme.py"
        head, found, _ = theme.read_text().partition('if __name__ == "__main__":\n')
        self.assertTrue(found)
        theme.write_text(head + found + '    p = Path(os.environ["HOME"], ".local/state/quickshell/colors.json")\n'
                                        '    p.parent.mkdir(parents=True, exist_ok=True)\n    p.write_text("{}")\n')
        fonts = self.t / "fonts.zip"
        with zipfile.ZipFile(fonts, "w") as z:
            for name in FONTS:
                z.writestr(name, "font")
        self.home = self.t / "home"
        self.hypr = self.home / ".config/hypr"
        self.module = self.hypr / "modules/sleepyshell.lua"
        self.link = self.home / ".config/quickshell/sleepyshell"
        self.state = self.home / ".local/state/sleepyshell/install"
        self.env |= {"PATH": f"{self.t}/bin:{tools}", "TERM": "xterm-256color",
                     "SLEEPYSHELL_FONT_ZIP": str(fonts), "SLEEPYSHELL_FONT_SHA256": hashlib.sha256(fonts.read_bytes()).hexdigest()}
        self.env.pop("SLEEPYSHELL_SETTINGS")

    def install(self, answers, *args, other="y", at=None, **env):
        """Runs install.sh with a terminal. `answers`: title -> the keys for it, one per drawing of that screen; then
        `other` answers a question and Enter closes a page. `at`: title -> a function called when that screen is there.
        Gives the exit code, what was printed, and the titles in order."""
        plain = "--plain" in args
        waits = QUESTION if plain else SCREEN
        left = {title: list(keys) for title, keys in answers.items()}
        me, terminal = pty.openpty()
        fcntl.ioctl(terminal, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 100, 0, 0))
        p = subprocess.Popen(["bash", str(self.src / "install.sh"), *args], stdin=terminal, stdout=terminal, stderr=terminal,
                             env=self.env | env, cwd=self.t, start_new_session=True,
                             preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(terminal)
        out, seen, titles, end = b"", 0, [], time.monotonic() + 100
        while True:
            if not select.select([me], [], [], max(0, end - time.monotonic()))[0]:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                self.fail(f"nothing more came after {titles}:\n" + out.decode(errors="replace")[-3000:])
            try:
                data = os.read(me, 65536)
            except OSError:  # the terminal has no more programs
                break
            out += data
            text = out.decode(errors="replace")
            for m in waits.finditer(text, seen):
                seen, title = m.end(), m[1]
                if not titles or titles[-1] != title:
                    titles.append(title)
                    if at and title in at:
                        at[title](p)
                key = left[title].pop(0) if left.get(title) else "\r" if title in PAGES or title == "Pick the parts" else other
                os.write(me, (key.strip("\r") + "\n" if plain else key).encode())
        os.close(me)
        return p.wait(timeout=30), text, titles

    def record(self):
        """The Installer's own record: (kind, details...) of each line."""
        lines = (self.state / "manifest.tsv").read_text().splitlines()
        return [tuple(x.split("\t")[1:]) for x in lines if not x.startswith("#")]

    def report(self):
        return " ".join(next(self.state.glob("report-*.txt")).read_text().split())

    def changes(self):
        """The calls that change the system; asking git or systemctl for something does not."""
        return [c for c in (self.t / "calls").read_text().splitlines()
                if c.startswith(("sudo", "paru", "makepkg")) or re.search(r" (enable|disable|start|stop|restart) ", c)]

    def nothing_changed(self):
        self.assertFalse(self.state.exists())
        self.assertFalse(self.link.exists())
        self.assertFalse((self.src / "sleepysettings.toml").exists())
        self.assertEqual(self.changes(), [])


class Everything(Installer):
    """Yes to every question, on a computer that has files of its own in each place."""
    def setUp(self):
        super().setUp()
        self.link.mkdir(parents=True)
        (self.link / "mine").write_text("mine")
        (self.hypr / "hyprland.lua").write_text('hl.bind("SUPER + Q", hl.dsp.exec_cmd("x"))\n')
        self.module.parent.mkdir()
        self.module.write_text("-- mine\n")
        self.matugen = self.home / ".config/matugen/config.toml"
        self.matugen.parent.mkdir()
        self.matugen.write_text("[config]")
        (self.t / "running").write_text("waybar\nhyprpolkitagent\n")
        (self.t / "agent").touch()
        aur = self.t / "aur"
        aur.mkdir()
        (aur / "PKGBUILD").write_text("pkgname=paru-bin\n" + "# a line\n" * 60)
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "one"]):
            subprocess.run([GIT, "-c", "user.name=t", "-c", "user.email=t@t.invalid", *args], cwd=aur,
                           env=self.env | {"GIT_CONFIG_GLOBAL": "/dev/null"}, check=True)

    def installed(self, code, titles):
        self.assertEqual(code, 0, self.report())
        self.assertIn("Sleepy Shell is installed.", self.report())
        for title in ("AUR helper", "Shell folder", "Your file: sleepyshell.lua", "Your file: hyprland.lua",
                      "Your file: matugen config", "First theme run", "Password prompt", "Monitor brightness: i2c-dev",
                      "Service: hypridle.service", "Start the shell", "Summary"):
            self.assertIn(title, titles)
        # the files of the user are changed, and the old text is in a copy
        self.assertEqual(self.link.resolve(), self.src)
        self.assertEqual([p.read_text() for p in self.link.parent.glob("sleepyshell.bak-*/mine")], ["mine"])
        self.assertIn("sleepyshell", (self.hypr / "hyprland.lua").read_text())
        self.assertIn("SUPER + Q", (self.hypr / "hyprland.lua").read_text())
        self.assertNotIn("-- mine", self.module.read_text())
        self.assertTrue(self.matugen.read_text().startswith("[config]\n"))
        self.assertIn("colors.json", self.matugen.read_text())
        copies = [p.read_text() for p in (self.state / "backups").rglob("*") if p.is_file()]
        for old in ("-- mine\n", "[config]"):
            self.assertIn(old, copies)
        # what it made
        for f in FONTS:
            self.assertEqual((self.home / ".local/share/fonts" / f).read_text(), "font")
        self.assertIn('defaultTerminal = "foot"', (self.src / "sleepysettings.toml").read_text())
        self.assertIn("lock-session", (self.hypr / "hypridle.conf").read_text())
        self.assertEqual((self.t / "proc/i2c-dev.conf").read_text(), "i2c-dev\n")
        self.assertEqual((self.t / "started").read_text(), "-c sleepyshell -d\n")
        self.assertIn("systemctl --user disable --now hyprpolkitagent.service", self.calls("systemctl"))
        self.assertIn("sudo systemctl enable --now NetworkManager.service", self.calls("sudo"))
        self.assertIn("paru -S --needed walker elephant elephant-clipboard", self.calls("paru"))
        # the record names all of it
        record = self.record()
        for line in (("package", "quickshell", "explicit", "repo"), ("package", "walker", "explicit", "aur"),
                     ("link", str(self.link), str(self.src)), ("service", "user", "hypridle.service"),
                     ("service-disabled", "user", "hyprpolkitagent.service"),
                     ("created", str(self.src / "sleepysettings.toml")), ("root-created", str(self.t / "proc/i2c-dev.conf"))):
            self.assertIn(line, record)

    def test_with_the_drawn_screens(self):
        code, _, titles = self.install({
            "Welcome": ["\t", RIGHT, UP, DOWN, "\r"],
            "Pick the parts": [DOWN, " ", UP, END, HOME, "n", "a", "\r"],
            "paru's build files": ["j", "k", END, HOME, "q"],
            "Summary": [PGDN, PGUP, END, HOME, "\x1b[Z", "y"],
        })
        self.installed(code, titles)

    def test_with_plain_questions(self):
        code, _, titles = self.install({"Pick the parts": ["3 99 x", "n", "a", "\r"]}, "--plain", TERM="dumb")
        self.installed(code, titles)


class No(Installer):
    def test_no_to_every_question_installs_only_the_basics(self):
        (self.hypr / "hyprland.lua").write_text("")
        self.module.parent.mkdir()
        self.module.write_text("-- mine\n")
        (self.t / "running").write_text("hyprpolkitagent\n")
        matugen = self.home / ".config/matugen/config.toml"
        matugen.parent.mkdir()
        matugen.write_text("[config]\n")
        code, _, titles = self.install({"Welcome": ["y"], "Pick the parts": ["a", "\r"], "Summary": ["y"]}, other="n")
        self.assertEqual(code, 0, self.report())
        self.assertEqual((self.hypr / "hyprland.lua").read_text(), "")
        self.assertEqual(self.module.read_text(), "-- mine\n")
        self.assertEqual(matugen.read_text(), "[config]\n")
        self.assertIn("polkitAgent = false", (self.src / "sleepysettings.toml").read_text())
        self.assertFalse((self.t / "started").exists())
        self.assertEqual([c for c in self.changes() if not c.startswith("sudo pacman ")], [])
        for left in ("walker elephant", "hypridle.service is not enabled", "i2c-dev is not loaded", "is yours and was kept",
                     "template was not added", "qs -c sleepyshell -d", "will not lock by itself"):
            self.assertIn(left, self.report())

    def test_quitting_changes_nothing(self):
        for title, key in (("Welcome", "n"), ("Pick the parts", "q"), ("Pick the parts", "\x1b"), ("Summary", "q")):
            with self.subTest(title, key=key):
                code, _, titles = self.install({title: [key]})
                self.assertNotEqual(code, 0)
                self.assertEqual([t for t in titles if t != "Cancelled"][-1], title)
                self.nothing_changed()

    def test_quitting_with_plain_questions_changes_nothing(self):
        code, _, titles = self.install({"Pick the parts": ["q"]}, "--plain")
        self.assertEqual((code, titles[-1]), (1, "Pick the parts"))
        self.nothing_changed()

    def test_a_shell_folder_that_must_stay_stops_it(self):
        self.link.parent.mkdir()
        self.link.symlink_to("/nowhere")
        code, _, titles = self.install({"Shell folder": ["n"]})
        self.assertEqual((code, titles[-1]), (1, "Shell folder"))
        self.assertEqual(os.readlink(self.link), "/nowhere")
        self.assertFalse(self.state.exists())

    def test_a_dry_run_changes_nothing(self):
        code, out, titles = self.install({}, "--dry-run")
        self.assertEqual((code, titles[-1]), (0, "Dry run"))
        self.nothing_changed()


class SecondRun(Installer):
    def test_what_is_there_stays(self):
        self.assertEqual(self.install({"Pick the parts": ["n", "\r"]})[0], 0)
        self.t.joinpath("calls").write_text("")
        module, settings = self.module, self.src / "sleepysettings.toml"
        main = self.hypr / "hyprland.lua"
        settings.write_text(settings.read_text() + "# mine\n")
        before = [f.read_text() for f in (module, settings, main)]
        code, out, titles = self.install({"Pick the parts": ["n", "\r"]}, other="n", )
        self.assertNotIn("Your file: hyprland.lua", titles)
        self.assertNotIn("Start the shell", titles)
        self.assertEqual([f.read_text() for f in (module, settings, main)], before)


class OwnStart(Installer):
    def test_a_start_line_like_the_modules_own_counts(self):
        """One copied into the user's config: a second start of the shell would be a second bar."""
        line = "grep -q /wayland-wm@ /proc/self/cgroup && exec uwsm app -- qs -c sleepyshell; exec qs -c sleepyshell"
        (self.hypr / "hyprland.lua").write_text(f'hl.on("hyprland.start", function()\n    hl.exec_cmd("{line}")\nend)\n')
        self.assertEqual(self.install({"Pick the parts": ["n", "\r"]})[0], 0)
        self.assertNotIn("exec qs -c sleepyshell", self.module.read_text())


class MovedConfig(Installer):
    def test_the_lock_key_follows_xdg_config_home(self):
        moved = self.home / "my config"
        (moved / "hypr").mkdir(parents=True)
        (moved / "hypr" / "hyprland.lua").write_text("-- a config\n")
        self.assertEqual(self.install({"Pick the parts": ["n", "\r"]}, XDG_CONFIG_HOME=str(moved))[0], 0)
        module = (moved / "hypr" / "modules" / "sleepyshell.lua").read_text()
        self.assertIn(f"qs -n -p '{moved}/quickshell/sleepyshell/sleepylock.qml'", module)
        self.assertNotIn("~/.config", module)


class Failures(Installer):
    def test_without_quickshell_the_other_steps_are_left_out(self):
        (self.t / "no-sudo").touch()
        code, out, _ = self.install({"Pick the parts": ["n", "\r"]})
        self.assertNotEqual(code, 0)
        self.assertIn("Sleepy Shell cannot start yet", self.report())
        self.assertIn("pacman stopped", self.report())
        self.assertFalse(self.link.exists())
        self.assertFalse((self.src / "sleepysettings.toml").exists())

    def test_a_wrong_font_archive_is_not_used(self):
        code, _, _ = self.install({"Pick the parts": ["n", "\r"]}, SLEEPYSHELL_FONT_SHA256="0" * 64)
        self.assertNotEqual(code, 0)
        self.assertIn("is not the expected one", self.report())
        self.assertFalse((self.home / ".local/share/fonts").exists())

    def test_a_file_changed_after_the_question_is_kept(self):
        main = self.hypr / "hyprland.lua"
        code, _, _ = self.install({"Pick the parts": ["n", "\r"]}, at={"Summary": lambda _: main.write_text("-- newer\n")})
        self.assertNotEqual(code, 0)
        self.assertEqual(main.read_text(), "-- newer\n")
        self.assertIn("changed after you were asked", self.report())

    def test_a_shell_folder_changed_after_the_question_is_kept(self):
        code, _, _ = self.install({"Pick the parts": ["n", "\r"]}, at={"Summary": lambda _: self.link.mkdir(parents=True)})
        self.assertNotEqual(code, 0)
        self.assertTrue(self.link.is_dir() and not self.link.is_symlink())

    def test_stopping_it_leaves_the_terminal_as_it_was(self):
        code, out, _ = self.install({}, at={"Summary": lambda p: os.kill(p.pid, signal.SIGTERM)})
        self.assertEqual(code, 130)
        self.assertIn("Stopped. Nothing more was changed", out)
        self.nothing_changed()

    def test_a_matugen_config_with_a_mistake_is_left_alone(self):
        matugen = self.home / ".config/matugen/config.toml"
        matugen.parent.mkdir()
        matugen.write_text("[config\n")
        self.assertEqual(self.install({"Pick the parts": ["n", DOWN, " ", "\r"]})[0], 0)
        self.assertEqual(matugen.read_text(), "[config\n")
        self.assertIn("has a mistake", self.report())


class WithoutPython(Installer):
    def setUp(self):
        super().setUp()
        for f in self.tools.glob("python*"):
            f.unlink()

    def test_a_dry_run_stops_at_the_question(self):
        code, _, titles = self.install({}, "--dry-run")
        self.assertEqual((code, titles), (1, ["Welcome", "Python 3"]))
        self.nothing_changed()

    def test_it_stops_when_python_cannot_be_installed(self):
        (self.t / "no-sudo").touch()
        code, _, titles = self.install({})
        self.assertEqual((code, titles[-1]), (1, "Stopped"))
        self.assertEqual(self.calls("sudo"), ["sudo pacman -S --needed python"])


class Refused(Installer):
    """A system it is not made for: one plain sentence, and nothing is changed."""
    def refused(self, *why, args=(), code=1, **env):
        got, out, titles = self.install({}, *args, **env)
        self.assertEqual((got, titles), (code, []))
        for text in why:
            self.assertIn(text, " ".join(out.split()))
        self.nothing_changed()

    def test_another_distribution(self):
        (self.t / "os-release").write_text('ID=debian\nPRETTY_NAME="Debian 13"\n')
        self.refused("only on Arch Linux", "This system is Debian 13.")

    def test_no_hyprland_session(self):
        self.refused("No Hyprland session was found", HYPRLAND_INSTANCE_SIGNATURE="")

    def test_an_old_hyprland(self):
        self.fake("hyprctl", "echo '\"tag\": \"v0.41.2\",'")
        self.refused("This is Hyprland 0.41.2")

    def test_a_hyprland_without_a_version(self):
        self.fake("hyprctl", "exit 1")
        self.refused("version could not be read")

    def test_the_old_config_format(self):
        (self.hypr / "hyprland.lua").rename(self.hypr / "hyprland.conf")
        self.refused("Your config is still", "hyprland.conf")

    def test_no_config(self):
        (self.hypr / "hyprland.lua").unlink()
        self.refused("hyprland.lua was not found")

    def test_a_copy_without_the_shell(self):
        (self.src / "shell.qml").unlink()
        self.refused("must be run from inside its Sleepy Shell clone")

    def test_an_unknown_option(self):
        self.refused("unknown option --what", args=("--what",), code=2)

    def test_help(self):
        self.refused("--dry-run", args=("--help",), code=0)


del Box, Installer
if __name__ == "__main__":
    unittest.main(verbosity=2)
