#!/usr/bin/env python3
"""tests/run.sh runs the tests it is given: by short name, by path, alone or repeated.

Runs a copy of tests/run.sh over three made-up tests in a throwaway folder.

    python3 tests/run_names.py
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parent / "run.sh"
QML = 'import QtTest\nTestCase {\n    name: "Toast"\n    function test_it() {\n        console.log("RAN toast_slots")\n    }\n}\n'


# plain lines, also when this test itself runs on GitHub, where run.sh prints colours
ENV = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "TEST_REPORT")}


class Names(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tests = Path(tmp.name, "tests")
        self.tests.mkdir()
        for name in ("run.sh", "_cases.py"):
            shutil.copy(RUN.parent / name, self.tests / name)
        for name in ("save_failure", "other"):
            (self.tests / f"{name}.py").write_text(f'print("RAN {name}")\n')
        (self.tests / "save_failure.qml").write_text("// a harness\n")
        (self.tests / "_module.py").write_text('print("RAN module")\n')
        (self.tests / "README.md").write_text("no test\n")
        (self.tests / "tst_toast_slots.qml").write_text(QML)

    def run_sh(self, *args):
        done = subprocess.run(["bash", str(self.tests / "run.sh"), *args], env=ENV, capture_output=True, text=True, timeout=60)
        out = done.stdout + done.stderr
        ran = sorted(name for name in ("save_failure", "toast_slots", "other", "module") if f"RAN {name}" in out)
        return done.returncode, ran, out

    def check(self, args, ran):
        code, got, out = self.run_sh(*args)
        self.assertEqual((code, got), (0, ran), out)
        return out

    def test_no_name_runs_everything(self):
        self.check([], ["other", "save_failure", "toast_slots"])

    def test_a_short_name_runs_that_test_only(self):
        self.check(["save_failure"], ["save_failure"])
        self.check(["toast_slots"], ["toast_slots"])
        self.check(["tst_toast_slots"], ["toast_slots"])

    def test_a_path_runs_that_test_only(self):
        self.check(["tests/save_failure.py"], ["save_failure"])
        self.check([str(self.tests / "tst_toast_slots.qml")], ["toast_slots"])

    def test_several_names(self):
        out = self.check(["save_failure", "toast_slots", "tests/save_failure.py"], ["save_failure", "toast_slots"])
        self.assertIn("all passed: 1 QML files, 1 Python tests", out)

    def test_a_name_that_fits_nothing_stops_before_any_test(self):
        for args in (["save_failure", "nothing"], ["_module"], ["tests/nothing.py"], ["--repeat", "2", "save_failure", "nothing"]):
            code, ran, out = self.run_sh(*args)
            self.assertEqual((code, ran), (1, []), out)
            self.assertIn(f"tests/run.sh: no test named {args[-1]}", out)

    def test_repeat_takes_short_names(self):
        out = self.check(["--repeat", "2", "save_failure", "toast_slots"], [])
        self.assertRegex(out, r"(?m)^✓ tests/save_failure.py +0 of 2 runs failed$")
        self.assertRegex(out, r"(?m)^✓ tests/tst_toast_slots.qml +0 of 2 runs failed$")

    def test_every_test_has_its_own_line_and_a_row_in_the_table(self):
        (self.tests / "other.py").write_text("raise SystemExit(1)\n")
        table = self.tests / "table.md"
        done = subprocess.run(["bash", str(self.tests / "run.sh")], capture_output=True, text=True, timeout=60,
                              env=ENV | {"TEST_REPORT": str(table)})
        self.assertEqual(done.returncode, 1, done.stdout)
        for mark, name in (("✓", "save_failure.py"), ("✗", "other.py"), ("✓", "tst_toast_slots.qml")):
            self.assertRegex(done.stdout, rf"(?m)^{mark} tests/{name} +\d+\.\d s$")
            self.assertRegex(table.read_text(), rf"(?m)^\| {mark} \| `tests/{name}` \| \d+\.\d s \|$")

    # what each kind of test file prints, and the lines that must come out of it
    KINDS = ("PASS   : qmltestrunner::Toast::initTestCase()\n"
             "PASS   : qmltestrunner::Toast::test_a()\n"
             "PASS   : qmltestrunner::Toast::test_b(two words)\n"
             "test_c (__main__.Names.test_c) ... ok\n"
             "test_d (__main__.Names.test_d) ... skipped 'no qs'\n"
             "PASS  the file /tmp/abc123/x is there\n"
             "THEMETEST ok   a step: with words\n"
             "lock_start: starts without flock: PASS\n"
             " ERROR quickshell.network: Network will not work.\n"
             "Ran 2 tests in 0.1s\n\nOK\n")
    SHOWN = ["✓ test_a", "✓ test_b (two words)", "✓ test_c", "- test_d", "✓ the file /tmp/…/x is there", "✓ a step: with words",
             "✓ lock_start: starts without flock"]

    def shown(self, out, name):
        """The lines under a file's own line."""
        after = out.split(f" tests/{name} ", 1)[1].splitlines()[1:]
        return [line.strip() for line in after[:next((i for i, x in enumerate(after) if not x.startswith("    ")), len(after))]]

    def test_every_single_test_is_shown(self):
        (self.tests / "other.py").write_text(f"print({self.KINDS!r})\n")
        for args in (["other"], ["--repeat", "3", "other"]):
            code, _, out = self.run_sh(*args)
            self.assertEqual(code, 0, out)
            self.assertEqual(self.shown(out, "other.py"), self.SHOWN)

    def test_a_single_test_that_failed_is_marked(self):
        (self.tests / "other.py").write_text("print('PASS  one')\nprint('FAIL  two')\nraise SystemExit(1)\n")
        self.assertEqual(self.shown(self.run_sh("other")[2], "other.py"), ["✓ one", "✗ two"])
        self.assertEqual(self.shown(self.run_sh("--repeat", "3", "other")[2], "other.py"),
                         ["✓ one", "✗ two   failed in 3 of 3 runs"])

    def test_repeat_leaves_out_paths_that_are_no_test(self):
        # what checks.yml hands over: every changed file below tests/
        out = self.check(["--repeat", "2", "tests/save_failure.qml", "tests/_module.py", "tests/README.md",
                          "tests/gone.py", "tests/gone.qml"], [])
        self.assertRegex(out, r"(?m)^✓ tests/save_failure.py +0 of 2 runs failed$")
        self.assertEqual(out.count("runs failed"), 1, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
