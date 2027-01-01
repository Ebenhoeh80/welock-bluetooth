"""API client for the WeLock mobile cloud (clientapi.welock.com.cn).

The cloud is used for setup, unlock commands, and on-demand read-only queries.
Every login can end other sessions of the account (e.g. the WeLock app), so the
client never polls; it logs in only when a cloud call is needed.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import re
import secrets
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import aiohttp

from .const import (
    BASE_API_URL,
    DEFAULT_ACCESS_LOG_PAGE_SIZE,
    ENDPOINT_AUTH,
    ENDPOINT_DEVICES,
    ENDPOINT_PERMISSION_LIST,
    ENDPOINT_SYNC_TIME_V1,
    ENDPOINT_SYNC_TIME_V2,
    ENDPOINT_UNLOCK,
    ENDPOINT_UNLOCK_RECORD,
)
from .protocol import (
    format_mac,
    validate_random_factor_data,
    validate_sync_random_factor_data,
    validate_sync_time_command,
)

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=20)


def md5_hex(value: str) -> str:
    """Compute MD5 hash in hex format."""
    return hashlib.md5(value.encode("utf-8"), usedforsecurity=False).hexdigest()


def request_signature(timestamp: str, device_id: str) -> str:
    """Compute double-MD5 reversed base64 request signature expected by WeLock Cloud."""
    encoded = base64.b64encode((device_id + timestamp)[::-1].encode("utf-8")).decode("ascii")
    return md5_hex(md5_hex(encoded))


def build_login_form(
    account: str, password: str, device_id: str, time_offset: int
) -> dict[str, str]:
    """Build form payload for WeLock cloud authentication."""
    acc = account.strip()
    return {
        "account": acc,
        "password": password,
        "timeOffset": str(time_offset),
        "platform": "ios",
        "model": "iPhone",
        "language": "en",
        "Jpushid": md5_hex(acc + "welockid-" + device_id),
        "isIot": "1",
    }


def build_request_headers(device_id: str, timestamp: str) -> dict[str, str]:
    """Build HTTP headers required by WeLock client API."""
    return {
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "Dart/3.7 (dart:io)",
        "identifierForVendor": device_id,
        "isPhysicalDevice": "true",
        "deviceModel": "iPhone",
        "operatingSystem": "ios",
        "appVersion": "4.5.2",
        "requestClientTimestamp": timestamp,
        "nonce": "".join(str(secrets.randbelow(10)) for _ in range(12)),
        "sign": request_signature(timestamp, device_id),
    }


class WeLockApiError(Exception):
    """General WeLock API exception."""


class CannotConnect(WeLockApiError):
    """Network, TLS or timeout error."""


class InvalidAuth(WeLockApiError):
    """Invalid credentials (email / password)."""


class LockUnavailable(WeLockApiError):
    """The cloud refused to issue an unlock command."""


@dataclass
class _AccountGate:
    """A lock and its active and waiting users, confined to one event loop."""

    loop: asyncio.AbstractEventLoop
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0


# Entries exist only while a request is active or waiting. A process-local keyed
# digest avoids retaining account names in the registry; credentials are never keys.
_GATE_KEY = secrets.token_bytes(32)
_ACCOUNT_GATES: dict[bytes, _AccountGate] = {}
_GATE_GUARD = threading.Lock()


@asynccontextmanager
async def _account_gate(username: str) -> AsyncIterator[None]:
    """Serialize an account in this process, failing closed across event loops.

    Case-folding conservatively groups common email case variants; other aliases
    of the same cloud account cannot be recognized without server support.
    """
    key = hmac.digest(_GATE_KEY, username.casefold().encode("utf-8"), "sha256")
    loop = asyncio.get_running_loop()
    with _GATE_GUARD:
        gate = _ACCOUNT_GATES.get(key)
        if gate is None:
            gate = _AccountGate(loop)
            _ACCOUNT_GATES[key] = gate
        elif gate.loop is not loop:
            raise CannotConnect("Account is in use on another event loop")
        gate.users += 1
    try:
        async with gate.lock:
            yield
    finally:
        with _GATE_GUARD:
            gate.users -= 1
            if gate.users == 0:
                del _ACCOUNT_GATES[key]


@dataclass(frozen=True)
class WeLockBleModule:
    """A BLE module of a lock as listed by the cloud (``ble[]`` entry)."""

    name: str  # ble[].deviceName, e.g. "WeLockABCDE" - required for /Command/UnLock
    address: str | None  # ble[].deviceMac formatted as AA:BB:CC:DD:EE:FF
    battery: int | None  # ble[].power
    position: int | None


@dataclass(frozen=True)
class WeLockDevice:
    """A lock as listed by ``/Device/GetDevices``."""

    device_number: str
    name: str
    model: str | None
    ble: tuple[WeLockBleModule, ...] = field(default_factory=tuple)


def parse_envelope(payload: Any) -> Any:
    """Return ``data`` of a ``{"code": 0, "data": ...}`` envelope or raise."""
    if not isinstance(payload, dict) or type(payload.get("code")) is not int:
        raise WeLockApiError("Invalid response format from WeLock Cloud")
    if payload["code"] != 0:
        # Do not include the message text: it is not needed and may echo request data.
        raise WeLockApiError(f"WeLock Cloud rejected the request (code {payload['code']})")
    if "data" not in payload:
        raise WeLockApiError("WeLock Cloud response has no data field")
    return payload["data"]


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _non_blank(value: Any) -> str | None:
    """Return ``value`` if it is a string with visible characters, else ``None``."""
    return value if isinstance(value, str) and value.strip() else None


def _parse_ble_module(entry: Any) -> WeLockBleModule | None:
    """Parse one ``ble`` entry of a device; ``None`` if it has no usable name."""
    if not isinstance(entry, dict):
        return None
    ble_name = _non_blank(entry.get("deviceName"))
    if ble_name is None:
        return None
    return WeLockBleModule(
        name=ble_name.strip(),
        address=format_mac(str(entry.get("deviceMac") or "")),
        battery=_as_int(entry.get("power")),
        position=_as_int(entry.get("position")),
    )


def _parse_device(item: Any) -> WeLockDevice | None:
    """Parse one device of the list; ``None`` if it has no device number."""
    if not isinstance(item, dict):
        return None
    number = _non_blank(item.get("deviceNumber"))
    if number is None:
        return None
    modules = (_parse_ble_module(entry) for entry in item.get("ble") or [])
    name = _non_blank(item.get("deviceName"))
    return WeLockDevice(
        device_number=number.strip(),
        name=name.strip() if name else number.strip(),
        model=item.get("model") if isinstance(item.get("model"), str) else None,
        ble=tuple(module for module in modules if module is not None),
    )


def parse_device_list(data: Any) -> list[WeLockDevice]:
    """Parse the ``data`` list of ``/Device/GetDevices``."""
    if not isinstance(data, list):
        raise WeLockApiError("Device list has an unknown format")
    devices = (_parse_device(item) for item in data)
    return [device for device in devices if device is not None]


# Legacy broad labels; the app classifies state 1 as FP1 (see ENGINEERING.md).
# Neither label independently proves the physical operation at the lock.
_OPERATING_STATE = {1: "local", 6: "app"}


@dataclass(frozen=True)
class WeLockAccessRecord:
    """One entry of the lock's access log (``/device/GetUnlockRecord``).

    The phone number present in the raw record is intentionally dropped; only the
    display name / account, time, method and result are kept.
    """

    time: str | None  # unlockingTime
    user: str | None  # nickName, else userName
    method: str  # "local" | "app" | "unknown" (from operatingState)
    success: bool | None  # unlockResult == 1
    position: int | None
    record_id: str | None = None  # cloud id, when present and safe to retain
    operating_state: int | None = None

    @property
    def method_detail(self) -> str | None:
        """App's classification, not independent proof of the physical method."""
        return "fingerprint" if self.operating_state == 1 else None


