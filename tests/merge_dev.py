#!/usr/bin/env python3
"""tools/merge-dev.sh: main gets dev without the dev-only paths, and a refused run changes no branch.

    python3 -I tests/merge_dev.py

Each case runs the script in a throwaway repository whose origin is a bare repository beside it. Git gets a clean
environment and may only use local repositories. Needs bash and git.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "merge-dev.sh"

MANIFEST = "# a comment\nprivate/\nlab   # a folder without a slash\n*.local\n"
# what main starts with, and what dev has on top of it
SHARED = {".github/dev-only": MANIFEST, "app.txt": "one\ntwo\nthree\n", "old.txt": "old\n"}
DEV_ONLY = {"private/a note.txt": "secret\n", "lab/try.sh": "try\n", "me.local": "mine\n"}


class MergeDev(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.TemporaryDirectory(prefix="merge-dev-")
        cls.addClassCleanup(cls.template.cleanup)
        cls.use(Path(cls.template.name))
        cls.run_git("init", "-q", "--bare", "--template=", "-b", "main", "origin.git", cwd=cls.tmp)
        cls.run_git("init", "-q", "--template=", "-b", "main", "repo", cwd=cls.tmp)
        cls.run_git("remote", "add", "origin", "../origin.git")
        (cls.repo / ".github" / "scripts").mkdir(parents=True)
        for name in ("devonly.sh", "guard.sh"):
            shutil.copy(ROOT / ".github" / "scripts" / name, cls.repo / ".github" / "scripts" / name)
        cls.commit(SHARED)
        cls.run_git("switch", "-q", "-c", "dev")
        cls.commit(DEV_ONLY | {"app.txt": "one\ntwo\nthree\nfour\n", "new.txt": "new\n", "old.txt": None})
        cls.run_git("push", "-q", "origin", "main", "dev")

    @classmethod
    def use(cls, tmp):
        cls.tmp, cls.repo = tmp, tmp / "repo"
        cls.repo.mkdir(exist_ok=True)
        (tmp / "tmp").mkdir(exist_ok=True)
        cls.env = {"PATH": os.environ["PATH"], "HOME": str(tmp), "TMPDIR": str(tmp / "tmp"), "LC_ALL": "C",
                   "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_ALLOW_PROTOCOL": "file",
                   "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.invalid",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.invalid"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="merge-dev-")
        self.addCleanup(folder.cleanup)
        shutil.copytree(self.template.name, folder.name, dirs_exist_ok=True)
        self.use(Path(folder.name))

    # helpers

    @classmethod
    def run_git(cls, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or cls.repo, env=cls.env, check=True, capture_output=True,
                              text=True, timeout=30).stdout.strip()

    @classmethod
    def commit(cls, files):
        """Commits on the checked-out branch: {path: content}, None removes the file."""
        for name, content in files.items():
            path = cls.repo / name
            if content is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
        cls.run_git("add", "-A")
        cls.run_git("commit", "-q", "-m", "change")
        return cls.run_git("rev-parse", "HEAD")

    def on_main(self, files):
        """A commit made directly on main; dev is checked out again afterwards."""
        self.run_git("switch", "-q", "main")
        sha = self.commit(files)
        self.run_git("switch", "-q", "dev")
        return sha

    def merge(self, *args, status=0):
        run = subprocess.run(["bash", str(SCRIPT), *args], cwd=self.repo, env=self.env, capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(run.returncode, status, run.stdout + run.stderr)
        self.assertEqual(list((self.tmp / "tmp").iterdir()), [], "a temporary folder was left behind")
        return run.stdout + run.stderr

    def sha(self, ref):
        return self.run_git("rev-parse", ref)

    def parents(self, ref):
        return self.run_git("show", "-s", "--format=%P", ref).split()

    def files(self, ref):
        names = self.run_git("ls-tree", "-r", "-z", "--name-only", ref).split("\0")
        return {n: self.run_git("show", f"{ref}:{n}") + "\n" for n in names if n and not n.startswith(".github/scripts/")}

    def state(self):
        """Every branch here and on origin, the checked-out branch and the working tree."""
        heads = ("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
        return (self.run_git(*heads), self.run_git(*heads, cwd=self.tmp / "origin.git"),
                self.run_git("symbolic-ref", "HEAD"), self.run_git("status", "--porcelain"), self.run_git("diff", "HEAD"))

    def refused(self, message, *args, status=1):
        before = self.state()
        out = self.merge(*args, status=status)
        self.assertIn(message, out)
        self.assertEqual(self.state(), before)
        return out

    def assert_clean_on_dev(self):
        self.assertEqual(self.run_git("symbolic-ref", "--short", "HEAD"), "dev")
        self.assertEqual(self.run_git("status", "--porcelain"), "")

    # arguments and refusals

    def test_help_and_unknown_option(self):
        out = self.merge("--help")
        self.assertIn("tools/merge-dev.sh [--dry-run] [--push] [--no-fetch]", out)
        self.assertIn("GitHub refuses this script's --push.", out)
        self.assertNotIn("set -euo", out)
        self.refused("unknown option --force", "--force", status=2)

    def test_refuses_off_dev(self):
        self.run_git("switch", "-q", "main")
        self.refused("check out dev first")
        self.run_git("switch", "-q", "--detach", "dev")
        before = self.sha("main")
        self.assertIn("check out dev first", self.merge(status=1))
        self.assertEqual(self.sha("main"), before)

    def test_refuses_uncommitted_changes(self):
        (self.repo / "app.txt").write_text("edited\n")
        self.refused("commit or stash")
        self.run_git("add", "app.txt")
        self.refused("commit or stash")

    def test_refuses_without_main(self):
        self.run_git("branch", "-q", "-m", "main", "other")
        self.refused("no local main branch")

    def test_refuses_without_the_list(self):
        self.on_main({".github/dev-only": None})
        self.commit({".github/dev-only": None})
        self.refused("no dev-only manifest")

    def test_refuses_a_branch_behind_origin_and_no_fetch_skips_the_look(self):
        for branch in ("main", "dev"):
            with self.subTest(branch):
                # someone else's commit on origin, which this repository has not fetched
                bare = self.tmp / "origin.git"
                old = self.run_git("rev-parse", branch, cwd=bare)
                new = self.run_git("commit-tree", f"{old}^{{tree}}", "-p", old, "-m", "elsewhere", cwd=bare)
                self.run_git("update-ref", f"refs/heads/{branch}", new, cwd=bare)
                self.merge("--no-fetch", "--dry-run")
                self.assertEqual(self.sha(f"origin/{branch}"), old)
                self.refused(f"{branch} is behind or has diverged from origin/{branch}")
                self.run_git("update-ref", f"refs/heads/{branch}", old, cwd=bare)
                self.run_git("fetch", "-q", "origin")

    def test_a_guard_that_fails_stops_the_merge(self):
        self.on_main({"hotfix.txt": "fix\n"})  # so a back-sync is pending too
        self.commit({".github/scripts/guard.sh": "echo guard says no >&2\nexit 1\n"})
        self.refused("guard says no")

    def test_unrelated_histories_stop(self):
        self.run_git("remote", "remove", "origin")
        lone = self.run_git("commit-tree", "dev^{tree}", "-m", "lone")
        self.run_git("update-ref", "refs/heads/main", lone)
        self.refused("git merge-tree failed", "--no-fetch")

    # merges

    def test_merge(self):
        main, dev = self.sha("main"), self.sha("dev")
        out = self.merge()
        self.assertIn("holds no dev-only paths", out)
        self.assertEqual(self.files("main"), {".github/dev-only": MANIFEST, "app.txt": "one\ntwo\nthree\nfour\n",
                                              "new.txt": "new\n"})
        self.assertEqual(self.parents("main"), [main, dev])
        self.assertEqual(self.sha("dev"), dev)
        self.assert_clean_on_dev()
        # origin is left alone without --push
        self.assertEqual(self.run_git("rev-parse", "main", cwd=self.tmp / "origin.git"), main)

        merged = self.sha("main")
        self.assertIn("nothing to merge", self.merge())
        self.assertEqual((self.sha("main"), self.sha("dev")), (merged, dev))

        # the next merge needs no back-sync for the merge commit that is only on main
        dev = self.commit({"new.txt": "newer\n"})
        self.merge()
        self.assertEqual(self.sha("dev"), dev)
        self.assertEqual(self.parents("main"), [merged, dev])
        self.assertEqual(self.files("main")["new.txt"], "newer\n")

    def test_an_entry_that_only_mains_list_has_still_counts(self):
        self.commit({".github/dev-only": "private/\n*.local\n"})
        self.merge()
        self.assertEqual(sorted(self.files("main")), [".github/dev-only", "app.txt", "new.txt"])

    def test_dry_run(self):
        self.on_main({"hotfix.txt": "fix\n"})
        before = self.state()
        out = self.merge("--dry-run", "--push")
        self.assertIn("Back-sync: main has changes dev lacks", out)
        self.assertIn("Forward merge: main", out)
        self.assertIn("Dry run: no branch was changed.", out)
        self.assertEqual(self.state(), before)

    def test_back_sync(self):
        dev = self.sha("dev")
        main = self.on_main({"hotfix.txt": "fix\n", "app.txt": "ONE\ntwo\nthree\n", "stray.local": "stray\n"})
        self.merge()
        synced = self.sha("dev")
        self.assertEqual(self.parents("dev"), [dev, main])
        shared = {".github/dev-only": MANIFEST, "app.txt": "ONE\ntwo\nthree\nfour\n", "new.txt": "new\n",
                  "hotfix.txt": "fix\n"}
        # main's dev-only file does not reach dev, and dev keeps its own
        self.assertEqual(self.files("dev"), shared | DEV_ONLY)
        self.assertEqual(self.files("main"), shared)
        self.assertEqual(self.parents("main"), [main, synced])
        self.assertEqual((self.repo / "hotfix.txt").read_text(), "fix\n")
        self.assert_clean_on_dev()

    def test_back_sync_with_nothing_to_merge_back(self):
        self.merge()
        main = self.on_main({"hotfix.txt": "fix\n"})
        dev = self.sha("dev")
        self.assertIn("nothing to merge", self.merge())
        self.assertEqual(self.sha("main"), main)
        self.assertEqual(self.parents("dev"), [dev, main])
        self.assertEqual(self.files("dev")["hotfix.txt"], "fix\n")

    def test_a_cherry_picked_commit_needs_no_back_sync(self):
        main = self.on_main({"hotfix.txt": "fix\n"})
        self.run_git("cherry-pick", main)
        # dev goes on to change the same file, so a three-way merge would conflict
        dev = self.commit({"hotfix.txt": "better fix\n"})
        self.assertIn("Back-sync not needed", self.merge())
        self.assertEqual(self.sha("dev"), dev)
        self.assertEqual(self.parents("main"), [main, dev])
        self.assertEqual(self.files("main")["hotfix.txt"], "better fix\n")

    def test_a_conflict_outside_the_dev_only_paths_stops(self):
        self.on_main({"app.txt": "one\ntwo\nthree\nMAIN\n", "me.local": "main's\n"})
        out = self.refused("conflict outside the dev-only paths")
        self.assertIn("\n  app.txt\n", out)
        self.assertNotIn("\n  me.local\n", out)

    def test_a_conflict_in_a_dev_only_path_is_solved(self):
        main = self.on_main({"me.local": "main's\n", "private/a note.txt": "main's\n", "hotfix.txt": "fix\n"})
        dev = self.sha("dev")
        self.merge()
        self.assertEqual(self.parents("dev"), [dev, main])
        self.assertEqual({n: self.files("dev")[n] for n in DEV_ONLY}, DEV_ONLY)
        self.assertEqual(self.files("main"), {".github/dev-only": MANIFEST, "app.txt": "one\ntwo\nthree\nfour\n",
                                              "new.txt": "new\n", "hotfix.txt": "fix\n"})
        self.assert_clean_on_dev()

    def test_push(self):
        self.on_main({"hotfix.txt": "fix\n"})
        bare = self.tmp / "origin.git"
        self.assertEqual(self.run_git("remote", "get-url", "origin"), "../origin.git")
        hook = bare / "hooks" / "post-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nwhile read -r old new ref; do echo "$ref" >>pushed; done\n')
        hook.chmod(0o755)
        self.merge("--push")
        for branch in ("main", "dev"):
            self.assertEqual(self.run_git("rev-parse", branch, cwd=bare), self.sha(branch))
        self.assertEqual((bare / "pushed").read_text().split(), ["refs/heads/dev", "refs/heads/main"])
        # nothing is ahead of origin, so nothing is pushed again
        self.merge("--push")
        self.assertEqual(len((bare / "pushed").read_text().split()), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
