"""BLE transport for WeLock locks via the Home Assistant Bluetooth stack.

Uses whatever adapter or ESPHome Bluetooth proxy Home Assistant has in range.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .const import (
    BLE_TIMEOUT,
    CONFIRM_TIMEOUT,
    TEARDOWN_TIMEOUT,
    TIME_SYNC_CONFIRMED,
    TIME_SYNC_FAILED,
    TIME_SYNC_UNCONFIRMED,
    TIME_SYNC_UNKNOWN,
)
from .protocol import (
    BATTERY_REQUEST,
    EXTENDED_STATUS_RESPONSE_LENGTH,
    NOTIFY_UUID,
    STATUS_REQUEST,
    WRITE_UUID,
    BatteryResponse,
    is_battery_response,
    is_status_response,
    is_unknown_status_response,
    parse_battery_response,
    parse_status_response,
    validate_raw_unlock_command,
    validate_unlock_command,
)

if TYPE_CHECKING:
    from bleak.backends.device import BLEDevice

_LOGGER = logging.getLogger(__name__)


class WeLockBleError(Exception):
    """BLE communication with the lock failed."""


class LockNotInRange(WeLockBleError):
    """Home Assistant currently has no connectable path to the lock."""


CommandProvider = Callable[[BatteryResponse], Awaitable[bytes]]
# Receives the coroutine that closes the connection and runs it in the background.
TeardownRunner = Callable[[Awaitable[None]], None]
# ``None`` = keep the verified battery request (55 30) for models with a known challenge.
# ``"app"`` = experimental: also issue the app's separate 55 44 status request.
# ``"extended"`` = use the 19-byte 55 30 answer as randomFactorData for TOUCAEBL51.
ChallengeRequest = Literal["app", "extended"] | None


@dataclass
class ExchangeReport:
    """What happened during an unlock exchange, filled in by ``async_exchange``.

    ``command_written`` is set once the unlock command has been written to the
    lock; ``confirmed`` once the lock answered it with a notification. The lock
    does not always answer, so "written but not confirmed" is not an error.
    """

    command_written: bool = False
    confirmed: bool = False
    # Milliseconds spent in each phase; ``None`` if the phase was not reached.
    # connect = establishing the BLE connection (includes waiting for a busy
    # adapter and retries), status = challenge request and answer, command =
    # obtaining the unlock command (cloud round-trip or cache lookup),
    # confirm = writing the command and waiting for the lock's answer,
    # teardown = stopping notifications and disconnecting.
    connect_ms: int | None = None
    status_ms: int | None = None
    command_ms: int | None = None
    confirm_ms: int | None = None
    teardown_ms: int | None = None
    # What Home Assistant knew about the lock when the connection was started:
    # age of the last advertisement (a large value means the lock was not heard
    # for a while, a small one that it was advertising but the connection still
    # took long), its signal strength then, and how many connection attempts the
    # retry helper needed. These tell "lock not advertising" apart from "adapter
    # could not connect".
    adv_age_ms: int | None = None
    rssi: int | None = None
    connect_attempts: int | None = None
    # Which adapter or proxy heard that advertisement, as a neutral label (see
    # ``scanner_label``). Observation only: it never influences the connection.
    scanner: str | None = None


@dataclass(frozen=True)
class TimeSyncReport:
    """Redacted, four-state result of an explicit time-sync attempt."""

    status: Literal["confirmed", "unconfirmed", "unknown", "failed"] = TIME_SYNC_UNKNOWN
    variant: Literal["v1", "v2"] | None = None
    product_type: int | None = None
    command_written: bool = False
    ack_family: str | None = None
    ack_code: int | None = None
    ack_length: int | None = None
    ack_mapped: bool | None = None
    duration_ms: int | None = None

    def __post_init__(self) -> None:
        if self.status not in (
            TIME_SYNC_CONFIRMED,
            TIME_SYNC_UNCONFIRMED,
            TIME_SYNC_UNKNOWN,
            TIME_SYNC_FAILED,
        ):
            raise ValueError("Invalid time-sync status")


def scanner_label(source: object) -> str | None:
    """Return a neutral label for the adapter or proxy that reported an advertisement.

    The source Home Assistant gives is the address of the adapter or proxy; it is
    shortened to a hash so statistics and diagnostics can tell scanners apart
    (is a proxy used, which one) without naming them.
    """
    if not isinstance(source, str) or not source:
        return None
    return "scanner-" + hashlib.sha256(source.encode()).hexdigest()[:8]


def _elapsed_ms(since: float) -> int:
    return round((time.monotonic() - since) * 1000)


_STATUS_REQUEST_ATTEMPTS = 3
_STATUS_REQUEST_RETRY_DELAY = 0.05
# ATT error 0x0e (14) is reported as "Unlikely Error"; accept that text or an
# explicit code, but never a bare hex fragment that could occur in unrelated text.
_UNLIKELY_ERROR_PATTERN = re.compile(r"unlikely[_ ]error|gatt protocol error:\s*14|\b0x0?e\b", re.I)


def _is_retryable_status_error(error: BaseException) -> bool:
    """Return True only for the transient GATT Unlikely Error (ATT 0x0e / 14).

    This is deliberately narrow: pairing, range and proxy problems must keep
    failing fast instead of being hidden behind retries.
    """
    parts = (
        error,
        getattr(error, "reason", None),
        getattr(error, "code", None),
        getattr(error, "error_code", None),
        getattr(error, "description", None),
    )
    if any(isinstance(part, int) and part == 14 for part in parts):
        return True
    return (
        _UNLIKELY_ERROR_PATTERN.search(" ".join(str(part) for part in parts if part is not None))
        is not None
    )


async def _async_write_status_request(
    client: BleakClientWithServiceCache,
    data: bytes,
    *,
    response: bool,
) -> None:
    """Write a read-only status request, retrying only GATT 14/Unlikely Error."""
    for attempt in range(_STATUS_REQUEST_ATTEMPTS):
        try:
            await client.write_gatt_char(WRITE_UUID, data, response=response)
            return
        except BleakError as err:
            if not _is_retryable_status_error(err) or attempt + 1 >= _STATUS_REQUEST_ATTEMPTS:
                raise
            await asyncio.sleep(_STATUS_REQUEST_RETRY_DELAY * (attempt + 1))


def lock_in_range(hass: HomeAssistant, address: str) -> bool:
    """Return True if a connectable adapter or proxy currently sees the lock."""
    return bluetooth.async_ble_device_from_address(hass, address, connectable=True) is not None


class _Notifications:
    """What the lock sends back during one exchange: the status answer and the follow-up."""

    def __init__(self, *, status_request: ChallengeRequest = None) -> None:
        loop = asyncio.get_running_loop()
        self.status: asyncio.Future[BatteryResponse] = loop.create_future()
        self.followup: asyncio.Future[None] = loop.create_future()
        self.waiting_for_followup = False
        self._status_request = status_request
        self.battery_frame: bytes | None = None
        # Set as soon as the 55 30 answer arrived; the experimental path waits for it
        # before asking the APK's separate 55 44 status operation.
        self.battery_seen = asyncio.Event()

    def on_notify(self, _sender: object, data: bytearray) -> None:
        """Receive a notification from the lock."""
        raw = bytes(data)
        if self.waiting_for_followup and not self.followup.done():
            if self._status_request is None:
                self.followup.set_result(None)
            # Experimental app/extended paths do not yet have hardware-confirmed echo semantics.
            # They remain unconfirmed even when a 55-31 notification is present.
            return
        if self.status.done():
            return
        if is_battery_response(raw):
            self._handle_battery_answer(raw)
        elif self._status_request == "app" and is_status_response(raw):
            self._handle_challenge_answer(raw)
        elif self._status_request == "app" and is_unknown_status_response(raw):
            self.status.set_exception(
                ValueError(
                    "Unknown 55 44 status reply received (5-byte type 0x00); "
                    "no challenge or cloud/unlock write is used"
                )
            )

    def _handle_battery_answer(self, raw: bytes) -> None:
        """Keep the battery answer; on the verified path it is also the status answer."""
        try:
            parsed = parse_battery_response(raw)
        except ValueError as err:
            self.status.set_exception(err)
            return
        self.battery_frame = parsed.status_frame
        if (
            self._status_request == "extended"
            and parsed.status_frame is not None
            and len(parsed.status_frame) == EXTENDED_STATUS_RESPONSE_LENGTH
        ):
            battery = parsed.status_frame[2]
            if 0 <= battery <= 100:
                parsed = BatteryResponse(
                    random_factor=None,
                    battery=battery,
                    status_frame=parsed.status_frame,
                    random_factor_data=parsed.status_frame.hex(),
                )
            else:
                parsed = BatteryResponse(
                    random_factor=None,
                    battery=None,
                    status_frame=parsed.status_frame,
                    random_factor_data=None,
                )
        self.battery_seen.set()
        # The experimental path waits for a separate 55 44 answer matching the
        # app-derived parser (0x11..0x14); verified models and read-only battery checks
        # finish on this answer.
        if self._status_request != "app":
            self.status.set_result(parsed)

    def _handle_challenge_answer(self, raw: bytes) -> None:
        """Take challenge and frame hex from the 55 44 answer of the app protocol."""
        try:
            parsed = parse_status_response(raw)
        except ValueError:
            return
        # Keep the verified 55 30 frame for the battery sensor; the challenge and
        # the frame hex for the cloud come from the 55 44 answer.
        if parsed.status_frame is None and self.battery_frame is not None:
            parsed = BatteryResponse(
                random_factor=parsed.random_factor,
                battery=parsed.battery,
                status_frame=self.battery_frame,
                random_factor_data=parsed.random_factor_data,
            )
        self.status.set_result(parsed)


def _note_advertisement(hass: HomeAssistant, address: str, report: ExchangeReport | None) -> None:
    """Record how recently and how strongly Home Assistant heard the lock."""
    info = bluetooth.async_last_service_info(hass, address, connectable=True)
    if report is not None and info is not None:
        report.adv_age_ms = max(0, round((time.monotonic() - info.time) * 1000))
        report.rssi = info.rssi
        report.scanner = scanner_label(getattr(info, "source", None))


async def _async_connect(
    hass: HomeAssistant,
    address: str,
    ble_device: BLEDevice,
    report: ExchangeReport | None,
) -> BleakClientWithServiceCache:
    """Open the BLE connection; the retry helper may try several adapters or proxies."""
    attempts = 0

    def _fresh_device() -> BLEDevice:
        # Called by the retry helper before every *retry*: use the newest device
        # object (it may now come from a different adapter or proxy) and count.
        nonlocal attempts
        attempts += 1
        return (
            bluetooth.async_ble_device_from_address(hass, address, connectable=True) or ble_device
        )

    phase = time.monotonic()
    try:
        client = await establish_connection(
            BleakClientWithServiceCache,
            ble_device,
            ble_device.name or address,
            max_attempts=3,
            ble_device_callback=_fresh_device,
        )
    except (BleakError, asyncio.TimeoutError, OSError) as err:
        raise WeLockBleError(f"Could not connect to {address}: {err}") from err
    finally:
        if report is not None:
            report.connect_ms = _elapsed_ms(phase)
            report.connect_attempts = attempts + 1
    return client


async def _async_read_status(
    client: BleakClientWithServiceCache,
    notifications: _Notifications,
    timeout: float,
    report: ExchangeReport | None,
    *,
    status_request: ChallengeRequest = None,
) -> BatteryResponse:
    """Ask the lock for its challenge and battery and wait for the answer."""
    phase = time.monotonic()
    await client.start_notify(NOTIFY_UUID, notifications.on_notify)
    await _async_write_status_request(client, BATTERY_REQUEST, response=False)
    if status_request == "app":
        # Experimental app-derived sequence: read 55 30 first, then issue the separate
        # 55 44 status request. Only replies matching the known parser are passed onward;
        # their role in the TOUCAEBL51 unlock has not been confirmed on hardware.
        await asyncio.wait_for(notifications.battery_seen.wait(), timeout)
        # The 30-byte app request exceeds the default ATT payload; use an acknowledged
        # GATT write, as in the owner's read-only test. This is only transport-level
        # confirmation; the status frame still has to pass the strict app parser.
        await _async_write_status_request(client, STATUS_REQUEST, response=True)
    state = await asyncio.wait_for(notifications.status, timeout)
    if report is not None:
        report.status_ms = _elapsed_ms(phase)
    return state


async def _async_send_command(
    client: BleakClientWithServiceCache,
    notifications: _Notifications,
    state: BatteryResponse,
    command_provider: CommandProvider,
    *,
    confirm_timeout: float,
    report: ExchangeReport | None,
    address: str,
    status_request: ChallengeRequest = None,
) -> None:
    """Get the unlock command for this challenge, write it once and wait for the lock's answer."""
    phase = time.monotonic()
    command = await command_provider(state)
    command = (
        validate_raw_unlock_command(command)
        if status_request in ("app", "extended")
        else validate_unlock_command(command)
    )
    if report is not None:
        report.command_ms = _elapsed_ms(phase)
    # Verified 55-30 models wait for a follow-up notification. The experimental
    # app/extended paths wait too, but never treat any notification as confirmation
    # until their echo/suffix semantics are hardware-proven.
    notifications.waiting_for_followup = True
    phase = time.monotonic()
    await client.write_gatt_char(WRITE_UUID, command, response=False)
    if report is not None:
        report.command_written = True
    try:
        await asyncio.wait_for(notifications.followup, confirm_timeout)
        if report is not None:
            report.confirmed = True
    except asyncio.TimeoutError:
        _LOGGER.debug("No confirmation notification from %s after unlock", address)
    if report is not None:
        report.confirm_ms = _elapsed_ms(phase)


