"""Tier 2 (a lock that cannot be unlocked without a working keyboard): the real Sleepylock on the test screen, unlocked
with the pointer alone through its on-screen keyboard, against the test PAM stack (ui.pam_stack; the account's own PAM
and pam_faillock are never asked).
  - the keyboard is closed until its button under the field is clicked;
  - clicked keys reach the password: Shift gives one capital, the symbols page gives digits and signs, Backspace
    removes the last character;
  - the on-screen Enter sends a wrong password to PAM once and the lock stays;
  - the right password, clicked in, unlocks and the lock's process ends with 0."""
import sys
from ui import Shell, Input, check, done, pam_stack

PASSWORD = "Sk7!x"
pam = pam_stack(PASSWORD)
calls = lambda: len((pam / "calls").read_text().splitlines()) if (pam / "calls").exists() else 0
s = Shell.launch(sys.argv[1], "sleepylock.qml", name="lock", pam=pam)
s.until("((a) => a.length && a)(scan().wins.map(w => w.info).filter(w => w.kind === 'lock' && w.visible))")

WINDOW = "scan().wins.find(w => w.info.kind === 'lock' && w.info.visible).obj.contentItem.Window.window"


def key(name):
    s.tap_key(name)
    if name == "symbols":
        # Switching pages rebuilds the rows. The new keys have their final
        # coordinates once Qt has presented the layout.
        check(s.told(WINDOW, "frameSwapped", "true", lambda: s.js(WINDOW + ".update()")),
              "the keyboard has drawn the new page")


check(not s.visible(objectName="osk-key-k"), "the keyboard starts closed")
toggle = s.until("find({objectName:'osk-toggle'}).length > 0")
check(bool(toggle), "a keyboard button shows under the field")
s.click(objectName="osk-toggle")
check(s.until("find({objectName:'osk-key-k'}).length > 0", 3), "the button opens the keyboard")

# a wrong one first: "k", then a stray "z" taken back with Backspace
for k in ("k", "z", "backspace", "enter"):
    key(k)
check(s.until("find({text:'Wrong password'}).length > 0"), "the on-screen Enter sends the typed text and a wrong one is refused")
check(calls() == 1 and s.proc.poll() is None, "one check, and the lock stays", f"{calls()} checks")

# Shift is one-shot: S then k; the symbols page for 7 and !, back to letters for x
for k in ("shift", "s", "k", "symbols", "7", "!", "symbols", "x"):
    key(k)
# Successful Enter tears down the driver. Process exit acknowledges the release.
s.key_down("enter")
Input.send("release", "left")
check(s.exited(10) and s.proc.returncode == 0, "the right password clicked in unlocks",
      f"exit {s.proc.poll()}, {calls()} checks")
check(calls() == 2, "exactly one more check", f"{calls()} checks")
errs = [e for e in s.errors() if "dbus" not in e.lower()]
check(not errs, "no QML errors", "; ".join(errs[:3]))
done()
