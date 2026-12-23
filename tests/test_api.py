"""Unit tests for the WeLock cloud client and BLE protocol helpers (no network, no HA)."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import MagicMock

# The integration package imports Home Assistant in __init__; stub it for pure-logic tests.
for mod in [
    "homeassistant",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.service",
    "homeassistant.helpers.storage",
    "homeassistant.helpers.update_coordinator",
    "homeassistant.components",
    "homeassistant.components.bluetooth",
    "homeassistant.components.diagnostics",
    "homeassistant.exceptions",
    "voluptuous",
    "bleak",
    "bleak.exc",
    "bleak_retry_connector",
]:
    sys.modules.setdefault(mod, MagicMock())

from custom_components.welock_ble.api import (  # noqa: E402
    CannotConnect,
    InvalidAuth,
    LockUnavailable,
    WeLockApiClient,
    WeLockApiError,
    access_records_from_attributes,
    build_unlock_form,
    parse_access_records,
    parse_device_list,
    parse_envelope,
    parse_unlock_command,
)
from custom_components.welock_ble.protocol import (  # noqa: E402
    BATTERY_REQUEST,
    format_mac,
    is_valid_random_factor_data,
    parse_battery_response,
    validate_random_factor_data,
    validate_unlock_command,
)

# Shape of a real /Device/GetDevices answer; values are made up.
SAMPLE_DEVICES = [
    {
        "type": 1,
        "model": "SECBREBL01",
        "deviceName": "12345678",
        "deviceNumber": "12345678",
        "devicePassword": "x",
        "ble": [
            {
                "position": 1,
                "deviceName": "WeLockABCDE",
                "deviceMac": "AABBCCDDEEFF",
                "devicePassword": None,
                "power": 100,
                "version": None,
            },
            {"position": 2, "deviceName": "WeLockXYZ", "deviceMac": "", "power": 0},
        ],
        "gatewayModel": None,
    },
    {"deviceNumber": "", "ble": []},
    "garbage",
]


class TestApi(unittest.TestCase):
    def test_exceptions_inherit(self) -> None:
        for exc in (InvalidAuth, CannotConnect, LockUnavailable):
            self.assertTrue(issubclass(exc, WeLockApiError))

    def test_repr_hides_password_and_password_not_stripped(self) -> None:
        client = WeLockApiClient("user@example.com", " secret ", session=None)
        self.assertNotIn("secret", repr(client))
        self.assertEqual(client._password, " secret ")
        self.assertEqual(client.username, "user@example.com")

    def test_parse_device_list(self) -> None:
        devices = parse_device_list(SAMPLE_DEVICES)
        self.assertEqual(len(devices), 1)
        dev = devices[0]
        self.assertEqual(dev.device_number, "12345678")
        self.assertEqual(dev.model, "SECBREBL01")
        self.assertEqual([m.name for m in dev.ble], ["WeLockABCDE", "WeLockXYZ"])
        self.assertEqual(dev.ble[0].address, "AA:BB:CC:DD:EE:FF")
        self.assertEqual(dev.ble[0].battery, 100)
        self.assertIsNone(dev.ble[1].address)

    def test_parse_device_list_rejects_non_list(self) -> None:
        with self.assertRaises(WeLockApiError):
            parse_device_list({"list": []})

    def test_parse_envelope(self) -> None:
        self.assertEqual(parse_envelope({"code": 0, "data": [1]}), [1])
        for bad in ({"code": 5, "data": None, "msg": "pw=abc"}, {"code": "0"}, [], {"code": 0}):
            with self.assertRaises(WeLockApiError) as ctx:
                parse_envelope(bad)
            self.assertNotIn("pw=abc", str(ctx.exception))

    def test_parse_unlock_command(self) -> None:
        cmd = b"U1ABCDEFGHIJKLM"
        self.assertEqual(parse_unlock_command({"command": cmd.hex()}), cmd)
        for bad in (None, {}, {"command": "abc"}, {"command": "zz"}):
            with self.assertRaises(LockUnavailable):
                parse_unlock_command(bad)


class TestProtocol(unittest.TestCase):
    def test_battery_request(self) -> None:
        self.assertEqual(len(BATTERY_REQUEST), 15)
        self.assertEqual(BATTERY_REQUEST[:2], b"\x55\x30")

    def test_parse_battery_response(self) -> None:
        state = parse_battery_response(bytes((0x55, 0x30, 0x2A, 0x5F)))
        self.assertEqual((state.random_factor, state.battery), (42, 95))
        with self.assertRaises(ValueError):
            parse_battery_response(b"\x55\x31\x00\x00")

    def test_validate_unlock_command(self) -> None:
        self.assertEqual(validate_unlock_command(b"U1ABCDEFGHIJKLM"), b"U1ABCDEFGHIJKLM")
        for bad in (b"U1SHORT", b"X1ABCDEFGHIJKLM", b"U1ABCDEFGHIJK-M"):
            with self.assertRaises(ValueError):
                validate_unlock_command(bad)

    def test_validate_random_factor_data_accepts_extended_19_byte_frame(self) -> None:
        frame = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        self.assertEqual(validate_random_factor_data(frame.hex()), frame.hex())
        self.assertTrue(is_valid_random_factor_data(frame.hex()))
        with self.assertRaises(ValueError):
            validate_random_factor_data("0043")

    def test_extended_unlock_form_uses_full_frame_and_no_random_factor(self) -> None:
        frame = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        form = build_unlock_form(
            "12345678",
            "WeLockTEST",
            None,
            60,
            frame.hex(),
            require_random_factor_data=True,
        )
        self.assertNotIn("randomFactor", form)
        self.assertEqual(form["battery"], "60")
        self.assertEqual(form["randomFactorData"], frame.hex())
        with self.assertRaises(LockUnavailable):
            build_unlock_form(
                "12345678", "WeLockTEST", None, 101, frame.hex(), require_random_factor_data=True
            )

    def test_format_mac(self) -> None:
        self.assertEqual(format_mac("aabbccddeeff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(format_mac("AA-BB-CC-DD-EE-FF"), "AA:BB:CC:DD:EE:FF")
        self.assertIsNone(format_mac(""))
        self.assertIsNone(format_mac("AABB"))


class AccessLogParsingTests(unittest.TestCase):
    def test_parse_access_records_maps_fields(self) -> None:
        data = [
            {
                "unlockingTime": "2026-11-12 09:30:00",
                "nickName": "Daniel",
                "userName": "someone@example.com",
                "mobile": "0123456789",
                "operatingState": 6,
                "unlockResult": 1,
                "position": 0,
            },
            {
                "unlockingTime": "2026-11-11 20:00:00",
                "userName": "someone@example.com",
                "operatingState": 1,
                "unlockResult": 0,
            },
        ]
        records = parse_access_records(data)
        self.assertEqual(len(records), 2)
        first = records[0]
        self.assertEqual(first.user, "Daniel")  # nickName preferred
        self.assertEqual(first.method, "app")  # operatingState 6
        self.assertTrue(first.success)
        # The phone number must not be carried over.
        self.assertNotIn("0123456789", str(first))
        second = records[1]
        self.assertEqual(second.user, "someone@example.com")  # falls back to userName
        self.assertEqual(second.method, "local")  # operatingState 1
        self.assertFalse(second.success)

    def test_restore_roundtrip_matches_sensor_attributes(self) -> None:
        """The sensor's ``records`` attribute can be turned back into records."""
        original = parse_access_records(
            [
                {
                    "unlockingTime": "2026-11-19 11:35:44",
                    "nickName": "Daniel",
                    "operatingState": 6,
                    "unlockResult": 1,
                },
                {"unlockingTime": "2026-11-19 08:01:02", "operatingState": 1, "unlockResult": 0},
            ]
        )
        attributes = {
            "records": [
                {"time": r.time, "user": r.user, "method": r.method, "success": r.success}
                for r in original
            ]
        }
        restored = access_records_from_attributes(attributes)
        self.assertEqual(len(restored), 2)
        self.assertEqual(restored[0].time, "2026-11-19 11:35:44")
        self.assertEqual(restored[0].user, "Daniel")
        self.assertEqual(restored[0].method, "app")
        self.assertIs(restored[0].success, True)
        self.assertIsNone(restored[1].user)
        self.assertEqual(restored[1].method, "local")
        self.assertIs(restored[1].success, False)

    def test_restore_ignores_missing_or_damaged_attributes(self) -> None:
        self.assertEqual(access_records_from_attributes(None), [])
        self.assertEqual(access_records_from_attributes({}), [])
        self.assertEqual(access_records_from_attributes({"records": "x"}), [])
        records = access_records_from_attributes(
            {"records": ["bad", 5, {"time": 3, "user": "", "method": None, "success": "yes"}]}
        )
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[0].time)
        self.assertIsNone(records[0].user)
        self.assertEqual(records[0].method, "unknown")
        self.assertIsNone(records[0].success)

    def test_parse_access_records_handles_bad_input(self) -> None:
        self.assertEqual(parse_access_records(None), [])
        self.assertEqual(parse_access_records({"not": "a list"}), [])
        records = parse_access_records([{"operatingState": 99}])
        self.assertEqual(records[0].method, "unknown")
        self.assertIsNone(records[0].success)


if __name__ == "__main__":
    unittest.main()
