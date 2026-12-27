"""Tests for tools/welock_re_kit.py. No network, no Bluetooth: fakes only."""

import asyncio
import contextlib
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tools import welock_re_contract as contract
from tools import welock_re_kit as kit
from tools.welock_protocol import BATTERY_REQUEST, STATUS_REQUEST, WRITE_UUID


class FakeClient:
    def __init__(self, replies: list[bytes | None]) -> None:
        self.replies = list(replies)
        self.writes: list[tuple[str, bytes]] = []
        self.callback = None
        self.stopped = False

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        self.writes.append((uuid, bytes(data)))
        reply = self.replies.pop(0) if self.replies else None
        if reply is not None and self.callback is not None:
            self.callback(self, bytearray(reply))

    async def start_notify(self, uuid: str, callback) -> None:
        self.callback = callback

    async def stop_notify(self, uuid: str) -> None:
        self.stopped = True


class ReadOnlyTests(unittest.TestCase):
    def test_only_the_two_status_requests_are_accepted(self) -> None:
        client = FakeClient([])
        lock = kit.ReadOnlyReLock(client)
        asyncio.run(lock.write(WRITE_UUID, bytes(BATTERY_REQUEST)))
        asyncio.run(lock.write(WRITE_UUID, bytes(STATUS_REQUEST)))
        self.assertEqual(len(client.writes), 2)
        with self.assertRaises(PermissionError):
            asyncio.run(lock.write(WRITE_UUID, b"U1ABCDEFGHIJKLM"))
        with self.assertRaises(PermissionError):
            asyncio.run(lock.write("00000000-0000-0000-0000-000000000000", bytes(BATTERY_REQUEST)))
        self.assertEqual(len(client.writes), 2)

    def test_collect_frames_redacts_unknown_layouts(self) -> None:
        client = FakeClient([b"\x55\x30\x01\x3c", None, b"\x55\x44\x00\xaa\xbb"])
        lock = kit.ReadOnlyReLock(client)
        frames = asyncio.run(kit.collect_frames(lock, 2, 1, timeout=0.01, gap=0.0, settle=0.0))
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[0]["classification"], "known_4b")
        self.assertEqual(frames[0]["hex"], "5530013c")
        self.assertEqual(frames[1]["length"], 0)
        self.assertEqual(frames[1]["classification"], "no_answer")
        self.assertEqual(frames[2]["classification"], "unknown")
        self.assertIsNone(frames[2]["hex"])
        self.assertTrue(frames[2]["header_match"])
        self.assertEqual(frames[2]["position_matches"], [0, 1, 2, 3, 4])
        self.assertTrue(client.stopped)
        self.assertEqual(
            [data for _, data in client.writes],
            [bytes(BATTERY_REQUEST)] * 2 + [bytes(STATUS_REQUEST)],
        )

    def test_unknown_frames_record_header_match_and_position_variance(self) -> None:
        client = FakeClient(
            [
                b"\x55\x30\x00\x01\x02",
                b"\x55\x30\x00\x03\x04",
                b"\x55\x31\x00\x01\x02",
            ]
        )
        lock = kit.ReadOnlyReLock(client)
        frames = asyncio.run(kit.collect_frames(lock, 3, 0, timeout=0.01, gap=0.0, settle=0.0))
        self.assertEqual([frame["header_match"] for frame in frames], [True, True, False])
        self.assertEqual(frames[0]["position_matches"], [0, 1, 2, 3, 4])
        self.assertEqual(frames[1]["position_matches"], [0, 1, 2])
        self.assertEqual(frames[2]["position_matches"], [0, 2, 3, 4])
        self.assertTrue(all(frame["hex"] is None for frame in frames))
        from tests.test_re_contract import STANDARD_GATT

        document = kit.build_document(
            "SBR00PRO09",
            80,
            STANDARD_GATT,
            [{"kind": "55_30", "length": 15, "count": 3}],
            frames,
            datetime(2026, 12, 27, 10, 0, 0),
        )
        self.assertEqual(
            document["observation"]["unknown_shapes"],
            [
                {
                    "request": "55_30",
                    "length": 5,
                    "count": 3,
                    "constant_positions": [0, 2],
                    "varying_positions": [1, 3, 4],
                    "header_match_count": 2,
                }
            ],
        )

    def test_write_failure_preserves_collected_partial_frames(self) -> None:
        class WriteFailClient(FakeClient):
            async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
                self.writes.append((uuid, bytes(data)))
                if len(self.writes) >= 2:
                    raise RuntimeError("GATT service discovery lost")
                reply = self.replies.pop(0) if self.replies else None
                if reply is not None and self.callback is not None:
                    self.callback(self, bytearray(reply))

        client = WriteFailClient([b"\x55\x30\x01\x3c"])
        lock = kit.ReadOnlyReLock(client)
        outcome: dict[str, object] = {}
        frames = asyncio.run(
            kit.collect_frames(lock, 8, 4, timeout=0.01, gap=0.0, settle=0.0, outcome=outcome)
        )
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["classification"], "known_4b")
        self.assertEqual(frames[0]["hex"], "5530013c")
        self.assertTrue(client.stopped)
        self.assertEqual(
            outcome,
            {
                "completed": False,
                "stop_reason": "write_error",
                "stopped_request": "55_30",
                "stopped_step": 2,
                "notify_stop_error": False,
            },
        )

    def test_status44_write_failure_preserves_all_status30_frames(self) -> None:
        class Status44FailClient(FakeClient):
            async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
                self.writes.append((uuid, bytes(data)))
                if bytes(data) == bytes(STATUS_REQUEST):
                    raise RuntimeError("Failed to initiate write")
                reply = self.replies.pop(0) if self.replies else None
                if reply is not None and self.callback is not None:
                    self.callback(self, bytearray(reply))

        client = Status44FailClient([b"\x55\x30\x01\x3c" for _ in range(8)])
        lock = kit.ReadOnlyReLock(client)
        outcome: dict[str, object] = {}
        frames = asyncio.run(
            kit.collect_frames(lock, 8, 4, timeout=0.01, gap=0.0, settle=0.0, outcome=outcome)
        )
        self.assertEqual(len(frames), 8)
        self.assertTrue(all(frame["classification"] == "known_4b" for frame in frames))
        self.assertEqual(outcome["stopped_request"], "55_44")
        self.assertEqual(outcome["stopped_step"], 1)

    def test_stop_notify_failure_never_masks_collected_frames(self) -> None:
        class StopFailClient(FakeClient):
            async def stop_notify(self, uuid: str) -> None:
                raise RuntimeError("service discovery lost")

        client = StopFailClient([b"\x55\x30\x01\x3c"])
        lock = kit.ReadOnlyReLock(client)
        outcome: dict[str, object] = {}
        frames = asyncio.run(
            kit.collect_frames(lock, 1, 0, timeout=0.01, gap=0.0, settle=0.0, outcome=outcome)
        )
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["classification"], "known_4b")
        self.assertTrue(outcome["completed"])
        self.assertTrue(outcome["notify_stop_error"])

    def test_gatt_extraction_reports_uuids_and_properties_only(self) -> None:
        service = type(
            "Service",
            (),
            {
                "uuid": "6e400001-b5a3-f393-e0a9-e50e24dcca9e",
                "characteristics": [
                    type(
                        "Char",
                        (),
                        {
                            "uuid": "6e400002-b5a3-f393-e0a9-e50e24dcca9e",
                            "properties": ["write", "write"],
                        },
                    )()
                ],
            },
        )()
        gatt = kit.gatt_from_services([service])
        self.assertEqual(gatt["nus_write_uuid"], "6e400002-b5a3-f393-e0a9-e50e24dcca9e")
        self.assertIsNone(gatt["nus_notify_uuid"])
        self.assertEqual(gatt["characteristics"][0]["properties"], ["write"])


