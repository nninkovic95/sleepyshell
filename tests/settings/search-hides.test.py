"""Tier 3 (search hides rows): while the search box has text, the rows of the open tab that do not match are hidden,
the matching row is shown, and an empty search shows every row again. A search that moved the window to another tab
puts it back when cleared, unless Enter chose that tab (#58)."""
import sys
from ui import Shell, Input, check, done

s = Shell.launch(sys.argv[1], "sleepysettings.qml")
start = s.js("win.tab")

# typed only: the window follows the search to Centre, and clearing the search puts the first tab back
s.click(contains="Search settings")
Input.type("clock font")
check(s.wait(lambda: s.js("win.tab") == "centre") and start != "centre", "typing moves the window to the Centre tab",
      f"from {start!r} to {s.js('win.tab')!r}")
Input.key("escape")
check(s.wait(lambda: s.js("win.query") == "" and s.js("win.tab") == start), "clearing a typed search puts the first tab back",
      f"query {s.js('win.query')!r}, tab {s.js('win.tab')!r}, first tab {start!r}")

# typed and chosen with Enter: Centre stays open when the search is cleared
s.click(contains="Search settings")
Input.type("clock font")
check(s.wait(lambda: s.js("win.query") != ""), "typing goes into the search box", s.js("win.query"))
Input.key("enter")
check(s.wait(lambda: s.js("win.tab") == "centre"), "Enter opens the Centre tab", s.js("win.tab"))
check(s.reveal(props={"key": "clockFont"}) is not None, "the matching row is shown")
check(s.wait(lambda: not s.find(props={"key": "clockSize"})), "a row that does not match is hidden",
      f"{[e['text'] for e in s.find(props={'key': 'clockSize'})]}")
check(not s.find(props={"key": "showDate"}), "another row that does not match is hidden")

Input.key("escape")
check(s.wait(lambda: s.js("win.query") == ""), "Escape clears the search")
check(not s.wait(lambda: s.js("win.tab") != "centre", timeout=1.5), "the tab Enter chose stays open", s.js("win.tab"))
check(s.wait(lambda: s.reveal(props={"key": "clockSize"}) is not None), "an empty search shows the rows again")
check(not s.errors(), "no QML errors", "; ".join(s.errors()[:3]))
done()
