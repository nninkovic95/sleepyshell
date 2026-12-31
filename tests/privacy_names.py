#!/usr/bin/env python3
"""The privacy list names an app as its .desktop file does, and only when it is sure which file is the app's.

Runs tests/privacy_names.qml headless in a throwaway copy of the Shell, with its own .desktop files and stand-in
streams. Needs qs. Exits 0 when every step passes.

    python3 tests/privacy_names.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, script_errors, tagged

# file name: (Name, Exec, further lines)
ENTRIES = {
    "discord": ("Chat App", "/usr/bin/discord %U", ""),
    "rec": ("Recorder Pro", "env A=1 rec-wrapper", ""),
    "org.example.Call": ("Example Call", "call", ""),
    "org.example.Cam": ("Example Camera", "cam", "NoDisplay=true\n"),
    "video-site": ("Web Video", "browser --app=https://example.org", ""),
    "tool": ("Some Tool", "python9 /opt/tool.py", ""),
    "one": ("First", "dual", ""),
    "two": ("Second", "dual", ""),
    "long": ("a" * 300, "long", ""),
}


def entry(name, command, more=""):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={command}\n{more}"


def main():
    with Shell("privacy_names.qml") as shell:
        apps = shell.home / "data" / "applications"
        apps.mkdir(parents=True)
        for file, (name, command, more) in ENTRIES.items():
            (apps / f"{file}.desktop").write_text(entry(name, command, more))
        # none of this computer's own entries
        out = shell.run(env={"XDG_DATA_DIRS": str(shell.dir / "none"), "APPS": str(apps),
                             "LATE": entry("Late App", "late")}, late="NAMES FAIL timed out")

    lines = tagged(out, "NAMES")
    errors = script_errors(out)
    passed = "NAMES PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
