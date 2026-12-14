"""Tests for tools/welock_owner_analysis.py. No Bluetooth, no network."""

import asyncio
import contextlib
import io
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from tools import welock_owner_analysis as analysis
from tools.welock_protocol import BATTERY_REQUEST, NOTIFY_UUID, WRITE_UUID

CREATED = datetime(2026, 12, 9, 12, 30, 0)
STATUS_19 = bytes((0x55, 0x30)) + bytes((0x10, 0x20, 0x2A, 0x5A)) + bytes(13)
STATUS_4 = bytes((0x55, 0x30, 0x7A, 0x58))


class FakeClient:
    """Answers each status request with the next prepared frame. Remembers every write."""

    def __init__(self, answers: list[bytes]) -> None:
        self.answers = list(answers)
        self.callback = None
        self.writes: list[tuple[str, bytes]] = []

    async def start_notify(self, uuid: str, callback) -> None:
        self.callback = callback

    async def stop_notify(self, uuid: str) -> None:
        self.callback = None

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        self.writes.append((uuid, bytes(data)))
        if self.answers:
            self.callback(None, bytearray(self.answers.pop(0)))


class SecretDetectionTests(unittest.TestCase):
    def test_a_clean_document_has_no_findings(self) -> None:
        text = '{"model": "TOUCAEBL51", "status_frames": [{"length": 4, "hex": "55305a2f"}]}'
        self.assertEqual(analysis.find_secrets(text, ["user@example.com"]), [])

    def test_mac_with_separators_is_found(self) -> None:
        self.assertIn("Bluetooth address", analysis.find_secrets("aa:bb:cc:dd:ee:ff", []))

    def test_mac_without_separators_is_found_as_known_identifier(self) -> None:
        text = "x 'aabbccddeeff' y"
        self.assertIn(
            "account or device identifier", analysis.find_secrets(text, ["AA:BB:CC:DD:EE:FF"])
        )

    def test_byte_reversed_mac_is_found_as_known_identifier(self) -> None:
        text = "ffeeddccbbaa"
        self.assertIn(
            "account or device identifier", analysis.find_secrets(text, ["AA:BB:CC:DD:EE:FF"])
        )

    def test_e_mail_is_found(self) -> None:
        self.assertIn("e-mail address", analysis.find_secrets("contact user@example.com", []))

    def test_an_unlock_command_is_found(self) -> None:
        self.assertIn("unlock command", analysis.find_secrets("U1ABCDEFGHIJKLM", []))

    def test_known_account_is_found_case_insensitively(self) -> None:
        found = analysis.find_secrets("Owner: USER@example.com", ["user@example.com"])
        self.assertIn("account or device identifier", found)


class DocumentTests(unittest.TestCase):
    def test_the_document_has_exactly_the_allowed_keys(self) -> None:
        document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19], CREATED)
        self.assertEqual(
            set(document),
            {
                "schema",
                "tool",
                "tool_version",
                "created",
                "model",
                "cloud_battery_percent",
                "status_frames",
            },
        )

    def test_unexpected_frame_lengths_are_only_counted(self) -> None:
        odd = bytes(range(15))
        document = analysis.build_document("X", None, [STATUS_4, odd], CREATED)
        self.assertEqual(document["status_frames"][0]["hex"], STATUS_4.hex())
        self.assertEqual(document["status_frames"][1], {"length": 15, "hex": None})


class WriteTests(unittest.TestCase):
    def test_a_clean_document_is_written_and_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19], CREATED)
            path = analysis.write_document(Path(tmp), document, ["user@example.com"])
            self.assertTrue(path.exists())
            self.assertEqual(path.name, "welock-analysis-TOUCAEBL51-20261209T123000.json")
            with self.assertRaises(FileExistsError):
                analysis.write_document(Path(tmp), document, ["user@example.com"])

    def test_a_document_with_a_secret_is_refused_and_nothing_is_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19], CREATED)
            document["model"] = "contact user@example.com"
            with self.assertRaises(analysis.SecretFound):
                analysis.write_document(Path(tmp), document, [])
            self.assertEqual(list(Path(tmp).iterdir()), [])


class ReadOnlyTests(unittest.TestCase):
    def test_the_status_request_is_the_only_allowed_write(self) -> None:
        client = FakeClient([])
        lock = analysis.ReadOnlyLock(client)
        asyncio.run(lock.write(WRITE_UUID, BATTERY_REQUEST))
        self.assertEqual(client.writes, [(WRITE_UUID, BATTERY_REQUEST)])

    def test_an_unlock_command_is_refused(self) -> None:
        client = FakeClient([])
        lock = analysis.ReadOnlyLock(client)
        with self.assertRaises(PermissionError):
            asyncio.run(lock.write(WRITE_UUID, b"U1" + bytes(13)))
        self.assertEqual(client.writes, [])

    def test_a_write_to_another_characteristic_is_refused(self) -> None:
        client = FakeClient([])
        with self.assertRaises(PermissionError):
            asyncio.run(analysis.ReadOnlyLock(client).write(NOTIFY_UUID, BATTERY_REQUEST))


class StatusCollectionTests(unittest.TestCase):
    def test_each_request_yields_one_answer(self) -> None:
        client = FakeClient([STATUS_19, STATUS_19])
        frames = asyncio.run(
            analysis.collect_status_frames(analysis.ReadOnlyLock(client), count=2, gap=0, timeout=1)
        )
        self.assertEqual(frames, [STATUS_19, STATUS_19])
        self.assertEqual(len(client.writes), 2)
        self.assertTrue(all(data == BATTERY_REQUEST for _, data in client.writes))

    def test_a_missing_answer_is_recorded_as_empty(self) -> None:
        client = FakeClient([])
        frames = asyncio.run(
            analysis.collect_status_frames(
                analysis.ReadOnlyLock(client), count=1, gap=0, timeout=0.01
            )
        )
        self.assertEqual(frames, [b""])


