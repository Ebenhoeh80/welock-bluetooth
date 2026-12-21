"""Tests for tools/welock_diag_bundle.py. No BLE, no network."""

import unittest
from pathlib import Path

from tools.welock_diag_bundle import _exc_details, _json_safe, _redact_address


class RedactAddressTests(unittest.TestCase):
    def test_redacts_mac_fully(self) -> None:
        self.assertEqual(_redact_address("AA:BB:CC:DD:EE:FF"), "XX:XX:XX:XX:XX:XX")
        self.assertEqual(_redact_address("aa-bb-cc-dd-ee-ff"), "XX:XX:XX:XX:XX:XX")

    def test_redacts_short_values(self) -> None:
        self.assertEqual(_redact_address("ABCD"), "REDACTED")


class JsonSafeTests(unittest.TestCase):
    def test_bytes_and_nested_values(self) -> None:
        payload = {"b": b"\x55\x30", "n": 1, "l": [True, None, {"x": "y"}]}
        self.assertEqual(_json_safe(payload), {"b": "5530", "n": 1, "l": [True, None, {"x": "y"}]})


class ExcDetailsTests(unittest.TestCase):
    def test_includes_type_and_message(self) -> None:
        err = RuntimeError("boom")
        details = _exc_details(err)
        self.assertEqual(details["type"], "RuntimeError")
        self.assertEqual(details["message"], "boom")

    def test_includes_selected_attributes(self) -> None:
        err = RuntimeError("boom")
        err.code = 14  # type: ignore[attr-defined]
        details = _exc_details(err)
        self.assertEqual(details["code"], 14)


class WrapperContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_power_shell_wrapper_uses_supported_probe_arguments(self) -> None:
        text = (self.root / "tools/run_welock_diag.ps1").read_text(encoding="utf-8")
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
