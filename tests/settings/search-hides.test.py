"""Tier 3 (search hides rows): while the search box has text, the rows of the open tab that do not match are hidden,
the matching row is shown, and an empty search shows every row again."""
import sys
from ui import Shell, Input, check, done

s = Shell.launch(sys.argv[1], "sleepysettings.qml")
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
check(s.wait(lambda: s.reveal(props={"key": "clockSize"}) is not None), "an empty search shows the rows again")
check(not s.errors(), "no QML errors", "; ".join(s.errors()[:3]))
done()
