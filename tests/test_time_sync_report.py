"""Redacted TimeSyncReport tests. No network or BLE."""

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

from custom_components.welock_ble.ble import TimeSyncReport  # noqa: E402


class TimeSyncReportTests(unittest.TestCase):
    def test_four_states_are_accepted(self) -> None:
        for status in ("confirmed", "unconfirmed", "unknown", "failed"):
            with self.subTest(status=status):
                report = TimeSyncReport(status=status)
                self.assertEqual(report.status, status)

    def test_invalid_status_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TimeSyncReport(status="succeeded")

    def test_report_contains_only_redacted_metadata(self) -> None:
        report = TimeSyncReport(
            status="confirmed",
            variant="v2",
            product_type=24,
            command_written=True,
            ack_family="55 39",
            ack_code=1,
            ack_length=5,
            ack_mapped=True,
            duration_ms=42,
        )
        fields = vars(report)
        self.assertNotIn("command", fields)
        self.assertNotIn("time", fields)
        self.assertNotIn("time_offset", fields)
        self.assertNotIn("mac", fields)


if __name__ == "__main__":
    unittest.main()
