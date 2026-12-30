import QtQuick
import QtTest
import "../services/NetState.js" as NetState

// What the network title, pill and rows say while Wi-Fi switches from one network to another.
TestCase {
    name: "NetState"

    // Wi-Fi on, the old network dropped, the new one not up yet
    function switching(more) {
        return Object.assign({
            wiredUp: false,
            wifiUp: false,
            hasWifi: true,
            wifiEnabled: true,
            activeName: "",
            connecting: true,
            connectingName: "Cafe",
            strength: 0.9,
            portal: false,
            noInternet: false
        }, more);
    }

    function test_title_names_the_network_being_joined() {
        compare(NetState.title(switching()), "Connecting to Cafe");
    }

    function test_title_after_a_failed_connection() {
        compare(NetState.title(switching({ connecting: false, connectingName: "" })), "Not connected");
    }

    function test_title_while_a_cable_is_plugged_in() {
        compare(NetState.title(switching({ wiredUp: true })), "Connecting to Cafe");
    }

    function test_pill_keeps_the_fan_and_percentage() {
        compare(NetState.showsWifi(switching()), true);
        compare(NetState.glyph(switching()), 0xF0928);
    }

    function test_pill_after_a_failed_connection() {
        const s = switching({ connecting: false, connectingName: "", strength: 0 });
        compare(NetState.showsWifi(s), false);
        compare(NetState.glyph(s), 0xF092F);
    }

    function test_pill_stays_wired() {
        compare(NetState.showsWifi(switching({ wiredUp: true })), false);
        compare(NetState.glyph(switching({ wiredUp: true })), 0xF0200);
    }

    function test_row_says_connecting() {
        compare(NetState.rowSub({ failure: "", connecting: true, connected: false, known: true, lock: "L" }), "Connecting  L");
        compare(NetState.rowSub({ failure: "", connecting: true, connected: false, known: false, lock: "" }), "Connecting");
    }

    function test_row_keeps_the_failure_reason() {
        compare(NetState.rowSub({ failure: "Could not connect", connecting: true, connected: false, known: true, lock: "L" }), "Could not connect");
    }

    function test_row_at_rest() {
        compare(NetState.rowSub({ failure: "", connecting: false, connected: false, known: true, lock: "L" }), "Saved  L");
        compare(NetState.rowSub({ failure: "", connecting: false, connected: false, known: false, lock: "L" }), "L");
        compare(NetState.rowSub({ failure: "", connecting: false, connected: true, known: true, lock: "" }), "Connected");
    }
}
