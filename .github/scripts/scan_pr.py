#!/usr/bin/env -S python3 -I
"""scan_pr.py BASE HEAD: look for signs of a malicious change in what HEAD adds since BASE.

Run by .github/workflows/scan.yml. Reads git objects only: nothing of the pull request is checked out or run.
A finding ("::error::") fails the scan: things an honest change to this project does not need. A note
("::notice::") does not: places where a harmful change would do the most, to be read with care.
It knows only the tricks listed here. A clean scan is no proof that a change is safe; a person still reads it.
"""
import re
import subprocess
import sys

# characters that show code in another order than it runs, or do not show at all ("Trojan Source"); tabs are fine
HIDDEN = re.compile("[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2069\u3164\ufeff\uffa0"
                    "\u034f\ufe00-\ufe0d\U000e0000-\U000e007f\U000e0100-\U000e0fff\u180b-\u180f\u17b4\u17b5\U0001d173-\U0001d17a\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]|[\ufe0e\ufe0f]{2}")
FAR_RIGHT = re.compile(r"\S[ \t]{120,}\S")
LONG_LINE = 1500
# files that a program on the reader's computer runs or obeys when the folder is opened
AUTORUN = re.compile(r"(^|/)(\.claude|\.codex|\.vscode|\.zed|\.idea|\.cursor|\.devcontainer|\.husky)/|"
                     r"(^|/)(\.mcp\.json|\.envrc|\.gitmodules|\.gitattributes|\.cursorrules|package\.json|conftest\.py|"
                     r"sitecustomize\.py|usercustomize\.py)$|\.pth$")
# not the end of a longer word: "hash=$(curl" runs nothing
SHELL = r"(?<![\w.-])(?:sudo\s+)?(?:env\s+)?(?:/(?:usr/)?bin/)?(?:r?ba|z|da|fi|m?k|pdk|t?c|ya|po|a)?sh\b|(?<![\w.-])(?:sudo\s+)?python3?\b"
def command_patterns(gap):
    return {
        "a download is run at once": re.compile(rf"\b(?:curl|wget)\b{gap}*\|&?\s*(?:{SHELL})|"
                                                rf"(?:{SHELL}){gap}*(?:<\(|\$\()\s*(?:curl|wget)\b"),
        "encoded text is run": re.compile(rf"\b(?:base64|base32|xxd|openssl)\b{gap}*\|&?\s*(?:{SHELL})|"
                                          r"\b(?:eval|exec)\s*\(\s*(?:\w+\.)*(?:b64decode|fromhex|decompress|atob)\b"),
        "a raw network connection from a shell": re.compile(rf"/dev/(?:tcp|udp)/|\b(?:nc|ncat|socat)\b{gap}*\s(?:-e|-c|exec:)",
                                                            re.I),
    }


# one line up to a "#", whatever stands around it; and a whole command, where a "#" can stand in a word or in quotes
LINE_COMMANDS, WHOLE_COMMANDS = command_patterns(r"[^#\n]"), command_patterns(r"[^\n]")
# a command longer than this is not one that a person can review, and joining without an end takes minutes
JOINED = 50
# and a text longer than this takes the patterns seconds
TOO_LONG = 10_000
# a local action builds its image from a file in its own folder
LOCAL_IMAGE = re.compile(r"image[\"']?\s*:\s*[\"']?(?:\./)?(?:[\w-]+/)*Dockerfile[\"']?\s*(?:$|[#,}])")
# YAML anchors (&x) and tags (!!str), which may stand before a key or a value
PROPS = r"(?:[&!][^\s,{}\[\]]*\s+)*"
# where a key of a workflow can start: at the line's start, or inside {braces} on one line; not in a comment
KEY = rf"^(?!\s*#)(?:\s*(?:-\s*)?|.*[{{,]\s*){PROPS}[\"']?"
WORKFLOW = {
    # an empty value counts too: it then stands on the next line
    "an action that is not pinned to a commit": re.compile(KEY + r"uses[\"']?\s*:\s*(?![\"']?\./)"
                                                           r"(?![\"']?[^\s\"',{}]+@[0-9a-f]{40}(?:[\s\"',}]|$))(?:\S|$)"),
    "an image that is not pinned to a digest": re.compile(KEY + r"(?:image[\"']?\s*:|container[\"']?\s*:(?!\s*(?:[{#]|$)))\s*"
                                                          r"(?![\"']?[^\s\"',{}]+@sha256:[0-9a-f]{64}\b)(?:\S|$)"),
    "a workflow with the rights of the repository": re.compile(r"\bpull_request_target\b|\bworkflow_run\b"),
    # the value may stand on a line of its own
    "a workflow that asks for write rights": re.compile(KEY + r"[\w-]+[\"']?\s*:\s*" + PROPS + r"[\"']?write\b|"
                                                        r"^\s*" + PROPS + r"[\"']?write(?:-all)?[\"']?\s*(?:#.*)?$"),
    # everything of the event, but for the numbers and ids that nobody can write a text into; the other ways to
    # reach it are by index and as a whole
    "text from outside inside a command": re.compile(
        r"\$\{\{(?!\s*github\.event\.(?:action|(?:pull_request|issue)\.number|pull_request\.(?:head|base)\.sha|"
        r"repository\.default_branch)\s*\}\})(?:(?!\}\}).)*\bgithub\s*(?:\.\s*(?:head_ref|base_ref|ref_name|event)\b|\[|\))", re.I),
    "an expression over several lines": re.compile(r"\$\{\{(?!.*\}\})"),
    # YAML joins its lines, so that no line here shows the whole command
    "an entry in braces over several lines": re.compile(r"^\s*(?:-\s+)?(?:[\w-]+\s*:\s*)?" + PROPS +
                                                        r"\{(?:[^{}$]|\$\{\{[^{}]*\}\}|\$|\{[^{}]*\})*$"),
}
MAGIC = {"png": rb"\x89PNG\r\n\x1a\n", "jpg": rb"\xff\xd8\xff", "jpeg": rb"\xff\xd8\xff", "gif": rb"GIF8[79]a",
         "webp": rb"RIFF.{4}WEBP", "ttf": rb"\x00\x01\x00\x00", "otf": rb"OTTO"}
