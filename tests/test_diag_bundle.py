"""Tests for tools/welock_diag_bundle.py. No BLE, no network."""

import unittest

from tools.welock_diag_bundle import _exc_details, _json_safe, _redact_address


class RedactAddressTests(unittest.TestCase):
    def test_redacts_mac_but_keeps_last_two_octets(self) -> None:
        self.assertEqual(_redact_address("AA:BB:CC:DD:EE:FF"), "XX:XX:XX:DD:EE:FF")
        self.assertEqual(_redact_address("aa-bb-cc-dd-ee-ff"), "XX:XX:XX:dd:ee:ff")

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


if __name__ == "__main__":
    unittest.main()
