"""bar/osk.test.py: the desktop's on-screen keyboard (sleepybar/popups/keyboard/OskPanel.qml, services/Osk.qml).

Tier 3 (typing with the pointer when the real keyboard has failed): the control centre's Keyboard tool opens the
keyboard and closes the control centre; each clicked key reaches wtype (a logging stand-in here, so nothing is typed)
with the right arguments: a letter as text, Shift as one capital, Ctrl held for one key, "-" and space as key names
(wtype would read them as an option or as nothing), Shift with Tab as a held modifier; held modifiers let go after one
key; a latched Super or Ctrl is also held down for real; Fn with Ins, Home, PgUp and Del sets the lighting; PrtSc,
ScrLk and Pause are real keys; a right click between the keys opens the keyboard's own menu (size, help, minimise,
close), and its Close and Hyprland's `toggle:keyboard` event close and open it."""
import json
import os
import sys
import time
from pathlib import Path

from ui import Input, check, commands, done, hypr_event
sys.path.insert(0, str(Path(sys.argv[0]).resolve().parent))
from centre_probes import TOML, toml, launch, centre_x

ENV_ERRORS = ("pipewire", "quickshell.network", "Network will not work")   # the sandbox has neither service
s = launch(sys.argv[1])

# the Keyboard tool is hidden by default; a stored list without it shows it
TOML.write_text(toml({"centre-island": {"toolsOrder": "keyboard,shuffle,wallpaper,picker,calendar,keybinds,settings,palette,mixer",
                                        "toolsHidden": "mixer,palette,shuffle"}}))
check(s.wait(lambda: "keyboard" in s.js("Settings.tools"), 5), "the Keyboard tool is listed once not hidden")
check(s.js("Deps.needs(['wtype'])") == "", "wtype counts as installed (its stand-in is on the path)")


def wtypes():
    return [json.loads(c.split(" ", 2)[2]) for c in commands() if c.startswith("RUN wtype ")]


def sent():
    """What the keys typed: the wtype runs, without the ones that hold a latched modifier down (holds())."""
    return [a for a in wtypes() if "-s" not in a]


def holds():
    return [a for a in wtypes() if "-s" in a]


# The driver places a layer surface by its anchors and margins; the centre island and the keyboard are centred by
# their own margin or by the compositor, so their items are clicked at positions worked out here.
W, H = int(os.environ.get("SLEEPYSHELL_TEST_W", "2560")), int(os.environ.get("SLEEPYSHELL_TEST_H", "1440"))


def panel():
    """The keyboard's left, top, width and height on the screen (its surface covers the screen; it moves inside it)."""
    kb = s.one(objectName="osk-panel")
    return kb["x"], kb["y"], kb["w"], kb["h"]


def key(name):
    s.click(objectName="osk-key-" + name)


def drag(dx, dy, button="left"):
    """A drag that starts in the panel's padding, just inside its top left corner (between the keys)."""
    x, y, _, _ = panel()
    Input.move(x + 4, y + 4)
    Input.send("press", button)
    for i in range(1, 11):
        Input.move(x + 4 + dx * i / 10, y + 4 + dy * i / 10)
        time.sleep(0.05)
    Input.send("release", button)
    time.sleep(0.4)


def space_menu():
    """A right click in the panel's padding, just inside its top left corner (between the keys)."""
    x, y, _, _ = panel()
    Input.click(x + 4, y + 4, "right")
    time.sleep(0.25)


def entry(name):
    s.click(objectName="osk-menu-" + name)


Input.move(centre_x(s), 12)
check(s.wait(lambda: s.visible(text="Keyboard")), "hovering the clock opens the control centre with the Keyboard tool")
# the tool's own click (a pointer click on a centre island tool does not land reliably on the test screen; the
# MenuItem it goes through is shared by every tool): it must run the Keyboard action
fired = s.js("""(function () { const c = Popouts.byName["clock"][0];
  let m = null;
  const find = it => { if (!m && it.label === "Keyboard" && typeof it.clicked === "function") m = it; for (let i = 0; i < it.children.length && !m; i++) find(it.children[i]); };
  find(c.contentItem);
  if (!m) return false;
  m.clicked();
  return true; })()""")
