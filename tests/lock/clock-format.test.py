"""Tier 3 (the lock looks wrong): the lock screen's clock follows the clockFormat setting like the centre island's clock
(#89), against the test PAM stack (ui.pam_stack).
  - with the default settings the clock shows hours and minutes, as before;
  - with clockFormat = "HH:mm:ss" it shows seconds too."""
import re
import sys
from ui import Shell, Input, check, done, pam_stack, RUN

pam = pam_stack("sleepytest-pass")
TOML = RUN / "s/sleepysettings.toml"


def clock_texts(s, pattern):
    """The visible texts of the lock windows that are a time in the given form."""
    wins = [i for i, w in enumerate(s.windows()) if w["kind"] == "lock" and w["visible"]]
    return [t for i in wins for t in s.texts(i) if re.fullmatch(pattern, t)]


def lock_and_read(name, pattern):
    s = Shell.launch(sys.argv[1], "sleepylock.qml", name=name, pam=pam)
    found = s.wait(lambda: clock_texts(s, pattern))
    Input.type("sleepytest-pass")
    Input.key("enter")
    ended = s.wait(lambda: s.proc.poll() is not None, 10)
    errs = [e for e in s.errors() if "dbus" not in e.lower()]
    if not ended:
        s.stop()
    return found, errs


found, errs = lock_and_read("lock-default", r"\d\d:\d\d")
check(found, "default settings: the clock shows hours and minutes")
check(not errs, "default settings: no QML errors", "; ".join(errs[:3]))

TOML.write_text('[centre-island]\nclockFormat = "HH:mm:ss"\n')
found, errs = lock_and_read("lock-seconds", r"\d\d:\d\d:\d\d")
check(found, 'clockFormat = "HH:mm:ss": the clock shows seconds', f"{found}")
check(not errs, "with seconds: no QML errors", "; ".join(errs[:3]))
done()
