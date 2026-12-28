"""BLE transport for WeLock locks via the Home Assistant Bluetooth stack.

Uses whatever adapter or ESPHome Bluetooth proxy Home Assistant has in range.
"""

from __future__ import annotations

import asyncio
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

from .const import BLE_TIMEOUT, CONFIRM_TIMEOUT, TEARDOWN_TIMEOUT
from .protocol import (
    BATTERY_REQUEST,
    EXTENDED_STATUS_RESPONSE_LENGTH,
    NOTIFY_UUID,
    STATUS_REQUEST,
    WRITE_UUID,
    AckFrame,
    BatteryResponse,
    classify_ack_frame,
    is_battery_response,
    is_status_response,
    is_unknown_status_response,
    parse_battery_response,
    parse_status_response,
    validate_raw_unlock_command,
    validate_unlock_command,
)
from .trace import record_trace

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
    # Safe metadata of the notification received after the unlock command. Raw
    # frame bytes are never stored; the ACK meaning stays unmapped until proven.
    ack_family: str | None = None
    ack_code: int | None = None
    ack_length: int | None = None
    ack_mapped: bool | None = None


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
    label = "battery_request" if data == BATTERY_REQUEST else "status_request"
    for attempt in range(_STATUS_REQUEST_ATTEMPTS):
        try:
            await client.write_gatt_char(WRITE_UUID, data, response=response)
            record_trace(
                "ble",
                "gatt_write_ok",
                request=label,
                attempt=attempt + 1,
                response=response,
            )
            return
        except BleakError as err:
            retryable = _is_retryable_status_error(err)
            record_trace(
                "ble",
                "gatt_write_error",
                request=label,
                attempt=attempt + 1,
                retryable=retryable,
                error_type=type(err).__name__,
            )
            if not retryable or attempt + 1 >= _STATUS_REQUEST_ATTEMPTS:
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
        self.followup_ack: AckFrame | None = None
        # Set as soon as the 55 30 answer arrived; the experimental path waits for it
        # before asking the APK's separate 55 44 status operation.
        self.battery_seen = asyncio.Event()

    def on_notify(self, _sender: object, data: bytearray) -> None:
        """Receive a notification from the lock."""
        raw = bytes(data)
        if self.waiting_for_followup and not self.followup.done():
            self.followup_ack = classify_ack_frame(raw)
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
        record_trace(
            "ble",
            "connect_failed",
            error_type=type(err).__name__,
            connect_attempts=attempts + 1,
        )
        raise WeLockBleError(f"Could not connect to {address}: {err}") from err
    finally:
        if report is not None:
            report.connect_ms = _elapsed_ms(phase)
            report.connect_attempts = attempts + 1
    if report is not None:
        record_trace(
            "ble",
            "connected",
            connect_ms=report.connect_ms,
            connect_attempts=report.connect_attempts,
            rssi=report.rssi,
            adv_age_ms=report.adv_age_ms,
            scanner=report.scanner,
        )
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
    record_trace(
        "ble",
        "status_received",
        status_ms=report.status_ms if report is not None else _elapsed_ms(phase),
        status_request=status_request or "battery",
        frame_length=len(state.status_frame) if state.status_frame else None,
        challenge_present=state.random_factor is not None,
        battery=state.battery,
        random_factor_data_present=state.random_factor_data is not None,
    )
    return state


def _validate_unlock_command(command: bytes, status_request: ChallengeRequest) -> bytes:
    """Validate the command against the active protocol family."""
    if status_request in ("app", "extended"):
        return validate_raw_unlock_command(command)
    return validate_unlock_command(command)


async def _write_unlock_command(
    client: BleakClientWithServiceCache,
    notifications: _Notifications,
    command: bytes,
) -> None:
    """Write the unlock command exactly once; it is never retried."""
    # Verified 55-30 models wait for a follow-up notification. The experimental
    # app/extended paths wait too, but never treat any notification as confirmation
    # until their echo/suffix semantics are hardware-proven.
    notifications.waiting_for_followup = True
    try:
        await client.write_gatt_char(WRITE_UUID, command, response=False)
    except BleakError as err:
        record_trace(
            "ble",
            "unlock_write_failed",
            error_type=type(err).__name__,
            command_length=len(command),
        )
        raise
    record_trace("ble", "unlock_write_ok", command_length=len(command))


