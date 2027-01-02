"""Unit tests for the WeLock cloud client and BLE protocol helpers (no network, no HA)."""

from __future__ import annotations

import asyncio
import sys
import unittest
from typing import Any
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
    _ACCOUNT_GATES,
    ENDPOINT_AUTH,
    ENDPOINT_DEVICES,
    ENDPOINT_UNLOCK,
    CannotConnect,
    InvalidAuth,
    LockUnavailable,
    WeLockApiClient,
    WeLockApiError,
    access_records_from_attributes,
    build_unlock_form,
    parse_access_records,
    parse_device_list,
    parse_envelope,
    parse_permissions,
    parse_unlock_command,
)
from custom_components.welock_ble.protocol import (  # noqa: E402
    BATTERY_REQUEST,
    format_mac,
    is_valid_random_factor_data,
    parse_battery_response,
    validate_random_factor_data,
    validate_unlock_command,
)

# Shape of a real /Device/GetDevices answer; values are made up.
SAMPLE_DEVICES = [
    {
        "type": 1,
        "model": "SECBREBL01",
        "deviceName": "12345678",
        "deviceNumber": "12345678",
        "devicePassword": "x",
        "ble": [
            {
                "position": 1,
                "deviceName": "WeLockABCDE",
                "deviceMac": "AABBCCDDEEFF",
                "devicePassword": None,
                "power": 100,
                "version": None,
            },
            {"position": 2, "deviceName": "WeLockXYZ", "deviceMac": "", "power": 0},
        ],
        "gatewayModel": None,
    },
    {"deviceNumber": "", "ble": []},
    "garbage",
]


class TestApi(unittest.TestCase):
    def test_exceptions_inherit(self) -> None:
        for exc in (InvalidAuth, CannotConnect, LockUnavailable):
            self.assertTrue(issubclass(exc, WeLockApiError))

    def test_repr_hides_password_and_password_not_stripped(self) -> None:
        client = WeLockApiClient("user@example.com", " secret ", session=None)
        self.assertNotIn("secret", repr(client))
        self.assertEqual(client._password, " secret ")
        self.assertEqual(client.username, "user@example.com")

    def test_parse_device_list(self) -> None:
        devices = parse_device_list(SAMPLE_DEVICES)
        self.assertEqual(len(devices), 1)
        dev = devices[0]
        self.assertEqual(dev.device_number, "12345678")
        self.assertEqual(dev.model, "SECBREBL01")
        self.assertEqual([m.name for m in dev.ble], ["WeLockABCDE", "WeLockXYZ"])
        self.assertEqual(dev.ble[0].address, "AA:BB:CC:DD:EE:FF")
        self.assertEqual(dev.ble[0].battery, 100)
        self.assertIsNone(dev.ble[1].address)

    def test_parse_device_list_rejects_non_list(self) -> None:
        with self.assertRaises(WeLockApiError):
            parse_device_list({"list": []})

    def test_parse_envelope(self) -> None:
        self.assertEqual(parse_envelope({"code": 0, "data": [1]}), [1])
        for bad in ({"code": 5, "data": None, "msg": "pw=abc"}, {"code": "0"}, [], {"code": 0}):
            with self.assertRaises(WeLockApiError) as ctx:
                parse_envelope(bad)
            self.assertNotIn("pw=abc", str(ctx.exception))

    def test_parse_unlock_command(self) -> None:
        cmd = b"U1ABCDEFGHIJKLM"
        self.assertEqual(parse_unlock_command({"command": cmd.hex()}), cmd)
        for bad in (None, {}, {"command": "abc"}, {"command": "zz"}):
            with self.assertRaises(LockUnavailable):
                parse_unlock_command(bad)


