"""Tier 1 for the kit (a watching viewer that could act on the test screen): the watch mode's VNC server (wayvnc with
the exact flags of common/ui/session.sh, on a Unix socket in the run folder) takes no input from a viewer.

A minimal RFB client (stdlib) clicks a workspace dot of the real bar through VNC. As a control, the same click
through a wayvnc started without --disable-input must switch the workspace (so the test can fail); with the watch
mode's flags nothing may happen. No viewer is shown anywhere: everything stays inside the sandbox."""
import os
import socket
import struct
import subprocess
import sys
from ui import Shell, check, done, commands, RUN


def rfb_click(path, x, y):
    """Connect as a VNC viewer over the Unix socket, then press and release the left button at x, y."""
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    c.settimeout(10)
    c.connect(str(path))
    def recv(n):
        b = bytearray()
        while len(b) < n:
            chunk = c.recv(n - len(b))
            if not chunk:
                raise ConnectionError("the server closed the connection")
            b += chunk
        return b
    version = recv(12)
    c.sendall(b"RFB 003.008\n")
    types = recv(recv(1)[0])
    if 1 not in types:
        raise ConnectionError(f"no 'None' security type offered: {list(types)}")
    c.sendall(b"\x01")
    if struct.unpack(">I", recv(4))[0] != 0:
        raise ConnectionError("security handshake failed")
    c.sendall(b"\x01")  # ClientInit, shared
    w, h = struct.unpack(">HH", recv(4))
    pixel_bytes = recv(16)[0] // 8
    recv(struct.unpack(">I", recv(4))[0])
    # Request a non-incremental raw update after the pointer events. Its reply
    # confirms that the server has processed the preceding messages on this socket.
    c.sendall(struct.pack(">BBHi", 2, 0, 1, 0))
    for mask in (0, 1, 0):
        c.sendall(struct.pack(">BBHH", 5, mask, int(x), int(y)))
    c.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, 1, 1))
    kind, _, count = struct.unpack(">BBH", recv(4))
    if kind != 0 or not count:
        raise ConnectionError("no framebuffer update")
    for _ in range(count):
        _, _, rw, rh, encoding = struct.unpack(">HHHHi", recv(12))
        if encoding != 0:
            raise ConnectionError("unexpected framebuffer encoding")
        recv(rw * rh * pixel_bytes)
    c.close()
    return version, (w, h)


def start_vnc(flags, sock):
    p = subprocess.Popen(["wayvnc", *flags, str(sock)], stdout=open(RUN / f"{sock.name}.log", "w"), stderr=subprocess.STDOUT)
    Shell.file_event(sock, sock.is_socket, 5)
    return p


s = Shell.launch(sys.argv[1], "shell.qml", name="bar")
s.still()
asked = lambda n: [c for c in commands() if c.startswith("HYPR") and f"workspace = {n}" in c]
dot = lambda n: s.centre(s.one(props={"wsId": n}))

watch_flags = os.environ["UI_VNC_FLAGS"].split()
check("--disable-input" in watch_flags and watch_flags[-1] == "--unix-socket", "the watch mode's flags disable input and use a Unix socket",
      f"{watch_flags}")

# control: input enabled, the click must work
control_flags = [f for f in watch_flags if f != "--disable-input"]
p = start_vnc(control_flags, RUN / "control.sock")
version, size = rfb_click(RUN / "control.sock", *dot(2))
p.terminate()
p.wait(5)
check(version.startswith(b"RFB ") and size == (2560, 1440), "a VNC client connects over the socket and sees the test screen", f"{version!r} {size}")
check(s.command_event(lambda: asked(2), 5), "control: without --disable-input a click through VNC reaches the bar",
      (RUN / "control.sock.log").read_text()[-600:])

# the watch mode's own flags: nothing may reach the screen
p = start_vnc(watch_flags, RUN / "watch.sock")
rfb_click(RUN / "watch.sock", *dot(4))
p.terminate()
p.wait(5)
# a click by the test's own pointer, after it: once the bar has that one, it would have had the viewer's too
focused = s.js("Hyprland.focusedWorkspace ? Hyprland.focusedWorkspace.id : -1")
s.click(props={"wsId": 3})
check(s.command_event(lambda: asked(3), 5), "a click by the test's own pointer reaches the bar")
check(not asked(4), "with the watch mode's flags a click through VNC reaches nothing", f"{asked(4)}")
check(focused == 2, "the focused workspace is unchanged", str(focused))
done()
