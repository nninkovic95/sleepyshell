.pragma library

// What the network title, pill and rows say, apart from Net so that it is tested with stand-in data
// (tests/tst_net_state.qml): a test cannot put a network of its own into Quickshell.Networking.
// `s` is Net.facts.

function title(s) {
    return (s.connecting ? "Connecting to " + s.connectingName : s.wiredUp ? "Wired" : s.wifiUp ? s.activeName : !s.hasWifi ? "No Wi-Fi adapter" : s.wifiEnabled ? "Not connected" : "Wi-Fi off") + (s.portal ? " · Sign-in needed" : s.noInternet ? " · No internet" : "");
}

function strengthGlyph(strength) {
    return strength > 0.8 ? 0xF0928 : strength > 0.55 ? 0xF0925 : strength > 0.3 ? 0xF0922 : 0xF091F;
}

// whether the pill shows the fan with its percentage
function showsWifi(s) {
    return (s.wifiUp || s.connecting) && !s.wiredUp;
}

function glyph(s) {
    if (s.wiredUp)
        return s.noInternet ? 0xF0202 : 0xF0200;
    if (!s.hasWifi || !s.wifiEnabled)
        return 0xF092D;
    if (!showsWifi(s))
        return 0xF092F;
    // without internet, the same strength with a "!": each strength glyph's alert variant is the next codepoint
    return strengthGlyph(s.strength) + (s.noInternet ? 1 : 0);
}

// the line under a network's name; `lock` is the glyph of a secured network, else ""
function rowSub(row) {
    if (row.failure !== "")
        return row.failure;
    const state = row.connecting ? "Connecting" : row.connected ? "Connected" : row.known ? "Saved" : "";
    return state + (row.lock !== "" ? (state !== "" ? "  " : "") + row.lock : "");
}
