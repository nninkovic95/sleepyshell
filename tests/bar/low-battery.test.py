"""Tier 2 (the machine suspends when it should not, or not when it should): the critical-battery countdown
(services/LowBattery.qml) on a simulated battery (Battery.simulate), with the grace period shortened where it must end
and notify-send and systemctl as the kit's stand-ins (commands.log) (#36).
  - at criticalPct while discharging: one "Battery critical" notification and a countdown;
  - charge jitter (one step above criticalPct and back while still discharging) neither restarts the countdown nor
    sends a second warning;
  - an "unknown" battery state for a moment is no plug-in: no "Charger connected", the countdown runs on;
  - the countdown ends in one `systemctl suspend`;
  - plugging in during a countdown cancels it: "Charger connected", and no suspend."""
import json
import sys
from pathlib import Path
from ui import Shell, check, done, commands

# the run's own copy of the service tells whether its countdown timer runs; QML gives no other way to reach a Scope's timer
service = Path(sys.argv[1]) / "services/LowBattery.qml"
code = service.read_text()
GRACE_LINE = "    property int graceSeconds: 60\n"
if code.count(GRACE_LINE) != 1 or "id: tick\n" not in code:
    sys.exit("FAIL services/LowBattery.qml changed: this test cannot find its countdown timer")
service.write_text(code.replace(GRACE_LINE, GRACE_LINE + "    readonly property bool kitTicking: tick.running\n"))

s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
calls = lambda name, text="": [c for c in commands() if c.startswith(f"RUN {name} ") and text in c]
critical = lambda: calls("notify-send", "Battery critical")
connected = lambda: calls("notify-send", "Charger connected")
suspends = lambda: [c for c in calls("systemctl") if json.loads(c.split(" ", 2)[2]) == ["suspend"]]


def battery(status, percent):
    s.js(f'Battery.simulate = ({{ present: true, status: "{status}", percent: {percent} }})')


def next_step(left):
    """Pause until the countdown went on below `left`; returns where it is (None: it did not go on)."""
    return s.until(f"lowBattery.countdown > 0 && lowBattery.countdown < {left} && lowBattery.countdown", 4)


# a long countdown, so the steps below never race its end; each step waits for the countdown's own next second
GRACE = 60
s.js(f"lowBattery.graceSeconds = {GRACE}")
battery("discharging", 50)
battery("discharging", 4)
check(s.command_event(lambda: len(critical()) == 1, 5), "at criticalPct: one critical notification", f"{critical()}")
left = next_step(GRACE)
check(left, "and a countdown runs", f"{s.js('lowBattery.countdown')}")

battery("discharging", 6)
battery("discharging", 4)
now = next_step(left or GRACE)
check(now, "charge jitter does not restart the countdown", f"{s.js('lowBattery.countdown')} s left, {left} s before")
check(len(critical()) == 1, "charge jitter sends no second warning", f"{len(critical())} warnings")

battery("unknown", 4)
then = next_step(now or GRACE)
battery("discharging", 4)
check(then and next_step(then), "an \"unknown\" state for a moment: the countdown runs on", f"{s.js('lowBattery.countdown')}")
check(not connected(), 'an "unknown" state for a moment is not a plug-in', f"{calls('notify-send')}")

battery("charging", 50)
check(s.command_event(lambda: len(connected()) == 1, 5), "plugging in cancels it with a notification")
check(s.js("lowBattery.countdown") == 0 and not suspends(), "and no suspend", f"{calls('systemctl')}")

# a short countdown, to its end (the critical warning re-armed when the charger was connected)
GRACE = 3
s.js(f"lowBattery.graceSeconds = {GRACE}")
battery("discharging", 4)
check(s.command_event(lambda: len(critical()) == 2, 5), "a new critical level starts a new countdown", f"{len(critical())} warnings")
check(s.command_event(lambda: len(suspends()) == 1, GRACE + 5), "the countdown ends in one suspend", f"{calls('systemctl')}")
check(s.js("lowBattery.countdown") == 0, "and is over")

# a short countdown, cancelled by the charger: past the time of its end nothing was suspended
battery("charging", 50)
battery("discharging", 4)
check(s.js("lowBattery.countdown") == GRACE, "a third critical level starts a countdown", f"{s.js('lowBattery.countdown')}")
ticking = s.js("lowBattery.kitTicking")
battery("charging", 4)
check(s.command_event(lambda: len(connected()) == 2, 5), "plugging in cancels it too", f"{len(connected())} notifications")
# nothing is left that could suspend: the countdown's own timer has stopped
check(ticking is True and s.js("lowBattery.kitTicking") is False, "the countdown's timer ran and has stopped",
      f"during: {ticking}, after: {s.js('lowBattery.kitTicking')}")
check(len(suspends()) == 1 and s.js("lowBattery.countdown") == 0, "and no second suspend", f"{calls('systemctl')}")
check(s.command_event(lambda: len(critical()) == 3, 5), "one warning for each countdown", f"{len(critical())} warnings")

# the sandbox has no PipeWire, NetworkManager or power-profiles-daemon
env_errors = ("dbus", "pipewire", "quickshell.network", "Network will not work", "powerprofiles")
errs = [e for e in s.errors() if not any(x in e.lower() for x in (x.lower() for x in env_errors))]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
