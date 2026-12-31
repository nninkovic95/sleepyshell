#!/usr/bin/env python3
"""The workflows: actions pinned by commit, no language model, checks on every pull request, and a changed
test of any name is repeated.

    python3 -I tests/ci_workflows.py

Reads the workflow files as text (no YAML module).
"""
import os
import re
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


class Workflows(unittest.TestCase):
    def test_actions_are_pinned_by_commit(self):
        for f in WORKFLOWS.glob("*.yml"):
            for use in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", f.read_text(), re.M):
                self.assertRegex(use, r"@[0-9a-f]{40}$", f.name)

    def test_no_workflow_uses_a_language_model(self):
        for f in WORKFLOWS.iterdir():
            self.assertNotRegex(f.read_text(), r"(?i)claude|anthropic|openai|copilot|gemini|\bllm\b", f.name)

    def test_checks_run_on_a_stacked_pull_request_too(self):
        on = (WORKFLOWS / "checks.yml").read_text().split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual(on.split(), ["pull_request:"], "a filter leaves out a pull request into another branch")

    def test_a_changed_test_of_any_name_is_repeated(self):
        step = (WORKFLOWS / "checks.yml").read_text().split("- name: Changed tests, 40 times each\n", 1)[1]
        script = textwrap.dedent(re.split(r"(?m)^ {6}\S", step.split("        run: |\n", 1)[1])[0])
        with tempfile.TemporaryDirectory() as tmp:
            repo, bin_ = Path(tmp, "repo"), Path(tmp, "bin")
            (repo / "tests").mkdir(parents=True)
            bin_.mkdir()
            # in place of the other user: only what tests/run.sh would get
            (bin_ / "setpriv").write_text('#!/bin/bash\nwhile [ "$1" != tests/run.sh ]; do shift; done\nprintf "%s\\n" "$@"\n')
            (bin_ / "setpriv").chmod(0o755)
            env = {"PATH": f"{bin_}:{os.environ['PATH']}", "HOME": tmp, "RUNNER_TEMP": tmp, "GIT_CONFIG_NOSYSTEM": "1"}

            def run(*command):
                return subprocess.run(command, cwd=repo, env=env, check=True, capture_output=True, text=True, timeout=30).stdout

            commit = ("git", "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "--allow-empty", "-m", "x")
            run("git", "init", "-q")
            run(*commit)
            for name in ("plain.py", "größe.py", "two words.py"):
                (repo / "tests" / name).write_text("")
            run("git", "add", "-A")
            run(*commit)
            self.assertEqual(sorted(run("bash", "-e", "-c", script).splitlines()),
                             sorted(["tests/run.sh", "--repeat", "40", "tests/größe.py", "tests/plain.py", "tests/two words.py"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
