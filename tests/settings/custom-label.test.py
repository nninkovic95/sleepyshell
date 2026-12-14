"""Tier 3 ("Custom" is a label, not a choice): the wallpaper timer's "Change every" list offers only the presets; it
reads "Custom" only while the value is "custom", and typing minutes in Custom interval is what sets that."""
import sys
import time
from ui import Shell, Input, check, done

s = Shell.launch(sys.argv[1], "sleepysettings.qml")
s.tab("Theme")
s.js("Settings.stage('wallpaperAuto', true)")
row = s.reveal(props={"key": "wallpaperEvery"})
check(row is not None, "the Change every row is there")
if row is None:
    done()


def texts():
    return [e["text"] for e in s.find(type="QQuickText") if e["text"]]


# the list: open it and read its entries
Input.click(*s.centre(s.find(type="Combo", inside={"props": {"key": "wallpaperEvery"}})[0]))
check(s.wait(lambda: "24 hours" in texts()), "the list opens with the presets", f"{texts()[:12]}")
check("Custom" not in texts(), "Custom is not an entry of the list", f"{texts()}")
Input.key("escape")
time.sleep(0.4)

# a value of "custom" is shown as the label
s.js("Settings.stage('wallpaperEvery', 'custom')")
check(s.wait(lambda: "Custom" in [e["text"] for e in s.find(type="QQuickText", inside={"props": {"key": "wallpaperEvery"}})]),
      "a value of custom reads Custom in the closed field")

# typing minutes makes it Custom
s.js("Settings.stage('wallpaperEvery', '60')")
check(s.visible(props={"key": "wallpaperCustomMin"}), "Custom interval is shown while the changer is on")
check(not s.errors(), "no QML errors", "; ".join(s.errors()[:3]))
done()
