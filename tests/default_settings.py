#!/usr/bin/env python3
"""tools/default-settings.sh renders the settings file the installer ships, and --check says when it is out of date.

    python3 -I tests/default_settings.py

Runs the script with --out or a copy of the tree, never writing the shipped data/default-settings.toml. Quickshell runs
offscreen with a throwaway home, XDG, runtime and temporary folder, no display and no bus. Needs qs.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "default-settings.sh"
SHIPPED = ROOT / "data" / "default-settings.toml"
# what the script itself starts; sh is for the Shell's look for missing programs
TOOLS = ("bash", "sh", "readlink", "dirname", "mktemp", "rm", "tar", "cp", "timeout", "tail", "sed", "cmp", "diff",
         "head", "mkdir")


class DefaultSettings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="defaultsettings-")
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        # no other program is found, so the Shell sees a machine with almost everything missing
        for name in TOOLS:
            (self.bin / name).symlink_to(shutil.which(name))
        self.env = {"PATH": str(self.bin), "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
                    "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={self.tmp}/no-bus",
                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/.config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data"), ("TMPDIR", "scratch")):
            (self.tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            self.env[var] = str(self.tmp / name)

    def qs(self, script=None):
        """Put the real qs on PATH, or a stand-in."""
        if script is None:
            (self.bin / "qs").symlink_to(shutil.which("qs"))
        else:
            (self.bin / "qs").write_text("#!/bin/sh\n" + script + "\n")
            (self.bin / "qs").chmod(0o755)

    def run_script(self, *args):
        done = subprocess.run([str(SCRIPT), *map(str, args)], cwd=self.tmp, env=self.env, capture_output=True, text=True,
                              timeout=90)
        self.assertEqual(list((self.tmp / "scratch").iterdir()), [], "the scratch copy was left behind")
        return done

    def stale(self):
        out = self.tmp / "stale.toml"
        out.write_text("workspaces = 7\n")
        return out

    def test_shipped_file_is_up_to_date(self):
        self.qs()
        before = SHIPPED.read_bytes(), SHIPPED.stat().st_mtime_ns
        done = self.run_script("--check")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, f"default-settings: {SHIPPED} is up to date\n")
        self.assertEqual((SHIPPED.read_bytes(), SHIPPED.stat().st_mtime_ns), before)

    def test_check_of_an_old_file(self):
        self.qs()
        out = self.stale()
        done = self.run_script("--check", "--out", out)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn(f"{out} is out of date", done.stderr)
        self.assertIn("\n-workspaces = 7\n", done.stderr)
        self.assertEqual(out.read_text(), "workspaces = 7\n")

    def test_tree_with_its_own_settings_gives_the_defaults(self):
        self.qs()
        tree = self.tmp / "tree"
        shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(".git", "tests", "docs", "gallery", "__pycache__"))
        changed = SHIPPED.read_text().replace("\nworkspaces = 5\n", "\nworkspaces = 7\n")
        self.assertNotEqual(changed, SHIPPED.read_text())
        (tree / "sleepysettings.toml").write_text(changed)
        (tree / "data" / "default-settings.toml").write_text("old\n")
        done = self.run_script("--tree", tree)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, f"default-settings: wrote {tree}/data/default-settings.toml\n")
        # also no notes about the programs this run has not got
        self.assertEqual((tree / "data" / "default-settings.toml").read_text(), SHIPPED.read_text())

    def test_out_in_a_new_folder(self):
        self.qs()
        out = self.tmp / "new" / "folder" / "settings.toml"
        done = self.run_script("--out", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(out.read_text(), SHIPPED.read_text())

    def failed_render(self, qs, why):
        self.qs(qs)
        out = self.stale()
        for args in (("--out", out), ("--check", "--out", out)):
            done = self.run_script(*args)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertIn(why, done.stderr)
            # the log of the run is shown
            self.assertIn("the stand-in's own words", done.stderr)
            self.assertEqual(out.read_text(), "workspaces = 7\n")

    def test_qs_fails(self):
        # it wrote something before it failed: that is not used
        self.failed_render('echo "the stand-in\'s own words" >&2\necho half >"$DEFAULTS_OUT"\nexit 1',
                           "rendering failed")

    def test_qs_renders_nothing(self):
        self.failed_render('echo "the stand-in\'s own words"\n: >"$DEFAULTS_OUT"', "nothing was rendered")

    def test_no_qs(self):
        out = self.stale()
        done = self.run_script("--out", out)
        self.assertEqual((done.returncode, done.stderr), (1, "default-settings: qs (Quickshell) is not installed\n"))
        self.assertEqual(out.read_text(), "workspaces = 7\n")

    def test_unknown_option(self):
        self.qs("exit 1")
        out = self.stale()
        done = self.run_script("--out", out, "--chek")
        self.assertEqual((done.returncode, done.stderr), (2, "default-settings: unknown option --chek\n"))
        self.assertEqual(out.read_text(), "workspaces = 7\n")

    def test_help(self):
        for flag in ("-h", "--help"):
            done = self.run_script(flag)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertTrue(done.stdout.startswith("default-settings.sh: the settings file the installer ships"))
            self.assertIn("\n  tools/default-settings.sh [--check] [--tree TREE] [--out FILE]\n", done.stdout)
            self.assertIn("it reads nothing of the user's.\n", done.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
