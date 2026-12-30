#!/usr/bin/env python3
"""The workflows that hold a token: actions pinned by commit, no stranger starts the @claude job, and a failed
review says why without printing what the model wrote.

    python3 -I tests/ci_workflows.py

Reads the workflow files as text (no YAML module) and runs the review's "Say why" step with made-up result files.
"""
import json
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

    def test_claude_starts_only_for_the_project_members(self):
        text = (WORKFLOWS / "claude.yml").read_text()
        condition = " ".join(text.split("    if: |\n", 1)[1].split("    runs-on:", 1)[0].split())
        self.assertTrue(condition.startswith(
            'contains(fromJSON(\'["OWNER","MEMBER","COLLABORATOR"]\'), github.event.comment.author_association || '
            "github.event.review.author_association || github.event.issue.author_association) && ("), condition)

    def why(self, messages):
        text = (WORKFLOWS / "claude-code-review.yml").read_text()
        step = text.split("- name: Say why Claude did not answer\n", 1)[1].split("        run: |\n", 1)[1]
        script = textwrap.dedent(step.split("\n      # ", 1)[0])
        with tempfile.TemporaryDirectory() as tmp:
            if messages is not None:
                Path(tmp, "claude-execution-output.json").write_text(json.dumps(messages))
            return subprocess.run(["bash", "-euo", "pipefail", "-c", script], capture_output=True, text=True,
                                  env={**os.environ, "RUNNER_TEMP": tmp}, check=True, timeout=60).stdout

    def test_a_changed_test_of_any_name_is_repeated(self):
        step = (WORKFLOWS / "checks.yml").read_text().split("- name: Changed tests, 40 times each\n", 1)[1]
        script = textwrap.dedent(step.split("        run: |\n", 1)[1])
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

    def test_refused_run_says_why_on_one_line_without_the_token(self):
        out = self.why([{"type": "result", "subtype": "success", "total_cost_usd": 0,
                         "result": "API Error: 401 sk-ant-oat01-AbC_def\n::error::x"}])
        self.assertIn("API Error: 401", out)
        self.assertNotIn("AbC_def", out)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertTrue(out.startswith("Reason: "))

    def test_text_of_the_model_is_not_printed(self):
        out = self.why([{"type": "result", "total_cost_usd": 0.2, "result": "file content"}])
        self.assertNotIn("file content", out)

    def test_no_result_file(self):
        self.assertIn("No result was written", self.why(None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