async def async_exchange(
    hass: HomeAssistant,
    address: str,
    command_provider: CommandProvider | None = None,
    *,
    timeout: float = BLE_TIMEOUT,
    report: ExchangeReport | None = None,
    confirm_timeout: float = CONFIRM_TIMEOUT,
    teardown_runner: TeardownRunner | None = None,
    status_request: ChallengeRequest = None,
) -> BatteryResponse:
    """Run the WeLock challenge exchange.

    1. Read the battery answer (``55 30 ...``).
    2. If ``status_request`` is ``"app"``, also issue the app's separate ``55 44 ...``
       status request and parse only known reply types. This is an experimental, unverified
       TOUCAEBL51 path. Otherwise the battery answer must already carry the challenge.
    3. If ``command_provider`` is given, obtain the unlock command for that
       challenge and write it once to the lock.

    Without a ``command_provider`` this is a read-only status/battery check.

    With a ``teardown_runner`` the connection is not closed before returning:
    after a completed unlock exchange the closing coroutine is handed to the
    runner, so the caller can report success right away. The runner must run it
    to completion; on any error the connection is closed here as before.
    """
    ble_device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if ble_device is None:
        raise LockNotInRange(f"No connectable Bluetooth adapter or proxy sees {address}")

    notifications = _Notifications(status_request=status_request)
    _note_advertisement(hass, address, report)
    client = await _async_connect(hass, address, ble_device, report)

    handed_off = False
    try:
        state = await _async_read_status(
            client, notifications, timeout, report, status_request=status_request
        )
        if command_provider is not None:
            await _async_send_command(
                client,
                notifications,
                state,
                command_provider,
                confirm_timeout=confirm_timeout,
                report=report,
                address=address,
                status_request=status_request,
            )
            if teardown_runner is not None:
                teardown_runner(_async_teardown(client, report))
                handed_off = True
        return state
    except (BleakError, asyncio.TimeoutError, ValueError) as err:
        raise WeLockBleError(f"BLE exchange with {address} failed: {err}") from err
    finally:
        if not handed_off:
            await _async_teardown(client, report)


async def _async_teardown(
    client: BleakClientWithServiceCache, report: ExchangeReport | None
) -> None:
    """Stop notifications and disconnect; never raises."""
    started = time.monotonic()
    # A failure to close must never mask the real exchange exception.
    with contextlib.suppress(BleakError, asyncio.TimeoutError, OSError):
        await asyncio.wait_for(client.stop_notify(NOTIFY_UUID), TEARDOWN_TIMEOUT)
    with contextlib.suppress(BleakError, asyncio.TimeoutError, OSError):
        await asyncio.wait_for(client.disconnect(), TEARDOWN_TIMEOUT)
    if report is not None:
        report.teardown_ms = _elapsed_ms(started)
