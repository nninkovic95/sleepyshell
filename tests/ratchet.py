#!/usr/bin/env python3
"""The linter ratchet looks at every tracked QML, Python and shell file, whatever its name is, and refuses what it cannot
open.

    python3 -I tests/ratchet.py

Runs .github/scripts/ratchet.py in a throwaway git repository. Needs git, qmllint and shellcheck.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RATCHET = Path(__file__).resolve().parent.parent / ".github" / "scripts" / "ratchet.py"
HEAD = "# shellcheck counted\n"
GOOD = {"a.qml": "import QtQuick\nItem { }\n", "a.py": "x = 1\n", "a.sh": "#!/bin/sh\ntrue\n"}
# one finding or one syntax error each
BAD = {".qml": "import QtQuick\nItem { x: nowhere }\n", ".py": "x = (\n", ".sh": "#!/bin/sh\necho $1\n"}
NAMES = ("plain", "carriage\rreturn", "line\nfeed", "tab\t", " space ", "-option", "@file", "caf\u00e9", "per%20cent#?")


class Ratchet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ratchet-test-")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        (self.repo / ".github").mkdir(parents=True)
        # the ratchet's own temporary folder is made here, so the test decides what lies above it
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env |= {"TMPDIR": tmp.name, "HOME": tmp.name, "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C.UTF-8"}
        self.git("init", "-q")
        self.write(".github/ratchet.txt", HEAD)
        for name, text in GOOD.items():
            self.write(name, text)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "x")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True, timeout=30)

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def ratchet(self, *args):
        r = subprocess.run([sys.executable, "-I", "-B", str(RATCHET), *args], cwd=self.repo, env=self.env,
                           capture_output=True, timeout=60)
        return r.returncode, (r.stdout + r.stderr).decode(errors="replace")

    def refused(self, *words):
        """Both modes refuse the staged change and name every one of words."""
        for mode in ((), ("--staged",)):
            code, out = self.ratchet(*mode)
            self.assertEqual(code, 1, f"{mode}: {out}")
            self.assertNotIn("Traceback", out)
            for word in words:
                self.assertIn(word, out, mode)

    def test_good_files_pass(self):
        self.write("b.qml", GOOD["a.qml"])
        self.git("add", "-A")
        self.assertEqual(self.ratchet(), (0, "ratchet: 2 QML, 1 Python and 1 shell files, nothing new\n"))
        self.assertEqual(self.ratchet("--staged")[0], 0)

    def test_every_name_is_checked(self):
        for name in NAMES:
            for ext, text in BAD.items():
                with self.subTest(name + ext):
                    self.write(name + ext, text)
                    self.git("add", "-A")
                    try:
                        self.refused({".qml": "unqualified", ".py": "never closed", ".sh": "SC2086"}[ext])
                    finally:
                        self.git("rm", "-qf", "--", name + ext)

    def test_name_cannot_hide_its_line(self):
        self.write("a\r\x1b[2K.py", BAD[".py"])
        self.git("add", "-A")
        self.refused("a??[2K.py")

    def test_held_findings_pass_and_one_more_does_not(self):
        self.write(".github/ratchet.txt", HEAD + "1 unqualified b.qml\n")
        self.write("b.qml", BAD[".qml"])
        self.git("add", "-A")
        self.assertEqual(self.ratchet()[0], 0)
        self.write("b.qml", BAD[".qml"].replace("}", "; y: nowhere }"))
        self.git("add", "-A")
        self.refused("2 x unqualified, 1 allowed")

    def test_missing_file_is_an_error(self):
        for name in GOOD:
            with self.subTest(name):
                (self.repo / name).unlink()
                code, out = self.ratchet()
                self.git("checkout", "-q", "--", name)
                self.assertEqual(code, 1, out)
                self.assertIn(f"{name}: tracked, but no file is there", out)

    def test_link_to_nothing_and_submodule_are_errors(self):
        (self.repo / "gone.qml").symlink_to("nowhere")
        self.git("add", "-A")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'a' * 40},sub")
        self.refused("gone.qml: tracked, but no file is there", "sub: tracked, but no file is there")

    def test_links_to_something_pass(self):
        (self.repo / "folder").mkdir()
        self.write("folder/b.py", GOOD["a.py"])
        (self.repo / "link").symlink_to("folder")
        (self.repo / "link.py").symlink_to("a.py")
        self.git("add", "-A")
        for mode in ((), ("--staged",)):
            self.assertEqual(self.ratchet(*mode)[0], 0)

    @unittest.skipIf(os.geteuid() == 0, "root can open every file")
    def test_file_that_cannot_be_opened_is_an_error(self):
        for name in GOOD:
            with self.subTest(name):
                (self.repo / name).chmod(0)
                code, out = self.ratchet()
                (self.repo / name).chmod(0o644)
                self.assertEqual(code, 1, out)
                self.assertIn("Permission denied", out)
                self.assertNotIn("Traceback", out)

    def test_settings_file_above_switches_nothing_off(self):
        self.write("b.qml", BAD[".qml"])
        self.git("add", "-A")
        (self.repo.parent / ".qmllint.ini").write_text("[Warnings]\nUnqualifiedAccess=disable\n")
        self.refused("1 x unqualified")


if __name__ == "__main__":
    unittest.main(verbosity=2)
