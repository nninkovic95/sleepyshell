pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Sends the on-screen keyboard's key presses (sleepybar/popups/keyboard/OskPanel.qml) to the focused window through
// wtype, over the compositor's virtual keyboard: the panel never takes keyboard focus, so the window typed into keeps
// it. One wtype call per press, queued so fast presses arrive in order. The arguments are an array, never a shell line.
// Typed text is never one of them: every user of the machine can read the arguments of a running program.
// wtype runs in a sandbox (bwrap) that has the Wayland socket and the programs in /usr, but no home folder, network or
// session bus. Without bwrap nothing is typed: there is no way around the sandbox.
Singleton {
    id: root

    // { command, typed }: what still has to run, and what it gets on its input
    property var queue: []
    readonly property bool busy: proc.running || root.queue.length > 0
    // the keyboard is open or closed for the whole desktop; the focused monitor's panel shows it
    property bool shown: false
    onShownChanged: if (shown)
        told = false
    // a failure is told once for each opening, not for each key
    property bool told: false

    // WAYLAND_DISPLAY is a name in the runtime folder, or a whole path
    readonly property string display: Quickshell.env("WAYLAND_DISPLAY") || "wayland-0"
    readonly property string socket: display.startsWith("/") ? display : Quickshell.env("XDG_RUNTIME_DIR") + "/" + display
    // /tmp is an empty folder of 1 MB in memory: wtype writes its keymap there. The rest is read-only. UTF-8, or wtype cannot read é from its input
    readonly property var sandbox: ["bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
        "--clearenv", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--size", "1048576", "--tmpfs", "/tmp", "--ro-bind", socket, "/run/wayland-0", "--remount-ro", "/",
        "--setenv", "PATH", "/usr/local/bin:/usr/bin", "--setenv", "LC_ALL", "C.UTF-8",
        "--setenv", "XDG_RUNTIME_DIR", "/run", "--setenv", "WAYLAND_DISPLAY", "wayland-0", "--"]

    // may the keyboard open? Says which program is missing when it may not
    function usable() {
        const why = Deps.needs(Settings.toolRequires.keyboard);
        if (why !== "")
            root.tell("The on-screen keyboard cannot open", why);
        return why === "";
    }
    function failed(why) {
        if (root.told)
            return;
        root.told = true;
        root.tell("The on-screen keyboard could not type", why);
    }
    function tell(title, body) {
        Quickshell.execDetached(["notify-send", "-a", "Sleepy Shell", title, body]);
    }

    // text: one printable character typed as is (it is already the shifted one); key: an XKB key name (Return, BackSpace,
    // Left, …), withShift: with Shift held for this one press.
    // There is no Ctrl, Alt or Super: the keyboard is a backup for writing. If one is ever added: for a character from its
    // input wtype sends a new keymap after it has pressed Ctrl, which lets go of Ctrl.
    function text(ch) {
        root.send(["-"], ch);   // "-": wtype reads the text from its input
    }
    function key(name, withShift) {
        root.send(withShift ? ["-M", "shift", "-k", name, "-m", "shift"] : ["-k", name]);
    }
    // a key held and let go as two presses (push-to-talk on Menu): -P presses it, -p lets it go
    function hold(name, down) {
        // its press was forgotten: there is nothing to let go
        if (!down && !root.held && !root.queue.some(press => press.command[1] === "-P"))
            return;
        root.send([down ? "-P" : "-p", name]);
    }

    // a key is down in the focused window
    property bool held: false

    // forgets what still waits, so it is not typed into another window later; a held key is still let go
    function drop() {
        root.queue = root.held ? root.queue.filter(press => press.command[1] === "-p").slice(0, 1) : [];
    }

    function send(args, typed) {
        // a wtype that hangs holds the queue; past this many waiting presses new ones are dropped, not stored forever.
        // Never the release of a held key: it would stay down.
        if (root.queue.length >= 64 && args[0] !== "-p")
            return;
        root.queue = root.queue.concat([{ command: ["wtype"].concat(args), typed: typed ?? "" }]);
        if (!proc.running)
            root.next();
    }

    function next() {
        if (root.queue.length === 0)
            return;
        const press = root.queue[0];
        if (["-P", "-p"].includes(press.command[1]))
            root.held = press.command[1] === "-P";
        proc.command = root.sandbox.concat(press.command);
        proc.typed = press.typed;
        proc.begun = false;
        proc.stdinEnabled = true;
        limit.restart();
        proc.running = true;
        root.queue = root.queue.slice(1);
    }

    // a wtype that hangs would hold the queue for good: it is ended, and what waited behind it is forgotten. Restarted for
    // each press: bound to `running` it would go on from one press to the next
    Timer {
        id: limit
        interval: 3000
        onTriggered: {
            root.failed("wtype took too long and was ended.");
            root.drop();
            proc.signal(9);
        }
    }

    Process {
        id: proc
        // thrown away: without a reader the Shell keeps all of it in memory
        stdout: SplitParser {
            splitMarker: ""
        }
        stderr: SplitParser {
            splitMarker: ""
        }
        property string typed: ""
        property bool begun: false
        // closed after the character: wtype types once its input has ended
        onStarted: {
            begun = true;
            write(typed);
            stdinEnabled = false;
        }
        onExited: code => {
            if (code !== 0)
                root.failed("wtype or its sandbox (bwrap) ended with an error.");
        }
        // on running, not exited: a wtype that fails to start may send no exit, and the queue must still move on
        onRunningChanged: {
            if (running)
                return;
            limit.stop();
            if (!begun) {
                root.failed("The sandbox (bwrap) did not start.");
                root.shown = false;   // no key can work
            }
            root.next();
        }
    }
}
