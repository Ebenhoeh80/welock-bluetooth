"""Tests for the local/CLI redacted trace bundle helper."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import tools.welock_trace_bundle as trace_bundle


class TraceBundleRedactionTests(unittest.TestCase):
    def test_redacts_credentials_identifiers_and_raw_values(self) -> None:
        payload = {
            "account": "owner@example.com",
            "token": "secret-token",
            "nonce": "1234567890abcdef",
            "mac": "AA:BB:CC:DD:EE:FF",
            "serial": "SN-12345",
            "user_id": "991122",
            "command": "U1ABCDEFGHIJKLM",
            "free_command": "command=U1ABCDEFGHIJKLM",
            "randomFactorData": "55" * 19,
            "raw": "AA:BB:CC:DD:EE:FF",
            "nested": [
                "mail owner@example.com token=abc password=hunter2",
                {"email": "second@example.com", "safe": "ok"},
                b"\x55\x30\x01\x02",
            ],
        }
        redacted = trace_bundle.redact_value(payload)
        text = json.dumps(redacted)
        for secret in (
            "owner@example.com",
            "second@example.com",
            "secret-token",
            "1234567890abcdef",
            "AA:BB:CC:DD:EE:FF",
            "SN-12345",
            "991122",
            "U1ABCDEFGHIJKLM",
            "5533" * 5,
            "abc",
            "hunter2",
        ):
            self.assertNotIn(secret, text)
        self.assertEqual(redacted["nested"][1]["safe"], "ok")
        self.assertEqual(redacted["nested"][2], "<4 bytes redacted>")

    def test_build_bundle_limits_events_and_merges_metadata(self) -> None:
        events = [{"step": "a", "token": "secret"}, {"step": "b"}, {"step": "c"}]
        bundle = trace_bundle.build_bundle(
            {"events": events, "metadata": {"account": "owner@example.com", "model": "SECBREBL01"}},
            {"note": "token=abc"},
            max_events=2,
        )
        self.assertTrue(bundle["redacted"])
        self.assertEqual(bundle["schema_version"], 1)
        self.assertEqual([event["step"] for event in bundle["events"]], ["b", "c"])
        self.assertEqual(bundle["metadata"]["account"], trace_bundle.REDACTED)
        self.assertEqual(bundle["metadata"]["model"], "SECBREBL01")
        self.assertNotIn("abc", bundle["metadata"]["note"])
        empty = trace_bundle.build_bundle(events, max_events=0)
        self.assertEqual(empty["events"], [])

    def test_parse_events_supports_json_jsonl_and_plain_log_lines(self) -> None:
        self.assertEqual(
            trace_bundle._parse_events('{"events": [{"step": "x"}]}'), {"events": [{"step": "x"}]}
        )
        self.assertEqual(trace_bundle._parse_events('[{"step": "x"}]'), [{"step": "x"}])
        lines = '{"step":"a"}\nplain token=abc\n'
        self.assertEqual(
            trace_bundle._parse_events(lines),
            [{"step": "a"}, {"line": "plain token=abc"}],
        )
        self.assertEqual(trace_bundle._parse_events(""), [])

    def test_cli_writes_redacted_bundle_and_never_prints_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "trace.log"
            source.write_text(
                '{"account":"owner@example.com","mac":"AA:BB:CC:DD:EE:FF","token":"secret"}\n'
                "plain line owner@example.com AA:BB:CC:DD:EE:FF nonce=abcdef123456\n",
                encoding="utf-8",
            )
            out = root / "bundle.json"
            parser = trace_bundle.build_arg_parser()
            args = parser.parse_args([str(source), "--out", str(out), "--model", "SECBREBL01"])
            self.assertEqual(args.input, str(source))
            self.assertEqual(
                trace_bundle.main([str(source), "--out", str(out), "--model", "SECBREBL01"]), 0
            )
            written = out.read_text(encoding="utf-8")
            self.assertIn("welock_trace_bundle", written)
            for secret in ("owner@example.com", "AA:BB:CC:DD:EE:FF", "secret", "abcdef123456"):
                self.assertNotIn(secret, written)
            bundle = json.loads(written)
            self.assertTrue(bundle["redacted"])
            self.assertEqual(len(bundle["events"]), 2)

    def test_cli_missing_input_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bundle.json"
            code = trace_bundle.main([str(Path(tmp) / "missing.json"), "--out", str(out)])
            self.assertEqual(code, 2)
            self.assertFalse(out.exists())
