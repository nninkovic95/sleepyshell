# /// script
# requires-python = ">=3.13"
# dependencies = ["coverage==7.18.1", "rich==14.3.2"]
# ///
"""How much of sleepyshell the tests reach. Runs all tests in a throwaway copy, so nothing in the project changes.

    uv run --script tools/test-coverage.py

Python: the lines that ran (coverage.py). Shell scripts: the lines that ran, from bash's own trace; a command over
several lines counts as one, and a line without a command (fi, else, }) does not count. QML has no tool that counts lines: a file counts when a test
really built it, which says that it loads and not that all of it is tested. JavaScript: a file with a tst_*.qml of its own.
COVERAGE_REPORT names a file that gets the same tables as Markdown.
The versions of the packages and their hashes are in test-coverage.py.lock.
"""
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path

import coverage
from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parent.parent
QML_MARK = ("property R10.QtObject coverageMark: R10.QtObject "
            "{ R10.Component.onCompleted: console.log(\"COVERED %s\") }").replace("R10", "CoverageQml")
TRACE = ("exec {coverage_fd}>>%s/sh-$$; BASH_XTRACEFD=$coverage_fd; "
         "PS4='+@${BASH_SOURCE-}:${LINENO}@ '; set -x")


def tracked():
    out = subprocess.run(["git", "-c", f"safe.directory={ROOT}", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True).stdout
    return [os.fsdecode(f) for f in out.split(b"\0") if f and (ROOT / os.fsdecode(f)).is_file()]


def code_lines(path, comment):
    return {n for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1)
            if line.strip() and not line.strip().startswith(comment)}


def shell_commands(path):
    """{line: the line its command starts on}. Bash names no line that holds only a word such as fi, else or }, the head
    of a function or one choice of a case, or text of a string, a list or a here-document: no test could reach those."""
    commands, start, quote, end, more, items = {}, 0, "", "", False, False
    for n, line in enumerate(path.read_text().splitlines(), 1):
        text = line.strip()
        if end:
            commands[n] = start
            end = "" if text == end else end
            continue
        inside = quote or more or items
        if not inside:
            if not text or text.startswith("#"):
                continue
            start = n
        commands[n] = start
        items = not text.endswith(")") if items else not quote and bool(re.search(r"\w=\($", text))
        plain = re.sub(r"\\.", "", line)
        for i, c in enumerate(plain):
            if quote:
                quote = "" if c == quote else quote
            elif c in "'\"":
                quote = c
            elif c == "#" and (i == 0 or plain[i - 1].isspace()):
                break
        more = not quote and line.endswith("\\")
        here = None if quote else re.search(r"(?<!<)<<-?\s*['\"]?(\w+)", line)
        end = here[1] if here else ""
        if not inside and re.fullmatch(r"(fi|done|else|then|do|esac|[{}()]|;;)[ ;})]*(<.*|\|\|.*|>.*|&.*)?|(function )?[\w-]+ ?\(\) \{|[^()$]*\)", text):
            del commands[n]
    return commands


def product(files, end):
    return [f for f in files if f.endswith(end) and not f.startswith(("tests/", "tools/showoff/", "tools/test-coverage.py", ".github/"))]


def mark(copy, files, notes):
    """Lets the copy tell what it runs. Line numbers stay as they are."""
    for f in product(files, ".qml"):
        text = (copy / f).read_text()
        text, one = re.subn(r"(?m)^([A-Z][\w.]*\s*\{)[ \t]*$", lambda m: f"{m[1]} {QML_MARK % f}", text, count=1)
        if one:
            text = re.sub(r"(?m)^import ", "import QtQml as CoverageQml; import ", text, count=1)
            (copy / f).write_text(text)
    for f in product(files, ".sh"):
        lines = (copy / f).read_text().split("\n")
        if lines[0].endswith(("/sh", "bash")) and lines[1].startswith("#"):
            lines[1] = TRACE % notes
            (copy / f).write_text("\n".join(lines))


