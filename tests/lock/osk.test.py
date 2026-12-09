"""Tier 2 (a lock that cannot be unlocked without a working keyboard): the real Sleepylock on the test screen, unlocked
with the pointer alone through its on-screen keyboard, against the test PAM stack (ui.pam_stack; the account's own PAM
and pam_faillock are never asked).
  - the keyboard is closed until its button under the field is clicked;
  - clicked keys reach the password: Shift gives one capital, the symbols page gives digits and signs, Backspace
    removes the last character;
  - the on-screen Enter sends a wrong password to PAM once and the lock stays;
  - the right password, clicked in, unlocks and the lock's process ends with 0."""
import sys
from ui import Shell, check, done, pam_stack

PASSWORD = "Sk7!x"
pam = pam_stack(PASSWORD)
calls = lambda: len((pam / "calls").read_text().splitlines()) if (pam / "calls").exists() else 0
s = Shell.launch(sys.argv[1], "sleepylock.qml", name="lock", pam=pam)
s.wait(lambda: [w for w in s.windows() if w["kind"] == "lock" and w["visible"]])

key = lambda name: s.click(objectName="osk-key-" + name)
check(not s.visible(objectName="osk-key-k"), "the keyboard starts closed")
toggle = s.wait(lambda: s.find(objectName="osk-toggle"))
check(bool(toggle), "a keyboard button shows under the field")
s.click(objectName="osk-toggle")
check(s.wait(lambda: s.visible(objectName="osk-key-k"), 3), "the button opens the keyboard")

# a wrong one first: "k", then a stray "z" taken back with Backspace
for k in ("k", "z", "backspace", "enter"):
    key(k)
check(s.wait(lambda: s.visible(text="Wrong password")), "the on-screen Enter sends the typed text and a wrong one is refused")
check(calls() == 1 and s.proc.poll() is None, "one check, and the lock stays", f"{calls()} checks")

# Shift is one-shot: S then k; the symbols page for 7 and !, back to letters for x
for k in ("shift", "s", "k", "symbols", "7", "!", "symbols", "x", "enter"):
    key(k)
check(s.wait(lambda: s.proc.poll() is not None, 10) and s.proc.returncode == 0, "the right password clicked in unlocks",
      f"exit {s.proc.poll()}, {calls()} checks")
check(calls() == 2, "exactly one more check", f"{calls()} checks")
errs = [e for e in s.errors() if "dbus" not in e.lower()]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