check(fired, "the Keyboard tool is a control centre item")
check(s.wait(lambda: s.visible(objectName="osk-key-k")), "the tool opens the keyboard")
check(s.wait(lambda: not s.visible(text="Keyboard")), "and closes the control centre")
Input.move(400, 500)

for k in ("k", "shift", "h", "ctrl", "c", "x", "-", "rshift", "1", "space", "backspace", "shift", "tab", "enter",
          "logo", "left", "caps", "a", "caps", "a", "up", "delete", "pgup", "f1", "esc"):
    key(k)
want = [["k"], ["H"], ["-M", "ctrl", "c", "-m", "ctrl"], ["x"], ["-k", "minus"], ["!"], ["-k", "space"], ["-k", "BackSpace"],
        ["-M", "shift", "-k", "Tab", "-m", "shift"], ["-k", "Return"], ["-M", "logo", "-k", "Left", "-m", "logo"], ["A"], ["a"],
        ["-k", "Up"], ["-k", "Delete"], ["-k", "Page_Up"], ["-k", "F1"], ["-k", "Escape"]]
check(s.wait(lambda: sent() == want, 5), "each key reaches wtype with the right arguments, in order", f"{sent()}")
check(holds() == [], "a latched Super or Ctrl is never held down for real (Hyprland took every click as Super+click)",
      f"{holds()}")
check(s.visible(text="!") and s.visible(text="{"), "number and sign keys show their shifted sign too, without Shift held")
tick, tilde = s.one(text="`"), s.one(text="~")   # "1" is on the numpad too
check(tilde["x"] > tick["x"] and abs(tilde["y"] - tick["y"]) <= 2, "beside the sign, not above it (\"` ~\", \"1 !\")",
      f"{tick} {tilde}")
check(s.visible(text="K") and s.visible(text="CapsLk"), "caps show capitals and the K557's words (CapsLk), typed text stays lower case")

# a right click is a Shift click; Shift does not stay on after it
for k in ("q", "2", "right", "w"):
    s.click(button="right" if k != "w" else "left", objectName="osk-key-" + k)
want += [["Q"], ["@"], ["-M", "shift", "-k", "Right", "-m", "shift"], ["w"]]
check(s.wait(lambda: sent() == want, 5), "a right click types the key with Shift, once", f"{sent()[len(want) - 4:]}")

before = panel()
drag(-200, -150)
after = panel()
# Qt starts a drag on the first move, so the first of the ten steps (20, 15) does not count
check(abs(after[0] - (before[0] - 180)) <= 2 and abs(after[1] - (before[1] - 135)) <= 2,
      "a drag between the keys moves the floating keyboard with the pointer", f"{before} -> {after}")
check(sent() == want, "the drag types nothing", f"{sent()[len(want):]}")

# Fn, left of Menu as on a real keyboard, turns an F key into what is printed on the user's Redragon K557 (F4 mute,
# F7 play/pause, F11 calculator ...), for one key as Shift does; a key Fn does nothing with stays itself
check(s.one(objectName="osk-key-fn")["x"] < s.one(objectName="osk-key-menu")["x"], "Fn sits left of Menu")
for k in ("fn", "f3", "f3", "fn", "f4", "fn", "f7", "fn", "f11", "fn", "tab"):
    key(k)
want += [["-k", "XF86AudioRaiseVolume"], ["-k", "F3"], ["-k", "XF86AudioMute"], ["-k", "XF86AudioPlay"],
         ["-k", "XF86Calculator"], ["-k", "Tab"]]
check(s.wait(lambda: sent() == want, 5), "Fn+F3 volume up, F4 mute, F7 play, F11 calculator, once each; Fn+Tab stays Tab",
      f"{sent()[len(want) - 6:]}")

