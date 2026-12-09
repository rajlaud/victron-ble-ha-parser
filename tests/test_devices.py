"""Tests for all supported device types."""

import pytest
from home_assistant_bluetooth import BluetoothServiceInfo
from syrupy.assertion import SnapshotAssertion

from victron_ble_ha_parser import VictronBluetoothDeviceData

# Test data from upstream keshavdv/victron-ble test suite

DEVICES = {
    "battery_monitor": {
        "name": "SmartShunt",
        "advertisement": "100289a302b040af925d09a4d89aa0128bdef48c6298a9",
        "key": "aff4d0995b7d1e176c0c33ecb9e70dcd",
    },
    "battery_sense": {
        "name": "Smart Battery Sense",
        "advertisement": "1000a4a3025f150d8dcbff517f30eb65e76b22a04ac4e1",
        "key": "0da694539597f9cf6c613cde60d7bf05",
    },
    "solar_charger": {
        "name": "BlueSolar MPPT",
        "advertisement": "100242a0016207adceb37b605d7e0ee21b24df5c",
        "key": "adeccb947395801a4dd45a2eaa44bf17",
    },
    "dc_dc_converter": {
        "name": "Orion Smart DC-DC",
        "advertisement": "1000c0a304121d64ca8d442b90bbdf6a8cba",
        "key": "64ba49f1a8562e45197a8e1fe50d7658",
    },
    "dc_energy_meter": {
        "name": "DC Energy Meter",
        "advertisement": "100289a30d787fafde83ccec982199fd815286",
        "key": "aff4d0995b7d1e176c0c33ecb9e70dcd",
    },
    "smart_battery_protect": {
        "name": "Smart Battery Protect",
        "advertisement": "1080b0a3093523fadedea38b1af8bcbde91ca8b6dbb60e",
        "key": "fac570d66380b797a5b7543758be00e4",
    },
    "vebus": {
        "name": "MultiPlus-II",
        "advertisement": "100380270c1252dad26f0b8eb39162074d140df410",
        "key": "da3f5fa2860cb1cf86ba7a6d1d16b9dd",
    },
    "ac_charger": {
        "name": "Smart Charger",
        "advertisement": "100030a308f926c1b5170a0d2280335bf12d5ed083",
        "key": "c129cf8f75c3fe5a1655b481e205fb7d",
    },
    # Inverter and Orion XS advertisements generated from known decrypted
    # payloads (no upstream victron-ble test fixtures exist for these yet).
    "inverter": {
        "name": "Phoenix Inverter",
        "advertisement": "100064a2033412aa4d1c7c1e0100570c5f4d938199990f1d",
        "key": "aabbccdd11223344aabbccdd11223344",
    },
    "orion_xs": {
        "name": "Orion XS",
        "advertisement": "1000f0a30f3412ff4633ad59199dc8614355ac6cb10d009c",
        "key": "ffeeddcc99887766ffeeddcc99887766",
    },
    # Lithium SuperPack NG (model 0xA1D0) broadcasts record type 0x0A,
    # which victron-ble maps to LynxSmartBMS.
    "lynx_smart_bms": {
        "name": "Lithium SuperPack NG",
        "advertisement": "1000d0a10a341211ae1f956442c38567a6edf405f8a360e7",
        "key": "112233445566778899aabbccddeeff00",
    },
    "solar_sense": {
        "name": "SolarSense 750",
        "advertisement": "100250c00100000100000000ffb400b007003421c8485300",
        "key": "0123456789abcdef0123456789abcdef",
    },
    # Multi RS Solar 48V/6000VA/100A (record type 0x0B): real-world decrypted
    # payload from a PMR482602020, re-encrypted with a test key.
    "multi_rs": {
        "name": "Multi RS Solar",
        "advertisement": "100042a40b785601d3348d74287d8e147fd9cfe586a899f9",
        "key": "0123456789abcdef0123456789abcdef",
    },
}


def make_service_info(device_id: str) -> BluetoothServiceInfo:
    device = DEVICES[device_id]
    return BluetoothServiceInfo(
        name=device["name"],
        address="AA:BB:CC:DD:EE:FF",
        rssi=-60,
        manufacturer_data={0x02E1: bytes.fromhex(device["advertisement"])},
        service_data={},
        service_uuids=[],
        source="local",
    )


@pytest.mark.parametrize("device_id", DEVICES.keys())
class TestDeviceSupported:
    def test_supported(self, device_id: str) -> None:
        """Test that each device type is recognized as supported."""
        device = VictronBluetoothDeviceData(DEVICES[device_id]["key"])
        assert device.supported(make_service_info(device_id))