SENSITIVE = {
    "runs in CI": re.compile(r"^\.github/|^tests/(run\.sh|_[^/]*\.py)$"),
    "the installer": re.compile(r"^(install\.sh|tools/install\.py)$"),
    "handles a password": re.compile(r"^sleepylock|polkit/|Launcher\.qml$"),
    "tells an agent what to do": re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|^docs/agents/"),
}
NOTE_LINE = {
    "names a secret": re.compile(r"\bsecrets\.\w+"),
    "asks for more rights": re.compile(r"\b(?:sudo|pkexec|doas|setuid)\b"),
    "a new address": re.compile(r"https?://[^\s\"'`<>)]+"),
}
# not .txt: a script can be run or read in under that name
TEXT_ABOUT_CODE = re.compile(r"\.md$")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True, timeout=120).stdout


def changed(base, head):
    """(mode, blob, path) of every file HEAD adds or changes; -z keeps odd names whole"""
    fields = git("diff-tree", "-r", "-z", "--no-renames", "--diff-filter=d", base, head).decode("utf-8", "surrogateescape").split("\0")
    for meta, path in zip(fields[::2], fields[1::2]):
        _, mode, _, blob, _ = meta.lstrip(":").split(" ")
        yield mode, blob, path


def added(base, head, path):
    """(line number, text) of the lines HEAD adds to a file"""
    out = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--text", "--unified=0", base, head, "--",
              f":(literal){path}").decode("utf-8", "replace")
    number = 0
    in_hunk = False
    # only "\n" ends a line here: splitlines() would also cut at the hidden characters this looks for
    for line in out.split("\n"):
        hunk = re.match(r"@@ -\S+ \+(\d+)", line)
        if hunk:
            number, in_hunk = int(hunk[1]), True
        elif in_hunk and line.startswith("+"):
            yield number, line[1:].removesuffix("\r")
            number += 1


def comment(line):
    # only spaces and tabs are blanks to a shell, and "#!" can name a command that is run
    start = line.lstrip(" \t")
    return start.startswith("#") and not start.startswith("#!")


def whole(lines):
    """A command that goes on in the next line is one command: (the numbers of its lines, its text)."""
    numbers, text = [], ""
    for number, line in lines:
        piped = text.rstrip().endswith(("|", "|&"))
        if piped and (not line.strip() or comment(line)):
            continue
        # a comment does not go on in the next line
        if not numbers and comment(line):
            continue
        line = line.rstrip()
        cut = re.sub(r"(\|&?)\s*#.*$", r"\1", line)
        numbers.append(number)
        if cut.endswith("\\"):
            text += cut[:-1]      # the shell joins with nothing: a word can be split
        elif cut.endswith(("|", "|&", "$(", "<(")):
            text += cut + " "
        else:
            yield numbers, text + cut
            numbers, text = [], ""
            continue
        if len(numbers) >= JOINED:
            yield numbers, text
            numbers, text = [], ""
    if numbers:
        yield numbers, text


def run_values(lines):
    """A workflow's "run:" value over several lines is one command when YAML folds it: (the line numbers, the text)."""
    numbers, parts, column = [], [], 0
    for number, line in [*lines, (0, "end")]:
        line = line.rstrip()
        if numbers and (not line or len(line) - len(line.lstrip(" ")) > column):
            if line:
                numbers.append(number)
                parts.append(line.lstrip(" "))
            continue
        if len(numbers) > 1:
            yield numbers, " ".join(parts)
        numbers, parts = [], []
        key = re.match(r"(\s*(?:-\s+)?)" + PROPS + r"[\"']?run[\"']?\s*:(?!\s*(?:[&!]\S*\s+)*\|)", line)
        if key:
            numbers, parts, column = [number], [line[key.end():].strip()], len(key[1])