# Fn with keys the K557 leaves free runs the shell's own tools: S the settings, W the wallpaper picker (P and R run
# theme.py, not started here), Space the next size (a held one only once: Space repeats), Esc closes; they type nothing
def popout_open(name):
    return s.js(f"Popouts.byName['{name}'].some(p => p.open)")


key("fn")
key("s")
check(s.wait(lambda: popout_open("settings") is True), "Fn+S opens the settings")
s.js("Popouts.byName['settings'].forEach(p => p.open = false)")
key("fn")
key("w")
check(s.wait(lambda: popout_open("wallpaper") is True), "Fn+W opens the wallpaper picker")
s.js("Popouts.byName['wallpaper'].forEach(p => p.open = false)")
w0 = panel()[2]
key("fn")
x, y, w, h = panel()
sp = s.one(objectName="osk-key-space")
Input.move(sp["x"] + sp["w"] / 2, sp["y"] + sp["h"] / 2)
Input.send("press", "left")
time.sleep(0.8)   # past the first repeat
Input.send("release", "left")
time.sleep(0.3)
w1 = panel()[2]
check(w1 > w0, "Fn+Space makes it one size larger", f"{w0} -> {w1}")
for _ in range(2):
    key("fn")
    key("space")
check(panel()[2] == w0, "and goes round the three sizes", f"{w0} {w1} {panel()[2]}")
check(sent() == want, "Fn with them types nothing, held or not", f"{sent()[len(want):]}")
key("s")
want += [["s"]]
check(s.wait(lambda: sent() == want, 5), "Fn lets go after one: S types s again", f"{sent()[len(want) - 1:]}")

# Fn with the keys marked 1 to 4 (Ins, Home, PgUp, Del) changes the backlight's effect, as on the K557; they type
# nothing, Del (which repeats) not even held
def light_mode():
    return s.js("Popouts.byName['keyboard'][0].lightMode")


modes = []
for k in ("home", "pgup", "insert"):
    key("fn")
    key(k)
    time.sleep(0.2)
    modes.append(light_mode())
key("fn")
dl = s.one(objectName="osk-key-delete")
Input.move(dl["x"] + dl["w"] / 2, dl["y"] + dl["h"] / 2)
Input.send("press", "left")
time.sleep(0.8)   # past the first repeat
Input.send("release", "left")
time.sleep(0.3)
modes.append(light_mode())
check(modes == [1, 2, 0, 3], "Fn+Home, PgUp, Ins and Del set the lighting effects 2, 3, 1 and 4", f"{modes}")
check(sent() == want, "and type nothing", f"{sent()[len(want):]}")

# over the navigation block are the real keyboard's PrtSc, ScrLk and Pause
for k in ("print", "scrolllock", "pause"):
    key(k)
want += [["-k", "Print"], ["-k", "Scroll_Lock"], ["-k", "Pause"]]
check(s.wait(lambda: sent() == want, 5), "PrtSc, ScrLk and Pause are keys", f"{sent()[len(want) - 3:]}")
for k in ("size", "minimize", "close"):
    check(not s.visible(objectName="osk-key-" + k), f"there is no {k} key")

# a numpad right of the navigation block, as on the full-size K557: + and Enter two rows tall, 0 two keys wide, the
# rows below them not pushed down; Num Lock (on at start) turns 7 into Home, as a real numpad does
kp = {k: s.one(objectName="osk-key-" + k) for k in ("pgup", "kp7", "kp9", "kpplus", "kp4", "kp0", "kp1", "kpenter", "a")}
check(kp["kp7"]["x"] > kp["pgup"]["x"] + kp["pgup"]["w"], "the numpad is right of the navigation block")
check(kp["kpplus"]["x"] > kp["kp9"]["x"] and kp["kpplus"]["h"] > 1.8 * kp["kp9"]["h"], "+ is right of 9 and two rows tall")
check(kp["kpenter"]["h"] > 1.8 * kp["kp1"]["h"] and kp["kp0"]["w"] > 1.8 * kp["kp1"]["w"], "numpad Enter is tall, 0 is wide")
check(kp["kp4"]["y"] == kp["a"]["y"], "the tall + does not push the row under it down", f"{kp['kp4']['y']} {kp['a']['y']}")
check(s.visible(objectName="osk-led-num") and s.visible(objectName="osk-led-caps"), "the lock lights sit over the numpad")
for k in ("kp7", "kpplus", "kp0", "kpenter", "kpdivide", "kpminus", "numlock", "kp7", "kpdecimal", "numlock", "kp7"):
    key(k)
