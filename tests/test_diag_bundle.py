"""Tests for tools/welock_diag_bundle.py. No BLE, no network."""

import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch

import tools.welock_diag_bundle as diag


class BleakErrorLike(Exception):
    """Mimics a BLE library error whose message carries device/session details."""


class RedactAddressTests(unittest.TestCase):
    def test_redacts_mac_fully(self) -> None:
        self.assertEqual(diag._redact_address("AA:BB:CC:DD:EE:FF"), "XX:XX:XX:XX:XX:XX")
        self.assertEqual(diag._redact_address("aa-bb-cc-dd-ee-ff"), "XX:XX:XX:XX:XX:XX")

    def test_redacts_short_values(self) -> None:
        self.assertEqual(diag._redact_address("ABCD"), "REDACTED")


class JsonSafeTests(unittest.TestCase):
    def test_bytes_and_nested_values(self) -> None:
        payload = {"b": b"\x55\x30", "n": 1, "l": [True, None, {"x": "y"}]}
        self.assertEqual(
            diag._json_safe(payload), {"b": "5530", "n": 1, "l": [True, None, {"x": "y"}]}
        )


class ExcDetailsTests(unittest.TestCase):
    def test_includes_type_and_message(self) -> None:
        err = RuntimeError("boom")
        details = diag._exc_details(err)
        self.assertEqual(details["type"], "RuntimeError")
        self.assertEqual(details["message"], "boom")

    def test_includes_selected_attributes(self) -> None:
        err = RuntimeError("boom")
        err.code = 14  # type: ignore[attr-defined]
        details = diag._exc_details(err)
        self.assertEqual(details["code"], 14)

    def test_redacts_addresses_accounts_and_secrets_in_error_text(self) -> None:
        err = BleakErrorLike(
            "Device AA:BB:CC:DD:EE:FF failed for owner@example.com "
            "token=supersecret 0123456789ABCDEF0123456789ABCDEF"
        )
        details = diag._exc_details(err)
        text = " ".join(str(v) for v in details.values())
        self.assertNotIn("AA:BB:CC:DD:EE:FF", text)
        self.assertNotIn("owner@example.com", text)
        self.assertNotIn("supersecret", text)
        self.assertNotIn("0123456789ABCDEF0123456789ABCDEF", text)
        self.assertIn("XX:XX:XX:XX:XX:XX", text)
        self.assertIn("REDACTED_HEX", text)


