"""Tests for structured, redacted trace events and the bounded ring buffer."""

from __future__ import annotations

import json
import logging
import sys
import unittest
from unittest.mock import MagicMock, patch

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

from custom_components.welock_ble import trace  # noqa: E402


class TraceRedactionTests(unittest.TestCase):
    def setUp(self) -> None:
        trace.clear_trace()

    def test_redact_text_scrubs_credentials_identifiers_and_hex(self) -> None:
        raw = (
            "owner@example.com AA:BB:CC:DD:EE:FF AABBCCDDEEFF "
            "Bearer abc.def.ghi token=supersecret password=hunter2 nonce=0123456789abcdef "
            "serial=SN-12345 user_id=991122 deviceNumber=22231059 "
            "0123456789ABCDEF0123456789ABCDEF"
        )
        text = trace.redact_text(raw)
        for secret in (
            "owner@example.com",
            "AA:BB:CC:DD:EE:FF",
            "AABBCCDDEEFF",
            "abc.def.ghi",
            "supersecret",
            "hunter2",
            "0123456789abcdef",
            "SN-12345",
            "991122",
            "22231059",
            "0123456789ABCDEF0123456789ABCDEF",
        ):
            self.assertNotIn(secret, text)
        self.assertIn(trace.REDACTED_EMAIL, text)
        self.assertIn(trace.REDACTED_MAC, text)
        self.assertIn(trace.REDACTED_TOKEN, text)
        self.assertIn(trace.REDACTED_HEX, text)

    def test_redact_value_recurses_and_reduces_bytes_to_length(self) -> None:
        payload = {
            "token": "secret-token",
            "access_token": "another-secret",
            "nonce": "1234567890abcdef",
            "mac": "AA:BB:CC:DD:EE:FF",
            "serial": "SN-1",
            "user_id": "42",
            "randomFactorData": "5530" * 10,
            "command": "U1ABCDEFGHIJKLM",
            "nested": [
                {"email": "a@b.example", "safe": "value"},
                b"\x55\x30\x01",
                {"free": "Bearer token.value password=abc user@example.com"},
            ],
        }
        redacted = trace.redact_value(payload)
        self.assertEqual(redacted["token"], trace.REDACTED)
        self.assertEqual(redacted["access_token"], trace.REDACTED)
        self.assertEqual(redacted["nonce"], trace.REDACTED)
        self.assertEqual(redacted["mac"], trace.REDACTED)
        self.assertEqual(redacted["serial"], trace.REDACTED)
        self.assertEqual(redacted["user_id"], trace.REDACTED)
        self.assertEqual(redacted["randomFactorData"], trace.REDACTED)
        self.assertEqual(redacted["command"], trace.REDACTED)
        nested = redacted["nested"]
        self.assertEqual(nested[0]["email"], trace.REDACTED)
        self.assertEqual(nested[0]["safe"], "value")
        self.assertEqual(nested[1], "<3 bytes redacted>")
        self.assertNotIn("token.value", nested[2]["free"])
        self.assertNotIn("abc", nested[2]["free"])
        self.assertNotIn("user@example.com", nested[2]["free"])

    def test_record_trace_redacts_event_and_debug_log(self) -> None:
        trace.register_sensitive_literal("22231059")
        try:
            with self.assertLogs("custom_components.welock_ble.trace", level=logging.DEBUG) as logs:
                event = trace.record_trace(
                    "cloud",
                    "auth_status",
                    account="owner@example.com",
                    token="secret-token",
                    note="device 22231059 token=abc123",
                    mac="AA:BB:CC:DD:EE:FF",
                )
        finally:
            trace.unregister_sensitive_literal("22231059")
        serialized = json.dumps(event)
        for secret in (
            "owner@example.com",
            "secret-token",
            "22231059",
            "abc123",
            "AA:BB:CC:DD:EE:FF",
        ):
            self.assertNotIn(secret, serialized)
        log_text = "\n".join(logs.output)
        self.assertNotIn("owner@example.com", log_text)
        self.assertNotIn("secret-token", log_text)
        self.assertNotIn("22231059", log_text)
        self.assertIn("auth_status", log_text)
        self.assertEqual(trace.recent_trace()[-1]["step"], "auth_status")

    def test_runtime_literal_registry_is_reference_counted(self) -> None:
        trace.register_sensitive_literal("WeLockTEST")
        trace.register_sensitive_literal("WeLockTEST")
        trace.unregister_sensitive_literal("WeLockTEST")
        self.assertEqual(trace.redact_text("x WeLockTEST y"), "x **REDACTED** y")
        trace.unregister_sensitive_literal("WeLockTEST")
        self.assertEqual(trace.redact_text("WeLockTEST"), "WeLockTEST")
        # short values are ignored
        trace.register_sensitive_literal("ab")
        self.assertEqual(trace.redact_text("ab"), "ab")

    def test_ring_buffer_is_bounded_and_cleared(self) -> None:
        for index in range(trace.MAX_TRACE_EVENTS + 25):
            trace.record_trace("unit", "step", index=index)
        self.assertEqual(len(trace.recent_trace()), trace.MAX_TRACE_EVENTS)
        self.assertEqual(trace.recent_trace()[0]["index"], 25)
        trace.clear_trace()
        self.assertEqual(trace.recent_trace(), [])

    def test_export_bundle_is_marked_redacted_and_copies_events(self) -> None:
        trace.record_trace("unit", "step", value=1)
        bundle = trace.export_trace_bundle({"account": "owner@example.com", "model": "SECBREBL01"})
        self.assertTrue(bundle["redacted"])
        self.assertEqual(bundle["tool"], "welock_trace_bundle")
        self.assertEqual(bundle["metadata"]["account"], trace.REDACTED)
        self.assertEqual(bundle["metadata"]["model"], "SECBREBL01")
        self.assertEqual(len(bundle["events"]), 1)
        bundle["events"].append({"mutated": True})
        self.assertEqual(len(trace.recent_trace()), 1)

    def test_edge_inputs_are_redacted_or_ignored_safely(self) -> None:
        trace.unregister_sensitive_literal(None)
        trace.unregister_sensitive_literal("ab")
        self.assertEqual(trace.redact_text(123), 123)
        self.assertFalse(trace._is_sensitive_key(1))
        self.assertFalse(trace._is_sensitive_key("safe"))
        self.assertTrue(trace._is_sensitive_key("access_token"))
        redacted = trace.redact_value(
            {
                "error": ValueError("login failed for owner@example.com"),
                "cycle": [],
            }
        )
        self.assertEqual(redacted["error"]["type"], "ValueError")
        self.assertNotIn("owner@example.com", redacted["error"]["message"])
        loop: list[object] = []
        loop.append(loop)
        self.assertEqual(trace.redact_value(loop), ["<cycle>"])

    def test_bad_record_fields_never_raise(self) -> None:
        with patch.object(trace, "redact_value", return_value=None):
            event = trace.record_trace("unit", "fallback", token="secret")
        self.assertEqual(event, {"component": "unit", "step": "fallback"})
        with patch.object(trace.json, "dumps", side_effect=TypeError("bad")):
            # The logger formatting may fail only if JSON serialisation fails; the event
            # itself is still built and stored safely with primitive values.
            event = trace.redact_value({"x": object()})
            self.assertIsInstance(event, dict)
