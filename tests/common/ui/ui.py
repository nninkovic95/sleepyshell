"""ui.py: what a whole-window test uses, inside a sandbox with the private desktop of session.sh running.

    from ui import Shell, check, done
    s = Shell.launch(tree, "sleepysettings.qml")      # a run copy's entry file, with the driver added
    s.click(text="Keybinds")                           # through the virtual pointer, at the item's place on screen
    s.until("win.tab === 'keybinds'")
    check(s.visible(text="Export…"), "the Export button shows")
    done()                                             # exit 1 if any check failed

Clicks and keys go through the test compositor's virtual devices (wlinput.py), so a hidden, covered or disabled
control does not answer, as for a user. The driver (driver.qml) reports where items are and runs read-only
expressions in the root's context.

No test sleeps for a guessed time; it pauses until the shell signals:
    s.until("Osk.open")        a state is true (a JS expression; the shell looks, the test is told)
    s.still()                  nothing on screen moves any more; s.still("expression") for one value
    s.seen(state, action)      a state was true on a drawn frame, however short
    s.changed(...)             a property changed so many times
    s.after(ms)                "and nothing happens": all the shell had due within ms has run, by the shell's own timers
    s.file_event(path, check)        a state outside the shell (a fake's log, a file)
"""
import json
import os
import select
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wait_for

RUN = Path(os.environ.get("UI_RUN") or os.environ["SLEEPYSHELL_SANDBOX"])
KIT = Path(os.environ["KIT"])
_fails = 0


def check(ok, what, detail=""):
    global _fails
    print(("PASS " if ok else "FAIL ") + what + ("" if ok or detail == "" else f": {detail}"), flush=True)
    _fails += 0 if ok else 1
    return bool(ok)


def done():
    sys.exit(1 if _fails else 0)


def recording_gaps(rows):
    """What a frame recording (Shell.record_stop) missed: rows inside the motion (from the first change to the last)
    that saw other than exactly one change since the row before, which is the check that counts; also frame numbers
    skipped between rows (FrameAnimation numbers its own ticks, so a stalled render shows as a row with two changes, not
    as a skipped number), an empty recording, or one that saw no change at all. An empty list means it is complete."""
    if not rows:
        return ["nothing was recorded"]
    gaps = [f"frame {a[0]} -> {b[0]}" for a, b in zip(rows, rows[1:]) if b[0] - a[0] != 1]
    changed = [i for i in range(1, len(rows)) if rows[i][1] != rows[i - 1][1]]
    if not changed:
        return gaps + ["no change was recorded"]
    for i in range(changed[0], changed[-1] + 1):
        seen = rows[i][1] - rows[i - 1][1]
        if seen != 1:
            gaps.append(f"frame {rows[i][0]} saw {seen} changes")
    return gaps


def commands():
    """The calls the fakes and the stand-in Hyprland logged, one string per line."""
    p = RUN / "commands.log"
    return p.read_text().splitlines() if p.exists() else []


def hypr_event(*lines):
    subprocess.run([sys.executable, "-I", str(KIT / "common/ui/fakehypr.py"), "event", str(RUN), *lines], check=True)


def pam_stack(password):
    """A PAM stack in RUN/pam that accepts only `password` (pam_exec and a script; no account, no pam_faillock), and
    the run copy's lock pointed at it. Returns the folder."""
    d = RUN / "pam"
    d.mkdir(exist_ok=True)
    (d / "password").write_text(password)
    check = d / "check.sh"
    check.write_text('#!/bin/sh\n# test PAM: the typed password arrives on stdin; only the one in the file next to this script passes;\n'
                     '# every check is counted in calls (a test can tell that nothing reached PAM)\n'
                     'IFS= read -r -d "" typed || true\n'
                     'echo check >>"$(dirname "$0")/calls"\n'
                     '[ "$typed" = "$(cat "$(dirname "$0")/password")" ]\n')
    check.chmod(0o755)
    stack = f"auth required pam_exec.so expose_authtok quiet {check}\naccount required pam_permit.so\n"
    (d / "login").write_text(stack)
    return d


