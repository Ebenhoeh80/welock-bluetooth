"""Unit tests for WeLock BLE protocol module (supports pytest and standard unittest)."""

import unittest

from custom_components.welock_ble.protocol import (
    build_touca_auth_frame,
    parse_touca_confirmation,
    validate_touca_unlock_command,
)
from tools.welock_protocol import (
    BATTERY_REQUEST,
    STATUS_REQUEST,
    BatteryResponse,
    is_battery_response,
    is_status_response,
    parse_battery_response,
    parse_status_response,
    validate_raw_unlock_command,
    validate_unlock_command,
)


class TestWeLockProtocol(unittest.TestCase):
    """Test battery exchange protocol."""

    def test_battery_request_structure(self) -> None:
        """Verify BATTERY_REQUEST has length 15 and starts with 0x55 0x30."""
        self.assertEqual(len(BATTERY_REQUEST), 15)
        self.assertEqual(BATTERY_REQUEST[:2], bytes((0x55, 0x30)))
        self.assertEqual(BATTERY_REQUEST[2:], bytes(13))

    def test_parse_battery_response_valid(self) -> None:
        """Verify parsing a valid 4-byte battery notification."""
        raw = bytes((0x55, 0x30, 0x7A, 0x58))  # random_factor=122, battery=88%
        parsed = parse_battery_response(raw)
        self.assertIsInstance(parsed, BatteryResponse)
        self.assertEqual(parsed.random_factor, 122)
        self.assertEqual(parsed.battery, 88)

    def test_parse_battery_response_invalid_length(self) -> None:
        """Verify ValueError is raised if length is not 4."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x30, 0x7A)))

        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x30, 0x7A, 0x58, 0x00)))

    def test_parse_battery_response_invalid_header(self) -> None:
        """Verify ValueError is raised if header is not 0x55 0x30."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x31, 0x7A, 0x58)))

    def test_parse_undecoded_19_byte_response(self) -> None:
        """A 19-byte status frame (issue #34) is accepted, but no value is read from it."""
        raw = bytes((0x55, 0x30)) + bytes((0x10, 0x20, 0x2A, 0x5A)) + bytes(13)
        self.assertEqual(len(raw), 19)
        parsed = parse_battery_response(raw)
        self.assertIsNone(parsed.random_factor)
        self.assertIsNone(parsed.battery)

    def test_parse_19_byte_response_still_checks_the_header(self) -> None:
        """Verify the 19-byte form is rejected when the header is wrong."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x31)) + bytes(17))

    def test_other_response_lengths_are_rejected(self) -> None:
        """Verify only the 4-byte and the 19-byte form are accepted."""
        for length in (0, 1, 3, 5, 18, 20):
            with self.subTest(length=length), self.assertRaises(ValueError):
                parse_battery_response(bytes((0x55, 0x30)) + bytes(length - 2))

    def test_status_request_structure(self) -> None:
        """Verify STATUS_REQUEST is the 30-byte app status/challenge request (55 44 ...)."""
        self.assertEqual(len(STATUS_REQUEST), 30)
        self.assertEqual(STATUS_REQUEST[:2], bytes((0x55, 0x44)))
        self.assertEqual(STATUS_REQUEST[2:], bytes(28))

    def test_parse_status_response_valid(self) -> None:
        """Parse a challenge answer: type 0x11, challenge at byte 6, battery at byte 8."""
        raw = bytes((0x55, 0x01, 0x11, 0x00, 0x01, 0x00, 0x2A, 0x00, 0x5F))
        self.assertTrue(is_status_response(raw))
        parsed = parse_status_response(raw)
        self.assertEqual(parsed.random_factor, 0x2A)
        self.assertEqual(parsed.battery, 0x5F)
        self.assertEqual(parsed.random_factor_data, raw.hex())

    def test_parse_status_response_accepts_known_type_codes(self) -> None:
        for type_code in (0x11, 0x12, 0x13, 0x14):
            with self.subTest(type_code=type_code):
                raw = bytes((0x55, 0x00, type_code, 0, 0, 0, 7, 0, 80))
                parsed = parse_status_response(raw)
                self.assertEqual((parsed.random_factor, parsed.battery), (7, 80))

    def test_parse_status_response_rejects_unknown_type_or_bad_header(self) -> None:
        with self.assertRaises(ValueError):
            parse_status_response(bytes((0x55, 0x00, 0x30, 0, 0, 0, 7, 0, 80)))
        with self.assertRaises(ValueError):
            parse_status_response(bytes((0x54, 0x00, 0x11, 0, 0, 0, 7, 0, 80)))

    def test_parse_status_response_rejects_short_or_implausible_battery(self) -> None:
        with self.assertRaises(ValueError):
            parse_status_response(bytes((0x55, 0x00, 0x11, 0, 0, 0, 7, 0)))
        with self.assertRaises(ValueError):
            parse_status_response(bytes((0x55, 0x00, 0x11, 0, 0, 0, 7, 0, 101)))

    def test_is_status_response_filters_non_candidates(self) -> None:
        self.assertFalse(is_status_response(bytes((0x55, 0x30, 0x2A, 0x5F))))  # battery response
        self.assertFalse(is_status_response(bytes((0x55, 0x00, 0x44, 0, 0, 0, 7, 0, 80))))
        self.assertFalse(is_battery_response(b""))
        # 19-byte 55 30 status frame must not be mistaken for an app challenge answer.
        touca = bytes((0x55, 0x30)) + bytes((0x10, 0x20, 0x2A, 0x5A)) + bytes(13)
        self.assertTrue(is_battery_response(touca))
        self.assertFalse(is_status_response(touca))

    def test_neutral_unknown_short_status_shape_is_not_decoded(self) -> None:
        """Neutral 5-byte status-like frames are deliberately not decoded."""
        for raw in (
            bytes((0x55, 0x44, 0x00, 0xA1, 0x5E)),
            bytes((0x55, 0x44, 0x00, 0x7F, 0x5E)),
            bytes((0x55, 0x44, 0x00, 0x33, 0x5E)),
        ):
            with self.subTest(raw=raw.hex()):
                self.assertFalse(is_status_response(raw))
                with self.assertRaises(ValueError):
                    parse_status_response(raw)

    def test_parse_status_response_keeps_full_frame_hex(self) -> None:
        raw = bytes(range(20))
        raw = bytes((0x55, 0x99, 0x12)) + raw[3:6] + bytes((0x01, 0x02, 64))
        raw = raw + bytes(20 - len(raw))
        parsed = parse_status_response(raw)
        self.assertEqual(parsed.random_factor_data, raw.hex())
        self.assertEqual(parsed.random_factor, 0x01)
        self.assertEqual(parsed.battery, 64)

    def test_touca_auth_frame_is_synthetic_and_exact(self) -> None:
        frame = build_touca_auth_frame(0x12345678, b"NEUTRAL1")
        self.assertEqual(len(frame), 15)
        self.assertEqual(frame[:3], bytes((0x55, 0x30, 0x01)))
        self.assertEqual(frame[3:7], bytes.fromhex("78563412"))
        self.assertEqual(frame[7:], b"NEUTRAL1")

    def test_touca_u1_and_confirmation_validation(self) -> None:
        command = b"U1" + b"TEST123456789"  # 15 bytes: U1 + 13 synthetic chars
        self.assertEqual(validate_touca_unlock_command(command), command)
        self.assertTrue(parse_touca_confirmation(bytes((0x55, 0x31, 0x01, 0, 0))))
        with self.assertRaises(ValueError):
            parse_touca_confirmation(bytes((0x55, 0x31, 0x02, 0, 0)))
        with self.assertRaises(ValueError):
            parse_touca_confirmation(bytes((0x55, 0x31, 0x01, 0)))

    def test_validate_unlock_command_accepts_only_the_verified_form(self) -> None:
        command = b"U1ABCDEFGHIJKLM"
        self.assertEqual(validate_unlock_command(command), command)
        for bad in (b"U1SHORT", b"X1ABCDEFGHIJKLM", b"U1ABCDEFGHIJK-M"):
            with self.assertRaises(ValueError):
                validate_unlock_command(bad)

    def test_validate_raw_unlock_command_accepts_any_short_command(self) -> None:
        # The app path takes the cloud command as-is; only the length the app can
        # write per command is enforced.
        for command in (b"U1ABCDEFGHIJKLM", bytes((0x02, 0x01, 0x06)), bytes(40)):
            self.assertEqual(validate_raw_unlock_command(command), command)
        for bad in (b"", bytes(41)):
            with self.assertRaises(ValueError):
                validate_raw_unlock_command(bad)


if __name__ == "__main__":
    unittest.main()
