"""Tier 3 (a setting that cannot be found, or a control that runs a missing program):
  - typing in the search box narrows the sidebar to the tabs with a match, and Enter opens the first one, with the row;
  - a row whose program is missing (matugen, through Deps' test hook) is greyed, says what is missing, and a click on
    its control stages nothing and runs nothing."""
import sys
from ui import Shell, Input, check, done, commands

s = Shell.launch(sys.argv[1], "sleepysettings.qml")

# search
s.click(contains="Search settings")
Input.type("clock font")
check(s.until("win.query !== ''"), "typing goes into the search box", s.js("win.query"))
listed = s.until("win.navPages.length && win.navPages.map(p => p.key)")
check(listed == ["centre"], "the sidebar lists only the tab with the row", f"{listed}")
Input.key("enter")
check(s.until("win.tab === 'centre'"), "Enter opens that tab", s.js("win.tab"))
check(s.reveal(props={"key": "clockFont"}), "the row is shown")
Input.key("escape")
check(s.until("win.query === ''"), "Escape clears the search")

# a missing program
s.js("Deps.fakeMissing = ['matugen']")
s.tab("Theme")
row = s.reveal(props={"key": "themeMode"})
check(row is not None, "the Light or dark row is there")
check(s.until("win.current && find({props:{key:'themeMode'}}).some(e => !e.enabled)"),
      "a row whose program is missing is greyed")
check(s.until("find({contains:'matugen'}).length > 0"),
      "the row says matugen is missing")
ran_before = len(commands())
light = [e for e in s.find(type="QQuickText", inside={"props": {"key": "themeMode"}}) if e["text"] == "Light"]
check(light, "the row shows its Light option")
if not light:
    done()
Input.click(*s.centre(light[0]))
check(s.received(), "the window has the click")
# the window starts one program itself: one the click had started would be in the log before it
s.js("Quickshell.execDetached(['xdg-open', 'last']), 0")
check(s.command_event(lambda: any(c.startswith("RUN xdg-open") and "last" in c for c in commands()[ran_before:]), 5), "the window's own start is logged")
check("themeMode" not in s.staged(), "a click on the greyed control stages nothing", f"{s.staged()}")
check(not [c for c in commands()[ran_before:] if "matugen" in c or "theme.py" in c], "and runs nothing", f"{commands()[ran_before:]}")
check(not s.errors(), "no QML errors", "; ".join(s.errors()[:3]))
done()
