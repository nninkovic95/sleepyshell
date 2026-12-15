"""kit-check.py COMMAND...: run the kit in CI and show its progress as the check "Kit" on one commit.

Prints the command's lines as they come and exits with its status. While it runs, the check's title follows the kit's
progress line ("21/69, 0 failed, 0:48"); at the end the check passes or fails and holds a table of the tests, which also
goes to the run's summary page. GitHub not answering never changes the result: the check is only a display.

Environment: KIT_SHA (the commit), KIT_TOKEN (a token with checks: write), KIT_EVERY (seconds between updates,
default 10), and what Actions sets. The command gets no variable with TOKEN in its name.
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import urllib.request

PROGRESS = re.compile(r"-- \[[# ]*\] +\d+%  (\d+) of (\d+) done: \d+ ok, (\d+) failed, (\d+:\d\d)$")
RESULT = re.compile(r"(ok|FAILED) +(\S+) \((.*?)(\d+)s\)$")


class Check:
    def __init__(self, env):
        repo = f"{env['GITHUB_API_URL']}/repos/{env['GITHUB_REPOSITORY']}/check-runs"
        self.url, self.token, self.id = repo, env["KIT_TOKEN"], None
        part = env.get("KIT_PART")
        self.start = {"name": f"Kit {part}" if part else "Kit", "head_sha": env["KIT_SHA"],
                      "details_url": f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/actions/runs/"
                                     f"{env['GITHUB_RUN_ID']}"}

    def send(self, title, summary="The kit is running.", conclusion=None):
        body = {"output": {"title": title, "summary": summary}}
        body.update({"status": "completed", "conclusion": conclusion} if conclusion else {"status": "in_progress"})
        url, method = f"{self.url}/{self.id}", "PATCH"
        if self.id is None:
            url, method = self.url, "POST"
            body.update(self.start)
        request = urllib.request.Request(url, json.dumps(body).encode(), method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "Content-Type": "application/json", "User-Agent": "kit-check"})
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                self.id = json.load(answer)["id"]
        except (OSError, ValueError, KeyError) as error:
            print(f"kit-check: the check was not updated: {error}", file=sys.stderr, flush=True)


def table(lines):
    """The summary's tests as Markdown: failed first, then the slowest."""
    found = [m.groups() for m in map(RESULT.match, lines) if m]
    if not found:
        return "The kit ended before its summary. See the log."
    found.sort(key=lambda r: (r[0] == "ok", -int(r[3])))
    rows = [f"| {state} | `{name}` | {checks.rstrip(', ')} | {secs} s |" for state, name, checks, secs in found]
    return "\n".join(["| Result | Test | Checks | Time |", "|---|---|---|---|", *rows, ""])


def main(command):
    check = Check(os.environ)
    every = float(os.environ.get("KIT_EVERY", 10))
    title, ended, stopped = "Starting", threading.Event(), False
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, errors="replace",
                            env={k: v for k, v in os.environ.items() if "TOKEN" not in k})

    def stop(*_):
        nonlocal stopped
        stopped = True
        proc.terminate()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    def follow():
        shown = None
        while True:
            if title != shown:
                shown = title
                check.send(shown)
            if ended.wait(every):
                return

    follower = threading.Thread(target=follow)
    follower.start()
    summary = None
    for line in proc.stdout:
        print(line, end="", flush=True)
        line = line.rstrip("\n")
        if match := PROGRESS.match(line):
            title = "{}/{}, {} failed, {}".format(*match.groups())
        if line == "== summary":
            summary = []
        elif summary is not None:
            summary.append(line)
    code = proc.wait()
    ended.set()
    follower.join()
    text = table(summary or [])
    check.send("Stopped" if stopped else title if title != "Starting" else "Ended without a test", text,
               "cancelled" if stopped else "success" if code == 0 else "failure")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as page:
            page.write(text)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
