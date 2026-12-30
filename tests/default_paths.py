#!/usr/bin/env python3
"""The files Sleepysettings changes by default lie in the folder that Hyprland and Voxtype read: $XDG_CONFIG_HOME when it is a full
path. A path the user chose, and the colours file, stay as they are.

Runs tests/default_paths.qml headless in a throwaway copy of the shell (tests/_headless.py). Needs qs.

    python3 tests/default_paths.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def run(xdg, folder, settings="", **other):
    """Whether the Shell names the files in `folder`; `other`: the paths that differ from that."""
    with Shell("default_paths.qml") as shell:
        (shell.root / "sleepysettings.toml").write_text("[bar]\nbarHeight = 33\n" + settings)
        out = shell.run(env={"XDG_CONFIG_HOME": xdg.format(shell.dir)})
        said = tagged(out, "PATHTEST ")
        got = json.loads(said[0].removeprefix("PATHTEST ")) if said else out
        base = folder.format(shell.dir)
        want = {"monitors": f"{base}/hypr/modules/monitors.lua", "staged": f"{base}/hypr/modules/monitors.lua",
                "binds": f"{base}/hypr/modules/sleepybinds.lua", "voxtype": f"{base}/voxtype/config.toml",
                "colors": f"{shell.home}/.local/state/quickshell/colors.json"}
        want |= {k: v.format(shell.home) for k, v in other.items()}
        print(f"{'ok  ' if got == want else 'FAIL'} XDG_CONFIG_HOME={xdg!r} {settings.strip()}" + ("" if got == want else f"\n  got  {got}\n  want {want}"))
        return got == want


if __name__ == "__main__":
    mine = "{}/.config/mine.lua"
    results = [run("{}/xdg", "{}/xdg"), run("", "{}/home/.config"), run("relative", "{}/home/.config"),
               run("{}/xdg", "{}/xdg", '[files]\npathMonitors = "~/.config/mine.lua"\n', monitors=mine, staged=mine)]
    sys.exit(0 if all(results) else 1)
