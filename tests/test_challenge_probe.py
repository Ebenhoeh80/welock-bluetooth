"""Tests for tools/welock_challenge_probe.py. No network, no BLE."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import welock_challenge_probe as probe
from tools import welock_command_probe as command_probe
from tools.welock_cloud_login import CloudError

# Distinct bytes, so no single-byte value can collide with a little-endian pair.
FRAME = bytes(range(0x10, 0x10 + 19))
FRAME = b"\x55\x30" + FRAME[2:]


def fake_command(value: int) -> bytes:
    return ("U1" + f"{value:013d}").encode("ascii")


class FakeOracle:
    def __init__(self, failing: set[int] | None = None) -> None:
        self.failing = failing or set()
        self.asked: list[int] = []

    def command_for(self, random_factor: int) -> bytes:
        self.asked.append(random_factor)
        if random_factor in self.failing:
            raise CloudError("simulated failure")
        return fake_command(random_factor)


class CandidateTests(unittest.TestCase):
    def test_there_are_49_candidates_with_unique_names(self) -> None:
        found = probe.candidates(FRAME)
        self.assertEqual(len(found), 49)
        self.assertEqual(len({name for name, _ in found}), 49)

    def test_a_5_byte_55_44_frame_candidates(self) -> None:
        frame = b"\x55\x44\x00\xaa\xbb"
        self.assertEqual(
            [name for name, _ in probe.candidates(frame)],
            ["u8[2]", "u8[3]", "u8[4]", "u16le[2:4]", "u16be[2:4]", "u16le[3:5]", "u16be[3:5]"],
        )

    def test_a_40_byte_frame_is_supported(self) -> None:
        frame = b"\x55\x30" + bytes(range(2, 40))
        found = probe.candidates(frame)
        self.assertEqual(len(found), 112)
        self.assertEqual(len({name for name, _ in found}), 112)

    def test_byte_two_is_tested_as_single_byte_and_as_pair(self) -> None:
        names = {name for name, _ in probe.candidates(FRAME)}
        self.assertIn("u8[2]", names)
        self.assertIn("u16le[2:4]", names)

    def test_pair_values_are_little_and_big_endian(self) -> None:
        values = dict(probe.candidates(FRAME))
        self.assertEqual(values["u16le[5:7]"], FRAME[5] | (FRAME[6] << 8))
        self.assertEqual(values["u16be[5:7]"], (FRAME[5] << 8) | FRAME[6])
        self.assertEqual(values["u8[7]"], FRAME[7])

    def test_the_default_battery_value_is_byte_two(self) -> None:
        self.assertEqual(probe.BATTERY_INDEX, 2)


class MatchTests(unittest.TestCase):
    def test_a_single_matching_pair_is_found(self) -> None:
        official = fake_command(FRAME[5] | (FRAME[6] << 8))
        matches, failures = probe.find_match(FakeOracle(), official, probe.candidates(FRAME))
        self.assertEqual(matches, ["u16le[5:7]"])
        self.assertEqual(failures, 0)

    def test_a_match_on_byte_two_is_found(self) -> None:
        official = fake_command(FRAME[2])
        matches, _ = probe.find_match(FakeOracle(), official, probe.candidates(FRAME))
        self.assertEqual(matches, ["u8[2]"])

    def test_no_match_is_reported(self) -> None:
        matches, failures = probe.find_match(
            FakeOracle(), fake_command(999999), probe.candidates(FRAME)
        )
        self.assertEqual(matches, [])
        self.assertEqual(probe.verdict(matches, failures, 51), "kein Treffer")

    def test_u16be_match_is_found(self) -> None:
        value = (FRAME[9] << 8) | FRAME[10]
        official = fake_command(value)
        matches, failures = probe.find_match(FakeOracle(), official, probe.candidates(FRAME))
        self.assertEqual(matches, ["u16be[9:11]"])
        self.assertEqual(failures, 0)

    def test_unique_cross_capture_match(self) -> None:
        frame2 = bytearray(FRAME)
        frame2[9] = 0xA1
        frame2[10] = 0xB2
        second = bytes(frame2)

        pair1_value = (FRAME[9] << 8) | FRAME[10]
        pair2_value = (second[9] << 8) | second[10]

        class PairOracle:
            def __init__(self, frame: bytes) -> None:
                self.frame = frame

            def command_for(self, random_factor: int) -> bytes:
                return fake_command(random_factor)

        def oracle_factory(frame: bytes):
            return PairOracle(frame)

        matches, failures = probe.cross_capture_matches(
            [(FRAME, fake_command(pair1_value)), (second, fake_command(pair2_value))],
            oracle_factory,
        )
        self.assertEqual(matches, ["u16be[9:11]"])
        self.assertEqual(failures, 0)
        self.assertEqual(
            probe.cross_capture_verdict(matches, failures, 2),
            "Cross-Capture: Treffer: u16be[9:11]\neindeutig: u16be[9:11]",
        )

    def test_cross_capture_no_match(self) -> None:
        def oracle_factory(frame: bytes):
            return FakeOracle()

        matches, failures = probe.cross_capture_matches(
            [(FRAME, fake_command(999999)), (FRAME, fake_command(999998))],
            oracle_factory,
        )
        self.assertEqual(matches, [])
        self.assertEqual(probe.cross_capture_verdict(matches, failures, 2), "kein Treffer")

    def test_cross_capture_drops_candidates_missing_in_shorter_frame(self) -> None:
        short = b"\x55\x44\x12\x3c\x05"
        official = fake_command(FRAME[2])
        matches, failures = probe.cross_capture_matches(
            [(FRAME, official), (short, official)],
            lambda frame: FakeOracle(),
        )
        self.assertEqual(matches, ["u8[2]"])
        self.assertEqual(failures, 0)

    def test_full_frame_match_is_tested_without_a_challenge_field(self) -> None:
        class FrameOracle:
            def __init__(self, frame: bytes) -> None:
                self.frame = frame

            def command_for_frame(self, frame: bytes) -> bytes:
                return fake_command(1)

        def oracle_factory(frame: bytes):
            return FrameOracle(frame)

        official = fake_command(1)
        matched, failures, first_error = probe.frame_data_matches(
            [(FRAME, official)], oracle_factory
        )
        self.assertTrue(matched)
        self.assertEqual(failures, 0)
        self.assertIsNone(first_error)
        self.assertEqual(
            probe.frame_data_verdict(matched, failures, first_error),
            "Treffer: randomFactorData (19-Byte-55-30)",
        )
        self.assertEqual(
            probe.frame_data_verdict(matched, failures, first_error, frame=FRAME),
            "Treffer: randomFactorData (19-Byte-55-30)",
        )
        short = b"\x55\x44\x00\x01\x02"
        self.assertEqual(
            probe.frame_data_verdict(True, 0, None, frame=short),
            "Treffer: randomFactorData (5-Byte-55-44)",
        )

    def test_full_frame_mismatch_is_reported(self) -> None:
        class FrameOracle:
            def __init__(self, frame: bytes) -> None:
                pass

            def command_for_frame(self, frame: bytes) -> bytes:
                return fake_command(2)

        matched, failures, first_error = probe.frame_data_matches(
            [(FRAME, fake_command(1))], lambda frame: FrameOracle(frame)
        )
        self.assertFalse(matched)
        self.assertEqual(failures, 0)
        self.assertIsNone(first_error)
        self.assertEqual(probe.frame_data_verdict(matched, failures, first_error), "kein Treffer")

    def test_full_frame_failure_reports_safe_error_detail(self) -> None:
        class FrameOracle:
            def command_for_frame(self, frame: bytes) -> bytes:
                raise CloudError("Die Cloud hat die Anfrage abgelehnt (Code 4001).")

        matched, failures, first_error = probe.frame_data_matches(
            [(FRAME, fake_command(1))], lambda frame: FrameOracle()
        )
        self.assertFalse(matched)
        self.assertEqual(failures, 1)
        self.assertEqual(first_error, "Die Cloud hat die Anfrage abgelehnt (Code 4001).")
        self.assertEqual(
            probe.frame_data_verdict(matched, failures, first_error),
            "Fehler: Cloud-Anfrage oder -Antwort fehlgeschlagen (Die Cloud hat die Anfrage abgelehnt (Code 4001).)",
        )

    def test_failed_requests_are_counted_and_the_run_goes_on(self) -> None:
        found = probe.candidates(FRAME)
        oracle = FakeOracle(failing={FRAME[7]})
        official = fake_command(FRAME[5] | (FRAME[6] << 8))
        matches, failures = probe.find_match(oracle, official, found)
        self.assertEqual(matches, ["u16le[5:7]"])
        self.assertEqual(failures, 1)
        self.assertEqual(len(oracle.asked), 49)

    def test_all_failures_give_an_error_verdict(self) -> None:
        found = probe.candidates(FRAME)
        oracle = FakeOracle(failing={value for _, value in found})
        matches, failures = probe.find_match(oracle, fake_command(1), found)
        self.assertEqual(matches, [])
        self.assertEqual(
            probe.verdict(matches, failures, len(found)),
            "Fehler: alle Cloud-Anfragen sind gescheitert",
        )


class VerdictTests(unittest.TestCase):
    def test_verdict_only_names_fields(self) -> None:
        text = probe.verdict(["u8[7]", "u16le[5:7]"], 0, 31)
        self.assertEqual(text, "mehrdeutig: u8[7], u16le[5:7]")
        self.assertNotRegex(text, r"[0-9a-fA-F]{8,}")


class InputTests(unittest.TestCase):
    def test_a_frame_must_be_4_to_40_bytes_with_header(self) -> None:
        probe.validate_frame(FRAME)
        probe.validate_frame(b"\x55\x44\x00\x3c")
        probe.validate_frame(b"\x55\x30" + b"\x01" * 38)
        for bad in (FRAME[:3], FRAME + b"\x00" * 22, b"\x55\x31" + FRAME[2:]):
            with self.subTest(length=len(bad)):
                with self.assertRaises(ValueError):
                    probe.validate_frame(bad)

    def test_default_battery_index_only_covers_known_layouts(self) -> None:
        self.assertEqual(probe.default_battery_index(FRAME), 2)
        self.assertEqual(probe.default_battery_index(b"\x55\x30\x01\x3c"), 3)
        self.assertIsNone(probe.default_battery_index(b"\x55\x30\x00\x01\x02"))
        self.assertIsNone(probe.default_battery_index(b"\x55\x44\x00\x01\x02\x03"))
        self.assertIsNone(probe.default_battery_index(b"\x55\x44\x3c\x00\x00\x01\x02"))
        self.assertEqual(probe.capture_battery(FRAME, None), FRAME[2])
        self.assertEqual(
            probe.capture_battery(b"\x55\x44\x00\x01\x02", 77),
            77,
        )
        with self.assertRaises(ValueError):
            probe.capture_battery(b"\x55\x44\x00\x01\x02", None)

    def test_a_command_must_be_15_bytes_starting_with_u1(self) -> None:
        probe.validate_command(fake_command(1))
        with self.assertRaises(ValueError):
            probe.validate_command(b"U0" + fake_command(1)[2:])

    def test_invalid_hex_error_does_not_repeat_the_content(self) -> None:
        path = Path(__file__).with_name("_tmp_invalid_hex.txt")
        path.write_text("ZZSECRETLOOKING", encoding="ascii")
        try:
            with self.assertRaises(ValueError) as caught:
                probe.load_hex(path)
            self.assertNotIn("SECRET", str(caught.exception))
        finally:
            path.unlink(missing_ok=True)


class LiveGateTests(unittest.TestCase):
    def test_app_status_live_unlock_is_blocked(self) -> None:
        with patch.object(command_probe.sys, "stdout"):
            result = command_probe.run_interactive(
                send_unlock=True,
                app_status=True,
                as_json=True,
            )
        self.assertEqual(result, 1)


class MainTests(unittest.TestCase):
    def test_unknown_layout_requires_explicit_battery_before_login(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "frame.hex"
            official = Path(directory) / "u1.hex"
            frame.write_text("5544000102", encoding="ascii")
            official.write_text(fake_command(1).hex(), encoding="ascii")
            with patch.object(probe, "CloudSession") as session:
                result = probe.main(
                    [
                        str(frame),
                        str(official),
                        "--number",
                        "123",
                        "--name",
                        "WeLockX",
                        "--yes",
                    ]
                )
        self.assertEqual(result, 1)
        session.assert_not_called()

    def test_cross_capture_main_output_has_no_name_error(self) -> None:
        class Session:
            access_token = "TOKEN"

            def authenticate(self, account: str, password: str) -> None:
                return None

        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "frame.hex"
            official = Path(directory) / "u1.hex"
            frame.write_text(FRAME.hex(), encoding="ascii")
            official.write_text(fake_command(1).hex(), encoding="ascii")
            capture = f"{frame}:{official}"

            with (
                patch.object(probe, "CloudSession", Session),
                patch.object(probe.getpass, "getpass", return_value="PW"),
                patch.object(probe, "cross_capture_matches", return_value=([], 0)),
            ):
                result = probe.main(
                    [
                        "--capture",
                        capture,
                        "--number",
                        "123",
                        "--name",
                        "WeLockX",
                        "--account",
                        "user@example.invalid",
                        "--yes",
                    ]
                )
        self.assertEqual(result, 0)


class OracleTests(unittest.TestCase):
    def test_the_oracle_reuses_the_token_and_sends_the_full_value(self) -> None:
        class Session:
            device_id = "DEVICE"
            access_token = "TOKEN"

        seen: list[dict] = []

        def fake_post(path, form, device_id, token=None):
            seen.append({"path": path, "form": form, "token": token})
            return b'{"code": 0, "data": {"command": "%s"}}' % fake_command(0).hex().encode()

        oracle = probe.CloudOracle(Session(), "123", "WeLockX", 60)
        with patch.object(probe, "post_form", fake_post):
            command = oracle.command_for(31036)
        self.assertEqual(command, fake_command(0))
        self.assertEqual(seen[0]["token"], "TOKEN")
        self.assertEqual(seen[0]["form"]["randomFactor"], "31036")
        self.assertEqual(seen[0]["form"]["battery"], "60")

    def test_the_full_frame_is_sent_as_random_factor_data(self) -> None:
        class Session:
            device_id = "DEVICE"
            access_token = "TOKEN"

        seen: list[dict] = []

        def fake_post(path, form, device_id, token=None):
            seen.append({"path": path, "form": form, "token": token})
            return b'{"code": 0, "data": {"command": "5531313031323033343536373839303132"}}'

        frame = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        oracle = probe.CloudOracle(Session(), "123", "WeLockX", 60)
        with patch.object(probe, "post_form", fake_post):
            oracle.command_for_frame(frame)
        self.assertNotIn("randomFactor", seen[0]["form"])
        self.assertEqual(seen[0]["form"]["battery"], "60")
        self.assertEqual(seen[0]["form"]["randomFactorData"], frame.hex())


if __name__ == "__main__":
    unittest.main()