def _record_id(value: Any) -> str | None:
    """Accept only bounded scalar cloud IDs; do not invent an identity."""
    if type(value) is int:
        value = str(value)
        return f"i:{value}" if len(value) <= 128 else None
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        return None
    return f"s:{value}"


def _stored_record_id(value: Any) -> str | None:
    """Restore only the typed identity created from an API response."""
    if not isinstance(value, str) or len(value) > 130:
        return None
    if value.startswith("s:") and value[2:].strip():
        return value
    if value.startswith("i:") and value[2:].lstrip("-").isdigit():
        return value
    return None


def _record_text(value: Any) -> str | None:
    """Keep cloud-provided access text bounded, without logging raw values."""
    value = _non_blank(value)
    return value.strip()[:256] if value else None


def _record_int(value: Any) -> int | None:
    """Do not interpret booleans or fractional numbers as cloud status codes."""
    return _as_int(value) if type(value) is int or isinstance(value, str) else None


def _validate_access_page(data: Any, page_size: int) -> None:
    """Reject malformed pages instead of mistaking them for an empty history."""
    if not isinstance(data, list) or len(data) > page_size:
        raise WeLockApiError("Access log has an invalid format")
    known_fields = {"id", "unlockingTime", "operatingState", "unlockResult"}
    for item in data:
        if not isinstance(item, dict) or not known_fields.intersection(item):
            raise WeLockApiError("Access log has an invalid format")


