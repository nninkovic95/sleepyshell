"""Tier 3 ("Custom" is a label, not a choice): the wallpaper timer's "Change every" list offers only the presets; it
reads "Custom" only while the value is "custom", and typing minutes in Custom interval is what sets that."""
import sys
from ui import Shell, check, done

s = Shell.launch(sys.argv[1], "sleepysettings.qml")
s.tab("Theme")
s.js("Settings.stage('wallpaperAuto', true)")
row = s.reveal(props={"key": "wallpaperEvery"})
check(row is not None, "the Change every row is there")
if row is None:
    done()


def entries():
    """The labels of the Change every list, read from its Combo's options (no click: #41 is about what the list
    offers, and opening a Combo by a click is tested in urgent-row)."""
    return s.js("(function () { const D = sleepytestDriver;"
                " const under = o => { for (let p = o.parent; p; p = p.parent) if (p.key === 'wallpaperEvery') return true; return false; };"
                " const c = D.scan().items.map(e => e.obj).find(o => D.typeName(o) === 'Combo' && under(o));"
                " return c ? c.options.map(x => x.label) : null; })()")


got = entries()
check(isinstance(got, list) and "24 hours" in got, "the list offers the presets", f"{got}")
check(isinstance(got, list) and "Custom" not in got, "Custom is not an entry of the list", f"{got}")

# a value of "custom" is shown as the label
s.js("Settings.stage('wallpaperEvery', 'custom')")
check(s.wait(lambda: "Custom" in [e["text"] for e in s.find(type="QQuickText", inside={"props": {"key": "wallpaperEvery"}})]),
      "a value of custom reads Custom in the closed field")

# typing minutes makes it Custom
s.js("Settings.stage('wallpaperEvery', '60')")
check(s.visible(props={"key": "wallpaperCustomMin"}), "Custom interval is shown while the changer is on")
check(not s.errors(), "no QML errors", "; ".join(s.errors()[:3]))
done()
