"""Tests for safe ACK metadata classification and unlock command handling."""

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

from custom_components.welock_ble.protocol import (  # noqa: E402
    classify_ack_frame,
    validate_raw_unlock_command,
    validate_unlock_command,
)


class AckClassificationTests(unittest.TestCase):
    def test_observed_55_31_family_keeps_code_and_stays_unmapped(self) -> None:
        ack = classify_ack_frame(bytes.fromhex("553101293C"))
        self.assertEqual(ack.family, "55 31")
        self.assertEqual(ack.code, 1)
        self.assertEqual(ack.length, 5)
        self.assertFalse(ack.mapped)
        self.assertEqual(
            ack.as_trace_fields(),
            {"ack_family": "55 31", "ack_code": 1, "ack_length": 5, "ack_mapped": False},
        )

    def test_short_55_31_has_no_code_byte(self) -> None:
        ack = classify_ack_frame(bytes.fromhex("5531"))
        self.assertEqual((ack.family, ack.code, ack.length, ack.mapped), ("55 31", None, 2, False))

    def test_other_follow_up_frames_only_expose_safe_header_and_length(self) -> None:
        ack = classify_ack_frame(bytes.fromhex("9999"))
        self.assertEqual((ack.family, ack.code, ack.length), ("9999", None, 2))
        self.assertEqual(ack.as_trace_fields()["ack_family"], "9999")
        single = classify_ack_frame(b"\x01")
        self.assertEqual((single.family, single.length), ("01", 1))
        empty = classify_ack_frame(b"")
        self.assertEqual((empty.family, empty.length, empty.code), ("", 0, None))

    def test_ack_metadata_never_contains_raw_frame_bytes(self) -> None:
        raw = bytes.fromhex("553177776757777767374141414175")
        fields = classify_ack_frame(raw).as_trace_fields()
        self.assertNotIn(raw.hex(), str(fields))
        self.assertNotIn("777675", str(fields))

    def test_unlock_command_validators_still_enforce_their_families(self) -> None:
        self.assertEqual(validate_unlock_command(b"U1ABCDEFGHIJKLM"), b"U1ABCDEFGHIJKLM")
        self.assertEqual(
            validate_raw_unlock_command(bytes.fromhex("553177")), bytes.fromhex("553177")
        )
        for bad in (b"", bytes(41)):
            with self.assertRaises(ValueError):
                validate_raw_unlock_command(bad)