class Input:
    @staticmethod
    def send(*words):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(30)
            c.connect(os.environ["UI_INPUT"])
            c.sendall((" ".join(map(str, words)) + "\n").encode())
            answer = c.makefile().readline().strip()
        if answer != "ok":
            raise RuntimeError(f"input {words}: {answer}")

    @classmethod
    def click(cls, x, y, button="left"):
        """Each command returns after its Wayland round trip."""
        cls.move(x, y)
        cls.send("press", button)
        cls.send("release", button)

    at = (0, 0)   # where the pointer is

    @classmethod
    def move(cls, x, y):
        cls.at = round(x), round(y)
        cls.send("move", *cls.at)

    @classmethod
    def type(cls, text):
        cls.send("type", text)

    @classmethod
    def key(cls, *names):
        cls.send("key", *names)


def sway_tree():
    return json.loads(subprocess.run(["swaymsg", "-t", "get_tree", "-r"], capture_output=True, text=True, check=True).stdout)


def floating_rects(pid):
    out = []

    def walk(n):
        if n.get("pid") == pid:
            out.append((n.get("name") or "", n["rect"]))
        for k in n.get("nodes", []) + n.get("floating_nodes", []):
            walk(k)
    walk(sway_tree())
    return out


class Shell:
    """One Quickshell instance of a run copy's entry file, with the driver."""
    live = []  # the launched instances, the newest last

    def __init__(self, entry, proc, log, server):
        self.entry, self.proc, self.log, self.server = entry, proc, log, server
        self.conn, self.buf, self.asked = None, b"", 0
        self.lock = threading.Lock()
        Shell.live.append(self)

    @classmethod
    def launch(cls, tree, entry_name, env=None, name=None, timeout=30, pam=None):
        tree = Path(tree)
        if "sleepylock" in entry_name and not pam:
            # the account's own PAM counts failed tries (pam_faillock); a lock test only ever uses the test stack
            raise RuntimeError("a lock test must pass pam=pam_stack(...)")
        entry = tree / f"sleepytest-{Path(entry_name).stem}.qml"
        subprocess.run([sys.executable, "-I", str(KIT / "common/ui/prepare.py"), str(tree)] + (["--pam", str(pam)] if pam else []), check=True)
        subprocess.run([sys.executable, "-I", str(KIT / "common/ui/inject.py"), str(tree / entry_name), str(entry)], check=True)
        log = RUN / f"{name or Path(entry_name).stem}.log"
        sock = RUN / f"driver-{len(cls.live)}.sock"
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(sock))
        server.listen(4)
        e = dict(os.environ)
        e.update(env or {})
        e["SLEEPYTEST_SOCK"] = str(sock)
        proc = subprocess.Popen(["qs", "-p", str(entry)], stdout=open(log, "w"), stderr=subprocess.STDOUT, env=e)
        s = cls(entry, proc, log, server)
        ok = wait_for.until(lambda: s.loaded() is not None, [log], timeout, proc.pid)
        if not ok or not s.loaded():
            s.stop()
            raise RuntimeError(f"{entry_name} did not load:\n" + "\n".join(s.errors()[:20]))
        if s.until("true", timeout) is not True:
            raise RuntimeError(f"{entry_name}: the driver does not answer")
        return s

    def loaded(self):
        t = self.log.read_text(errors="replace")
        if "Configuration Loaded" in t:
            return True
        if "Failed to load configuration" in t or self.proc.poll() is not None:
            return False
        return None

    def connect(self, timeout):
        """The driver's newest connection: a reloaded shell has a new driver, which connects again."""
        while select.select([self.server], [], [], 0)[0]:
            self.drop()
            self.conn = self.server.accept()[0]
        if self.conn and select.select([self.conn], [], [], 0)[0] and not self.read():
            self.drop()
        if not self.conn:
            if not select.select([self.server], [], [], timeout)[0]:
                raise RuntimeError("the driver does not connect")
            self.conn = self.server.accept()[0]

    def drop(self):
        if self.conn:
            self.conn.close()
        self.conn, self.buf = None, b""

    def read(self):
        chunk = self.conn.recv(1 << 20)
        self.buf += chunk
        return chunk

    def ask(self, op, *args, timeout=20.0):
        """One question to the driver; pauses until its answer comes."""
        with self.lock:
            self.connect(timeout)
            self.asked += 1
            try:
                self.conn.sendall((json.dumps({"id": self.asked, "op": op, "args": args}) + "\n").encode())
                end = time.monotonic() + timeout
                while True:
                    while b"\n" in self.buf:
                        line, self.buf = self.buf.split(b"\n", 1)
                        got = json.loads(line)
                        if got["id"] == self.asked:
                            return got["value"]
                    if not select.select([self.conn], [], [], max(0, end - time.monotonic()))[0]:
                        raise RuntimeError(f"the driver does not answer: {op} {str(args)[:200]}")
                    if not self.read():
                        raise ConnectionResetError
            except OSError:
                self.drop()
                raise RuntimeError(f"the shell closed or reloaded during: {op} {str(args)[:200]}") from None

    def signal(self, op, *args, timeout):
        """ask, for a question that is answered later; asked again if the shell reloads meanwhile."""
        end = time.monotonic() + timeout + 20
        while True:
            try:
                got = self.ask(op, *args, timeout=max(1.0, end - time.monotonic()))
            except RuntimeError:
                if self.conn or self.proc.poll() is not None or time.monotonic() > end:
                    raise
                continue
            if isinstance(got, dict) and set(got) == {"error"}:
                raise RuntimeError(f"driver: {op} {args}: {got['error']}")
            return got

    def until(self, state, timeout=10.0):
        """Pause until `state` (a JS expression, the driver's find() is in scope) is true in the shell. Returns its value,
        None if it never was."""
        return self.signal("until", state, round(timeout * 1000), timeout=timeout)

    def still(self, value="", frames=6, timeout=3.0):
        """Pause until nothing moved for `frames` frames: the value of a JS expression, by default every visible item's
        place, size and opacity. Returns whether it came to rest."""
        return self.signal("still", value, frames, round(timeout * 1000), timeout=timeout) is True

    def frames(self, n, timeout=20.0):
        """Pause until the shell's animation clock ticked n times."""
        return self.signal("frames", n, timeout=timeout)

    def told(self, target, signal, value, action, timeout=10.0):
        """Do `action`, then pause until `signal` of `target` (a JS expression) fires. Returns what the shell then says: the
        `value` expression once every handler of that event has run. Also the way to check that something did NOT happen:
        the shell has handled the event, so its answer is final. None if the signal never came."""
        got = self.ask("listen", target, signal, value)
        if got is not True:
            raise RuntimeError(f"driver: cannot listen to {target}.{signal}: {got}")
        action()
        return self.signal("heard", round(timeout * 1000), timeout=timeout)

    def key_down(self, name, button="left"):
        """Press a virtual key through its MouseArea. The driver arms the signal before input."""
        key = "osk-key-" + name
        item = self.one(objectName=key)
        Input.move(*self.centre(item))
        area = (f"Array.from(scan().items.find(e => e.obj.objectName === {json.dumps(key)} && e.obj.visible)"
                ".obj.data).find(o => o.pressedButtons !== undefined)")
        if not self.told(area, "pressedChanged", "true", lambda: Input.send("press", button), 3):
            Input.send("release", button)
            raise RuntimeError(f"{key} did not receive the press")
        return area

    def key_up(self, area, button="left"):
        """MouseArea emits released before clicked. Read the result after the handlers finish."""
        if not self.told(area, "released", "true", lambda: Input.send("release", button), 3):
            raise RuntimeError("the virtual key did not receive the release")

    def tap_key(self, name, button="left"):
        self.key_up(self.key_down(name, button), button)

    def received(self, timeout=5.0):
        """Pause until the shell has received all the pointer did so far: the pointer moves one pixel and back, and the
        window under it confirms it. The compositor sends input in order, so an earlier click or hover has been handled
        too: the signal for "a click here changes nothing". Returns whether the confirmation came."""
        x, y = Input.at
        self.js("sleepytestDriver.pointerStart()")
        try:
            Input.move(x + 1, y)
            Input.move(x, y)
            return self.until("sleepytestDriver.pointerCame()", timeout) is True
        finally:
            self.js("sleepytestDriver.pointerStop()")

    def after(self, ms):
        """Pause until a timer of ms ended in the shell itself. Timers end in the order they are due, so all the shell had
        due within ms has run: a check that something did NOT happen holds on a slow machine too."""
        return self.signal("after", round(ms), timeout=ms / 1000)

    def call(self, target, fn, *args):
        """A function of the instance's own IPC target (as a script would call it), e.g. call("sleepysettings", "stage", k, v)."""
        r = subprocess.run(["qs", "-p", str(self.entry), "ipc", "call", target, fn, *map(str, args)], capture_output=True, text=True, timeout=20)
        return r.stdout.strip()

    def js(self, code):
        return self.ask("js", code)

    def record_start(self, probe, target, prop):
        """Start the driver's frame recorder: `probe` (a JS expression) is kept every frame, with the frame number and
        the count of `prop` changes on `target` (a JS expression). The probe is wrapped in parentheses so it never
        starts with a bracket on the command line."""
        r = self.ask("recordStart", f"({probe})", target, prop)
        if r != "ok":
            raise RuntimeError(f"frame recorder did not start: {r}")

    def record_stop(self):
        """Stop the recorder; its rows, each [frame, changes so far, probe value]."""
        return self.ask("recordStop") or []

    def seen(self, state, action, timeout=10.0):
        """Do `action`, then pause until the shell has drawn a frame on which `state` (a JS expression; the driver's
        find() is in scope) is true. Returns the seconds from the action to that frame, None if it never came. The shell
        looks on every frame and notes the time itself, so a slow test neither misses a short state nor adds its own
        time to the answer."""
        self.record_start(f"[Date.now(), !!({state})]", "sleepytestDriver", "recFrames")
        try:
            t0 = time.time()
            action()
            self.until("recLog.some(r => r[2][1] === true || !Array.isArray(r[2]))", timeout)
        finally:
            rows = self.record_stop()
        broken = [v for _, _, v in rows if not isinstance(v, list)]
        if broken:
            raise RuntimeError(f"seen({state!r}): {broken[0]}")
        return next((v[0] / 1000 - t0 for _, _, v in rows if v[1] and v[0] / 1000 >= t0), None)

    def changed(self, target, prop, times, action, timeout=10.0):
        """Do `action`, then pause until `prop` of `target` (a JS expression) has changed `times` times. The shell counts
        its own change signals, so no change is missed, however short. Returns whether they came."""
        self.record_start("null", target, prop)
        try:
            action()
            return self.until(f"recChanges >= {times}", timeout) is True
        finally:
            self.record_stop()

    def windows(self):
        return self.ask("windows") or []

    def find(self, **spec):
        return self.ask("find", spec) or []

    def visible(self, **spec):
        return bool(self.find(**spec))

    def texts(self, win):
        return self.ask("texts", win) or []

    def one(self, top=False, **spec):
        """The one visible item that matches; with top=True the topmost of several (a page with two alike fields)."""
        found = self.find(**spec)
        if top and found:
            return min(found, key=lambda e: (e["y"], e["x"]))
        if len(found) != 1:
            raise LookupError(f"{spec}: {len(found)} visible matches")
        return found[0]

    def origin(self, item):
        """Where the item's window sits on the test screen: a layer surface from its anchors and margins (the driver
        works it out), any other window from the compositor's tree."""
        if item["winKind"] in ("panel", "lock"):
            return item["winX"], item["winY"]
        rects = floating_rects(self.proc.pid)
        match = [r for n, r in rects if n == item["winTitle"]] or [r for _, r in rects]
        if not match:
            raise LookupError(f"window {item['winTitle']!r} is not on screen")
        return match[0]["x"], match[0]["y"]

    def centre(self, item):
        """Where to click an item on the test screen; an item off the screen's edge cannot be clicked by a user either."""
        ox, oy = self.origin(item)
        x, y = ox + item["x"] + item["w"] / 2, oy + item["y"] + item["h"] / 2
        sw, sh = int(os.environ.get("SLEEPYSHELL_TEST_W", "2560")), int(os.environ.get("SLEEPYSHELL_TEST_H", "1440"))
        if not (0 <= x < sw and 0 <= y < sh):
            raise LookupError(f"{item['type']} {item['text']!r} is off the {sw}x{sh} screen at {x:.0f},{y:.0f}")
        return ox + item["x"] + item["w"] / 2, oy + item["y"] + item["h"] / 2

    def reveal(self, tries=40, **spec):
        """Bring an item on screen as a user would: open the page's collapsed Advanced section if the item is in one,
        then scroll with the mouse wheel until it shows. Returns the visible match, or None."""
        hidden = self.find(all=True, **spec)
        if hidden and not self.find(**spec) and self.find(all=True, type="AdvancedSection", props={"expanded": False}):
            for header in self.find(type="CollapseHeader", props={"open": False}):
                if header["winTitle"] == hidden[0]["winTitle"]:
                    Input.click(*self.centre(header))
                    self.still()
        for _ in range(tries):
            seen = self.find(**spec)
            if seen:
                return seen[0]
            hidden = self.find(all=True, **spec)
            if not hidden:
                return None
            h = hidden[0]
            win = next((w for w in self.windows() if w["index"] == h["win"]), None)
            if not win:
                return None
            ox, oy = self.origin(h)
            Input.move(ox + win["width"] * 0.6, oy + win["height"] / 2)
            Input.send("scroll", 3 if h["y"] > win["height"] / 2 else -3)
            self.still(f"find({json.dumps(dict(spec, all=True))}).map(e => e.y)", frames=4)
        return None

    def settled(self, top=False, timeout=3.0, **spec):
        """The item once it has stopped moving (a bar or dialog that slides in): its place is the same on 4 frames."""
        self.still(f"find({json.dumps(spec)}).map(e => [e.x, e.y, e.winX, e.winY])", frames=4, timeout=timeout)
        return self.one(top=top, **spec)

    def click(self, button="left", top=False, rest=True, **spec):
        """Click an item, then pause until all it started to move stands still (rest=False: go on at once)."""
        if not self.find(**spec):
            self.reveal(**spec)
        item = self.settled(top=top, **spec)
        Input.click(*self.centre(item), button)
        if rest:
            self.rest()
        return item

    def rest(self, timeout=1.5):
        """still(), for after an action that may also close the shell."""
        try:
            return self.still(timeout=timeout)
        except RuntimeError:
            if self.proc.poll() is None:
                raise
            return True

    # --- settings window helpers -------------------------------------------------------------------------------
    def row(self, key):
        """The visible row of a settings key."""
        return next(iter(self.find(props={"key": key})), None)

    def toggle(self, key):
        """Click the switch of a key's row, as a user does."""
        return self.click(type="Toggle", inside={"props": {"key": key}})

    def button(self, text, **spec):
        """Click the button with this text (a BarButton: its label alone would match twice)."""
        return self.click(type="BarButton", text=text, **spec)

    def dialog_button(self, text):
        """Click a button of the open question (the page's own buttons stay visible behind its dimmer)."""
        return self.click(type="BarButton", text=text, inside={"type": "ConfirmDialog"})

    def apply(self):
        return self.button("Apply")

    def tab(self, label, expect=True):
        """Open a tab from its sidebar entry (the entry once it stopped moving; the sidebar re-sorts after a search).
        expect=False: one click only, for a test that expects a question instead of the tab."""
        self.until(f"find({{ text: {json.dumps(label)} }}).some(e => e.x < 200)", 5)  # a cleared search brings the entries back
        for _ in range(2 if expect else 1):
            entry = [e for e in self.find(text=label) if e["x"] < 200]
            if not entry:
                raise LookupError(f"no sidebar entry {label!r}")
            self.still()  # the sidebar slides back after a search; read the entry again once it stands
            entry = [e for e in self.find(text=label) if e["x"] < 200] or entry
            Input.click(*self.centre(entry[0]))
            if not expect:
                self.still()
                return True
            if self.until(f"win.current.label === {json.dumps(label)}", 3):
                return True
        return False

    def dialog(self):
        """The open question of the settings window (ConfirmDialog): its title, the lines it shows (the exact line or
        file content of an ask-first prompt), and its buttons; None when none is open."""
        lines = [e["text"] for e in self.find(inside={"objectName": "dialogLine"}) if e["text"]]
        mark = self.find(objectName="dialogMark")
        if not mark and not lines:
            return None
        win = (mark or self.find(objectName="dialogLine"))[0]["win"]
        return {"lines": lines, "texts": self.texts(win)}

    def bar_icons(self):
        """The bar's visible icons (Glyph items in the islands' surface) by their widget: {name: vertical centre}. The
        name is the nearest objectName up the tree, else the type of the widget the icon sits in."""
        js = """(function () {
          const out = {};
          for (const e of sleepytestDriver.scan().items) {
            const o = e.obj;
            if (sleepytestDriver.typeName(o) !== "Glyph" || !o.visible || o.text === "" || e.win.info.type !== "Sleepybar") continue;
            let h = o.parent;
            while (h && !h.objectName && h.parent && !/^(Clipboard|PrivacyPill|Network|Notifications|Updates|Bluetooth)/.test(sleepytestDriver.typeName(h)))
              h = h.parent;
            const name = (h && (h.objectName || sleepytestDriver.typeName(h))) || "?";
            const p = o.mapToItem(null, 0, 0);
            out[name] = Math.round((p.y + o.height / 2) * 10) / 10;
          }
          return out;
        })()"""
        return self.js(js) or {}

    def stored(self, key):
        return self.js(f"Settings.stored({json.dumps(key)})")

    def staged(self):
        return self.js("Settings.pending") or {}

    def hover(self, **spec):
        Input.move(*self.centre(self.one(**spec)))

    def equals(self, expression, expected, timeout=10.0):
        """One IPC request, including when the expected value is false or an array."""
        return self.until(f"JSON.stringify({expression}) === JSON.stringify({json.dumps(expected)})", timeout)

    def exited(self, timeout=10.0):
        try:
            self.proc.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False

    @staticmethod
    def file_event(path, check, timeout=10.0):
        """Check the initial state and subsequent inotify events, including atomic replacement."""
        def changed():
            try:
                return check()
            except FileNotFoundError:
                return False
        return wait_for.until(changed, [path], timeout)

    def command_event(self, check, timeout=10.0):
        return self.file_event(RUN / "commands.log", check, timeout)

    def wait_visible(self, timeout=10.0, **spec):
        return self.until(f"(function () {{ const f = find({json.dumps(spec)}); return f.length ? f : null; }})()", timeout) or []

    def wait_gone(self, timeout=10.0, **spec):
        return self.until(f"find({json.dumps(spec)}).length === 0", timeout) is True

    def errors(self):
        """QML errors and script exceptions in this instance's log."""
        bad = ("ERROR", "TypeError", "ReferenceError", "is not a type", "Cannot assign", "Unable to assign", "is not defined",
               "is not a function", "Cannot read property", "Binding loop")
        lines = self.log.read_text(errors="replace").splitlines() if self.log.exists() else []
        return [l for l in lines if any(b in l for b in bad)]

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# --- screenshots -----------------------------------------------------------------------------------------------------

