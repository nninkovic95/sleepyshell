"""Tier 2 (the machine suspends when it should not, or not when it should): the critical-battery countdown
(services/LowBattery.qml) on a simulated battery (Battery.simulate), with the grace period shortened to a few seconds
and notify-send and systemctl as the kit's stand-ins (commands.log) (#36).
  - at criticalPct while discharging: one "Battery critical" notification and a countdown;
  - charge jitter (one step above criticalPct and back while still discharging) neither restarts the countdown nor
    sends a second warning;
  - an "unknown" battery state for a moment is no plug-in: no "Charger connected", the countdown runs on;
  - the countdown ends in one `systemctl suspend`;
  - plugging in during a countdown cancels it: "Charger connected", and no suspend."""
import json
import sys
import time
from ui import Shell, check, done, commands

GRACE = 6
s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
calls = lambda name, text="": [c for c in commands() if c.startswith(f"RUN {name} ") and text in c]
critical = lambda: calls("notify-send", "Battery critical")
suspends = lambda: [c for c in calls("systemctl") if json.loads(c.split(" ", 2)[2]) == ["suspend"]]


def battery(status, percent):
    s.js(f'Battery.simulate = ({{ present: true, status: "{status}", percent: {percent} }})')


s.js(f"lowBattery.graceSeconds = {GRACE}")
battery("discharging", 50)
time.sleep(0.5)
battery("discharging", 4)
check(s.wait(lambda: len(critical()) == 1, 5), "at criticalPct: one critical notification", f"{critical()}")
check(s.wait(lambda: 0 < s.js("lowBattery.countdown") < GRACE, 3), "and a countdown runs", f"{s.js('lowBattery.countdown')}")

time.sleep(1.2)
battery("discharging", 6)
time.sleep(0.3)
battery("discharging", 4)
time.sleep(0.3)
left = s.js("lowBattery.countdown")
check(len(critical()) == 1, "charge jitter sends no second warning", f"{len(critical())} warnings")
check(0 < left < GRACE - 1, "charge jitter does not restart the countdown", f"{left} s left of {GRACE}")

battery("unknown", 4)
time.sleep(0.3)
battery("discharging", 4)
time.sleep(0.3)
check(not calls("notify-send", "Charger connected"), 'an "unknown" state for a moment is not a plug-in', f"{calls('notify-send')}")
check(s.js("lowBattery.countdown") > 0, "and the countdown runs on", f"{s.js('lowBattery.countdown')}")

check(s.wait(lambda: len(suspends()) == 1, GRACE + 2), "the countdown ends in one suspend", f"{calls('systemctl')}")
check(s.js("lowBattery.countdown") == 0, "and is over")

# a second countdown, cancelled by the charger (the critical warning re-arms once the charge is back above criticalPct)
battery("charging", 50)
time.sleep(0.5)
battery("discharging", 4)
check(s.wait(lambda: len(critical()) == 2, 5), "a new critical level starts a new countdown", f"{len(critical())} warnings")
battery("charging", 4)
check(s.wait(lambda: calls("notify-send", "Charger connected"), 3), "plugging in cancels it with a notification")
time.sleep(GRACE + 1)
check(len(suspends()) == 1 and s.js("lowBattery.countdown") == 0, "and no second suspend", f"{calls('systemctl')}")

# the sandbox has no PipeWire, NetworkManager or power-profiles-daemon
env_errors = ("dbus", "pipewire", "quickshell.network", "Network will not work", "powerprofiles")
errs = [e for e in s.errors() if not any(x in e.lower() for x in (x.lower() for x in env_errors))]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