def run_tests(copy, notes):
    """The tests in the copy, with every Python they start measured and the output of every Shell kept."""
    config = notes / "config"
    # a test copies the scripts to a folder of its own: they are the same files
    config.write_text(f"[run]\ndata_file = {notes}/python\nparallel = true\nsource_pkgs =\n"
                      f"include =\n    */scripts/*.py\n    */tools/install.py\n"
                      f"[paths]\nscripts =\n    {copy}/scripts\n    */scripts\ntools =\n    {copy}/tools\n    */tools\n")
    # not by the environment alone: many tests give their programs a clean one
    start = Path(site.getsitepackages()[0], "sleepyshell-coverage.pth")
    start.write_text(f"import os, coverage; os.environ['COVERAGE_PROCESS_START'] = {str(config)!r}; coverage.process_startup()\n")
    programs = notes / "bin"
    programs.mkdir()
    qs = programs / "qs"
    qs.write_text(f"#!/bin/bash\nexec {shutil.which('qs')} \"$@\" > >(tee -a {notes}/qs-$$) 2>&1\n")
    qs.chmod(0o755)
    path = f"{programs}:{Path(sys.executable).parent}:{os.environ['PATH']}"
    try:
        return subprocess.run(["tests/run.sh"], cwd=copy, env=os.environ | {"PATH": path, "TEST_REPORT": ""},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    finally:
        start.unlink()


def python_rows(copy, files, notes):
    data = coverage.Coverage(config_file=str(notes / "config"))
    data.combine([str(notes)])
    rows = []
    for f in product(files, ".py"):
        try:
            _, lines, _, missing, _ = data.analysis2(str(copy / f))
        except coverage.exceptions.NoSource:
            continue
        rows.append((f, len(lines) - len(missing), len(lines)))
    return rows


def shell_rows(files, notes):
    ran = {}
    for log in notes.glob("sh-*"):
        for name, line in re.findall(r"@(?:[^@\n]*/)?([\w.-]+):(\d+)@", log.read_text(errors="replace")):
            ran.setdefault(name, set()).add(int(line))
    rows = []
    for f in product(files, ".sh"):
        commands = shell_commands(ROOT / f)
        done = {commands[n] for n in ran.get(Path(f).name, set()) if n in commands}
        rows.append((f, len(done), len(set(commands.values()))))
    return rows


def qml_rows(files, notes):
    built = set()
    for log in notes.glob("qs-*"):
        built |= set(re.findall(r"COVERED (\S+)", log.read_text(errors="replace")))
    rows = {}
    for f in product(files, ".qml"):
        parts = f.split("/")
        area = "/".join(parts[:-1][:2]) or "(top folder)"
        size = len(code_lines(ROOT / f, "//"))
        done, all_ = rows.get(area, (0, 0))
        rows[area] = (done + (size if f in built else 0), all_ + size)
    return [(area, *n) for area, n in sorted(rows.items())], [f for f in product(files, ".qml") if f not in built]


def js_rows(files):
    tests = "".join((ROOT / f).read_text() for f in files if re.fullmatch(r"tests/tst_.*\.qml", f))
    rows = []
    for f in product(files, ".js"):
        size = len(code_lines(ROOT / f, "//"))
        rows.append((f, size if f"/{f}\"" in tests else 0, size))
    return rows


def show(console, title, rows, report):
    rows = sorted(rows, key=lambda r: r[1] / r[2] if r[2] else 1)
    done, all_ = sum(r[1] for r in rows), sum(r[2] for r in rows)
    table = Table(title=title, title_justify="left", title_style="bold")
    table.add_column("")
    table.add_column("", width=20)
    table.add_column("%", justify="right")
    table.add_column("lines", justify="right")
    report.append(f"\n### {title}\n\n| | | % | lines |\n|---|---|--:|--:|")
    for name, part, whole in [*rows, ("all", done, all_)]:
        share = 100 * part / whole if whole else 100.0
        colour = "green" if share >= 80 else "yellow" if share >= 50 else "red"
        bar = "█" * round(share / 5)
        table.add_row(name, f"[{colour}]{bar}[/]", f"{share:.0f}", f"{part}/{whole}", style="bold" if name == "all" else "",
                      end_section=name == rows[-1][0])
        report.append(f"| {name} | {bar} | {share:.0f} | {part}/{whole} |")
    console.print(table)


def main():
    if os.geteuid() == 0:
        sys.exit("test-coverage.py: run this as a normal user, not as root")
    console = Console(width=None if sys.stdout.isatty() else 110)
    files, report = tracked(), ["## Test coverage"]
    with tempfile.TemporaryDirectory(prefix="coverage-", ignore_cleanup_errors=True) as tmp:
        copy, notes = Path(tmp, "copy"), Path(tmp, "notes")
        notes.mkdir()
        for f in files:
            (copy / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, copy / f, follow_symlinks=False)
        subprocess.run(["git", "init", "-q", copy], check=True)
        mark(copy, files, notes)
        with console.status("The tests run in a copy…"):
            out = run_tests(copy, notes)
        qml, not_built = qml_rows(files, notes)
        show(console, "Python: lines that ran", python_rows(copy, files, notes), report)
        show(console, "Shell scripts: commands that ran", shell_rows(files, notes), report)
        show(console, "QML: lines in files that a test built", qml, report)
        show(console, "JavaScript: lines in files with a test of their own", js_rows(files), report)
    if not_built:
        console.print("QML files that no test builds: " + ", ".join(not_built), highlight=False)
        report.append("\nQML files that no test builds: " + ", ".join(not_built))
    # the marks are in the way of a test that compares a file with its text
    failed = re.findall(r"(?m)^FAILED: (.*)$", out)
    if failed:
        note = "Failed here, so counted in part (the marks can be in the way; `tests/run.sh` decides): " + ", ".join(failed)
        console.print(note, highlight=False, markup=False)
        report.append("\n" + note)
    if os.environ.get("COVERAGE_REPORT"):
        Path(os.environ["COVERAGE_REPORT"]).write_text("\n".join(report) + "\n")


if __name__ == "__main__":
    main()