def shot(path, region=None):
    """grim of the test compositor's screen (or region (x, y, w, h)) into path."""
    cmd = ["grim"]
    if region:
        x, y, w, h = map(round, region)
        cmd += ["-g", f"{x},{y} {w}x{h}"]
    subprocess.run(cmd + [str(path)], check=True)
    return Path(path)


def read_png(path):
    """(width, height, rows of RGBA bytes) of an 8-bit RGB or RGBA PNG, as grim writes them."""
    data = Path(path).read_bytes()
    pos, idat, w = 8, b"", 0
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            if depth != 8 or ctype not in (2, 6):
                raise ValueError("only 8-bit RGB/RGBA PNGs")
            bpp = 4 if ctype == 6 else 3
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line) if bpp == 4 else bytes(v for px in range(w) for v in (*line[px * 3:px * 3 + 3], 255)))
        prev = line
    return w, h, rows


def write_png(path, w, h, rows):
    raw = b"".join(b"\0" + r for r in rows)
    chunk = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b) & 0xFFFFFFFF)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def compare(actual, name, tolerance=0.002, channel=24):
    """Compare a screenshot with the reference tests/refs/NAME.png. A pixel differs when a channel is off by more than
    `channel`; the check passes when at most `tolerance` of the pixels differ. On a failure (or a missing reference)
    the actual image and a diff go to RUN/failed/, which run-ui.sh copies to tests/jobs/failed/<run>/. References are
    only ever written by `tests/run.sh --update-refs`."""
    ref = KIT / "refs" / f"{name}.png"
    keep = RUN / "failed"  # run-ui.sh copies it to tests/jobs/failed/ after the sandbox ends
    if os.environ.get("SLEEPYSHELL_UPDATE_REFS") == "1":
        keep.mkdir(parents=True, exist_ok=True)
        (keep / f"{name}.png").write_bytes(Path(actual).read_bytes())
        print(f"note: --update-refs: {name}.png kept as a candidate reference; nothing was compared", flush=True)
        return True, "reference candidate kept"
    if not ref.exists():
        keep.mkdir(parents=True, exist_ok=True)
        (keep / f"{name}.png").write_bytes(Path(actual).read_bytes())
        return False, f"no reference {ref.name}; actual kept in {keep}"
    aw, ah, arows = read_png(actual)
    rw, rh, rrows = read_png(ref)
    if (aw, ah) != (rw, rh):
        keep.mkdir(parents=True, exist_ok=True)
        (keep / f"{name}.png").write_bytes(Path(actual).read_bytes())
        return False, f"size {aw}x{ah}, reference {rw}x{rh}"
    bad, diff = 0, []
    for ra, rr in zip(arows, rrows):
        line = bytearray()
        for i in range(0, len(ra), 4):
            off = max(abs(ra[i + k] - rr[i + k]) for k in range(3)) > channel
            bad += off
            line += b"\xff\x00\x00\xff" if off else bytes((rr[i] // 4, rr[i + 1] // 4, rr[i + 2] // 4, 255))
        diff.append(bytes(line))
    share = bad / (aw * ah)
    if share > tolerance:
        keep.mkdir(parents=True, exist_ok=True)
        (keep / f"{name}.png").write_bytes(Path(actual).read_bytes())
        write_png(keep / f"{name}-diff.png", aw, ah, diff)
        return False, f"{share:.2%} of pixels differ (allowed {tolerance:.2%}); actual and diff in {keep}"
    return True, f"{share:.3%} differ"
