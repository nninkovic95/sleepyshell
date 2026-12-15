"""Check kit-check.py against a stand-in run and a stand-in GitHub on this machine's loopback."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import unittest

SCRIPT = Path(__file__).with_name("kit-check.py")
RUN = """
echo "token:${KIT_TOKEN:-}${GITHUB_TOKEN:-}."
echo "-- [##########          ]  50%  1 of 2 done: 1 ok, 0 failed, 0:03"
read -r release
echo "-- [####################] 100%  2 of 2 done: 1 ok, 1 failed, 0:05"
echo "== summary"
echo "ok      bar/a.test.sh (3 checks, 2s)"
echo "FAILED  bar/b.test.sh (1 passed, 1 failed, 3s)"
echo "2 tests, 1 failed"
exit 1
"""


class KitCheckTest(unittest.TestCase):
    def setUp(self):
        self.calls = calls = []
        self.progress = threading.Event()
        self.status = 201
        case = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((self.command, self.path, body))
                if body["output"]["title"] == "1/2, 0 failed, 0:03":
                    case.progress.set()
                self.send_response(case.status)
                self.end_headers()
                self.wfile.write(b'{"id": 7}')

            do_POST = do_PATCH = answer

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.summary = Path(tmp.name) / "summary.md"
        self.env = dict(os.environ, KIT_TOKEN="secret", GITHUB_TOKEN="secret", KIT_SHA="abc", KIT_EVERY="0.1",
                        GITHUB_API_URL=f"http://127.0.0.1:{self.server.server_port}", GITHUB_REPOSITORY="o/r",
                        GITHUB_SERVER_URL="https://example.invalid", GITHUB_RUN_ID="5",
                        GITHUB_STEP_SUMMARY=str(self.summary))

    def start(self, script):
        return subprocess.Popen([sys.executable, "-I", "-B", SCRIPT, "bash", "-c", script], env=self.env, text=True,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_progress_result_and_table(self):
        proc = self.start(RUN)
        reported = self.progress.wait(10)
        out, _ = proc.communicate("continue\n", timeout=20)
        self.assertTrue(reported)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("token:.", out)
        method, path, first = self.calls[0]
        self.assertEqual((method, path, first["head_sha"], first["status"]),
                         ("POST", "/repos/o/r/check-runs", "abc", "in_progress"))
        self.assertIn("1/2, 0 failed, 0:03", [c[2]["output"]["title"] for c in self.calls])
        method, path, last = self.calls[-1]
        self.assertEqual((method, path, last["conclusion"], last["output"]["title"]),
                         ("PATCH", "/repos/o/r/check-runs/7", "failure", "2/2, 1 failed, 0:05"))
        table = self.summary.read_text()
        self.assertEqual(table, last["output"]["summary"])
        self.assertLess(table.index("bar/b.test.sh"), table.index("bar/a.test.sh"))

    def test_pass(self):
        proc = self.start("exit 0")
        proc.communicate(timeout=20)
        self.assertEqual((proc.returncode, self.calls[-1][2]["conclusion"]), (0, "success"))

    def test_a_refusing_github_does_not_change_the_result(self):
        self.status = 403
        for script, code in (("exit 0", 0), (RUN, 1)):
            proc = self.start(script)
            _, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, code)
            self.assertIn("403", err)
            self.assertNotIn("secret", err)

    def test_a_stop_ends_the_run_and_the_check(self):
        proc = self.start("""exec python3 -I -c 'import signal
def stop(*_):
    print("stopped")
    raise SystemExit(130)
signal.signal(signal.SIGTERM, stop)
print("up", flush=True)
signal.pause()'""")
        self.assertEqual(proc.stdout.readline(), "up\n")
        proc.send_signal(signal.SIGINT)
        out, _ = proc.communicate(timeout=20)
        self.assertIn("stopped", out)
        self.assertEqual((proc.returncode, self.calls[-1][2]["conclusion"]), (130, "cancelled"))


if __name__ == "__main__":
    unittest.main()
