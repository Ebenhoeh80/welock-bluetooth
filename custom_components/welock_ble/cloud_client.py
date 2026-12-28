"""Cloud-assisted BLE unlock client with bounded token caching.

The legacy ``WeLockApiClient`` intentionally performs one fresh login per
operation and drops the token again. This dedicated client is used for the
verified cloud-assisted BLE unlock path (and on-demand cloud calls of a loaded
entry): it logs in once, caches the access token in memory only for a bounded
lifetime, refreshes it deterministically on expiry or one HTTP 401/403, and
never writes credentials, tokens, account identifiers or MACs to logs.

The inherited ``async_request_unlock_command`` keeps the exact form validation
and error mapping of the base client; only token handling, timeout and logging
are replaced.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import aiohttp

from .api import (
    BASE_API_URL,
    ENDPOINT_AUTH,
    CannotConnect,
    InvalidAuth,
    WeLockApiClient,
    WeLockApiError,
    _account_gate,
    build_login_form,
    build_request_headers,
    parse_envelope,
)
from .trace import record_trace

_LOGGER = logging.getLogger(__name__)

DEFAULT_TOKEN_TTL = 300.0
DEFAULT_REFRESH_MARGIN = 30.0
DEFAULT_CLOUD_TIMEOUT = 20.0
MAX_ACCESS_TOKEN_LENGTH = 4096


def _jwt_lifetime_seconds(token: str, now_epoch: float) -> float | None:
    """Return the remaining lifetime claimed by a JWT ``exp`` claim, if parseable.

    The signature is never verified here; the claim only bounds how long the
    token is cached. Any malformed or missing claim returns ``None`` and lets
    the caller fall back to the fixed token TTL.
    """
    parts = token.split(".")
    if len(parts) != 3 or not parts[0] or not parts[1]:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, binascii.Error, TypeError):
        return None
    exp = data.get("exp") if isinstance(data, dict) else None
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        return None
    return max(0.0, float(exp) - now_epoch)


def _valid_header_token(token: Any) -> bool:
    """Return whether a login token is safe to send as an Authorization header."""
    return (
        isinstance(token, str)
        and 0 < len(token) <= MAX_ACCESS_TOKEN_LENGTH
        and all(32 < ord(char) < 127 for char in token)
    )


class WeLockCloudAssistClient(WeLockApiClient):
    """Cached-token WeLock cloud client for cloud-assisted BLE unlock calls."""

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession | None,
        base_url: str = BASE_API_URL,
        *,
        timeout: float = DEFAULT_CLOUD_TIMEOUT,
        token_ttl: float = DEFAULT_TOKEN_TTL,
        refresh_margin: float = DEFAULT_REFRESH_MARGIN,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        """Initialize the cached-token cloud client."""
        super().__init__(username, password, session, base_url=base_url)
        self._timeout_seconds = float(timeout)
        self._token_ttl = max(0.0, float(token_ttl))
        self._refresh_margin = max(0.0, float(refresh_margin))
        self._clock = clock
        self._wall_clock = wall_clock
        self._token_expires_at: float | None = None
        self._login_count = 0

    def __repr__(self) -> str:
        """Return a safe representation without account or token values."""
        return (
            f"<WeLockCloudAssistClient authenticated={bool(self._access_token)} "
            f"token_cached={self._token_cached()}>"
        )

    @property
    def login_count(self) -> int:
        """Number of successful logins performed by this client (for diagnostics/tests)."""
        return self._login_count

    def _token_cached(self) -> bool:
        """Return whether a token is present and still inside its cached lifetime."""
        return bool(self._access_token) and (
            self._token_expires_at is not None and self._clock() < self._token_expires_at
        )

    def _clear_token(self, reason: str) -> None:
        """Drop the cached token and record only the neutral reason."""
        if self._access_token or self._token_expires_at is not None:
            record_trace("cloud", "token_cleared", reason=reason)
        self._access_token = None
        self._token_expires_at = None

    def _store_token(self, token: str) -> None:
        """Cache a validated token with a bounded monotonic expiry."""
        lifetime = self._token_ttl
        jwt_lifetime = _jwt_lifetime_seconds(token, self._wall_clock())
        if jwt_lifetime is not None:
            lifetime = min(lifetime, jwt_lifetime)
        margin = min(self._refresh_margin, max(0.0, lifetime / 2.0))
        self._access_token = token
        self._token_expires_at = self._clock() + max(0.0, lifetime - margin)
        record_trace(
            "cloud",
            "token_cached",
            lifetime_seconds=round(lifetime, 1),
            margin_seconds=round(margin, 1),
        )

    async def _post(
        self, path: str, form: dict[str, str], token: str | None = None
    ) -> tuple[int, Any]:
        """Send one HTTPS POST with the configured total timeout and no redirects."""
        if self._session is None:
            raise CannotConnect("ClientSession is not available")
        headers = build_request_headers(self._device_id, str(time.time_ns() // 1_000_000))
        if token:
            headers["Authorization"] = token
        timeout = aiohttp.ClientTimeout(total=self._timeout_seconds)
        try:
            async with self._session.post(
                f"{self._base_url}{path}",
                data=form,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    record_trace("cloud", "http_response", http_status=response.status)
                    return response.status, None
                return 200, await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            record_trace("cloud", "transport_error", error_type=type(err).__name__)
            raise CannotConnect("Connection to WeLock Cloud failed") from err
        except ValueError as err:
            record_trace("cloud", "invalid_json", error_type=type(err).__name__)
            raise CannotConnect("WeLock Cloud returned invalid JSON") from err

    async def _login_unlocked(self) -> str:
        """Log in while holding the account gate and cache the token."""
        self._clear_token("refresh")
        if not self._username or not self._password:
            record_trace("cloud", "auth_status", status="invalid_input")
            raise InvalidAuth("Email and password must not be empty")
        offset = datetime.now().astimezone().utcoffset()
        time_offset = int(offset.total_seconds()) if offset else 0
        status, payload = await self._post(
            ENDPOINT_AUTH,
            build_login_form(self._username, self._password, self._device_id, time_offset),
        )
        if status in (401, 403):
            record_trace("cloud", "auth_status", status="rejected", http_status=status)
            raise InvalidAuth("Invalid email or password")
        if status != 200:
            record_trace("cloud", "auth_status", status="http_error", http_status=status)
            raise CannotConnect(f"Unexpected HTTP status {status} during login")
        try:
            data = parse_envelope(payload)
        except WeLockApiError as err:
            record_trace("cloud", "auth_status", status="invalid_envelope")
            raise InvalidAuth(str(err)) from None
        token = data.get("access_token") if isinstance(data, dict) else None
        if not _valid_header_token(token):
            record_trace("cloud", "auth_status", status="missing_token")
            raise InvalidAuth("No access_token in login response")
        assert isinstance(token, str)
        self._login_count += 1
        self._store_token(token)
        record_trace("cloud", "auth_status", status="ok")
        _LOGGER.debug("Logged in to WeLock Cloud (token cached in memory)")
        return token

    async def _ensure_token_unlocked(self, *, force_refresh: bool = False) -> str:
        """Return a valid cached token, logging in only when required."""
        if not force_refresh and self._token_cached() and self._access_token:
            record_trace("cloud", "token_reused")
            return self._access_token
        return await self._login_unlocked()

    async def async_authenticate(self) -> None:
        """Force a fresh login and cache the token (serialised per account)."""
        async with _account_gate(self._username):
            await self._login_unlocked()

    async def async_get_access_token(self, *, force_refresh: bool = False) -> str:
        """Return the cached access token (sensitive: never log the return value)."""
        async with _account_gate(self._username):
            return await self._ensure_token_unlocked(force_refresh=force_refresh)

    async def _authorized(self, path: str, form: dict[str, str]) -> Any:
        """Reuse a cached token; refresh deterministically once on expiry or 401/403."""
        async with _account_gate(self._username):
            token = await self._ensure_token_unlocked()
            status, payload = await self._post(path, form, token)
            refreshed = False
            if status in (401, 403):
                record_trace("cloud", "token_rejected", http_status=status, action="refresh_once")
                self._clear_token("rejected")
                token = await self._ensure_token_unlocked(force_refresh=True)
                refreshed = True
                status, payload = await self._post(path, form, token)
            if status in (401, 403):
                self._clear_token("rejected")
                if refreshed:
                    record_trace("cloud", "token_refresh_failed", http_status=status)
                raise InvalidAuth(f"WeLock Cloud rejected the token (HTTP {status})")
            if status != 200:
                raise CannotConnect(f"Unexpected HTTP status {status}")
            record_trace("cloud", "request_ok", path=path, refreshed=refreshed)
            return parse_envelope(payload)