class CollectBundleTests(unittest.TestCase):
    def test_scan_step_does_not_conflict_with_step_name(self) -> None:
        class FakeDevice:
            name = "WeLockDD3F98"
            rssi = -61

        class FakeScanner:
            @staticmethod
            async def find_device_by_address(address: str, timeout: float):
                return FakeDevice()

        class FakeServices:
            @staticmethod
            def get_service(uuid: str):
                return None

        class FakeClient:
            def __init__(self, device, timeout: float):
                self.services = FakeServices()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

        with (
            patch.object(diag, "BleakScanner", FakeScanner),
            patch.object(diag, "BleakClient", FakeClient),
            patch.object(diag, "BLEAK_VERSION", "0.0-test"),
        ):
            report = asyncio.run(
                diag._collect(
                    "AA:BB:CC:DD:EE:FF",
                    timeout=1.0,
                    include_app_status=False,
                    include_raw_frames=False,
                )
            )

        names = [step["name"] for step in report["steps"]]
        self.assertIn("scan", names)
        scan = next(step for step in report["steps"] if step["name"] == "scan")
        self.assertTrue(scan["ok"])
        self.assertEqual(scan["device_name"], "WeLockDD3F98")
        self.assertEqual(scan["rssi"], -61)

    def test_unknown_5544_reply_is_reported_without_decoding_or_cloud_note(self) -> None:
        class FakeDevice:
            name = "WeLockDD3F98"
            rssi = -61

        class FakeScanner:
            @staticmethod
            async def find_device_by_address(address: str, timeout: float):
                return FakeDevice()

        class WriteCharacteristic:
            uuid = diag.WRITE_UUID

        class NotifyCharacteristic:
            uuid = diag.NOTIFY_UUID

        class FakeService:
            characteristics = [WriteCharacteristic(), NotifyCharacteristic()]

        class FakeServices:
            @staticmethod
            def get_service(uuid: str):
                return FakeService()

        class FakeClient:
            def __init__(self, device, timeout: float):
                self.services = FakeServices()
                self.callback = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def start_notify(self, uuid, callback):
                self.callback = callback

            async def stop_notify(self, uuid):
                return None

            async def write_gatt_char(self, characteristic, data, response=False):
                if data == diag.BATTERY_REQUEST:
                    self.callback(
                        None, bytearray(bytes.fromhex("55306484A60B6C5248B215E51427892A12DBAC"))
                    )
                elif data == diag.STATUS_REQUEST:
                    self.callback(None, bytearray(bytes.fromhex("554400335F")))

        with (
            patch.object(diag, "BleakScanner", FakeScanner),
            patch.object(diag, "BleakClient", FakeClient),
            patch.object(diag, "BLEAK_VERSION", "0.0-test"),
        ):
            report = asyncio.run(
                diag._collect(
                    "AA:BB:CC:DD:EE:FF",
                    timeout=1.0,
                    include_app_status=True,
                    include_raw_frames=False,
                )
            )

        unknown = [frame for frame in report["frames"] if frame["is_unknown_status_response"]]
        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0]["len"], 5)
        self.assertFalse(unknown[0]["is_status_response"])
        self.assertEqual(unknown[0]["unknown_status"]["decoded"], False)
        self.assertFalse(unknown[0]["unknown_status"]["cloud_request_allowed"])
        self.assertFalse(unknown[0]["unknown_status"]["unlock_write_allowed"])


class WrapperContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_power_shell_wrapper_uses_supported_probe_arguments(self) -> None:
        text = (self.root / "tools/run_welock_diag.ps1").read_text(encoding="utf-8")
        self.assertIn("[switch]$IncludeRawFrames", text)
        self.assertIn("--include-raw-frames", text)
        self.assertIn("-Capture", text)
        self.assertIn("--capture", text)
        self.assertIn("--number", text)
        self.assertIn("--name", text)
        self.assertIn("--frame-data", text)
        self.assertNotIn("--device-number", text)
        self.assertNotIn("--verbose", text)
        self.assertNotIn("$Password", text)

    def test_shell_wrapper_uses_supported_probe_arguments(self) -> None:
        text = (self.root / "tools/run_welock_diag.sh").read_text(encoding="utf-8")
        self.assertIn("--include-raw-frames", text)
        self.assertIn("--capture", text)
        self.assertIn("--number", text)
        self.assertIn("--name", text)
        self.assertIn("--frame-data", text)
        self.assertNotIn("--device-number", text)
        self.assertNotIn('--frame-data "', text)
        self.assertNotIn("--verbose", text)

    def test_log_collectors_mask_the_complete_mac_address(self) -> None:
        ps1 = (self.root / "tools/collect_ha_welock_logs.ps1").read_text(encoding="utf-8")
        sh = (self.root / "tools/collect_ha_welock_logs.sh").read_text(encoding="utf-8")
        self.assertIn("XX:XX:XX:XX:XX:XX", ps1)
        self.assertIn("XX:XX:XX:XX:XX:XX", sh)

    def test_probe_help_advertises_frame_data_aliases(self) -> None:
        text = (self.root / "tools/welock_challenge_probe.py").read_text(encoding="utf-8")
        self.assertIn("--frame-data", text)
        self.assertIn("--device-number", text)
        self.assertIn("--device-name", text)
        self.assertIn("--username", text)


if __name__ == "__main__":
    unittest.main()
