"""Local coordinator: Bluetooth presence, RSSI and battery. Never polls the cloud."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .access_history import AccessHistory
from .api import (
    CannotConnect,
    InvalidAuth,
    LockUnavailable,
    WeLockAccessRecord,
    WeLockApiClient,
    WeLockApiError,
)
from .ble import (
    ChallengeRequest,
    ExchangeReport,
    LockNotInRange,
    WeLockBleError,
    async_exchange,
)
from .cache import CommandCache
from .const import (
    CONF_ADDRESS,
    CONF_BATTERY_INTERVAL,
    CONF_BLE_NAME,
    CONF_DEVICE_NUMBER,
    CONF_EXPERIMENTAL_UNLOCK,
    CONF_LOCAL_UNLOCK,
    CONF_MODEL,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_BATTERY_INTERVAL,
    DEFAULT_EXPERIMENTAL_UNLOCK,
    DEFAULT_LOCAL_UNLOCK,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_UNLOCK_INTERVAL,
    PATH_CLOUD,
    PATH_NONE,
    PATH_OFFLINE,
    RESULT_CONFIRMED,
    RESULT_FAILED,
    RESULT_UNCONFIRMED,
)
from .health import QualityReport, connection_quality
from .issues import WeLockIssues
from .models import battery_from_status, model_for
from .protocol import BatteryResponse
from .stats import PhaseTimes, UnlockAttempt, UnlockStats
from .trace import record_trace, register_sensitive_literal, unregister_sensitive_literal

_LOGGER = logging.getLogger(__name__)

# After a failed Bluetooth battery read, retry soon instead of waiting a full
# battery interval (which may be several hours).
BATTERY_RETRY_INTERVAL = 300

# A status frame that is recognised but not decoded (issue #34) has no challenge value,
# so no unlock command may be built from it.
UNDECODED_STATUS_MESSAGE = (
    "Unlock not possible: the lock sent an undecoded status response (issue #34)"
)

WeLockConfigEntry = ConfigEntry["WeLockCoordinator"]


def static_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """Return options that need a reload (exclude live unlock switches)."""
    return {
        key: value
        for key, value in options.items()
        if key not in {CONF_LOCAL_UNLOCK, CONF_EXPERIMENTAL_UNLOCK}
    }


@dataclass(frozen=True)
class _UnlockOutcome:
    """The facts of one unlock attempt that are needed to record it afterwards."""

    path: str
    random_factor: int | None
    report: ExchangeReport
    duration_ms: int
    rssi: int | None


def _phase_times(report: ExchangeReport) -> PhaseTimes:
    """Return the per-phase times of an exchange for an unlock attempt."""
    return {
        "connect_ms": report.connect_ms,
        "status_ms": report.status_ms,
        "command_ms": report.command_ms,
        "confirm_ms": report.confirm_ms,
        "teardown_ms": report.teardown_ms,
        "adv_age_ms": report.adv_age_ms,
        "connect_attempts": report.connect_attempts,
        "scanner": report.scanner,
    }


async def choose_unlock_command(
    *,
    local_unlock: bool,
    cache: CommandCache,
    request_cloud: Callable[[BatteryResponse], Awaitable[bytes]],
    state: BatteryResponse,
) -> tuple[str, bytes]:
    """Pick the unlock command for a challenge and say where it came from.

    With the offline switch on and a stored command for exactly this challenge
    value, that command is used (no cloud request, no app logout). In every other
    case - switch off, unknown challenge value, damaged entry - the cloud is asked.
    Only while the switch is on is the cloud's answer learned and stored, so the
    table never fills itself for users who have not enabled offline unlocking.
    Nothing is ever sent that was not either returned by the cloud or validated
    when it was read back from the table.
    """
    if state.random_factor is None or state.battery is None:
        raise WeLockBleError(UNDECODED_STATUS_MESSAGE)
    if local_unlock:
        cached = cache.get(state.random_factor)
        if cached is not None:
            _LOGGER.debug(
                "Local unlock command for randomFactor=%d (cache hit)", state.random_factor
            )
            return PATH_OFFLINE, cached
    command = await request_cloud(state)
    if local_unlock:
        await cache.async_put(state.random_factor, command)
    return PATH_CLOUD, command


def options_change_is_live(applied: Mapping[str, Any], options: Mapping[str, Any]) -> bool:
    """Return True if only the offline switch differs, so no reload is needed."""
    return static_options(options) == dict(applied)


class WeLockCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Tracks one WeLock BLE module and serialises all BLE access to it."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WeLockConfigEntry,
        api: WeLockApiClient,
        cache: CommandCache,
        stats: UnlockStats,
    ) -> None:
        """Initialize the coordinator."""
        scan = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.data[CONF_ADDRESS]}",
            update_interval=timedelta(seconds=scan),
            config_entry=entry,
        )
        self.api = api
        self.cache = cache
        self.stats = stats
        self._entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.device_number: str = entry.data[CONF_DEVICE_NUMBER]
        self.ble_name: str = entry.data[CONF_BLE_NAME]
        self._local_unlock: bool = entry.options.get(CONF_LOCAL_UNLOCK, DEFAULT_LOCAL_UNLOCK)
        self._experimental_unlock: bool = entry.options.get(
            CONF_EXPERIMENTAL_UNLOCK, DEFAULT_EXPERIMENTAL_UNLOCK
        )
        # Every option except the offline-unlock switch needs a reload to take effect.
        self._applied_options = static_options(entry.options)
        self._unlock_listeners: list[Callable[[UnlockAttempt], None]] = []
        hours = entry.options.get(CONF_BATTERY_INTERVAL, DEFAULT_BATTERY_INTERVAL)
        self._battery_interval = hours * 3600
        self._model = model_for(entry.data.get(CONF_MODEL))
        self._ble_lock = asyncio.Lock()
        self._last_unlock = 0.0
        self.issues = WeLockIssues(hass, entry.entry_id, entry.title)
        # Connections that are being closed in the background after an unlock.
        self._teardown_tasks: set[asyncio.Task[None]] = set()
        # First battery read a minute after start, so setup is not blocked by BLE.
        self._next_battery_read = time.monotonic() + 60
        self.battery: int | None = None
        self.battery_last_read: datetime | None = None
        # Access log, filled on demand by the fetch_access_log service (never polled).
        self.access_records: list[WeLockAccessRecord] = []
        self.access_history = AccessHistory(hass, entry.entry_id)
        self._access_lock = asyncio.Lock()
        # Runtime values of this entry are registered for literal redaction in
        # every structured trace event and log line.
        self._sensitive_literals = tuple(
            value
            for value in (
                entry.data.get(CONF_USERNAME),
                entry.data.get(CONF_ADDRESS),
                entry.data.get(CONF_DEVICE_NUMBER),
                entry.data.get(CONF_BLE_NAME),
                entry.title,
                entry.entry_id,
            )
            if isinstance(value, str) and value
        )
        for value in self._sensitive_literals:
            register_sensitive_literal(value)
        self._literals_released = False
        record_trace(
            "coordinator",
            "initialized",
            model=self._model.cloud_model if self._model is not None else None,
            unlock_allowed=(
                self._model.unlock_allowed(experimental_opt_in=self._experimental_unlock)
                if self._model is not None
                else False
            ),
        )

    def release_redaction_literals(self) -> None:
        """Drop this entry's runtime redaction literals once it is unloaded."""
        if self._literals_released:
            return
        self._literals_released = True
        for value in self._sensitive_literals:
            unregister_sensitive_literal(value)

    @property
    def _status_request(self) -> ChallengeRequest:
        """Which challenge request the model needs, or None for the verified path."""
        if self._model is not None:
            if self._model.challenge_request == "status":
                return "app"
            if self._model.challenge_request == "extended":
                return "extended"
        return None

    @property
    def unlock_supported(self) -> bool:
        """Whether the capability matrix allows unlock for this model and option state.

        ``cloud_ble_unlock`` requires a verified BLE path; fail-closed and
        research-only models (TOUCAEBL51, SBR00PRO09, TouchEBL41, TOUCHEBL63) stay
        disabled. The compatibility switch ``experimental_unlock`` never activates
        itself and currently matches no model.
        """
        if self._model is None:
            return False
        return self._model.unlock_allowed(experimental_opt_in=self._experimental_unlock)

    @property
    def offline_unlock_supported(self) -> bool:
        """Whether the local command cache may be used for this model.

        The 256-command cache is only proven for the one-byte challenge of the
        ``55 30`` answer. Experimental app and 19-byte extended status paths
        always ask the cloud and must not import or show a table that would never be used.
        """
        return self._status_request is None

    @property
    def local_unlock(self) -> bool:
        """Whether a learned command may be used instead of asking the cloud."""
        return self._local_unlock

    def apply_options(self, options: Mapping[str, Any]) -> bool:
        """Apply a changed offline-unlock setting without reloading the entry.

        Returns ``False`` when any other option changed; the entry must then be
        reloaded for the change to take effect.
        """
        if not options_change_is_live(self._applied_options, options):
            return False
        self._local_unlock = bool(options.get(CONF_LOCAL_UNLOCK, DEFAULT_LOCAL_UNLOCK))
        self._experimental_unlock = bool(
            options.get(CONF_EXPERIMENTAL_UNLOCK, DEFAULT_EXPERIMENTAL_UNLOCK)
        )
        self.async_update_listeners()
        return True

    async def async_set_local_unlock(self, enabled: bool) -> None:
        """Switch offline unlocking on or off and remember it across restarts."""
        self._local_unlock = enabled
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_LOCAL_UNLOCK: enabled}
        )
        self.async_update_listeners()

    def async_add_unlock_listener(
        self, listener: Callable[[UnlockAttempt], None]
    ) -> Callable[[], None]:
        """Call ``listener`` for every recorded unlock attempt; returns the remover."""
        self._unlock_listeners.append(listener)

        def _remove() -> None:
            if listener in self._unlock_listeners:
                self._unlock_listeners.remove(listener)

        return _remove

    async def _async_record_unlock(self, attempt: UnlockAttempt) -> None:
        """Store an attempt and tell the statistics entities about it."""
        await self.stats.async_record(attempt)
        for listener in list(self._unlock_listeners):
            listener(attempt)
        self.issues.update_quality(self.quality_report)
        self.async_update_listeners()

    @property
    def quality_report(self) -> QualityReport:
        """How well Home Assistant reaches the lock, from the latest unlock attempts."""
        return connection_quality(list(self.stats.history), (self.data or {}).get("rssi"))

    def _run_teardown_in_background(
        self, teardown: Awaitable[None], report: ExchangeReport, recorded: asyncio.Event
    ) -> None:
        """Close the connection after the unlock was reported; hold the BLE lock until done.

        The lock stays reserved so no other exchange starts while the connection is
        still closing. The teardown time is added to the recorded attempt afterwards.
        """

        async def _run() -> None:
            try:
                await teardown
            finally:
                self._ble_lock.release()
            try:
                await asyncio.wait_for(recorded.wait(), 10)
            except asyncio.TimeoutError:
                return
            attempt = self.stats.latest
            if (
                attempt is not None
                and attempt.teardown_ms is None
                and await self.stats.async_update_latest(attempt, teardown_ms=report.teardown_ms)
            ):
                self.async_update_listeners()

        run = _run()
        try:
            task = self.hass.async_create_background_task(run, f"welock teardown {self.address}")
        except Exception:
            # Nothing will await either coroutine now; close both so Python does
            # not warn and the connection is not left half-open. The caller
            # releases the BLE lock.
            run.close()
            if asyncio.iscoroutine(teardown):
                teardown.close()
            raise
        self._teardown_tasks.add(task)
        task.add_done_callback(self._teardown_tasks.discard)

    async def async_shutdown(self) -> None:
        """Let connections that are still closing finish, then shut down."""
        if self._teardown_tasks:
            await asyncio.wait(self._teardown_tasks, timeout=10)
        await super().async_shutdown()
        self.release_redaction_literals()

    def _map_unlock_error(self, err: Exception) -> HomeAssistantError | None:
        """Translate an unlock error for the user; ``None`` if it is not one of ours."""
        if isinstance(err, LockNotInRange):
            return HomeAssistantError(
                translation_domain=DOMAIN, translation_key="lock_not_in_range"
            )
        if isinstance(err, InvalidAuth):
            self._entry.async_start_reauth(self.hass)
            return HomeAssistantError(translation_domain=DOMAIN, translation_key="reauth_required")
        if isinstance(err, CannotConnect | LockUnavailable):
            return HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cloud_error",
                translation_placeholders={"error": str(err)},
            )
        if isinstance(err, WeLockBleError):
            return HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="bluetooth_error",
                translation_placeholders={"error": str(err)},
            )
        return None

    def _record_battery(self, state: BatteryResponse) -> bool:
        """Keep a plausible BLE reading and its time; never replace it with unknown data."""
        frame_battery = battery_from_status(self._model, state.status_frame)
        battery = state.battery if state.battery is not None else frame_battery
        if battery is None or not 0 <= battery <= 100:
            return False
        self.battery = battery
        self.battery_last_read = datetime.now(timezone.utc)
        self.issues.update_battery(battery)
        return True

    def _schedule_battery_retry(self) -> None:
        """Retry a failed or undecodable battery read before the normal interval."""
        self._next_battery_read = time.monotonic() + min(
            BATTERY_RETRY_INTERVAL, self._battery_interval
        )

    async def _async_update_data(self) -> dict[str, Any]:
        info = bluetooth.async_last_service_info(self.hass, self.address, connectable=False)
        present = bluetooth.async_address_present(self.hass, self.address, connectable=True)
        if (
            present
            and self._battery_interval > 0
            and time.monotonic() >= self._next_battery_read
            and not self._ble_lock.locked()
        ):
            self._next_battery_read = time.monotonic() + self._battery_interval
            try:
                async with self._ble_lock:
                    state = await async_exchange(
                        self.hass,
                        self.address,
                        status_request=self._status_request,
                    )
                if not self._record_battery(state):
                    self._schedule_battery_retry()
            except WeLockBleError as err:
                self._schedule_battery_retry()
                record_trace("ble", "battery_read_failed", error_type=type(err).__name__)
                _LOGGER.debug("Battery read failed: %s", type(err).__name__)
        self.issues.update_presence(present)
        self.issues.update_battery(self.battery)
        return {
            "present": present,
            "rssi": info.rssi if info else None,
            "battery": self.battery,
        }

    def _ensure_unlock_possible(self) -> None:
        """Fail closed before any unlock-related BLE or cloud access."""
        if not self.unlock_supported:
            record_trace("unlock", "refused", reason="unlock_not_supported")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="unlock_not_supported",
            )
        wait = MIN_UNLOCK_INTERVAL - (time.monotonic() - self._last_unlock)
        if wait > 0:
            record_trace("unlock", "refused", reason="unlock_too_soon")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="unlock_too_soon",
                translation_placeholders={
                    "wait": str(int(wait) + 1),
                    "min_interval": str(MIN_UNLOCK_INTERVAL),
                },
            )
        if self._ble_lock.locked():
            record_trace("unlock", "refused", reason="lock_busy")
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="lock_busy")

    async def _cloud_command(self, state: BatteryResponse) -> bytes:
        random_factor, battery = state.random_factor, state.battery
        if battery is None:
            raise WeLockBleError(UNDECODED_STATUS_MESSAGE)
        if self._status_request in ("app", "extended"):
            if state.random_factor_data is None:
                raise WeLockBleError(UNDECODED_STATUS_MESSAGE)
        elif random_factor is None:
            raise WeLockBleError(UNDECODED_STATUS_MESSAGE)
        record_trace(
            "cloud",
            "unlock_command_request",
            status_request=self._status_request or "battery",
            battery=battery,
            challenge_present=random_factor is not None,
            random_factor_data_present=state.random_factor_data is not None,
        )
        try:
            command = await self.api.async_request_unlock_command(
                self.device_number,
                self.ble_name,
                random_factor,
                battery,
                random_factor_data=state.random_factor_data,
                require_random_factor_data=self._status_request in ("app", "extended"),
            )
        except Exception as err:
            record_trace(
                "cloud",
                "unlock_command_failed",
                error_type=type(err).__name__,
                status_request=self._status_request or "battery",
            )
            raise
        record_trace(
            "cloud",
            "unlock_command_ok",
            command_length=len(command),
            status_request=self._status_request or "battery",
        )
        return command

    async def async_unlock(self) -> None:
        """Challenge -> cloud command -> BLE write. Raises HomeAssistantError."""
        self._ensure_unlock_possible()

        started = time.monotonic()
        report = ExchangeReport()
        path = PATH_NONE
        random_factor: int | None = None
        status_request = self._status_request

        async def _cloud(state: BatteryResponse) -> bytes:
            nonlocal path
            path = PATH_CLOUD  # recorded even if the cloud request itself fails
            return await self._cloud_command(state)

        async def _command(state: BatteryResponse) -> bytes:
            nonlocal path, random_factor
            # The BLE read already succeeded even if obtaining/writing the command fails.
            if self._record_battery(state):
                self.async_set_updated_data({**(self.data or {}), "battery": self.battery})
            random_factor = state.random_factor
            # Experimental app/extended challenges are not proven for the local cache,
            # so the cache is only used on the verified battery-challenge path.
            if status_request in ("app", "extended"):
                return await _cloud(state)
            path, command = await choose_unlock_command(
                local_unlock=self._local_unlock,
                cache=self.cache,
                request_cloud=_cloud,
                state=state,
            )
            return command

        state: BatteryResponse | None = None
        error: Exception | None = None
        recorded = asyncio.Event()
        handed_off = False

        def _hand_off(teardown: Awaitable[None]) -> None:
            nonlocal handed_off
            self._run_teardown_in_background(teardown, report, recorded)
            # Only after the task was scheduled: if scheduling fails, the caller
            # must close the connection and release the BLE lock itself.
            handed_off = True

        await self._ble_lock.acquire()
        try:
            state = await async_exchange(
                self.hass,
                self.address,
                _command,
                report=report,
                teardown_runner=_hand_off,
                status_request=status_request,
            )
        except Exception as err:  # noqa: BLE001 - recorded, then re-raised below
            error = err
        finally:
            if not handed_off:
                self._ble_lock.release()

        outcome = _UnlockOutcome(
            path=path,
            random_factor=random_factor,
            report=report,
            duration_ms=round((time.monotonic() - started) * 1000),
            # The signal strength when the connection started beats the polled value,
            # which can be up to a minute old.
            rssi=report.rssi if report.rssi is not None else (self.data or {}).get("rssi"),
        )
        if state is None:
            failure = error or WeLockBleError("The exchange ended without a status answer")
            await self._async_record_failed_unlock(failure, outcome)
            mapped = self._map_unlock_error(failure)
            if mapped is None:
                raise failure
            raise mapped from failure

        await self._async_record_successful_unlock(outcome)
        recorded.set()
        self.async_set_updated_data({**(self.data or {}), "battery": self.battery})

    async def _async_record_failed_unlock(self, error: Exception, outcome: _UnlockOutcome) -> None:
        """Record a failed attempt; a stored command that failed while being written is dropped."""
        record_trace(
            "unlock",
            "failed",
            path=outcome.path,
            error_type=type(error).__name__,
            command_written=outcome.report.command_written,
            duration_ms=outcome.duration_ms,
        )
        evicted = False
        if (
            outcome.path == PATH_OFFLINE
            and outcome.report.command_written
            and outcome.random_factor is not None
        ):
            # It is not trusted again; the next attempt for this challenge asks the cloud.
            evicted = await self.cache.async_discard(outcome.random_factor)
            _LOGGER.warning(
                "Offline unlock for randomFactor=%d failed; the stored command was dropped",
                outcome.random_factor,
            )
        await self._async_record_unlock(
            UnlockAttempt(
                time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                path=outcome.path,
                result=RESULT_FAILED,
                duration_ms=outcome.duration_ms,
                random_factor=outcome.random_factor,
                error=type(error).__name__,
                rssi=outcome.rssi,
                evicted=evicted,
                **_phase_times(outcome.report),
            )
        )

    async def _async_record_successful_unlock(self, outcome: _UnlockOutcome) -> None:
        """Record a completed unlock; its battery was captured before the command."""
        self._last_unlock = time.monotonic()
        record_trace(
            "unlock",
            "succeeded",
            path=outcome.path,
            result=RESULT_CONFIRMED if outcome.report.confirmed else RESULT_UNCONFIRMED,
            command_written=outcome.report.command_written,
            ack_family=outcome.report.ack_family,
            ack_code=outcome.report.ack_code,
            ack_mapped=outcome.report.ack_mapped,
            duration_ms=outcome.duration_ms,
        )
        await self._async_record_unlock(
            UnlockAttempt(
                time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                path=outcome.path,
                result=RESULT_CONFIRMED if outcome.report.confirmed else RESULT_UNCONFIRMED,
                duration_ms=outcome.duration_ms,
                random_factor=outcome.random_factor,
                rssi=outcome.rssi,
                **_phase_times(outcome.report),
            )
        )

    async def async_fetch_access_log(self, page_size: int, page_no: int = 1) -> int:
        """Fetch one cloud page on demand, serialising baseline and event updates."""
        async with self._access_lock:
            try:
                records = await self.api.async_get_access_log(
                    self.device_number, page_no=page_no, page_size=page_size
                )
            except WeLockApiError as err:
                await self.access_history.async_failure(err)
                self.async_update_listeners()
                if isinstance(err, InvalidAuth):
                    self._entry.async_start_reauth(self.hass)
                    raise HomeAssistantError(
                        translation_domain=DOMAIN, translation_key="reauth_required"
                    ) from err
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="cloud_error",
                    translation_placeholders={"error": str(err)},
                ) from err

            new = await self.access_history.async_accept(page_no, records)
            self.access_records = self.access_history.records
            self.async_update_listeners()
            for record in reversed(new):
                self.hass.bus.async_fire(
                    f"{DOMAIN}_access",
                    {
                        "config_entry_id": self._entry.entry_id,
                        "source": "cloud_access_log",
                        "time": record.time,
                        "method": record.method,
                        "method_detail": record.method_detail,
                        "success": record.success,
                        "position": record.position,
                    },
                )
            return len(records)