def _store_ack(
    report: ExchangeReport | None,
    *,
    confirmed: bool,
    ack: AckFrame | None,
) -> None:
    """Store only the safe ACK metadata on the report (never raw frame bytes)."""
    if report is None:
        return
    report.confirmed = confirmed
    if ack is not None:
        report.ack_family = ack.family
        report.ack_code = ack.code
        report.ack_length = ack.length
        report.ack_mapped = ack.mapped


async def _wait_for_followup(
    notifications: _Notifications,
    confirm_timeout: float,
    *,
    status_request: ChallengeRequest,
) -> tuple[bool, bool, AckFrame | None]:
    """Wait for the follow-up notification; return (answered, confirmed, ack)."""
    try:
        await asyncio.wait_for(notifications.followup, confirm_timeout)
    except asyncio.TimeoutError:
        _LOGGER.debug("No confirmation notification after unlock")
        return False, False, notifications.followup_ack
    return True, status_request is None, notifications.followup_ack


def _trace_ack(confirmed: bool, answered: bool, ack: AckFrame | None) -> None:
    """Record the ACK outcome as safe metadata only."""
    fields = ack.as_trace_fields() if ack is not None else {}
    record_trace(
        "ble",
        "ack",
        confirmed=confirmed,
        answered=answered,
        **fields,
    )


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
    record_trace("ble", "command_request_start", status_request=status_request or "battery")
    command = _validate_unlock_command(await command_provider(state), status_request)
    record_trace(
        "ble",
        "command_ready",
        command_length=len(command),
        status_request=status_request or "battery",
    )
    if report is not None:
        report.command_ms = _elapsed_ms(phase)
    phase = time.monotonic()
    await _write_unlock_command(client, notifications, command)
    if report is not None:
        report.command_written = True
    answered, confirmed, ack = await _wait_for_followup(
        notifications, confirm_timeout, status_request=status_request
    )
    _store_ack(report, confirmed=confirmed, ack=ack)
    if report is not None:
        report.confirm_ms = _elapsed_ms(phase)
    _trace_ack(confirmed, answered, ack)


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
        record_trace("ble", "lock_not_in_range", command_requested=command_provider is not None)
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
        record_trace(
            "ble",
            "exchange_failed",
            error_type=type(err).__name__,
            command_requested=command_provider is not None,
            status_request=status_request or "battery",
        )
        raise WeLockBleError(f"BLE exchange with {address} failed: {err}") from err
    finally:
        if not handed_off:
            await _async_teardown(client, report)


def _error_label(err: BaseException) -> str:
    """Return only the exception class name; never raw error text with identifiers."""
    return type(err).__name__


async def _async_teardown(
    client: BleakClientWithServiceCache, report: ExchangeReport | None
) -> None:
    """Stop notifications and disconnect; never raises."""
    started = time.monotonic()
    # A failure to close must never mask the real exchange exception.
    stop_outcome = "ok"
    try:
        await asyncio.wait_for(client.stop_notify(NOTIFY_UUID), TEARDOWN_TIMEOUT)
    except (BleakError, asyncio.TimeoutError, OSError) as err:
        stop_outcome = _error_label(err)
    disconnect_outcome = "ok"
    try:
        await asyncio.wait_for(client.disconnect(), TEARDOWN_TIMEOUT)
    except (BleakError, asyncio.TimeoutError, OSError) as err:
        disconnect_outcome = _error_label(err)
    elapsed = _elapsed_ms(started)
    record_trace(
        "ble",
        "teardown",
        stop_notify=stop_outcome,
        disconnect=disconnect_outcome,
        teardown_ms=elapsed,
    )
    if report is not None:
        report.teardown_ms = elapsed
