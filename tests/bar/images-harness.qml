// Harness of tests/bar/local-images.sh, copied into the root of the tree under test and run there with
// `qs -p` on the offscreen platform (nothing is drawn on a real screen). It holds the tree's real notification
// cards, toasts and tray, plus one control image pointed at the request counter (it must be fetched: proof that a
// fetch would be seen). Once every expected notification and tray item is in and no image is loading any more (an
// image that asks the network stays in loading until the counter has answered, so its request is counted by then), it
// prints one line "RESULT <json>" and quits; after 25 s it prints what it has.
// Environment: T3_PORT (the counter), T3_NOTIFS and T3_TRAY (how many to wait for), T3_NAME (an icon the theme has),
// T3_PIC (a local PNG).
import QtQuick
import Quickshell
import Quickshell.Services.SystemTray
import qs.services
import qs.sleepybar.widgets.notifications
import qs.sleepybar.widgets.tray
import "services/LocalImage.js" as LocalImage

Scope {
    id: h
    readonly property string port: Quickshell.env("T3_PORT") ?? ""
    readonly property int wantNotifs: Number(Quickshell.env("T3_NOTIFS") ?? "0")
    readonly property int wantTray: Number(Quickshell.env("T3_TRAY") ?? "0")
    readonly property string name: Quickshell.env("T3_NAME") ?? ""
    readonly property string pic: Quickshell.env("T3_PIC") ?? ""
    readonly property bool ready: Notifs.list.length >= wantNotifs && SystemTray.items.values.length >= wantTray
    property bool done: false

    // the pure checks: [what, got, expected]
    function units() {
        const r = [];
        const u = "http://127.0.0.1:" + h.port + "/unit.png";
        const t = (what, got, want) => r.push([what, got, want]);
        for (const s of [u, "https://127.0.0.1:" + h.port + "/u.ico", "ftp://127.0.0.1/x.png", "data:image/png;base64,AAAA",
                "qrc:/x.png", "file://127.0.0.1/x.png", "image://other/x", "//127.0.0.1/x.png", ""])
            t("only(" + s + ")", LocalImage.only(s), "");
        for (const s of ["file:///a.png", "image://icon/a", "image://qsimage/1/2", "image://qspixmap/1/2"])
            t("only(" + s + ")", LocalImage.only(s), s);
        t("fileUrl(/a b#c?.png)", LocalImage.fileUrl("/a b#c?.png"), "file:///a%20b%23c%3F.png");
        t("fileUrl(relative)", LocalImage.fileUrl("a.png"), "");
        t("fileUrl(//host/a)", LocalImage.fileUrl("//host/a.png"), "");
        t("fromFileUrl(file:/a.png)", LocalImage.fromFileUrl("file:/a.png"), "file:///a.png");
        t("fromFileUrl(file://localhost/a.png)", LocalImage.fromFileUrl("file://localhost/a.png"), "file:///a.png");
        t("fromFileUrl(file://host/a.png)", LocalImage.fromFileUrl("file://127.0.0.1/a.png"), "");
        t("fromFileUrl(file:////host/a.png)", LocalImage.fromFileUrl("file:////127.0.0.1/a.png"), "");
        t("localIcon(theme name)", Notifs.localIcon(h.name), "image://icon/" + h.name);
        t("localIcon(missing name)", Notifs.localIcon("sleepyshell-test-no-such-icon"), "");
        t("localIcon(path)", Notifs.localIcon(h.pic), "file://" + h.pic);
        t("localIcon(url)", Notifs.localIcon(u), "");
        t("localIcon(name?path=)", Notifs.localIcon(h.name + "?path=/tmp"), "");
        t("tray(name?path=url)", tray.iconSource("image://icon/sleepyshell-test-no-such-icon?path=http://127.0.0.1:" + h.port + "/d"), "");
        t("tray(name?path=/dir)", tray.iconSource("image://icon/sleepyshell-test-no-such-icon?path=/tmp/d/"), "file:///tmp/d/sleepyshell-test-no-such-icon");
        t("tray(theme name?path=)", tray.iconSource("image://icon/" + h.name + "?path=/tmp/d"), "image://icon/" + h.name);
        t("tray(url)", tray.iconSource(u), "");
        t("tray(icon url)", tray.iconSource("image://icon/" + u), "");
        t("tray(icon missing name)", tray.iconSource("image://icon/sleepyshell-test-no-such-icon"), "");
        t("tray(icon theme name)", tray.iconSource("image://icon/" + h.name), "image://icon/" + h.name);
        t("tray(icon path)", tray.iconSource("image://icon/" + h.pic), "file://" + h.pic);
        t("tray(icon file url with host)", tray.iconSource("image://icon/file://127.0.0.1/x.png"), "");
        return r;
    }

    function find(obj, name) {
        for (const c of obj.children) {
            if (c.objectName === name)
                return c;
            const r = h.find(c, name);
            if (r)
                return r;
        }
        return null;
    }

    // what each tray delegate draws: its icon, or the glyph in its place
    function trayShown() {
        const out = {};
        for (const c of tray.children) {
            if (c.modelData === undefined)
                continue;
            const icon = h.find(c, "trayIcon");
            const glyph = h.find(c, "trayGlyph");
            out[c.modelData.id] = { icon: icon ? icon.visible : null, glyph: glyph ? glyph.visible : null };
        }
        return out;
    }

    function report() {
        if (h.done)
            return;
        h.done = true;
        const cards = [];
        for (let i = 0; i < cardRep.count; i++) {
            const c = cardRep.itemAt(i);
            const tt = toastRep.itemAt(i);
            cards.push({ summary: c.notif?.summary ?? "", image: String(c.notif?.image ?? ""), appIcon: String(c.notif?.appIcon ?? ""),
                sources: c.iconSources, card: c.iconSource, toast: tt ? tt.iconSource : null });
        }
        const shown = h.trayShown();
        const trays = SystemTray.items.values.map(it => ({ id: it.id, raw: String(it.icon), src: tray.iconSource(it.icon),
            icon: shown[it.id]?.icon ?? null, glyph: shown[it.id]?.glyph ?? null }));
        console.log("RESULT " + JSON.stringify({ control: control.status, units: h.units(), cards: cards, tray: trays }));
        Qt.callLater(Qt.exit, 0);
    }

    // the first image in the window that is still loading
    function loading(obj) {
        if (obj.status === Image.Loading && obj.source !== undefined && obj.statusChanged)
            return obj;
        for (const c of obj.children) {
            const r = h.loading(c);
            if (r)
                return r;
        }
        return null;
    }

    // report once nothing loads; until then ask again when the image found has its answer
    function settled() {
        const img = h.loading(column);
        if (!img) {
            h.report();
            return;
        }
        const again = () => {
            img.statusChanged.disconnect(again);
            Qt.callLater(h.settled);
        };
        img.statusChanged.connect(again);
    }

    onReadyChanged: if (ready) Qt.callLater(h.settled)

    Timer {
        running: true
        interval: 25000
        onTriggered: h.report()
    }

    FloatingWindow {
        implicitWidth: 520
        implicitHeight: 1800

        Column {
            id: column
            width: 500

            Image {
                id: control
                width: 16
                height: 16
                source: "http://127.0.0.1:" + h.port + "/control.png"
            }

            Repeater {
                id: cardRep
                model: Notifs.list
                NotifCard {
                    required property var modelData
                    notif: modelData
                    width: 500
                }
            }

            Repeater {
                id: toastRep
                model: Notifs.list
                CompactToast {
                    required property var modelData
                    notif: modelData
                    width: 500
                }
            }

            Tray {
                id: tray
                bar: null
            }
        }
    }
}
