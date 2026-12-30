"""The single tests in the output of a test file, one line each, for tests/run.sh.

    python3 -I tests/_cases.py [--markdown NAME] LOG...

Knows the lines of qmltestrunner, of unittest (verbosity=2) and of the harnesses here ("PASS  words", "x: words: ok").
Several logs are several runs of one file: a test then says in how many of them it failed. With --markdown the same comes
as a part that opens with a click.
"""
import re
import sys
from pathlib import Path

GOOD, BAD = r"PASS|ok|XFAIL", r"FAIL!?|XPASS|ERROR|not ok"
LINES = [
    re.compile(rf"(?P<how>{GOOD}|{BAD}|SKIP) +: (?P<name>\S.*)"),          # qmltestrunner
    re.compile(rf"(?P<name>\S.*?) \.\.\. (?P<how>{GOOD}|{BAD}|skipped)\b.*"),  # unittest
    re.compile(rf"(?:[A-Z][A-Z0-9]+ )?(?P<how>{GOOD}|FAIL!?|not ok):? +(?P<name>\S.*)"),
    re.compile(rf"(?P<name>\S.*?):? +(?P<how>{GOOD}|{BAD})"),
]


def cases(text):
    """[(name, "passed" | "failed" | "skipped")] in their order."""
    found = []
    for line in text.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        for form in LINES:
            if m := form.fullmatch(line):
                break
        else:
            continue
        name = re.sub(r"^(test\w*) \(.*\)$", r"\1", m["name"])
        if re.search(r"::(init|cleanup)TestCase\(\)", name):
            continue
        name = re.sub(r"^qmltestrunner::\w+::(\w+)\((.*)\)$", lambda q: q[1] + (f" ({q[2]})" if q[2] else ""), name)
        # a throwaway folder has another name in each run
        name = "".join(c if c.isprintable() else "?" for c in re.sub(r"/tmp/[^\s'\"/,)]+", "/tmp/…", name))
        how = m["how"]
        found.append((name if len(name) <= 110 else name[:109] + "…",
                      "skipped" if how.lower().startswith("skip") else "passed" if re.fullmatch(GOOD, how) else "failed"))
    return found


def lines(runs):
    """One line for each test of these runs."""
    failed, skipped = {}, set()
    for run in runs:
        for name in dict.fromkeys(n for n, _ in run):
            hows = {h for n, h in run if n == name}
            failed[name] = failed.get(name, 0) + ("failed" in hows)
            if "skipped" in hows:
                skipped.add(name)
    for name, times in failed.items():
        mark = "✗" if times else "-" if name in skipped else "✓"
        yield f"{mark} {name}" + (f"   failed in {times} of {len(runs)} runs" if times and len(runs) > 1 else "")


def main(argv):
    title = None
    if argv[:1] == ["--markdown"]:
        title, argv = argv[1], argv[2:]
    out = list(lines([cases(Path(f).read_text(errors="replace")) for f in argv]))
    if title is None:
        print("".join(f"    {line}\n" for line in out), end="")
    elif out:
        text = "\n".join(out).replace("```", "'''")
        name = title.replace("&", "&amp;").replace("<", "&lt;")
        print(f"\n<details><summary>{name}: {len(out)} tests</summary>\n\n```text\n{text}\n```\n</details>")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
