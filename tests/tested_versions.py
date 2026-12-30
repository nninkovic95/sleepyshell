#!/usr/bin/env python3
"""The running Hyprland and Quickshell versions beside the tested ones, and whether the running one is newer.

Runs `scripts/sysinfo.py versions` from a copy, with stand-ins for hyprctl and for the running Quickshell.

    python3 tests/tested_versions.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Versions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for name in ("scripts/sysinfo.py", "data/tested-versions.json"):
            (self.tmp / name).parent.mkdir(exist_ok=True)
            shutil.copy(ROOT / name, self.tmp / name)

    def program(self, path, says):
        """A stand-in at `path` that prints `says` and leaves a mark that it ran."""
        path = self.tmp / path
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"#!/bin/sh\n: >\"$0.ran\"\necho '{says}'\n")
        path.chmod(0o755)
        return path

    def versions(self, hyprland, *running):
        if hyprland:
            self.program("bin/hyprctl", json.dumps({"version": hyprland}))
        done = subprocess.run([sys.executable, "-I", str(self.tmp / "scripts" / "sysinfo.py"), "versions", *map(str, running)],
                              env={"PATH": str(self.tmp / "bin")}, check=True, capture_output=True, text=True, timeout=30)
        return json.loads(done.stdout)

    def quickshell(self, version, folder="qs"):
        return self.program(f"{folder}/quickshell", f"Quickshell {version} (revision abc, distributed by someone)")

    def test_the_tested_versions_are_not_newer(self):
        self.assertEqual(self.versions("0.57.2", self.quickshell("0.3.2")), {
            "hyprland": {"running": "0.57.2", "tested": "0.57", "newer": False},
            "quickshell": {"running": "0.3.2", "tested": "0.3", "newer": False}})

    def test_newer_versions_are_told(self):
        got = self.versions("0.100.0", self.quickshell("0.4.0"))
        self.assertEqual((got["hyprland"]["newer"], got["quickshell"]["newer"]), (True, True))

    def test_older_versions_are_not(self):
        got = self.versions("0.56.2", self.quickshell("0.2.1"))
        self.assertEqual((got["hyprland"]["newer"], got["quickshell"]["newer"]), (False, False))

    def test_no_answer_is_unknown(self):
        got = self.versions("", self.tmp / "gone")
        self.assertEqual(got["hyprland"], {"running": "", "tested": "0.57", "newer": False})
        self.assertEqual(got["quickshell"], {"running": "", "tested": "0.3", "newer": False})

    def test_the_first_program_that_is_there_counts(self):
        # the Shell that started the window ended meanwhile
        got = self.versions("", self.tmp / "gone", self.quickshell("0.3.1"), self.quickshell("0.9.0", "other"))
        self.assertEqual(got["quickshell"]["running"], "0.3.1")

    def test_a_replaced_program_still_counts(self):
        # /proc/<pid>/exe of a program whose package was updated points at a "(deleted)" file
        link = self.tmp / "exe"
        link.symlink_to(self.program("old/quickshell (deleted)", "Quickshell 0.3.0 (revision abc)"))
        self.assertEqual(self.versions("", link)["quickshell"]["running"], "0.3.0")

    def test_another_program_is_never_started(self):
        # the number of an ended Shell can belong to any program by now
        other = self.program("qs/editor", "Quickshell 9.9.9")
        self.assertEqual(self.versions("", other)["quickshell"]["running"], "")
        self.assertFalse(Path(f"{other}.ran").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
