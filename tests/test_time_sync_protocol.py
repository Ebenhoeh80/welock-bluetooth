"""Unit tests for the time-sync protocol helpers and cloud request (no network)."""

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

from custom_components.welock_ble.api import (  # noqa: E402
    ENDPOINT_SYNC_TIME_V1,
    ENDPOINT_SYNC_TIME_V2,
    CannotConnect,
    InvalidAuth,
    LockUnavailable,
    WeLockApiClient,
    WeLockApiError,
    build_sync_time_form,
    parse_sync_time_command,
)
from custom_components.welock_ble.protocol import (  # noqa: E402
    MAX_UNLOCK_COMMAND_LENGTH,
    SyncTimeAck,
    classify_sync_time_ack,
    validate_sync_random_factor_data,
    validate_sync_time_command,
)

STATUS_FRAME = bytes((0x55, 0x30, 7, 80))
EXTENDED_FRAME = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
APP_STATUS = bytes((0x55, 0x00, 0x11, 0, 1, 2, 42, 5, 90))
SYNC_39 = bytes.fromhex("553901293C")


class SyncAckTests(unittest.TestCase):
    def test_55_39_is_mapped_to_success_or_failure(self) -> None:
        ack = classify_sync_time_ack(SYNC_39)
        self.assertEqual(ack, SyncTimeAck(family="55 39", code=1, length=5, mapped=True))
        failed = classify_sync_time_ack(bytes.fromhex("553900"))
        self.assertTrue(failed.mapped and failed.code == 0 and failed.family == "55 39")
        other = classify_sync_time_ack(bytes((0x55, 0x39, 2)))
        self.assertTrue(other.mapped and other.code == 2)

    def test_short_55_39_and_55_30_are_not_mapped(self) -> None:
        short = classify_sync_time_ack(b"\x55\x39")
        self.assertEqual((short.family, short.code, short.mapped), ("55 39", None, False))
        status = classify_sync_time_ack(STATUS_FRAME)
        self.assertEqual(
            (status.family, status.code, status.length, status.mapped),
            ("55 30", 7, 4, False),
        )
        short_status = classify_sync_time_ack(b"\x55\x30")
        self.assertEqual((short_status.family, short_status.code), ("55 30", None))

    def test_other_families_and_empty_frames_stay_unknown_metadata(self) -> None:
        for raw, family in ((bytes.fromhex("553101293C"), "5531"), (b"\x01", "01"), (b"", "")):
            with self.subTest(raw=raw):
                ack = classify_sync_time_ack(raw)
                self.assertEqual(ack.family, family)
                self.assertIsNone(ack.code)
                self.assertFalse(ack.mapped)
                self.assertEqual(
                    ack.as_trace_fields(),
                    {
                        "ack_family": family,
                        "ack_code": None,
                        "ack_length": len(raw),
                        "ack_mapped": False,
                    },
                )


