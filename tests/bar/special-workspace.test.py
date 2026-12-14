"""Tier 3 (an open special workspace missing from the bar, or only one named "magic" counted): the real bar with the
stand-in Hyprland, which opens a special workspace named "scratch" the way a keybind would:
  - while it is open the Left island grows by one slot at the right end of the workspace dots, drawn like a workspace;
  - that slot takes the accent disc, and the workspace behind it gives it up;
  - a click on the slot asks Hyprland to hide "scratch" again; once hidden the slot goes, the island shrinks back and
    the disc returns to the active workspace."""
import json
import subprocess
import sys
import time
from ui import Shell, check, done, commands

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
time.sleep(1.5)

ISLAND = {"props": {"attach": "topLeft"}}
WIDGET = "sleepytestDriver.scan().items.map(e => e.obj).find(o => o.specialFull !== undefined && o.focusedItem !== undefined)"


def island_width():
    return s.one(**ISLAND)["w"]


def disc_on():
    """Where the accent disc sits: "special", a workspace id, or None."""
    return s.js(f"(function () {{ const w = {WIDGET}; const f = w ? w.focusedItem : null; "
                "return f ? (f.isSpecial ? 'special' : f.wsId) : null; })()")


def ws_focused(n):
    return s.js(f"(function () {{ const d = sleepytestDriver.scan().items.find(e => e.obj.wsId === {n} && !e.obj.isSpecial); "
                "return d ? d.obj.isFocused : null; })()")


check(s.wait(lambda: disc_on() == 1), "the disc sits on workspace 1 at start", json.dumps(disc_on()))
check(not s.visible(props={"isSpecial": True}), "no special slot while no special workspace is open")
before = island_width()

subprocess.run(["hyprctl", "dispatch", 'hl.dsp.workspace.toggle_special("scratch")'], capture_output=True)
check(s.wait(lambda: s.visible(props={"isSpecial": True})), "opening the special workspace \"scratch\" adds a slot")
if s.visible(props={"isSpecial": True}):
    slot = s.one(props={"isSpecial": True})
    others = s.js("sleepytestDriver.scan().items.map(e => e.obj).filter(o => o.wsId !== undefined && !o.isSpecial && o.visible)"
                  ".map(o => o.mapToItem(null, 0, 0).x)") or []
    check(others and slot["x"] > max(others), "the slot sits right of every workspace dot", json.dumps([slot["x"], others]))
    check(s.wait(lambda: island_width() >= before + slot["w"] - 1), "the Left island grows by about one slot",
          json.dumps([before, island_width(), slot["w"]]))
    check(s.wait(lambda: disc_on() == "special"), "the disc moves to the special slot", json.dumps(disc_on()))
    check(ws_focused(1) is False, "workspace 1 gives the disc up while the special workspace covers it")

    s.click(props={"isSpecial": True})
    check(s.wait(lambda: len([c for c in commands() if c.startswith("HYPR") and 'toggle_special("scratch")' in c]) >= 2),
          "a click on the slot asks Hyprland to hide \"scratch\"", json.dumps([c for c in commands() if "special" in c]))
    check(s.wait(lambda: not s.visible(props={"isSpecial": True})), "once hidden the slot goes")
    check(s.wait(lambda: island_width() <= before + 1), "the island shrinks back", json.dumps([before, island_width()]))
    check(s.wait(lambda: disc_on() == 1 and ws_focused(1) is True), "the disc returns to workspace 1", json.dumps(disc_on()))

env_errors = ("pipewire", "quickshell.network", "Network will not work")
errs = [e for e in s.errors() if not any(x in e for x in env_errors)]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
