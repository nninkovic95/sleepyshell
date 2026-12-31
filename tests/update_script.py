#!/usr/bin/env python3
"""scripts/update.sh: the banner in blue, then one `paru -Syu --newsonupgrade`, and the window stays until Enter.

    python3 -I tests/update_script.py

PATH holds only stand-ins for paru and pacman and the real cat, so no package manager can start. Needs sh.
"""
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "update.sh"
BLUE, RESET = "\033[1;34m", "\033[0m"
END = "Done. Press Enter to close.\n"


class Updater(unittest.TestCase):
    def setUp(self):
        # a full path would go past the stand-ins: then the script is not run at all
        self.assertNotRegex(SCRIPT.read_text(), r"/(paru|pacman|yay)\b")
        folder = tempfile.TemporaryDirectory(prefix="updatescript-")
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.bin, self.log = self.tmp / "bin", self.tmp / "log"
        self.bin.mkdir()
        (self.bin / "cat").symlink_to(shutil.which("cat"))

    def update(self, status):
        """Run the script with a paru that ends with `status`; what it printed."""
        for name in ("paru", "pacman"):
            (self.bin / name).write_text(f'#!/bin/sh\necho "{name} $# $*" >>"$LOG"\necho PARU RAN\nexit {status}\n')
            (self.bin / name).chmod(0o755)
        self.assertEqual(shutil.which("paru", path=str(self.bin)), str(self.bin / "paru"))
        run = subprocess.Popen(["/bin/sh", str(SCRIPT)], cwd=self.tmp, env={"PATH": str(self.bin), "LOG": str(self.log)},
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        # only fails the test: a script that asks too early never prints its last line
        guard = threading.Timer(30, run.kill)
        guard.start()
        try:
            out = ""
            for line in run.stdout:
                out += line
                if line == END:
                    break
            self.assertTrue(out.endswith(END), out)
            with self.assertRaises(subprocess.TimeoutExpired, msg="the script did not wait for Enter"):
                run.wait(timeout=0.5)
            rest = run.communicate("\n", timeout=30)[0]
            self.assertEqual((run.returncode, rest), (0, ""))
        finally:
            guard.cancel()
            run.kill()
            run.wait()
            run.stdin.close()
            run.stdout.close()
        return out

    def test_one_full_upgrade_with_the_news(self):
        out = self.update(0)
        self.assertEqual(self.log.read_text(), "paru 2 -Syu --newsonupgrade\n")
        self.assertTrue(out.startswith(BLUE), repr(out[:20]))
        # the colour is reset before paru writes
        banner, after = out[len(BLUE):].split(RESET)
        self.assertEqual(after, "PARU RAN\n\n" + END)
        art = [line for line in banner.splitlines() if line]
        self.assertEqual((len(art), max(map(len, art))), (8, 106))
        self.assertRegex(art[0], re.escape("UUU    UUU     PPPPPPPPPP"))
        self.assertRegex(art[-1], re.escape("UUUUUUUU      PPPP"))

    def test_a_failed_upgrade_keeps_the_window_open(self):
        out = self.update(1)
        self.assertEqual(self.log.read_text(), "paru 2 -Syu --newsonupgrade\n")
        self.assertTrue(out.endswith(RESET + "PARU RAN\n\n" + END), repr(out[-80:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
