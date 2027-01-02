"""Unit tests for WeLock BLE protocol module (supports pytest and standard unittest)."""

import unittest

from tools.welock_protocol import (
    BATTERY_REQUEST,
    STATUS_REQUEST,
    BatteryResponse,
    is_battery_response,
    is_status_response,
    is_unknown_status_response,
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
        """Verify ValueError is raised for a length that is not decoded."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x30, 0x7A)))

    def test_parse_battery_response_invalid_header(self) -> None:
        """Verify ValueError is raised if header is not 0x55 0x30."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x31, 0x7A, 0x58)))

    def test_parse_5_byte_status_response_is_undecoded_fail_closed(self) -> None:
        """Issue #58: a 5-byte 55 30 frame is recognised but no field is guessed."""
        raw = bytes.fromhex("5530010203")
        parsed = parse_battery_response(raw)
        self.assertIsNone(parsed.random_factor)
        self.assertIsNone(parsed.battery)
        self.assertIsNone(parsed.random_factor_data)
        self.assertEqual(parsed.status_frame, raw)

    def test_parse_19_byte_response_uses_battery_and_keeps_full_frame(self) -> None:
        """A 19-byte status frame keeps battery/hex for the experimental app path."""
        raw = bytes.fromhex("55306484A60B6C5248B215E51427892A12DBAC")
        self.assertEqual(len(raw), 19)
        parsed = parse_battery_response(raw)
        self.assertIsNone(parsed.random_factor)
        self.assertIsNone(parsed.battery)
        self.assertEqual(parsed.status_frame, raw)
        self.assertIsNone(parsed.random_factor_data)

    def test_parse_19_byte_response_still_checks_the_header(self) -> None:
        """Verify the 19-byte form is rejected when the header is wrong."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes((0x55, 0x31)) + bytes(17))

    def test_parse_5_byte_response_still_checks_the_header(self) -> None:
        """Verify the 5-byte form is rejected when the header is wrong."""
        with self.assertRaises(ValueError):
            parse_battery_response(bytes.fromhex("5531010203"))

    def test_other_response_lengths_are_rejected(self) -> None:
        """Verify only the 4-byte, 5-byte and 19-byte forms are accepted."""
        for length in (0, 1, 3, 6, 18, 20):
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
        touca = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        self.assertTrue(is_battery_response(touca))
        self.assertFalse(is_status_response(touca))

    def test_owner_reported_shape_is_not_a_known_app_status_frame(self) -> None:
        """The owner's 5-byte 55 44 / type-0x00 frames are deliberately not decoded."""
        for raw in (
            bytes.fromhex("554400a15e"),
            bytes.fromhex("5544007f5e"),
            bytes.fromhex("554400335e"),
        ):
            with self.subTest(raw=raw.hex()):
                self.assertFalse(is_status_response(raw))
                with self.assertRaises(ValueError):
                    parse_status_response(raw)

    def test_owner_reported_short_status_is_recognized_as_unknown(self) -> None:
        for raw in (
            bytes.fromhex("554400a15e"),
            bytes.fromhex("5544007f5e"),
            bytes.fromhex("554400335e"),
            bytes.fromhex("554400335f"),
            bytes.fromhex("5544003350"),
        ):
            with self.subTest(raw=raw.hex()):
                self.assertTrue(is_unknown_status_response(raw))
                self.assertFalse(is_status_response(raw))

        self.assertFalse(is_unknown_status_response(bytes.fromhex("554400335f00")))

    def test_parse_status_response_keeps_full_frame_hex(self) -> None:
        raw = bytes(range(20))
        raw = bytes((0x55, 0x99, 0x12)) + raw[3:6] + bytes((0x01, 0x02, 64))
        raw = raw + bytes(20 - len(raw))
        parsed = parse_status_response(raw)
        self.assertEqual(parsed.random_factor_data, raw.hex())
        self.assertEqual(parsed.random_factor, 0x01)
        self.assertEqual(parsed.battery, 64)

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
