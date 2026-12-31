#!/usr/bin/env python3
"""tests/run.sh does not call a run a pass that ran nothing or was killed, and names a test it would never run.

    python3 -I tests/run_script.py

Runs a copy of run.sh on made-up tests in a throwaway folder.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
# ends its own shell, the one that would note the result
KILLS = "import os, signal\nprint('a: ok', flush=True)\nos.kill(os.getppid(), signal.SIGKILL)\n"


class Run(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="runsh-")
        self.addCleanup(tmp.cleanup)
        self.tests = Path(tmp.name) / "tests"
        self.tests.mkdir()
        for name in ("run.sh", "_cases.py"):
            shutil.copy(TESTS / name, self.tests / name)

    def run_it(self, body, *args, github=False):
        (self.tests / "made.py").write_text(body)
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8"} | ({"GITHUB_ACTIONS": "true"} if github else {})
        return subprocess.run(["bash", str(self.tests / "run.sh"), *args, "made"], env=env, capture_output=True, text=True, timeout=60)

    def test_a_reported_test_passes(self):
        for args in ((), ("--repeat", "2")):
            out = self.run_it("print('a: ok')\n", *args)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_a_file_that_ran_nothing_fails(self):
        for body in ("pass\n", "import unittest\nunittest.main()\n"):
            for args in ((), ("--repeat", "2")):
                self.assertEqual(self.run_it(body, *args).returncode, 1)

    def test_all_skipped_fails_on_github_only(self):
        body = "print('SKIP a: no tool')\nprint('test_a (x) ... skipped')\n"
        self.assertEqual(self.run_it(body).returncode, 0)
        self.assertEqual(self.run_it(body, github=True).returncode, 1)

    def test_stderr_of_a_test_does_not_make_it_skipped(self):
        body = ("import sys, unittest\nclass T(unittest.TestCase):\n    def test_a(self): print('note', file=sys.stderr)\n"
                "    @unittest.skip('no tool')\n    def test_b(self): pass\nunittest.main(verbosity=2)\n")
        out = self.run_it(body, github=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_a_qml_file_without_a_test_fails(self):
        qml = "import QtTest\nTestCase {{ name: \"Made\"\n{} }}\n"
        file = self.tests / "tst_made.qml"
        for body, github, want in (("", False, 1), ("function test_a() {}", False, 0),
                                   ('function initTestCase() { skip("no") }\nfunction test_a() {}', False, 0),
                                   ('function initTestCase() { skip("no") }\nfunction test_a() {}', True, 1)):
            file.write_text(qml.format(body))
            env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8"} | ({"GITHUB_ACTIONS": "true"} if github else {})
            out = subprocess.run(["bash", str(self.tests / "run.sh"), "tst_made"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, want, body + out.stdout + out.stderr)

    def test_a_killed_run_is_no_pass(self):
        out = self.run_it(KILLS, "--repeat", "2")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)

    def test_a_test_in_a_subfolder_is_named(self):
        (self.tests / "more").mkdir()
        (self.tests / "more" / "hidden.py").write_text("")
        out = self.run_it("print('a: ok')\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("does not run", out.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
