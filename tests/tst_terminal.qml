import QtTest
import "../services/Terminal.js" as Terminal

// The argument list that runs a program in each terminal. The last argument of argv stands for hostile text: it must
// stay one argument.
TestCase {
    name: "Terminal"

    readonly property var argv: ["sh", "-c", "a b; 'c'"]
    readonly property var opts: ({ cls: "my.class", title: "My title" })

    function test_command_data() {
        return [
            { tag: "kitty", before: ["kitty", "--class", "my.class", "--title", "My title", "-e"], bare: ["kitty", "-e"] },
            { tag: "foot", before: ["foot", "--app-id", "my.class", "--title", "My title"], bare: ["foot"] },
            { tag: "alacritty", before: ["alacritty", "--class", "my.class", "--title", "My title", "-e"], bare: ["alacritty", "-e"] },
            { tag: "wezterm", before: ["wezterm", "start", "--class", "my.class", "--"], bare: ["wezterm", "start", "--"] },
            { tag: "ghostty", before: ["ghostty", "--class=my.class", "--title=My title", "-e"], bare: ["ghostty", "-e"] },
            { tag: "konsole", before: ["konsole", "-p", "tabtitle=My title", "-e"], bare: ["konsole", "-e"] },
            { tag: "gnome-terminal", before: ["gnome-terminal", "--class=my.class", "--title=My title", "--"], bare: ["gnome-terminal", "--"] },
            { tag: "xterm", before: ["xterm", "-class", "my.class", "-T", "My title", "-e"], bare: ["xterm", "-e"] },
            // one the list does not know gets no options it might not take
            { tag: "st", before: ["st", "-e"], bare: ["st", "-e"] }
        ];
    }
    function test_command(row) {
        const run = ["sh", "-c", "a b; 'c'"];
        compare(Terminal.command(row.tag, argv, opts), row.before.concat(run));
        compare(Terminal.command(row.tag, argv), row.bare.concat(run));
        compare(Terminal.command(row.tag, argv, { cls: "", title: "" }), row.bare.concat(run));
        compare(argv, run);
    }
}