want += [["-k", "KP_7"], ["-k", "KP_Add"], ["-k", "KP_0"], ["-k", "KP_Enter"], ["-k", "KP_Divide"],
         ["-k", "KP_Subtract"], ["-k", "KP_Home"], ["-k", "KP_Delete"], ["-k", "KP_7"]]
check(s.wait(lambda: sent() == want, 5), "numpad keys reach wtype; with Num Lock off 7 is Home and . is Del",
      f"{sent()[len(want) - 9:]}")

# the keyboard's own controls are in a menu, opened by a right click between the keys (not on a key, not by a drag)
check(not s.visible(objectName="osk-menu"), "the menu is not open after the right clicks on keys and the drag")
w0 = panel()[2]
space_menu()
check(s.wait(lambda: s.visible(objectName="osk-menu")), "a right click between the keys opens the keyboard's menu")
entry("size-l")
w1 = panel()[2]
check(s.wait(lambda: not s.visible(objectName="osk-menu")), "choosing an entry closes the menu")
space_menu()
entry("size-m")
check(w1 > w0 and panel()[2] == w0, "the menu's L makes it larger, M brings it back", f"{w0} {w1} {panel()[2]}")
space_menu()
x, y, w, h = panel()
Input.click(x + 4, y + h - 4)   # a left click between the keys, away from the menu
check(s.wait(lambda: not s.visible(objectName="osk-menu")), "a left click on the keyboard closes the menu unused")
check(sent() == want, "the menu types nothing", f"{sent()[len(want):]}")

# the menu's Help: a card with what Fn does with each key, and the other things a click can do
space_menu()
entry("help")
check(s.wait(lambda: s.visible(objectName="osk-help")), "the menu's Help shows the help card")
check(s.visible(text="Fn + F1 – F12") and s.visible(text="Fn + Ins / Home / PgUp / Del"),
      "it lists Fn with the F keys and the lighting keys")
s.click(objectName="osk-help")
check(s.wait(lambda: not s.visible(objectName="osk-help")), "a click on the card closes it")
check(sent() == want, "the help types nothing", f"{sent()[len(want):]}")
placed = panel()[:2]
space_menu()
entry("minimize")
check(s.wait(lambda: not s.visible(objectName="osk-key-k") and panel()[2] < 100), "minimise shrinks it to a small button")
drag(300, 100)
check(panel()[:2] != placed, "the small button can be dragged away", f"{placed} -> {panel()[:2]}")
s.click(objectName="osk-panel")
check(s.wait(lambda: s.visible(objectName="osk-key-k")), "a click on the button brings the keyboard back")
check(panel()[:2] == placed, "where it was before it was minimised", f"{placed} -> {panel()[:2]}")
space_menu()
entry("close")
check(s.wait(lambda: not s.visible(objectName="osk-key-k")), "the menu's Close closes the keyboard")
hypr_event("custom>>sleepyshell:toggle:keyboard")
check(s.wait(lambda: s.visible(objectName="osk-key-k")), "Hyprland's toggle:keyboard event opens it again")
key("fn")
key("esc")
check(s.wait(lambda: not s.visible(objectName="osk-key-k")), "Fn+Esc closes it")
check(sent() == want, "and types no Escape", f"{sent()[len(want):]}")
hypr_event("custom>>sleepyshell:toggle:keyboard")
check(s.wait(lambda: s.visible(objectName="osk-key-k")), "the event opens it again")
hypr_event("custom>>sleepyshell:toggle:keyboard")
check(s.wait(lambda: not s.visible(objectName="osk-key-k")), "and closes it")

errs = [e for e in s.errors() if not any(x in e for x in ENV_ERRORS)]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