def parse_access_records(data: Any) -> list[WeLockAccessRecord]:
    """Parse the ``data`` list of ``/device/GetUnlockRecord``."""
    if not isinstance(data, list):
        return []
    records: list[WeLockAccessRecord] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        state = _record_int(item.get("operatingState"))
        result = _record_int(item.get("unlockResult"))
        user = _record_text(item.get("nickName") or item.get("userName"))
        records.append(
            WeLockAccessRecord(
                time=_record_text(item.get("unlockingTime")),
                user=user.strip() if user else None,
                method=_OPERATING_STATE.get(state, "unknown") if state is not None else "unknown",
                success=(result == 1) if result in (0, 1) else None,
                position=_record_int(item.get("position")),
                record_id=_record_id(item.get("id")),
                operating_state=state,
            )
        )
    return records


def _record_from_attributes(item: Any) -> WeLockAccessRecord | None:
    """Rebuild one record from a restored attribute entry; ``None`` if it is not a dict."""
    if not isinstance(item, dict):
        return None
    method = item.get("method")
    success = item.get("success")
    return WeLockAccessRecord(
        time=_record_text(item.get("time")),
        user=_record_text(item.get("user")),
        method=_record_text(method) or "unknown",
        success=success if isinstance(success, bool) else None,
        position=_record_int(item.get("position")),
        record_id=_stored_record_id(item.get("record_id")),
        operating_state=_record_int(item.get("operating_state")),
    )


def access_records_from_attributes(attributes: Any) -> list[WeLockAccessRecord]:
    """Rebuild access records from the ``records`` attribute of a restored state.

    Used to bring the last-access sensor back after a restart. Anything that is
    not a well-formed entry is skipped, so a damaged state never breaks setup.
    """
    if not isinstance(attributes, dict):
        return []
    items = attributes.get("records")
    if not isinstance(items, list):
        return []
    records = (_record_from_attributes(item) for item in items)
    return [record for record in records if record is not None]


def normalize_app_random_factor_data(
    value: str | None,
    *,
    required: bool,
) -> str | None:
    """Normalize optional app status data and map invalid data to a lock error."""
    if not required and value is None:
        return None
    try:
        return validate_random_factor_data(value)
    except ValueError as err:
        raise LockUnavailable(str(err)) from err