class FlowTests(unittest.TestCase):
    def test_explain_does_no_io(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(kit.main(["--explain"]), 0)
        self.assertIn(f"{len(kit.PLAN)} steps", out.getvalue())

    def test_build_document_does_not_alias_caller_mappings(self) -> None:
        gatt = {
            "service_uuids": [],
            "characteristics": [],
            "nus_write_uuid": "a",
            "nus_notify_uuid": "b",
        }
        doc = kit.build_document("TOUCAEBL51", 60, gatt, [], [], datetime(2026, 12, 25, 10, 0, 0))
        doc["observation"]["gatt"]["nus_write_uuid"] = "aa:bb:cc:dd:ee:ff"
        self.assertEqual(gatt["nus_write_uuid"], "a")

    def test_confirmation_phrase_gate(self) -> None:
        out = io.StringIO()
        self.assertFalse(kit.confirm_disclaimer(lambda _: "yes", out))
        self.assertFalse(kit.confirm_disclaimer(lambda _: "", out))
        self.assertTrue(kit.confirm_disclaimer(lambda _: kit.CONFIRM_PHRASE, out))

    def test_save_checked_writes_once_and_rejects_secrets(self) -> None:
        from tests.test_re_contract import sample_document

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = sample_document()
            saved = kit.save_checked(doc, ["owner@example.com"], folder)
            self.assertTrue(saved.exists())
            self.assertEqual(contract.validate_document(doc), [])
            with self.assertRaises(FileExistsError):
                kit.save_checked(doc, [], folder)
            bad = sample_document()
            bad["model"] = "aa:bb:cc:dd:ee:ff"
            with self.assertRaises(PermissionError):
                kit.save_checked(bad, [], folder)

    def test_analyze_accepts_a_good_file_and_rejects_a_forged_verdict(self) -> None:
        from tests.test_re_contract import sample_document

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = sample_document()
            good = folder / "good.json"
            good.write_text(__import__("json").dumps(doc), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(kit.analyze(good, out), 0)
            self.assertIn("verdict=" + contract.READY_STATUS, out.getvalue())
            self.assertIn("Unlock and challenge semantics are not certified", out.getvalue())
            doc["verdict"]["checks"]["unlock_verified"] = True
            bad = folder / "bad.json"
            bad.write_text(__import__("json").dumps(doc), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(kit.analyze(bad, out), 1)
            self.assertIn("verdict.checks", out.getvalue())

    def test_analyze_reports_a_partial_capture_without_byte_values(self) -> None:
        from tests.test_re_contract import sample_document

        doc = sample_document()
        doc["observation"]["capture"] = {
            "completed": False,
            "stop_reason": "write_error",
            "stopped_request": "55_44",
            "stopped_step": 1,
            "notify_stop_error": False,
        }
        doc["verdict"] = contract.verdict_for(doc)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partial.json"
            path.write_text(__import__("json").dumps(doc), encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(kit.analyze(path, out), 0)
            text = out.getvalue()
            self.assertIn("Capture: interrupted (write_error at 55_44 step 1)", text)
            self.assertNotIn("5530013c", text)

    def test_analyze_never_prints_secret_categories_or_values(self) -> None:
        from tests.test_re_contract import sample_document

        with tempfile.TemporaryDirectory() as tmp:
            doc = sample_document()
            doc["model"] = "aa:bb:cc:dd:ee:ff"
            secret = Path(tmp) / "secret.json"
            secret.write_text(__import__("json").dumps(doc), encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(kit.analyze(secret, out), 1)
            text = out.getvalue()
            self.assertIn("Refused: secret suspicion", text)
            self.assertNotIn("Bluetooth address", text)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", text)


if __name__ == "__main__":
    unittest.main()