@pytest.mark.parametrize("device_id", DEVICES.keys())
class TestDeviceSensors:
    def test_sensors(self, device_id: str, snapshot: SnapshotAssertion) -> None:
        """Test that each device type produces the expected sensor update."""
        device = VictronBluetoothDeviceData(DEVICES[device_id]["key"])
        update = device.update(make_service_info(device_id))
        assert update == snapshot


def make_service_info_with_data(manufacturer_data: bytes) -> BluetoothServiceInfo:
    """Create a BluetoothServiceInfo with arbitrary Victron manufacturer data."""
    return BluetoothServiceInfo(
        name="Test Device",
        address="AA:BB:CC:DD:EE:FF",
        rssi=-60,
        manufacturer_data={0x02E1: manufacturer_data},
        service_data={},
        service_uuids=[],
        source="local",
    )


# A known-good advertisement payload used to exercise key validation in isolation.
_BATTERY_MONITOR_ADV = bytes.fromhex(DEVICES["battery_monitor"]["advertisement"])


@pytest.mark.parametrize(
    "raw_data",
    [
        b"",
        b"\x10",
        bytes.fromhex("deadbeef"),
    ],
)
class TestMalformedManufacturerData:
    """Malformed manufacturer data must never raise and must not be reported as supported."""

    def test_supported_returns_false(self, raw_data: bytes) -> None:
        """supported() returns False for malformed advertisement payloads."""
        device = VictronBluetoothDeviceData(DEVICES["battery_monitor"]["key"])
        assert not device.supported(make_service_info_with_data(raw_data))

    def test_validate_key_returns_false(self, raw_data: bytes) -> None:
        """validate_advertisement_key() returns False for malformed advertisement payloads."""
        device = VictronBluetoothDeviceData(DEVICES["battery_monitor"]["key"])
        assert device.validate_advertisement_key(raw_data) is False


class TestStaleDataCleared:
    """Verify that stale sensor data from a previous update does not leak."""

    def test_no_stale_entity_values_after_non_victron_packet(self) -> None:
        """entity_values must not contain stale sensors after a non-Victron packet."""
        device = VictronBluetoothDeviceData(DEVICES["battery_monitor"]["key"])
        # First update succeeds
        update1 = device.update(make_service_info("battery_monitor"))
        assert len(update1.entity_values) > 1

        # Second update has no Victron data
        non_victron = BluetoothServiceInfo(
            name="SmartShunt",
            address="AA:BB:CC:DD:EE:FF",
            rssi=-60,
            manufacturer_data={0x0000: b"garbage"},
            service_data={},
            service_uuids=[],
            source="local",
        )
        update2 = device.update(non_victron)
        # Only signal_strength should remain (added by BluetoothData.update)
        assert len(update2.entity_values) <= 1

    def test_no_stale_entity_values_after_bad_key(self) -> None:
        """entity_values must not contain stale sensors when decryption fails."""
        good_key = DEVICES["battery_monitor"]["key"]
        device = VictronBluetoothDeviceData(good_key)
        update1 = device.update(make_service_info("battery_monitor"))
        assert len(update1.entity_values) > 1

        # Switch to a bad key and try again with the same advertisement
        device._advertisement_key = "00" + good_key[2:]
        update2 = device.update(make_service_info("battery_monitor"))
        assert len(update2.entity_values) <= 1


@pytest.mark.parametrize(
    "key",
    [
        "",
        "not-hex",
        "00",
    ],
)
class TestInvalidAdvertisementKey:
    """Invalid advertisement keys must never raise and validate_advertisement_key must return False."""

    def test_validate_key_returns_false(self, key: str) -> None:
        """validate_advertisement_key() returns False for invalid key strings."""
        device = VictronBluetoothDeviceData(key)
        assert device.validate_advertisement_key(_BATTERY_MONITOR_ADV) is False


def test_unrecognized_off_reason_reported_as_none() -> None:
    """Off-reason values unknown to victron-ble must not break other sensors."""
    # dc_dc_converter advertisement re-encrypted with off_reason 0x200
    advertisement = bytes.fromhex("1000c0a304121d64ca8d442b90bb5f688cba")
    device = VictronBluetoothDeviceData(DEVICES["dc_dc_converter"]["key"])
    update = device.update(make_service_info_with_data(advertisement))

    values = {
        key.key: value.native_value for key, value in update.entity_values.items()
    }
    assert values["off_reason"] is None
    assert values["input_voltage"] == 13.15


@pytest.mark.parametrize(
    "key", ["0123456789abcdef0123456789abcdef", "ff23456789abcdef0123456789abcdef"]
)
def test_solar_sense_accepts_any_well_formed_key(key: str) -> None:
    """SolarSense advertisements are unencrypted, so no key check byte applies."""
    # Real SolarSense 750 capture contributed in PR #19
    advertisement = bytes.fromhex("100050c0ffc20c010514000400000020000000c0cac61afc")
    assert VictronBluetoothDeviceData(key).validate_advertisement_key(advertisement)
