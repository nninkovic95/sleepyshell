pragma Singleton
import Quickshell
import Quickshell.Io

// Sends the on-screen keyboard's key presses (sleepybar/popups/keyboard/OskPanel.qml) to the focused window through
// wtype, over the compositor's virtual keyboard: the panel never takes keyboard focus, so the window typed into keeps
// it. One wtype call per press, queued so fast presses arrive in order. The arguments are an array, never a shell line.
// A typed character is never one of them: every user of the machine can read the arguments of a running program.
Singleton {
    id: root

    // { command, typed }: what still has to run, and what it gets on its input
    property var queue: []
    readonly property bool busy: proc.running || root.queue.length > 0
    // the keyboard is open or closed for the whole desktop; the focused monitor's panel shows it
    property bool shown: false

    // text: one printable character typed as is; key: an XKB key name (Return, BackSpace, Left, …).
    // mods: held for this one press, from ctrl, alt, logo, shift.
    function text(ch, mods) {
        root.send(["-"], mods, ch);   // "-": wtype reads the text from its input
    }
    function key(name, mods) {
        root.send(["-k", name], mods);
    }
    // a key held and let go as two presses (push-to-talk on Menu): -P presses it, -p lets it go
    function hold(name, down) {
        root.send([down ? "-P" : "-p", name], []);
    }

    // forgets what still waits, so it is not typed into another window later; a held key is still let go
    function drop() {
        root.queue = root.queue.filter(press => ["-P", "-p"].includes(press.command[1]));
    }

    function send(args, mods, typed) {
        const m = mods ?? [];
        const down = m.reduce((a, x) => a.concat(["-M", x]), []);
        const up = m.reduce((a, x) => a.concat(["-m", x]), []);
        // a wtype that hangs holds the queue; past this many waiting presses new ones are dropped, not stored forever.
        // Never the release of a held key: it would stay down.
        if (root.queue.length >= 64 && args[0] !== "-p")
            return;
        root.queue = root.queue.concat([{ command: ["wtype"].concat(down, args, up), typed: typed ?? "" }]);
        if (!proc.running)
            root.next();
    }

    function next() {
        if (root.queue.length === 0)
            return;
        const press = root.queue[0];
        proc.command = press.command;
        proc.typed = press.typed;
        proc.stdinEnabled = true;
        proc.running = true;
        root.queue = root.queue.slice(1);
    }

    Process {
        id: proc
        property string typed: ""
        // closed after the character: wtype types once its input has ended
        onStarted: {
            write(typed);
            stdinEnabled = false;
        }
        // on running, not exited: a wtype that fails to start may send no exit, and the queue must still move on
        onRunningChanged: if (!running)
            root.next()
    }
}
