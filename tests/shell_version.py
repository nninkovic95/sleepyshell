#!/usr/bin/env python3
"""The System tab's sleepyshell version: the release on Main, the Dev commit on Dev, and nothing when it is not known.

Runs a copy of scripts/sysinfo.py in made-up Shell folders. Needs git.

    python3 tests/shell_version.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SYSINFO = Path(__file__).resolve().parent.parent / "scripts" / "sysinfo.py"


class Version(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        # git alone: the script's other readings find no program, so none of the machine's is asked
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin" / "git").symlink_to(shutil.which("git"))
        self.env = {"PATH": str(self.tmp / "bin"), "HOME": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@localhost", "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@localhost", "GIT_COMMITTER_DATE": "2026-03-04T12:00:00+00:00"}
        self.shell = self.copy(self.tmp / "shell")

    def copy(self, folder):
        (folder / "scripts").mkdir(parents=True)
        shutil.copy(SYSINFO, folder / "scripts" / "sysinfo.py")
        return folder

    def git(self, *args, at=None):
        return subprocess.run(["git", "-C", str(at or self.shell), *args], env=self.env, check=True,
                              capture_output=True, text=True, timeout=30).stdout.strip()

    def repo(self, branch, at=None):
        """A repository on `branch` with one commit; returns its short hash."""
        self.git("init", "-q", "-b", branch, at=at)
        self.git("commit", "-q", "--allow-empty", "-m", "x", at=at)
        return self.git("rev-parse", "HEAD", at=at)[:7]

    def version(self, shell=None, **env):
        done = subprocess.run([sys.executable, "-I", str((shell or self.shell) / "scripts" / "sysinfo.py")],
                              env=self.env | env, check=True, capture_output=True, text=True, timeout=30)
        return json.loads(done.stdout)["sleepyshell"]

    def test_main_on_a_release_shows_it(self):
        self.repo("main")
        self.git("tag", "v0.9.0")
        self.git("tag", "-a", "-m", "x", "v0.10.0")
        self.git("tag", "zz-backup")
        self.assertEqual(self.version(), "v0.10.0")

    def test_a_release_checked_out_by_its_tag(self):
        self.repo("main")
        self.git("tag", "v1.2.3")
        self.git("checkout", "-q", "v1.2.3")
        self.assertEqual(self.version(), "v1.2.3")

    def test_main_after_a_release_does_not_claim_it(self):
        self.repo("main")
        self.git("tag", "v1.2.3")
        self.git("commit", "-q", "--allow-empty", "-m", "y")
        commit = self.git("rev-parse", "HEAD")[:7]
        self.assertEqual(self.version(), f"Unknown release (Main, commit {commit})")

    def test_dev_shows_the_commit_and_its_day(self):
        commit = self.repo("dev")
        self.git("tag", "v1.2.3")
        self.assertEqual(self.version(), f"Dev, commit {commit} of 2026-03-04")

    def test_another_branch_is_named(self):
        commit = self.repo("my-change")
        self.assertEqual(self.version(), f"Branch my-change, commit {commit}")

    def test_no_repository_is_unknown_also_inside_one(self):
        self.repo("main", at=self.tmp)
        self.git("tag", "v5.0.0", at=self.tmp)
        self.assertEqual(self.version(), "")
        (self.shell / ".git").mkdir()   # no repository either: git would go on to the folder above
        self.assertEqual(self.version(), "")

    def test_the_callers_git_variables_do_not_count(self):
        other = self.tmp / "other"
        other.mkdir()
        self.repo("main", at=other)
        self.git("tag", "v5.0.0", at=other)
        commit = self.repo("dev")
        self.assertEqual(self.version(GIT_DIR=str(other / ".git")), f"Dev, commit {commit} of 2026-03-04")


if __name__ == "__main__":
    unittest.main(verbosity=2)
