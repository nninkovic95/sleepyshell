import QtQuick
import QtTest
import "../sleepybar/widgets/bluetooth/BtBattery.js" as BtBattery

// The battery figures of the Bluetooth Widget: the lowest one on the Widget, one per device in its Dropdown.
TestCase {
    name: "BtBattery"

    function device(connected, reports, battery) {
        return { connected: connected, batteryAvailable: reports, battery: battery };
    }

    function test_each_device() {
        compare(BtBattery.percent(device(true, true, 0.456)), 46);
        compare(BtBattery.percent(device(true, true, 0)), 0);
        compare(BtBattery.note(device(true, true, 0)), "0%");
    }

    function test_a_device_that_reports_none_has_none() {
        compare(BtBattery.percent(device(true, false, 0)), -1);
        compare(BtBattery.percent(device(false, true, 0.5)), -1);
        compare(BtBattery.note(device(true, false, 0)), "");
    }

    function test_widget_shows_the_lowest() {
        const devices = [device(true, true, 0.8), device(true, true, 0.3), device(true, false, 0), device(false, true, 0.1)];
        compare(BtBattery.lowest(devices), 30);
        compare(BtBattery.figure(devices), "30%");
    }

    function test_widget_without_a_battery_counts_the_devices() {
        const devices = [device(true, false, 0), device(true, false, 0), device(false, false, 0)];
        compare(BtBattery.lowest(devices), -1);
        compare(BtBattery.figure(devices), "2");
        compare(BtBattery.figure([]), "");
    }
}