class SyncCommandValidationTests(unittest.TestCase):
    def test_command_length_bound_follows_the_app(self) -> None:
        self.assertEqual(MAX_UNLOCK_COMMAND_LENGTH, 40)
        for raw in (b"\x55", b"\x55\x39\x01", bytes(40)):
            with self.subTest(length=len(raw)):
                self.assertEqual(validate_sync_time_command(raw), raw)
        for bad in (b"", bytes(41), bytearray(b"\x55"), "5539", None, [0x55]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_sync_time_command(bad)  # type: ignore[arg-type]

    def test_random_factor_data_accepts_only_known_status_frames(self) -> None:
        self.assertIsNone(validate_sync_random_factor_data(None))
        for raw in (STATUS_FRAME, EXTENDED_FRAME, APP_STATUS):
            with self.subTest(raw=raw.hex()):
                text = f"  {raw.hex().upper()}  "
                self.assertEqual(validate_sync_random_factor_data(text), raw.hex())
        for bad in (
            123,
            "",
            "   ",
            "abc",
            "zz",
            "55",
            "553101293C",
            "553001",  # 3 bytes: neither 4 nor 19
            bytes((0x55, 0x30)) + bytes(5),  # 7-byte 55 30: unknown length
            STATUS_FRAME + bytes(37),  # 41 bytes, too long
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_sync_random_factor_data(bad)  # type: ignore[arg-type]


class SyncTimeFormTests(unittest.TestCase):
    def test_form_field_order_and_string_values_follow_the_app(self) -> None:
        form = build_sync_time_form("22231059", "WeLockTEST", 7, 80, 3600, 123456)
        self.assertEqual(
            list(form.items()),
            [
                ("deviceNumber", "22231059"),
                ("deviceName", "WeLockTEST"),
                ("randomFactor", "7"),
                ("battery", "80"),
                ("timeOffset", "3600"),
                ("time", "123456"),
            ],
        )
        with_frame = build_sync_time_form(
            "22231059", "WeLockTEST", 7, 80, 3600, 123456, f" {STATUS_FRAME.hex().upper()} "
        )
        self.assertEqual(with_frame["randomFactorData"], STATUS_FRAME.hex())
        self.assertEqual(list(with_frame)[-1], "randomFactorData")

    def test_form_rejects_missing_or_out_of_range_values(self) -> None:
        good = ("22231059", "WeLockTEST", 7, 80, 3600, 123456)
        for index, bad in (
            (0, ""),
            (0, "   "),
            (0, None),
            (0, 123),
            (1, ""),
            (1, None),
            (2, -1),
            (2, 256),
            (2, True),
            (2, 7.0),
            (2, "7"),
            (3, -1),
            (3, 101),
            (3, False),
            (4, -64801),
            (4, 64801),
            (4, True),
            (5, 2**53 + 1),
            (5, -(2**53) - 1),
            (5, True),
        ):
            args = list(good)
            args[index] = bad
            with self.subTest(index=index, bad=bad), self.assertRaises(LockUnavailable):
                build_sync_time_form(*args)  # type: ignore[arg-type]

    def test_form_accepts_the_documented_bounds(self) -> None:
        for offset in (-64800, 64800):
            form = build_sync_time_form("22231059", "WeLockTEST", 0, 0, offset, -(2**53))
            self.assertEqual(form["timeOffset"], str(offset))
        form = build_sync_time_form("22231059", "WeLockTEST", 255, 100, 0, 2**53)
        self.assertEqual(form["time"], str(2**53))

    def test_form_rejects_unknown_random_factor_data(self) -> None:
        for bad in ("0043", "5531", "zz", 5):
            with self.subTest(bad=bad), self.assertRaises(LockUnavailable):
                build_sync_time_form(
                    "22231059", "WeLockTEST", 7, 80, 3600, 123456, bad  # type: ignore[arg-type]
                )

    def test_parse_sync_time_command_accepts_strict_hex(self) -> None:
        self.assertEqual(parse_sync_time_command({"command": "553901"}), b"\x55\x39\x01")
        self.assertEqual(parse_sync_time_command({"command": "AA" * 40}), b"\xaa" * 40)
        for bad in (
            None,
            [],
            {},
            {"command": None},
            {"command": 553901},
            {"command": ""},
            {"command": "553"},
            {"command": "0x5539"},
            {"command": "zz"},
            {"command": "55" * 41},
        ):
            with self.subTest(bad=bad), self.assertRaises(LockUnavailable):
                parse_sync_time_command(bad)


_DEFAULT_RESULT = object()


class RecordingClient(WeLockApiClient):
    """Cloud stub that records the authorised request instead of using HTTP."""

    def __init__(
        self, result: object = _DEFAULT_RESULT, error: BaseException | None = None
    ) -> None:
        super().__init__("user@example.com", "secret-password", None)
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.result = {"command": "553901"} if result is _DEFAULT_RESULT else result
        self.error = error

    async def _authorized(self, path: str, form: dict[str, str]) -> object:
        self.calls.append((path, dict(form)))
        if self.error is not None:
            raise self.error
        return self.result


class SyncTimeClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_variant_selects_the_endpoint_and_passes_the_validated_form(self) -> None:
        for variant, endpoint in (("v1", ENDPOINT_SYNC_TIME_V1), ("v2", ENDPOINT_SYNC_TIME_V2)):
            with self.subTest(variant=variant):
                client = RecordingClient()
                command = await client.async_request_sync_time_command(
                    "22231059",
                    "WeLockTEST",
                    7,
                    80,
                    3600,
                    123456,
                    STATUS_FRAME.hex(),
                    variant=variant,
                )
                self.assertEqual(command, b"\x55\x39\x01")
                self.assertEqual(len(client.calls), 1)
                path, form = client.calls[0]
                self.assertEqual(path, endpoint)
                self.assertEqual(
                    list(form.items()),
                    [
                        ("deviceNumber", "22231059"),
                        ("deviceName", "WeLockTEST"),
                        ("randomFactor", "7"),
                        ("battery", "80"),
                        ("timeOffset", "3600"),
                        ("time", "123456"),
                        ("randomFactorData", STATUS_FRAME.hex()),
                    ],
                )

    async def test_unknown_variant_fails_before_any_request(self) -> None:
        client = RecordingClient()
        with self.assertRaises(ValueError):
            await client.async_request_sync_time_command(
                "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v3"
            )
        self.assertEqual(client.calls, [])

    async def test_cloud_errors_are_mapped_without_retry(self) -> None:
        for error, expected in (
            (InvalidAuth("rejected"), InvalidAuth),
            (CannotConnect("offline"), CannotConnect),
            (WeLockApiError("refused"), LockUnavailable),
        ):
            with self.subTest(error=type(error).__name__):
                client = RecordingClient(error=error)
                with self.assertRaises(expected):
                    await client.async_request_sync_time_command(
                        "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v1"
                    )
                self.assertEqual(len(client.calls), 1)

    async def test_malformed_cloud_command_is_refused(self) -> None:
        for result in (None, {}, {"command": "zz"}, {"command": "55" * 41}):
            with self.subTest(result=result):
                client = RecordingClient(result=result)
                with self.assertRaises(LockUnavailable):
                    await client.async_request_sync_time_command(
                        "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v2"
                    )


if __name__ == "__main__":
    unittest.main()
