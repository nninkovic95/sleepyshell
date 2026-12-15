"""Tier 1 (the session ends or the machine shuts down by a slip): the session menu opens from Hyprland's custom event;
a quick click on Shut down, Reboot or Log out does nothing but say to hold; only a press held until the ring is full
runs the command; Sleep runs at a click; Escape closes the menu.

Every command lands on a logging stand-in in the sandbox (no system bus either), so nothing is ever really run."""
# kit: alone
import sys
from ui import Shell, Input, check, done, commands, hypr_event

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
MENU = "Popouts.byName['session'][0]"


def open_menu():
    hypr_event("custom>>sleepyshell:toggle:session")
    return s.wait_visible(text="Shut down")


def ran(word):
    return [c for c in commands() if c.startswith("RUN ") and word in c]


check(open_menu(), "the session menu opens from Hyprland's custom event")

# the menu takes the press and the release (`held` changes twice); a command would have closed it (SessionMenu.qml, run)
for label, cmd in (("Shut down", "poweroff"), ("Reboot", "reboot")):
    took = s.changed(MENU, "held", 2, lambda: s.click(text=label, rest=False))
    check(took and s.js(MENU + ".open") is True and not ran(cmd), f"a quick click on {label} runs nothing", f"{ran(cmd)}")
# endHold shows a hint only after the ring has started filling. Release
# inside that range and read the hint after the release handler has run.
Input.move(*s.centre(s.settled(text="Log out")))
Input.send("press")
try:
    started = s.until("scan().items.some(e => e.obj.pressing && e.obj.hold > 0.02 && e.obj.hold < 1)", 2)
finally:
    hint = s.told(MENU, "heldChanged", MENU + ".hint", lambda: Input.send("release"), 2)
check(started and hint == "Hold to log out" and s.wait_visible(text=hint), "the menu says to hold", repr(hint))
check(s.js(MENU + ".open") is True and not ran("uwsm"), "a quick click on Log out runs nothing", f"{ran('uwsm')}")

item = s.one(text="Reboot")
Input.move(*s.centre(item))
Input.send("press")
s.until(MENU + ".open" + " === false")  # the ring is full: the menu closes and runs the command
Input.send("release")
check(s.command_event(lambda: ran("reboot")), "a held press on Reboot runs it once the ring is full", f"{commands()[-3:]}")
check(not ran("poweroff") and not ran("uwsm"), "nothing else ran")

check(open_menu(), "the menu opens again")
s.click(text="Sleep")
check(s.command_event(lambda: ran("suspend")), "Sleep runs at a click")
check(not ran("poweroff") and not ran("uwsm") and len(ran("reboot")) == 1, "and still nothing else ran", f"{commands()[-3:]}")
check(open_menu(), "and opens again")
Input.key("escape")
check(s.wait_gone(text="Shut down"), "Escape closes the menu")
env_errors = ("pipewire", "quickshell.network", "Network will not work")
errs = [e for e in s.errors() if not any(x in e for x in env_errors)]
check(not errs, "no QML errors (besides the sandbox's missing PipeWire and NetworkManager)", "; ".join(errs[:3]))
done()