def build_unlock_form(
    device_number: str,
    ble_name: str,
    random_factor: int | None,
    battery: int,
    random_factor_data: str | None,
    *,
    require_random_factor_data: bool,
) -> dict[str, str]:
    """Build and validate the cloud unlock form, keeping optional values out."""
    if not device_number.strip() or not ble_name.strip():
        raise LockUnavailable("Device number and BLE name are required")
    if random_factor is not None and not 0 <= random_factor <= 255:
        raise LockUnavailable("BLE challenge value is out of range")
    if not 0 <= battery <= 100:
        raise LockUnavailable("BLE battery value is out of range")
    normalized = normalize_app_random_factor_data(
        random_factor_data,
        required=require_random_factor_data,
    )
    form = {
        "deviceNumber": device_number,
        "deviceName": ble_name,
        "battery": str(battery),
    }
    if random_factor is not None:
        form["randomFactor"] = str(random_factor)
    if normalized:
        form["randomFactorData"] = normalized
    return form


def _require_bounded_int(value: Any, *, name: str, minimum: int, maximum: int) -> int:
    """Require a plain integer inside a closed range for cloud form fields."""
    if type(value) is not int or not minimum <= value <= maximum:
        raise LockUnavailable(f"{name} is out of range")
    return value


def build_sync_time_form(
    device_number: str,
    ble_name: str,
    random_factor: int,
    battery: int,
    time_offset: int,
    time_value: int,
    random_factor_data: str | None = None,
) -> dict[str, str]:
    """Build the validated form for ``/Command/DeviceSyncTime`` (V1/V2).

    Field order and names follow the analysed app request. ``randomFactorData``
    is included only when present.
    """
    if not isinstance(device_number, str) or not device_number.strip():
        raise LockUnavailable("Device number is required")
    if not isinstance(ble_name, str) or not ble_name.strip():
        raise LockUnavailable("BLE name is required")
    _require_bounded_int(random_factor, name="BLE challenge value", minimum=0, maximum=255)
    _require_bounded_int(battery, name="BLE battery value", minimum=0, maximum=100)
    _require_bounded_int(
        time_offset,
        name="Time offset",
        minimum=-18 * 3600,
        maximum=18 * 3600,
    )
    _require_bounded_int(
        time_value,
        name="Time value",
        minimum=-(2**53),
        maximum=2**53,
    )
    try:
        normalized = validate_sync_random_factor_data(random_factor_data)
    except ValueError as err:
        raise LockUnavailable(str(err)) from err
    form = {
        "deviceNumber": device_number,
        "deviceName": ble_name,
        "randomFactor": str(random_factor),
        "battery": str(battery),
        "timeOffset": str(time_offset),
        "time": str(time_value),
    }
    if normalized is not None:
        form["randomFactorData"] = normalized
    return form


def parse_sync_time_command(data: Any) -> bytes:
    """Turn the ``data`` of ``/Command/DeviceSyncTime`` into raw command bytes.

    The response must contain a strict hex ``command`` string whose decoded
    bytes fit the app's per-command write bound. No prefix semantics are
    assumed because the analysed app validates none.
    """
    if not isinstance(data, dict):
        raise LockUnavailable("Time-sync command response has an unknown format")
    command = data.get("command")
    if (
        not isinstance(command, str)
        or not command
        or len(command) % 2
        or re.fullmatch(r"[0-9A-Fa-f]+", command) is None
    ):
        raise LockUnavailable("Time-sync command is not a valid hex string")
    try:
        raw = bytes.fromhex(command)
    except ValueError as err:  # pragma: no cover - guarded by the regex above
        raise LockUnavailable("Time-sync command is not a valid hex string") from err
    try:
        return validate_sync_time_command(raw)
    except ValueError as err:
        raise LockUnavailable(str(err)) from err


@dataclass(frozen=True)
class WeLockPermission:
    """Allowlisted fields from a cloud permission; local profiles are not represented."""

    nickname: str | None
    account: str | None
    role_id: int | None
    begin_time: str | None
    end_time: str | None


def _permission_text(item: dict[str, Any], key: str) -> str | None:
    value = item.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 for c in value):
        raise WeLockApiError("Invalid permission field")
    return value


