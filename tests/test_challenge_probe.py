"""Tests for tools/welock_challenge_probe.py. No network, no BLE."""

import unittest
from pathlib import Path
from unittest.mock import patch

from tools import welock_challenge_probe as probe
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
    def test_there_are_33_candidates_with_unique_names(self) -> None:
        found = probe.candidates(FRAME)
        self.assertEqual(len(found), 33)
        self.assertEqual(len({name for name, _ in found}), 33)

    def test_byte_two_is_tested_as_single_byte_and_as_pair(self) -> None:
        names = {name for name, _ in probe.candidates(FRAME)}
        self.assertIn("u8[2]", names)
        self.assertIn("u16le[2:4]", names)

    def test_pair_values_are_little_endian(self) -> None:
        values = dict(probe.candidates(FRAME))
        self.assertEqual(values["u16le[5:7]"], FRAME[5] | (FRAME[6] << 8))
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
        self.assertEqual(probe.verdict(matches, failures, 33), "kein Treffer")

    def test_failed_requests_are_counted_and_the_run_goes_on(self) -> None:
        found = probe.candidates(FRAME)
        oracle = FakeOracle(failing={FRAME[7]})
        official = fake_command(FRAME[5] | (FRAME[6] << 8))
        matches, failures = probe.find_match(oracle, official, found)
        self.assertEqual(matches, ["u16le[5:7]"])
        self.assertEqual(failures, 1)
        self.assertEqual(len(oracle.asked), 33)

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
    def test_a_frame_must_be_19_bytes_with_header(self) -> None:
        probe.validate_frame(FRAME)
        with self.assertRaises(ValueError):
            probe.validate_frame(FRAME[:18])
        with self.assertRaises(ValueError):
            probe.validate_frame(b"\x55\x31" + FRAME[2:])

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


if __name__ == "__main__":
    unittest.main()