def commands(path, lines, added_numbers, binary=False):
    """What COMMANDS finds in the lines of a file that HEAD adds to, also when it adds only the end of a command."""
    found, seen = [], set()

    def look(patterns, number, text):
        for why, p in patterns.items():
            m = p.search(text)
            # the random bytes of a picture can spell a short command; a script is text where it matters
            if m and not (binary and "network" in why and not ("\ufffd" not in m[0] and m[0].replace("\t", " ").isprintable())):
                if (number, why) not in seen:
                    seen.add((number, why))
                    found.append((path, number, why))

    for number, line in lines:
        if number in added_numbers:
            look(LINE_COMMANDS, number, line)
    for numbers, text in whole(lines):
        new = [n for n in numbers if n in added_numbers]
        if new:
            if len(numbers) >= JOINED:
                found.append((path, new[0], "a command over too many lines"))
            if len(text) <= TOO_LONG:
                look(WHOLE_COMMANDS, new[0], text)
            elif not binary:
                found.append((path, new[0], "a command too long to review"))
    return found


def scan(base, head):
    """([(path, line, text)] findings, the same for notes)"""
    findings, notes = [], []
    for mode, blob, path in changed(base, head):
        for why, pattern in SENSITIVE.items():
            if pattern.search(path):
                notes.append((path, 0, why))
        if HIDDEN.search(path) or "\n" in path:
            findings.append((path, 0, "a file name with hidden characters"))
        if AUTORUN.search(path):
            findings.append((path, 0, "a file that programs run or obey when the folder is opened"))
        if mode == "160000":
            findings.append((path, 0, "a submodule: code from another repository"))
            continue
        if mode == "120000":
            findings.append((path, 0, "a symbolic link"))
            continue
        ext = path.rsplit(".", 1)[-1].lower()
        data = git("cat-file", "blob", blob)
        if ext in MAGIC:
            if not re.match(MAGIC[ext], data, re.S):
                findings.append((path, 0, f"not a real .{ext} file"))
                continue
        try:
            data.decode("utf-8")
            text = b"\0" not in data
        except UnicodeDecodeError:
            text = False
        # a script can start like a picture: what is text all through is read as text, and the rest still for commands
        if ext in MAGIC and not text:
            # a shell passes over zero bytes
            lines = list(enumerate(data.replace(b"\0", b"").decode("utf-8", "replace").split("\n"), 1))
            findings += commands(path, lines, {n for n, _ in lines}, binary=True)
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            findings.append((path, 0, "a binary file, which nobody can review"))
            continue
        workflow = path.startswith(".github/") and ext in ("yml", "yaml") or path.split("/")[-1] in ("action.yml", "action.yaml")
        lines = list(added(base, head, path))
        if not TEXT_ABOUT_CODE.search(path):
            every = list(enumerate(data.decode("utf-8").split("\n"), 1))
            found = commands(path, every, {n for n, _ in lines})
            if workflow:
                new = {n for n, _ in lines}
                for numbers, text in run_values(every):
                    at = [n for n in numbers if n in new]
                    if at and len(text) > TOO_LONG:
                        found.append((path, at[0], "a command too long to review"))
                    elif at:
                        known = {why for _, n, why in found if n in numbers}
                        found += [(path, at[0], why) for why, p in WHOLE_COMMANDS.items() if why not in known and p.search(text)]
            findings += found
        for number, line in lines:
            hidden = HIDDEN.search(line)
            if hidden:
                findings.append((path, number, f"a hidden character, U+{ord(hidden[0][0]):04X}"))
            if FAR_RIGHT.search(line):
                findings.append((path, number, "text pushed out of sight by spaces"))
            if len(line) > LONG_LINE and not TEXT_ABOUT_CODE.search(path):
                findings.append((path, number, f"a line of {len(line)} characters"))
            if not TEXT_ABOUT_CODE.search(path):
                notes += [(path, number, why) for why, p in NOTE_LINE.items() if p.search(line)]
            if workflow:
                # "write" is an ordinary value of an action's own settings
                findings += [(path, number, why) for why, p in WORKFLOW.items()
                             if p.search(line) and (path.startswith(".github/") or "write rights" not in why
                                                  and not ("image" in why and LOCAL_IMAGE.search(line)))]
    return findings, notes


def say(kind, path, line, text):
    # a file name is the author's text: nothing in it may end this line or start another command
    name = re.sub(r"[^\w./ -]", "?", path, flags=re.A)[:200]
    print(f"::{kind}::{name}{f':{line}' if line else ''}: {text}")


def main():
    if len(sys.argv) != 3 or not all(re.fullmatch(r"[0-9a-f]{40}", a) for a in sys.argv[1:]):
        print("usage: scan_pr.py BASE HEAD (full commit ids)", file=sys.stderr)
        return 2
    findings, notes = scan(*sys.argv[1:])
    for f in findings:
        say("error", *f)
    # the sensitive files (line 0) first: a change with many lines to read must not push them past the cut
    for n in sorted(notes, key=lambda n: n[1] != 0)[:50]:
        say("notice", *n)
    print(f"scan: {len(findings)} findings, {len(notes)} places to read with care. A clean scan is no proof.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
