.pragma library

// What the Widget and its Dropdown say about batteries, apart from them so that it is tested with stand-in devices
// (tests/tst_bt_battery.qml): a test cannot put a device of its own into Quickshell.Bluetooth.

// whole percent of a connected device that reports its battery, else -1
function percent(device) {
    return device.connected && device.batteryAvailable ? Math.round(device.battery * 100) : -1;
}

// the same as text, "" when it reports none
function note(device) {
    const p = percent(device);
    return p < 0 ? "" : p + "%";
}

// the lowest of them, -1 when no device reports one
function lowest(devices) {
    return devices.map(percent).reduce((low, p) => p >= 0 && (low < 0 || p < low) ? p : low, -1);
}

// the figure beside the Widget's glyph: the lowest battery, else how many devices are connected
function figure(devices) {
    const low = lowest(devices);
    if (low >= 0)
        return low + "%";
    const count = devices.filter(d => d.connected).length;
    return count > 0 ? String(count) : "";
}