def parse_permissions(data: Any) -> list[WeLockPermission]:
    """Parse only known fields; reject unknown list shapes rather than reporting empty."""
    if not isinstance(data, list):
        raise WeLockApiError("Invalid permission list")
    permissions = []
    for item in data:
        if not isinstance(item, dict) or not any(
            key in item for key in ("nickName", "account", "roleID", "beginTime", "endTime")
        ):
            raise WeLockApiError("Invalid permission entry")
        role = item.get("roleID")
        if role is not None and type(role) is not int:
            raise WeLockApiError("Invalid permission role")
        permissions.append(
            WeLockPermission(
                nickname=_permission_text(item, "nickName"),
                account=_permission_text(item, "account"),
                role_id=role,
                begin_time=_permission_text(item, "beginTime"),
                end_time=_permission_text(item, "endTime"),
            )
        )
    return permissions


def parse_unlock_command(data: Any) -> bytes:
    """Turn the ``data`` of ``/Command/UnLock`` into the raw command bytes."""
    if not isinstance(data, dict):
        raise LockUnavailable("Unlock command response has an unknown format")
    command = data.get("command")
    if not isinstance(command, str) or not command or len(command) % 2:
        raise LockUnavailable("Unlock command is not a valid hex string")
    try:
        return bytes.fromhex(command)
    except ValueError as err:
        raise LockUnavailable("Unlock command is not a valid hex string") from err


