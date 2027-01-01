"""Unit tests for the cached-token cloud-assisted BLE unlock client (no network)."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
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
    CannotConnect,
    InvalidAuth,
    WeLockApiClient,
)
from custom_components.welock_ble.cloud_client import (  # noqa: E402
    WeLockCloudAssistClient,
    _jwt_lifetime_seconds,
    _valid_header_token,
)
from custom_components.welock_ble.trace import clear_trace, recent_trace  # noqa: E402


def _jwt(payload: dict[str, Any]) -> str:
    head = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"{head}.{body}.sig"


class FakeResponse:
    def __init__(self, status: int, payload: Any, *, invalid_json: bool = False) -> None:
        self.status = status
        self.payload = payload
        self.invalid_json = invalid_json

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> bool:
        return False

    async def json(self, content_type: str | None = None) -> Any:
        if self.invalid_json:
            raise ValueError("bad json")
        return self.payload


class FakeSession:
    """Plays the WeLock cloud; handler gets (path, form, token) and returns response tuple."""

    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[tuple[str, dict[str, str], str | None, Any]] = []

    def post(
        self,
        url: str,
        *,
        data: dict[str, str],
        headers: dict[str, str],
        timeout: Any,
        allow_redirects: bool,
    ) -> Any:
        path = url.split("/api", 1)[-1]
        token = headers.get("Authorization")
        self.calls.append((path, dict(data), token, allow_redirects))
        result = self.handler(path, data, token)
        if isinstance(result, BaseException):
            raise result
        status, payload = result
        return FakeResponse(status, payload, invalid_json=(status == 200 and payload is None))


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _client(
    handler, *, clock: Clock | None = None, **kwargs
) -> tuple[WeLockCloudAssistClient, FakeSession]:
    session = FakeSession(handler)
    clock = clock or Clock()
    client = WeLockCloudAssistClient(
        "user@example.com",
        "secret-password",
        session,  # type: ignore[arg-type]
        base_url="https://cloud.example/api",
        clock=clock,
        wall_clock=lambda: 2_000_000.0,
        **kwargs,
    )
    return client, session


class CloudClientTokenTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        clear_trace()

    def _auth_handler(self, tokens: list[str], calls: list[tuple[str, str | None]]):
        iterator = iter(tokens)

        def handle(path: str, form: dict[str, str], token: str | None):
            calls.append((path, token))
            if path == "/Account/token/welock":
                return 200, {"code": 0, "data": {"access_token": next(iterator)}}
            if path == "/Command/UnLock":
                if token in tokens:
                    return 200, {"code": 0, "data": {"command": b"U1ABCDEFGHIJKLM".hex()}}
                return 401, None
            return 200, {"code": 0, "data": []}

        return handle

    async def test_token_is_cached_and_reused_within_lifetime(self) -> None:
        calls: list[tuple[str, str | None]] = []
        clock = Clock()
        client, session = _client(self._auth_handler(["token-1"], calls), clock=clock)
        self.assertEqual(await client.async_get_access_token(), "token-1")
        self.assertEqual(await client.async_get_access_token(), "token-1")
        self.assertEqual(client.login_count, 1)
        self.assertEqual(sum(path == "/Account/token/welock" for path, _ in calls), 1)
        self.assertIn("token", session.calls[0][0] or "")
        # repr never leaks account, password or token
        text = repr(client)
        self.assertNotIn("user@example.com", text)
        self.assertNotIn("secret-password", text)
        self.assertNotIn("token-1", text)
        self.assertIn("authenticated=True", text)

    async def test_token_expiry_triggers_a_fresh_login(self) -> None:
        calls: list[tuple[str, str | None]] = []
        clock = Clock()
        client, _ = _client(
            self._auth_handler(["token-1", "token-2"], calls),
            clock=clock,
            token_ttl=60.0,
            refresh_margin=20.0,
        )
        self.assertEqual(await client.async_get_access_token(), "token-1")
        clock.now += 39.0
        self.assertEqual(await client.async_get_access_token(), "token-1")
        clock.now += 2.0  # past ttl - margin (40 s)
        self.assertEqual(await client.async_get_access_token(), "token-2")
        self.assertEqual(client.login_count, 2)

    async def test_jwt_expiration_caps_the_cache_lifetime(self) -> None:
        token = _jwt({"exp": 2_000_030})  # 30 s from the fake wall clock
        self.assertAlmostEqual(_jwt_lifetime_seconds(token, 2_000_000.0) or 0.0, 30.0, places=3)
        self.assertIsNone(_jwt_lifetime_seconds("not-a-jwt", 0.0))
        self.assertIsNone(_jwt_lifetime_seconds("a.b.c", 0.0))
        calls: list[tuple[str, str | None]] = []
        clock = Clock()
        client, _ = _client(self._auth_handler([token, "token-2"], calls), clock=clock)
        self.assertEqual(await client.async_get_access_token(), token)
        clock.now += 16.0  # margin is min(30, 30/2) = 15 s
        self.assertEqual(await client.async_get_access_token(), "token-2")
        self.assertEqual(client.login_count, 2)

    async def test_unlock_request_uses_cached_token_and_refreshes_once_on_401(self) -> None:
        calls: list[tuple[str, str | None]] = []
        clock = Clock()

        def handle(path: str, form: dict[str, str], token: str | None):
            calls.append((path, token))
            if path == "/Account/token/welock":
                return 200, {"code": 0, "data": {"access_token": f"token-{client.login_count + 1}"}}
            if path == "/Command/UnLock":
                if token == "token-1":
                    return 401, None
                if token == "token-2":
                    return 200, {"code": 0, "data": {"command": b"U1ABCDEFGHIJKLM".hex()}}
            return 500, None

        client, _ = _client(handle, clock=clock)
        command = await client.async_request_unlock_command("12345678", "WeLockTEST", 7, 80)
        self.assertEqual(command, b"U1ABCDEFGHIJKLM")
        self.assertEqual(client.login_count, 2)
        unlock_tokens = [token for path, token in calls if path == "/Command/UnLock"]
        self.assertEqual(unlock_tokens, ["token-1", "token-2"])
        # a second unlock within lifetime reuses token-2 (no further login)
        command2 = await client.async_request_unlock_command("12345678", "WeLockTEST", 7, 80)
        self.assertEqual(command2, b"U1ABCDEFGHIJKLM")
        self.assertEqual(client.login_count, 2)

    async def test_second_rejection_raises_invalid_auth_and_clears_token(self) -> None:
        calls: list[tuple[str, str | None]] = []

        def handle(path: str, form: dict[str, str], token: str | None):
            calls.append((path, token))
            if path == "/Account/token/welock":
                return 200, {"code": 0, "data": {"access_token": "token-x"}}
            return 401, None

        client, _ = _client(handle)
        with self.assertRaises(InvalidAuth):
            await client.async_request_unlock_command("12345678", "WeLockTEST", 7, 80)
        self.assertIsNone(client._access_token)
        self.assertEqual(client.login_count, 2)
        self.assertEqual(sum(path == "/Command/UnLock" for path, _ in calls), 2)
        events = recent_trace()
        self.assertTrue(any(event["step"] == "token_refresh_failed" for event in events))

    async def test_login_rejection_and_transport_errors_map_to_api_errors(self) -> None:
        def reject(path: str, form: dict[str, str], token: str | None):
            return 403, None

        client, _ = _client(reject)
        with self.assertRaises(InvalidAuth):
            await client.async_get_access_token()

        def timeout(path: str, form: dict[str, str], token: str | None):
            return asyncio.TimeoutError()

        client, _ = _client(timeout, timeout=1.5)
        with self.assertRaises(CannotConnect):
            await client.async_get_access_token()
        events = recent_trace()
        self.assertTrue(any(event["step"] == "transport_error" for event in events))

    async def test_configured_timeout_is_passed_to_the_session(self) -> None:
        calls: list[tuple[str, str | None]] = []

        def handle(path: str, form: dict[str, str], token: str | None):
            calls.append((path, token))
            return 200, {"code": 0, "data": {"access_token": "token-1"}}

        session_calls: list[Any] = []
        session = FakeSession(handle)
        original = session.post
        session.post = lambda *a, **kw: (session_calls.append(kw["timeout"]), original(*a, **kw))[1]  # type: ignore[method-assign]
        client = WeLockCloudAssistClient(
            "user@example.com",
            "secret-password",
            session,  # type: ignore[arg-type]
            timeout=7.5,
        )
        await client.async_get_access_token()
        self.assertEqual(session_calls[0].total, 7.5)

    async def test_server_error_on_unlock_does_not_replay_the_command_request(self) -> None:
        calls: list[tuple[str, str | None]] = []

        def handle(path: str, form: dict[str, str], token: str | None):
            calls.append((path, token))
            if path == "/Account/token/welock":
                return 200, {"code": 0, "data": {"access_token": "token-1"}}
            return 500, None

        client, _ = _client(handle)
        with self.assertRaises(CannotConnect):
            await client.async_request_unlock_command("12345678", "WeLockTEST", 7, 80)
        self.assertEqual(sum(path == "/Command/UnLock" for path, _ in calls), 1)

    async def test_trace_and_logs_redact_account_password_token_and_mac(self) -> None:
        calls: list[tuple[str, str | None]] = []
        client, _ = _client(self._auth_handler(["secret-jwt-token"], calls))
        with self.assertLogs("custom_components.welock_ble.trace", level=logging.DEBUG) as logs:
            await client.async_get_access_token()
        text = "\n".join(logs.output)
        for secret in ("user@example.com", "secret-password", "secret-jwt-token"):
            self.assertNotIn(secret, text)
        serialized = json.dumps(recent_trace())
        for secret in ("user@example.com", "secret-password", "secret-jwt-token"):
            self.assertNotIn(secret, serialized)

    async def test_header_token_validation_rejects_control_characters_and_oversize(self) -> None:
        self.assertTrue(_valid_header_token("token-1"))
        for bad in (None, "", "line\nbreak", "x" * 5000, 5, "a b"):
            self.assertFalse(_valid_header_token(bad))

    async def test_missing_session_and_invalid_json_map_to_cannot_connect(self) -> None:
        client = WeLockCloudAssistClient("user@example.com", "secret-password", None)
        with self.assertRaises(CannotConnect):
            await client.async_get_access_token()

        client, _ = _client(lambda path, form, token: (200, None))
        with self.assertRaises(CannotConnect):
            await client.async_get_access_token()
        events = recent_trace()
        self.assertTrue(any(event["step"] == "invalid_json" for event in events))

    async def test_login_input_and_response_errors_are_classified(self) -> None:
        with self.assertRaises(InvalidAuth):
            await WeLockCloudAssistClient(
                "", "secret-password", FakeSession(lambda *a: (200, {}))  # type: ignore[arg-type]
            ).async_get_access_token()

        client, _ = _client(lambda path, form, token: (500, None))
        with self.assertRaises(CannotConnect):
            await client.async_get_access_token()

        client, _ = _client(lambda path, form, token: (200, {"code": 9}))
        with self.assertRaises(InvalidAuth):
            await client.async_get_access_token()

        client, _ = _client(lambda path, form, token: (200, {"code": 0, "data": {}}))
        with self.assertRaises(InvalidAuth):
            await client.async_get_access_token()

        statuses = [
            event.get("status") for event in recent_trace() if event.get("step") == "auth_status"
        ]
        for expected in ("invalid_input", "http_error", "invalid_envelope", "missing_token"):
            self.assertIn(expected, statuses)

    async def test_async_authenticate_forces_a_new_login(self) -> None:
        calls: list[tuple[str, str | None]] = []
        client, _ = _client(self._auth_handler(["token-1", "token-2"], calls))
        self.assertEqual(await client.async_get_access_token(), "token-1")
        await client.async_authenticate()
        self.assertEqual(client.login_count, 2)
        self.assertEqual(await client.async_get_access_token(), "token-2")

    async def test_non_jwt_or_expired_jwt_falls_back_to_ttl(self) -> None:
        self.assertIsNone(_jwt_lifetime_seconds("plain-token", 0.0))
        self.assertEqual(_jwt_lifetime_seconds(_jwt({"exp": 900.0}), 1000.0), 0.0)
        self.assertIsNone(_jwt_lifetime_seconds(_jwt({"exp": True}), 0.0))

    async def test_sync_time_requests_use_cached_token_and_variant_endpoint(self) -> None:
        seen: list[tuple[str, dict[str, str], str | None]] = []

        def handle(path: str, form: dict[str, str], token: str | None):
            if path == "/Account/token/welock":
                return 200, {"code": 0, "data": {"access_token": "token-1"}}
            seen.append((path, dict(form), token))
            return 200, {"code": 0, "data": {"command": "553901"}}

        client, _ = _client(handle)
        for variant, endpoint in (
            ("v1", "/Command/DeviceSyncTime"),
            ("v2", "/Command/DeviceSyncTimeV2"),
        ):
            with self.subTest(variant=variant):
                command = await client.async_request_sync_time_command(
                    "22231059",
                    "WeLockTEST",
                    7,
                    80,
                    3600,
                    123456,
                    "55300750",
                    variant=variant,
                )
                self.assertEqual(command, bytes.fromhex("553901"))
                path, form, token = seen[-1]
                self.assertEqual((path, token), (endpoint, "token-1"))
                self.assertEqual(
                    form,
                    {
                        "deviceNumber": "22231059",
                        "deviceName": "WeLockTEST",
                        "randomFactor": "7",
                        "battery": "80",
                        "timeOffset": "3600",
                        "time": "123456",
                        "randomFactorData": "55300750",
                    },
                )
        self.assertEqual(client.login_count, 1)
        self.assertEqual(len(seen), 2)

    async def test_base_client_keeps_the_single_login_contract(self) -> None:
        calls: list[tuple[str, str | None]] = []
        base = WeLockApiClient("user@example.com", "pw", FakeSession(self._auth_handler(["t"], calls)))  # type: ignore[arg-type]
        self.assertIsInstance(base, WeLockApiClient)
        self.assertFalse(isinstance(base, WeLockCloudAssistClient))
