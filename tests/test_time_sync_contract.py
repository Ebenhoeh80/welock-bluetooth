"""Pure contract tests for WeLock time sync. No network, BLE or HA runtime."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import MagicMock

for mod in (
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
):
    sys.modules.setdefault(mod, MagicMock())

from custom_components.welock_ble.api import (  # noqa: E402
    LockUnavailable,
    build_sync_time_form,
    parse_sync_time_command,
)
from custom_components.welock_ble.const import (  # noqa: E402
    ENDPOINT_SYNC_TIME_V1,
    ENDPOINT_SYNC_TIME_V2,
)


class SyncTimeApiContractTests(unittest.TestCase):
    def test_v1_and_v2_endpoints_are_distinct(self) -> None:
        self.assertEqual(ENDPOINT_SYNC_TIME_V1, "/Command/DeviceSyncTime")
        self.assertEqual(ENDPOINT_SYNC_TIME_V2, "/Command/DeviceSyncTimeV2")

    def test_build_form_has_exact_fields_and_optional_frame(self) -> None:
        form = build_sync_time_form("22231059", "WeLockTEST", 7, 80, 3600, 123456)
        self.assertEqual(
            form,
            {
                "deviceNumber": "22231059",
                "deviceName": "WeLockTEST",
                "randomFactor": "7",
                "battery": "80",
                "timeOffset": "3600",
                "time": "123456",
            },
        )

        with_frame = build_sync_time_form(
            "22231059", "WeLockTEST", 7, 80, 3600, 123456, "5530" + "3c" + "00" * 16
        )
        self.assertEqual(with_frame["randomFactorData"], "55303c" + "00" * 16)

    def test_invalid_form_fields_fail_closed(self) -> None:
        cases = (
            ("", "WeLockTEST", 7, 80, 3600, 123456, None),
            ("22231059", "", 7, 80, 3600, 123456, None),
            ("22231059", "WeLockTEST", -1, 80, 3600, 123456, None),
            ("22231059", "WeLockTEST", 256, 80, 3600, 123456, None),
            ("22231059", "WeLockTEST", 7, 101, 3600, 123456, None),
            ("22231059", "WeLockTEST", 7, 80, 18 * 3600 + 1, 123456, None),
            ("22231059", "WeLockTEST", 7, 80, 3600, None, None),
        )
        for args in cases:
            with self.subTest(args=args), self.assertRaises(LockUnavailable):
                build_sync_time_form(*args)

    def test_parse_command_accepts_only_one_to_forty_bytes_of_hex(self) -> None:
        self.assertEqual(parse_sync_time_command({"command": "553901"}), b"\x55\x39\x01")
        self.assertEqual(parse_sync_time_command({"command": "AA" * 40}), b"\xaa" * 40)

    def test_parse_command_rejects_invalid_formats(self) -> None:
        invalid = (
            None,
            {},
            {"command": None},
            {"command": ""},
            {"command": "0"},
            {"command": "GG"},
            {"command": "AA" * 41},
        )
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(LockUnavailable):
                parse_sync_time_command(value)


if __name__ == "__main__":
    unittest.main()