class WeLockApiClient:
    """WeLock mobile cloud client."""

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession | None,
        base_url: str = BASE_API_URL,
    ) -> None:
        """Initialize the API client."""
        self._username = (username or "").strip()
        self._password = password or ""  # never strip: spaces may be part of it
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._device_id = str(uuid.uuid4()).upper()
        self._access_token: str | None = None

    @property
    def username(self) -> str:
        """Return the account username / email."""
        return self._username

    def __repr__(self) -> str:
        """Return safe string representation redacting secrets."""
        return (
            f"<WeLockApiClient account={self._username!r} authenticated={bool(self._access_token)}>"
        )

    async def _post(
        self, path: str, form: dict[str, str], token: str | None = None
    ) -> tuple[int, Any]:
        if self._session is None:
            raise CannotConnect("ClientSession is not available")
        headers = build_request_headers(self._device_id, str(time.time_ns() // 1_000_000))
        if token:
            headers["Authorization"] = token
        try:
            async with self._session.post(
                f"{self._base_url}{path}",
                data=form,
                headers=headers,
                timeout=_TIMEOUT,
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    return response.status, None
                return 200, await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CannotConnect("Connection to WeLock Cloud failed") from err
        except ValueError as err:
            raise CannotConnect("WeLock Cloud returned invalid JSON") from err

    async def async_authenticate(self) -> None:
        """Log in and keep the access token in memory only.

        This standalone login is serialized too, but the retained token can be
        invalidated by a later login, including one from another client or app.
        Normal API requests always perform their own fresh login.
        """
        async with _account_gate(self._username):
            await self._authenticate_unlocked()

    async def _authenticate_unlocked(self) -> None:
        """Log in while holding the account gate."""
        self._access_token = None
        if not self._username or not self._password:
            raise InvalidAuth("Email and password must not be empty")
        offset = datetime.now().astimezone().utcoffset()
        time_offset = int(offset.total_seconds()) if offset else 0
        status, payload = await self._post(
            ENDPOINT_AUTH,
            build_login_form(self._username, self._password, self._device_id, time_offset),
        )
        if status in (401, 403):
            raise InvalidAuth("Invalid email or password")
        if status != 200:
            raise CannotConnect(f"Unexpected HTTP status {status} during login")
        try:
            data = parse_envelope(payload)
        except WeLockApiError as err:
            raise InvalidAuth(str(err)) from None
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise InvalidAuth("No access_token in login response")
        self._access_token = token
        _LOGGER.debug("Logged in to WeLock Cloud")

    async def _authorized(self, path: str, form: dict[str, str]) -> Any:
        """Log in, send one request and drop the token again.

        The token is treated as single-use: any app login invalidates it anyway.
        """
        async with _account_gate(self._username):
            try:
                await self._authenticate_unlocked()
                status, payload = await self._post(path, form, self._access_token)
            finally:
                self._access_token = None
            if status in (401, 403):
                raise InvalidAuth(f"WeLock Cloud rejected the token (HTTP {status})")
            if status != 200:
                raise CannotConnect(f"Unexpected HTTP status {status}")
            return parse_envelope(payload)

    async def async_get_devices(self) -> list[WeLockDevice]:
        """Return the locks of the account including their BLE modules."""
        data = await self._authorized(ENDPOINT_DEVICES, {"pageSize": "40", "pageNo": "1"})
        return parse_device_list(data)

    async def async_get_access_log(
        self,
        device_number: str,
        page_no: int = 1,
        page_size: int = DEFAULT_ACCESS_LOG_PAGE_SIZE,
    ) -> list[WeLockAccessRecord]:
        """Return the access log of a lock (who opened it, when, how).

        Read-only. Like every cloud call this logs in and therefore ends other
        sessions of the account; it is meant to be used sparingly, on demand.
        """
        if not isinstance(device_number, str) or not device_number.strip():
            raise WeLockApiError("Device number is required")
        if type(page_no) is not int or not 1 <= page_no <= 1000:
            raise WeLockApiError("Page number must be between 1 and 1000")
        if type(page_size) is not int or not 1 <= page_size <= 100:
            raise WeLockApiError("Page size must be between 1 and 100")
        data = await self._authorized(
            ENDPOINT_UNLOCK_RECORD,
            {
                "deviceNumber": device_number,
                "pageNo": str(page_no),
                "pageSize": str(page_size),
            },
        )
        _validate_access_page(data, page_size)
        return parse_access_records(data)

    async def async_get_permissions(self, device_number: str) -> list[WeLockPermission]:
        """Fetch cloud permissions for one lock, only when explicitly requested."""
        if not device_number.strip():
            raise WeLockApiError("Device number is required")
        data = await self._authorized(ENDPOINT_PERMISSION_LIST, {"deviceNumber": device_number})
        return parse_permissions(data)

    async def async_request_unlock_command(
        self,
        device_number: str,
        ble_name: str,
        random_factor: int | None,
        battery: int,
        random_factor_data: str | None = None,
        require_random_factor_data: bool = False,
    ) -> bytes:
        """Ask the cloud for a one-time unlock command for a fresh BLE challenge."""
        form = build_unlock_form(
            device_number,
            ble_name,
            random_factor,
            battery,
            random_factor_data,
            require_random_factor_data=require_random_factor_data,
        )
        try:
            data = await self._authorized(ENDPOINT_UNLOCK, form)
        except InvalidAuth:
            raise
        except CannotConnect:
            raise
        except WeLockApiError as err:
            raise LockUnavailable(str(err)) from None
        return parse_unlock_command(data)

    async def async_request_sync_time_command(
        self,
        device_number: str,
        ble_name: str,
        random_factor: int,
        battery: int,
        time_offset: int,
        time_value: int,
        random_factor_data: str | None = None,
        *,
        variant: str = "v1",
    ) -> bytes:
        """Ask the cloud for one time-sync command for a fresh BLE challenge."""
        if variant not in ("v1", "v2"):
            raise ValueError("Unknown time-sync cloud variant")
        form = build_sync_time_form(
            device_number,
            ble_name,
            random_factor,
            battery,
            time_offset,
            time_value,
            random_factor_data,
        )
        endpoint = ENDPOINT_SYNC_TIME_V2 if variant == "v2" else ENDPOINT_SYNC_TIME_V1
        try:
            data = await self._authorized(endpoint, form)
        except InvalidAuth:
            raise
        except CannotConnect:
            raise
        except WeLockApiError as err:
            raise LockUnavailable(str(err)) from None
        return parse_sync_time_command(data)