class DeviceMatchTests(unittest.TestCase):
    def test_exactly_one_lock_of_the_account_must_match_a_nearby_one(self) -> None:
        devices = [
            {"deviceNumber": "1", "ble": [{"deviceMac": "AA:BB:CC:DD:EE:01", "deviceName": "A"}]},
            {"deviceNumber": "2", "ble": [{"deviceMac": "AA:BB:CC:DD:EE:02", "deviceName": "B"}]},
        ]
        device, entry = analysis.pick_device(devices, {"AABBCCDDEE02"})
        self.assertEqual(device["deviceNumber"], "2")
        self.assertEqual(entry["deviceName"], "B")
        with self.assertRaises(RuntimeError):
            analysis.pick_device(devices, {"AABBCCDDEE03"})


class ConfirmationTests(unittest.TestCase):
    def test_the_exact_phrase_is_accepted(self) -> None:
        out = io.StringIO()
        self.assertTrue(analysis.confirm(lambda _: analysis.CONFIRM_PHRASE, out))

    def test_the_phrase_may_have_surrounding_spaces(self) -> None:
        out = io.StringIO()
        self.assertTrue(analysis.confirm(lambda _: f"  {analysis.CONFIRM_PHRASE}  ", out))

    def test_anything_else_is_refused(self) -> None:
        for answer in ("YES", "yes", "I UNDERSTAND", "i understand and accept", ""):
            with self.subTest(answer=answer):
                out = io.StringIO()
                self.assertFalse(analysis.confirm(lambda _, a=answer: a, out))
                self.assertIn("Cancelled", out.getvalue())

    def test_end_of_input_and_interrupt_cancel_without_a_traceback(self) -> None:
        def eof(_: str) -> str:
            raise EOFError

        def interrupt(_: str) -> str:
            raise KeyboardInterrupt

        for ask in (eof, interrupt):
            with self.subTest(ask=ask.__name__):
                self.assertFalse(analysis.confirm(ask, io.StringIO()))

    def test_the_disclaimer_names_every_side_effect(self) -> None:
        text = "\n".join(analysis.DISCLAIMER)
        for word in (
            "cloud",
            "Bluetooth",
            "JSON",
            "upload",
            "unlock",
            analysis.CONFIRM_PHRASE,
        ):
            self.assertIn(word, text)


class MainGateTests(unittest.TestCase):
    def test_the_yes_flag_no_longer_exists(self) -> None:
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            analysis.main(["--yes"])

    def test_without_a_terminal_nothing_runs(self) -> None:
        with (
            patch.object(analysis, "CloudSession") as cloud,
            bleak_installed(),
            patch.object(sys, "stdin", io.StringIO("")),
            contextlib.redirect_stderr(io.StringIO()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(analysis.main(["--account", "a@example.com"]), 1)
        cloud.assert_not_called()

    def test_a_refused_disclaimer_stops_before_the_cloud_login(self) -> None:
        with (
            patch.object(analysis, "CloudSession") as cloud,
            bleak_installed(),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(analysis.main(["--account", "a@example.com"], ask=lambda _: "no"), 1)
        cloud.assert_not_called()

    def test_missing_bleak_stops_before_anything_else(self) -> None:
        with (
            patch.object(analysis, "CloudSession") as cloud,
            patch.object(analysis.importlib.util, "find_spec", return_value=None),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(analysis.main(["--account", "a@example.com"], ask=lambda _: "x"), 2)
        cloud.assert_not_called()
        self.assertIn("pip install --user bleak", out.getvalue())


class ExplainTests(unittest.TestCase):
    def test_explain_shows_the_plan_and_touches_nothing(self) -> None:
        with (
            patch.object(analysis, "CloudSession") as cloud,
            patch.object(analysis, "discover_welock_macs") as scan,
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            code = analysis.main(["--explain"], ask=lambda _: self.fail("asked a question"))
        self.assertEqual(code, 0)
        cloud.assert_not_called()
        scan.assert_not_called()
        self.assertIn(f"{len(analysis.PLAN)} steps", out.getvalue())
        self.assertIn("does not use the internet", out.getvalue())


class PreviewAndNamingTests(unittest.TestCase):
    def test_the_preview_never_shows_hex(self) -> None:
        document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19, b""], CREATED)
        text = analysis.preview_text(document, Path("."))
        self.assertIn("Model:", text)
        self.assertIn("1 of 2 received", text)
        self.assertNotIn(STATUS_19.hex(), text)

    def test_an_existing_file_gets_a_new_name_instead_of_being_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19], CREATED)
            first = analysis.free_target_path(Path(tmp), document)
            analysis.write_document(Path(tmp), document, [], path=first)
            second = analysis.free_target_path(Path(tmp), document)
            self.assertEqual(second.name, "welock-analysis-TOUCAEBL51-20261209T123000-2.json")
            self.assertTrue(first.exists())

    def test_no_partial_file_is_left_behind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            document = analysis.build_document("TOUCAEBL51", 60, [STATUS_19], CREATED)
            analysis.write_document(Path(tmp), document, [])
            self.assertEqual([p.suffix for p in Path(tmp).iterdir()], [".json"])


def bleak_installed():
    return patch.object(analysis.importlib.util, "find_spec", return_value=object())


if __name__ == "__main__":
    unittest.main()