class TestProtocol(unittest.TestCase):
    def test_battery_request(self) -> None:
        self.assertEqual(len(BATTERY_REQUEST), 15)
        self.assertEqual(BATTERY_REQUEST[:2], b"\x55\x30")

    def test_parse_battery_response(self) -> None:
        state = parse_battery_response(bytes((0x55, 0x30, 0x2A, 0x5F)))
        self.assertEqual((state.random_factor, state.battery), (42, 95))
        with self.assertRaises(ValueError):
            parse_battery_response(b"\x55\x31\x00\x00")

    def test_validate_unlock_command(self) -> None:
        self.assertEqual(validate_unlock_command(b"U1ABCDEFGHIJKLM"), b"U1ABCDEFGHIJKLM")
        for bad in (b"U1SHORT", b"X1ABCDEFGHIJKLM", b"U1ABCDEFGHIJK-M"):
            with self.assertRaises(ValueError):
                validate_unlock_command(bad)

    def test_validate_random_factor_data_accepts_extended_19_byte_frame(self) -> None:
        frame = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        self.assertEqual(validate_random_factor_data(frame.hex()), frame.hex())
        self.assertTrue(is_valid_random_factor_data(frame.hex()))
        with self.assertRaises(ValueError):
            validate_random_factor_data("0043")

    def test_validate_random_factor_data_rejects_undecoded_5_byte_frame(self) -> None:
        """Issue #58: a recognised 5-byte status frame is never sent to the cloud."""
        frame = "5530010203"
        self.assertFalse(is_valid_random_factor_data(frame))
        with self.assertRaises(ValueError):
            validate_random_factor_data(frame)

    def test_extended_unlock_form_uses_full_frame_and_no_random_factor(self) -> None:
        frame = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")
        form = build_unlock_form(
            "12345678",
            "WeLockTEST",
            None,
            60,
            frame.hex(),
            require_random_factor_data=True,
        )
        self.assertNotIn("randomFactor", form)
        self.assertEqual(form["battery"], "60")
        self.assertEqual(form["randomFactorData"], frame.hex())
        with self.assertRaises(LockUnavailable):
            build_unlock_form(
                "12345678", "WeLockTEST", None, 101, frame.hex(), require_random_factor_data=True
            )

    def test_format_mac(self) -> None:
        self.assertEqual(format_mac("aabbccddeeff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(format_mac("AA-BB-CC-DD-EE-FF"), "AA:BB:CC:DD:EE:FF")
        self.assertIsNone(format_mac(""))
        self.assertIsNone(format_mac("AABB"))


class AccessLogParsingTests(unittest.TestCase):
    def test_parse_access_records_maps_fields(self) -> None:
        data = [
            {
                "unlockingTime": "2026-11-12 09:30:00",
                "nickName": "Daniel",
                "userName": "someone@example.com",
                "mobile": "0123456789",
                "operatingState": 6,
                "unlockResult": 1,
                "position": 0,
            },
            {
                "unlockingTime": "2026-11-11 20:00:00",
                "userName": "someone@example.com",
                "operatingState": 1,
                "unlockResult": 0,
            },
        ]
        records = parse_access_records(data)
        self.assertEqual(len(records), 2)
        first = records[0]
        self.assertEqual(first.user, "Daniel")  # nickName preferred
        self.assertEqual(first.method, "app")  # operatingState 6
        self.assertTrue(first.success)
        # The phone number must not be carried over.
        self.assertNotIn("0123456789", str(first))
        second = records[1]
        self.assertEqual(second.user, "someone@example.com")  # falls back to userName
        self.assertEqual(second.method, "local")  # operatingState 1
        self.assertFalse(second.success)

    def test_restore_roundtrip_matches_sensor_attributes(self) -> None:
        """The sensor's ``records`` attribute can be turned back into records."""
        original = parse_access_records(
            [
                {
                    "unlockingTime": "2026-11-19 11:35:44",
                    "nickName": "Daniel",
                    "operatingState": 6,
                    "unlockResult": 1,
                },
                {"unlockingTime": "2026-11-19 08:01:02", "operatingState": 1, "unlockResult": 0},
            ]
        )
        attributes = {
            "records": [
                {"time": r.time, "user": r.user, "method": r.method, "success": r.success}
                for r in original
            ]
        }
        restored = access_records_from_attributes(attributes)
        self.assertEqual(len(restored), 2)
        self.assertEqual(restored[0].time, "2026-11-19 11:35:44")
        self.assertEqual(restored[0].user, "Daniel")
        self.assertEqual(restored[0].method, "app")
        self.assertIs(restored[0].success, True)
        self.assertIsNone(restored[1].user)
        self.assertEqual(restored[1].method, "local")
        self.assertIs(restored[1].success, False)

    def test_restore_ignores_missing_or_damaged_attributes(self) -> None:
        self.assertEqual(access_records_from_attributes(None), [])
        self.assertEqual(access_records_from_attributes({}), [])
        self.assertEqual(access_records_from_attributes({"records": "x"}), [])
        records = access_records_from_attributes(
            {"records": ["bad", 5, {"time": 3, "user": "", "method": None, "success": "yes"}]}
        )
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[0].time)
        self.assertIsNone(records[0].user)
        self.assertEqual(records[0].method, "unknown")
        self.assertIsNone(records[0].success)

    def test_parse_access_records_handles_bad_input(self) -> None:
        self.assertEqual(parse_access_records(None), [])
        self.assertEqual(parse_access_records({"not": "a list"}), [])
        records = parse_access_records([{"operatingState": 99}])
        self.assertEqual(records[0].method, "unknown")
        self.assertIsNone(records[0].success)


class ControlledClient(WeLockApiClient):
    """Cloud stub with an explicit pause at a selected request."""

    def __init__(self, account: str, name: str, calls: list[tuple[str, str]]) -> None:
        super().__init__(account, "password", None)
        self.name = name
        self.calls = calls
        self.pause: str | None = None
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.error: Exception | None = None
        self.fail_path: str | None = None
        self.status = 200

    async def _post(
        self, path: str, form: dict[str, str], token: str | None = None
    ) -> tuple[int, Any]:
        self.calls.append((self.name, path))
        if path == self.pause:
            self.entered.set()
            await self.release.wait()
        if path == self.fail_path and self.error is not None:
            raise self.error
        status = self.status if path == self.fail_path else 200
        if path == ENDPOINT_AUTH:
            return status, {"code": 0, "data": {"access_token": self.name}}
        assert token == self.name
        if path == ENDPOINT_UNLOCK:
            return status, {"code": 0, "data": {"command": "5531"}}
        return status, {"code": 0, "data": []}


class TestAccountSerialization(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self) -> None:
        self.assertEqual(_ACCOUNT_GATES, {})

    async def test_same_account_clients_and_same_instance_serialize(self) -> None:
        for shared in (False, True):
            calls: list[tuple[str, str]] = []
            first = ControlledClient(" User@Example.com ", "first", calls)
            second = first if shared else ControlledClient("user@example.COM", "second", calls)
            first.pause = ENDPOINT_DEVICES
            one = asyncio.create_task(first.async_get_devices())
            await asyncio.wait_for(first.entered.wait(), 1)
            two = asyncio.create_task(second.async_request_unlock_command("123", "BLE", 1, 50))
            await asyncio.sleep(0)
            self.assertEqual(calls, [("first", ENDPOINT_AUTH), ("first", ENDPOINT_DEVICES)])
            first.release.set()
            await asyncio.gather(one, two)
            self.assertEqual(
                calls[2:], [(second.name, ENDPOINT_AUTH), (second.name, ENDPOINT_UNLOCK)]
            )
            self.assertIsNone(first._access_token)
            self.assertIsNone(second._access_token)

    async def test_other_accounts_are_not_blocked(self) -> None:
        calls: list[tuple[str, str]] = []
        first = ControlledClient("first@example.com", "first", calls)
        other = ControlledClient("other@example.com", "other", calls)
        first.pause = ENDPOINT_AUTH
        one = asyncio.create_task(first.async_get_devices())
        await asyncio.wait_for(first.entered.wait(), 1)
        await asyncio.wait_for(other.async_get_devices(), 1)
        self.assertEqual(calls[-2:], [("other", ENDPOINT_AUTH), ("other", ENDPOINT_DEVICES)])
        first.release.set()
        await one

    async def test_standalone_login_waits_and_retains_token(self) -> None:
        calls: list[tuple[str, str]] = []
        first = ControlledClient("user", "first", calls)
        second = ControlledClient("user", "second", calls)
        first.pause = ENDPOINT_DEVICES
        one = asyncio.create_task(first.async_get_devices())
        await asyncio.wait_for(first.entered.wait(), 1)
        two = asyncio.create_task(second.async_authenticate())
        await asyncio.sleep(0)
        self.assertEqual(len(calls), 2)
        first.release.set()
        await asyncio.gather(one, two)
        self.assertEqual(second._access_token, "second")
        self.assertEqual(calls[-1], ("second", ENDPOINT_AUTH))

    async def test_cancellation_releases_owner_and_waiter_without_clobbering_token(self) -> None:
        for paused in (ENDPOINT_AUTH, ENDPOINT_DEVICES):
            calls: list[tuple[str, str]] = []
            client = ControlledClient("user", "first", calls)
            client.pause = paused
            owner = asyncio.create_task(client.async_get_devices())
            await asyncio.wait_for(client.entered.wait(), 1)
            waiter = asyncio.create_task(client.async_get_devices())
            await asyncio.sleep(0)
            waiter.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await waiter
            if paused == ENDPOINT_DEVICES:
                self.assertEqual(client._access_token, "first")
            owner.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await owner
            self.assertIsNone(client._access_token)
            self.assertEqual(_ACCOUNT_GATES, {})
            client.pause = None
            await asyncio.wait_for(client.async_get_devices(), 1)

    async def test_failures_clear_token_and_do_not_retry_unlock(self) -> None:
        for failure in (CannotConnect("offline"), InvalidAuth("rejected")):
            calls: list[tuple[str, str]] = []
            client = ControlledClient("user", "first", calls)
            await client.async_authenticate()
            client.error = failure
            client.fail_path = ENDPOINT_AUTH
            with self.assertRaises(type(failure)):
                await client.async_get_devices()
            self.assertIsNone(client._access_token)
            client.error = None
            client.fail_path = ENDPOINT_UNLOCK
            client.status = 500
            with self.assertRaises(CannotConnect):
                await client.async_request_unlock_command("123", "BLE", 1, 50)
            self.assertIsNone(client._access_token)
            self.assertEqual(sum(path == ENDPOINT_UNLOCK for _, path in calls), 1)
            client.fail_path = None
            await client.async_get_devices()

    async def test_waiter_proceeds_after_owner_fails(self) -> None:
        for path in (ENDPOINT_AUTH, ENDPOINT_DEVICES):
            calls: list[tuple[str, str]] = []
            first = ControlledClient("user", "first", calls)
            second = ControlledClient("user", "second", calls)
            first.pause = path
            first.fail_path = path
            first.error = CannotConnect("offline")
            owner = asyncio.create_task(first.async_get_devices())
            await asyncio.wait_for(first.entered.wait(), 1)
            waiter = asyncio.create_task(second.async_get_devices())
            await asyncio.sleep(0)
            self.assertNotIn(("second", ENDPOINT_AUTH), calls)
            first.release.set()
            with self.assertRaises(CannotConnect):
                await owner
            await asyncio.wait_for(waiter, 1)
            self.assertIsNone(first._access_token)
            self.assertIsNone(second._access_token)

    async def test_standalone_login_failure_and_cancellation_clear_old_token(self) -> None:
        for cancel in (False, True):
            client = ControlledClient("user", "first", [])
            await client.async_authenticate()
            self.assertEqual(client._access_token, "first")
            client.pause = ENDPOINT_AUTH
            client.fail_path = ENDPOINT_AUTH
            client.error = InvalidAuth("rejected")
            login = asyncio.create_task(client.async_authenticate())
            await asyncio.wait_for(client.entered.wait(), 1)
            self.assertIsNone(client._access_token)
            if cancel:
                login.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await login
            else:
                client.release.set()
                with self.assertRaises(InvalidAuth):
                    await login
            self.assertIsNone(client._access_token)

    async def test_concurrent_other_event_loop_fails_closed(self) -> None:
        calls: list[tuple[str, str]] = []
        client = ControlledClient("user", "first", calls)
        client.pause = ENDPOINT_DEVICES
        owner = asyncio.create_task(client.async_get_devices())
        await asyncio.wait_for(client.entered.wait(), 1)

        def run_other_loop() -> None:
            other = ControlledClient("user", "other", calls)
            with self.assertRaises(CannotConnect):
                asyncio.run(other.async_get_devices())

        await asyncio.to_thread(run_other_loop)
        self.assertEqual(len(calls), 2)
        client.release.set()
        await owner
        await asyncio.to_thread(
            lambda: asyncio.run(ControlledClient("user", "later", calls).async_get_devices())
        )


class PermissionParsingTests(unittest.TestCase):
    def test_only_allowlisted_fields_survive(self) -> None:
        from dataclasses import asdict

        raw = [
            {
                "nickName": "Alice",
                "account": "alice@example.test",
                "roleID": 7,
                "beginTime": "start",
                "endTime": "end",
                "password": "hidden",
                "access_token": "secret",
                "mobile": "private",
                "remark": "private",
            }
        ]
        result = asdict(parse_permissions(raw)[0])
        self.assertEqual(
            result,
            {
                "nickname": "Alice",
                "account": "alice@example.test",
                "role_id": 7,
                "begin_time": "start",
                "end_time": "end",
            },
        )
        self.assertEqual(parse_permissions([]), [])
        self.assertIsNone(parse_permissions([{"account": None}])[0].account)

    def test_bad_shapes_are_errors_not_empty_lists(self) -> None:
        for data in (
            None,
            {},
            [None],
            [{}],
            [{"roleID": True}],
            [{"roleID": "1"}],
            [{"account": []}],
            [{"account": "x\nsecret"}],
            [{"nickName": "x" * 257}],
        ):
            with self.subTest(data=data), self.assertRaises(WeLockApiError):
                parse_permissions(data)


if __name__ == "__main__":
    unittest.main()
