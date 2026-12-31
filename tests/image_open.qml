import QtQuick
import Quickshell
import qs.services

// The harness of tests/image_open.py, which copies it as shell.qml into a throwaway shell folder: it says which
// path the shell takes from a notification, then clicks "Open" on the files the runner made. What would be
// launched goes to the runner (SLEEPYSHELL_APPS_LOG).
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property string dir: Quickshell.env("OPENTEST_DIR")

    function note(image) {
        return { image: image, appIcon: "", appName: "test", hints: {} };
    }

    Component.onCompleted: {
        const paths = ["evil.desktop%00.png", "a%0Ab.png", "a%7F.png", "good%20one.png"].map(n => Notifs.imagePath(note("file://" + t.dir + "/" + n)));
        console.log("OPENTEST " + JSON.stringify(paths));
        // an SVG is no picture for the click, a screenshot's neither: it does what the sender's action says
        let acted = 0;
        const shot = Object.assign(note(t.dir + "/drawing.svg"), { appName: "hyprshot", resident: true,
            actions: [{ identifier: "default", invoke: () => acted++ }] });
        const path = Notifs.screenshotPath(shot);
        Notifs.activate(shot);
        console.log("OPENTEST-SVG " + JSON.stringify([path, acted]));
        Notifs.openImage(note(t.dir + "/page.png"));
        Notifs.openImage(note(t.dir + "/good one.png"));
        Qt.callLater(Qt.quit); // at once it is ignored: the event loop has not started
    }
}
