"""Explicit admin time sync inside a real Home Assistant core (CI only, no radio)."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser

from custom_components.welock_ble.api import CannotConnect, LockUnavailable
from custom_components.welock_ble.const import (
    CONF_MODEL,
    DOMAIN,
    TIME_SYNC_CONFIRMED,
    TIME_SYNC_FAILED,
    TIME_SYNC_UNCONFIRMED,
    TIME_SYNC_UNKNOWN,
)
from custom_components.welock_ble.diagnostics import async_get_config_entry_diagnostics
from custom_components.welock_ble.protocol import BatteryResponse
from custom_components.welock_ble.time_sync import (
    TimeOffsetChangedError,
    TimeSyncValues,
)
from custom_components.welock_ble.trace import clear_trace, recent_trace

from .conftest import ADDRESS, DEVICE_NUMBER, FakeLock
from .test_integration import _entity_id, _setup

SYNC_API = "custom_components.welock_ble.api.WeLockApiClient.async_request_sync_time_command"
FRESH_INFO = "custom_components.welock_ble.coordinator.bluetooth.async_last_service_info"
SYNC_EXCHANGE = "custom_components.welock_ble.coordinator.async_sync_time_exchange"
BUILD_VALUES = "custom_components.welock_ble.coordinator.build_time_sync_values"
CHECK_OFFSET = "custom_components.welock_ble.coordinator.check_offset_unchanged"
SYNC_COMMAND = bytes.fromhex("553901293C55")
STATUS_FRAME = bytes((0x55, 0x30, 7, 80))
PCB_DATA = {0x4147: bytes((24, 1, 2, 0))}
TIME_VALUES = TimeSyncValues(time_zone="Europe/Berlin", time_offset=3600, time=123456)
SYNC_STATE = BatteryResponse(
    random_factor=7,
    battery=80,
    status_frame=STATUS_FRAME,
)


def _device_id(hass: HomeAssistant) -> str:
    entity = er.async_get(hass).async_get(_entity_id(hass, "lock", "lock"))
    assert entity and entity.device_id
    return entity.device_id


def _admin(hass: HomeAssistant) -> MockUser:
    return MockUser(is_owner=True).add_to_hass(hass)


def _fresh_info(manufacturer_data=PCB_DATA, *, fresh: bool = True) -> SimpleNamespace:
    stamp = time.monotonic() if fresh else time.monotonic() - 60
    return SimpleNamespace(time=stamp, rssi=-60, manufacturer_data=manufacturer_data)


def _fake_exchange(
    record: dict, *, state: BatteryResponse = SYNC_STATE, outcome: dict | None = None
):
    """Fake exchange that calls the real command provider and records safe facts."""
    outcome = outcome or {}
    status = outcome.get("status", TIME_SYNC_CONFIRMED)
    ack_family = outcome.get("ack_family", "55 39")
    ack_code = outcome.get("ack_code", 1)
    ack_mapped = outcome.get("ack_mapped", True)
    command_written = outcome.get("command_written", True)

    async def exchange(
        hass,
        address,
        command_provider,
        *,
        variant="v1",
        timeout=15.0,
        report=None,
        confirm_timeout=3.0,
    ):
        record["exchange_calls"] = record.get("exchange_calls", 0) + 1
        record["variant"] = variant
        record["address"] = address
        try:
            command = await command_provider(state)
        except Exception as err:  # noqa: BLE001 - the test records what the provider raised
            record["error"] = type(err).__name__
            raise
        record["command"] = command
        if report is not None:
            report.command_written = command_written
            report.write_started = True
            report.status = status
            report.ack_family = ack_family
            report.ack_code = ack_code
            report.ack_mapped = ack_mapped
            report.connect_ms = 120
            report.status_ms = 30
            report.command_ms = 40
            report.confirm_ms = 50
            report.teardown_ms = 60
        return state

    return exchange


async def _call_sync(
    hass: HomeAssistant,
    device_id: str,
    user: MockUser,
    time_zone: str = "Europe/Berlin",
):
    return await hass.services.async_call(
        DOMAIN,
        "sync_time",
        {"device_id": device_id, "time_zone": time_zone},
        blocking=True,
        return_response=True,
        context=Context(user_id=user.id),
    )


def _patch_fresh(manufacturer_data=PCB_DATA, *, fresh: bool = True):
    return patch(
        FRESH_INFO,
        side_effect=lambda *args, **kwargs: _fresh_info(manufacturer_data, fresh=fresh),
    )


async def test_admin_service_reports_a_confirmed_v2_sync_and_redacts_values(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    clear_trace()
    with (
        _patch_fresh(),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record)),
        patch(BUILD_VALUES, return_value=TIME_VALUES) as build,
        patch(CHECK_OFFSET, return_value=3600) as check,
    ):
        result = await _call_sync(hass, _device_id(hass), admin)
    assert result == {
        "status": TIME_SYNC_CONFIRMED,
        "variant": "v2",
        "product_type": 24,
        "command_written": True,
        "ack_family": "55 39",
        "ack_code": 1,
        "ack_mapped": True,
        "duration_ms": 300,
    }
    assert coordinator.last_time_sync == result
    assert record["variant"] == "v2"
    assert record["command"] == SYNC_COMMAND
    build.assert_called_once_with("Europe/Berlin")
    check.assert_called_once_with("Europe/Berlin", 3600)
    cloud.assert_awaited_once_with(
        DEVICE_NUMBER,
        "WeLockTEST",
        7,
        80,
        3600,
        123456,
        STATUS_FRAME.hex(),
        variant="v2",
    )
    text = str(recent_trace())
    assert SYNC_COMMAND.hex() not in text.lower()
    assert ADDRESS not in text and DEVICE_NUMBER not in text
    assert "123456" not in text and "3600" not in text
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["capabilities"]["cloud_time_sync"] is True
    assert diagnostics["capabilities"]["time_sync_allowed"] is True
    assert diagnostics["time_sync"] == result
    serialized = json.dumps(diagnostics, default=str)
    assert DEVICE_NUMBER not in serialized and SYNC_COMMAND.hex() not in serialized


@pytest.mark.parametrize(
    ("status", "ack_family", "ack_code", "ack_mapped"),
    [
        (TIME_SYNC_FAILED, "55 39", 0, True),
        (TIME_SYNC_UNCONFIRMED, "55 30", 7, False),
        (TIME_SYNC_UNKNOWN, None, None, None),
    ],
)
async def test_service_reports_non_confirmed_outcomes_without_upgrading_them(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    status: str,
    ack_family: str | None,
    ack_code: int | None,
    ack_mapped: bool | None,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    outcome = {
        "status": status,
        "ack_family": ack_family,
        "ack_code": ack_code,
        "ack_mapped": ack_mapped,
    }
    with (
        _patch_fresh(),
        patch(SYNC_API, return_value=SYNC_COMMAND),
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record, outcome=outcome)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, return_value=3600),
    ):
        result = await _call_sync(hass, _device_id(hass), admin)
    assert result["status"] == status
    assert result["ack_family"] == ack_family
    assert result["ack_code"] == ack_code
    assert result["ack_mapped"] == ack_mapped
    assert result["command_written"] is True
    assert record["command"] == SYNC_COMMAND


async def test_service_falls_back_to_the_random_factor_data_field(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    state = BatteryResponse(
        random_factor=7,
        battery=80,
        status_frame=None,
        random_factor_data=STATUS_FRAME.hex(),
    )
    with (
        _patch_fresh(),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record, state=state)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, return_value=3600),
    ):
        result = await _call_sync(hass, _device_id(hass), admin)
    assert result["status"] == TIME_SYNC_CONFIRMED
    cloud.assert_awaited_once_with(
        DEVICE_NUMBER,
        "WeLockTEST",
        7,
        80,
        3600,
        123456,
        STATUS_FRAME.hex(),
        variant="v2",
    )


async def test_sync_time_is_admin_only_and_requires_a_loaded_selected_device(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    regular = MockUser().add_to_hass(hass)
    assert hass.services.supports_response(DOMAIN, "sync_time") is SupportsResponse.OPTIONAL
    with (
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange({})) as exchange,
    ):
        with pytest.raises(Unauthorized):
            await _call_sync(hass, _device_id(hass), regular)
        with pytest.raises(ServiceValidationError):
            await _call_sync(hass, "no-such-device", admin)
    cloud.assert_not_called()
    exchange.assert_not_called()


@pytest.mark.parametrize("model", ["TOUCAEBL51", "SBR00PRO09", "TouchEBL41"])
async def test_unverified_models_refuse_time_sync_without_cloud_or_ble(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    model: str,
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_MODEL: model}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED
    coordinator = config_entry.runtime_data
    admin = _admin(hass)
    with (
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange({})) as exchange,
    ):
        with pytest.raises(HomeAssistantError):
            await _call_sync(hass, _device_id(hass), admin)
    assert coordinator.time_sync_supported is False
    cloud.assert_not_called()
    exchange.assert_not_called()


async def test_invalid_zone_fails_closed_before_advertisement_or_cloud(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    with (
        patch(FRESH_INFO, side_effect=AssertionError("must not read advertisements")),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange({})) as exchange,
    ):
        for zone in ("   ", "Mars/Olympus", "../Europe/Berlin", "Europe/Berlin\x00"):
            with pytest.raises(HomeAssistantError):
                await _call_sync(hass, _device_id(hass), admin, zone)
        # The schema rejects an empty zone before the service handler runs.
        with pytest.raises(vol.Invalid):
            await _call_sync(hass, _device_id(hass), admin, "")
    cloud.assert_not_called()
    exchange.assert_not_called()


async def test_busy_lock_refuses_time_sync(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    admin = _admin(hass)
    await coordinator._ble_lock.acquire()
    try:
        with (
            patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
            patch(SYNC_EXCHANGE, side_effect=_fake_exchange({})) as exchange,
            pytest.raises(HomeAssistantError),
        ):
            await _call_sync(hass, _device_id(hass), admin)
    finally:
        coordinator._ble_lock.release()
    cloud.assert_not_called()
    exchange.assert_not_called()


@pytest.mark.parametrize(
    ("manufacturer_data", "fresh"),
    [
        ({0x4147: bytes((24, 1, 2))}, False),  # advertisement predates the request
        (None, True),
        ({}, True),
        ({0x4147: bytes((24,))}, True),  # too short
        ({0x4147: bytes((24, 1, 2)), 0x1234: bytes((24, 1, 2))}, True),
        ({0x1234: bytes((24, 1, 2))}, True),  # company is not AG
        ({0x4147: bytes((19, 1, 2))}, True),  # wrong product type for SECBREBL01
    ],
)
async def test_missing_or_unexpected_fresh_manufacturer_data_refuses_without_write(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    manufacturer_data,
    fresh: bool,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    with (
        _patch_fresh(manufacturer_data, fresh=fresh),
        patch("custom_components.welock_ble.coordinator.FRESH_ADVERTISEMENT_TIMEOUT", 0.02),
        patch("custom_components.welock_ble.coordinator.FRESH_ADVERTISEMENT_POLL", 0.005),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record)) as exchange,
    ):
        with pytest.raises(HomeAssistantError):
            await _call_sync(hass, _device_id(hass), admin)
    cloud.assert_not_called()
    exchange.assert_not_called()
    assert "command" not in record


async def test_undecoded_challenge_is_refused_before_cloud_and_write(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    state = BatteryResponse(random_factor=None, battery=None, status_frame=None)
    with (
        _patch_fresh(),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record, state=state)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, return_value=3600),
    ):
        with pytest.raises(HomeAssistantError):
            await _call_sync(hass, _device_id(hass), admin)
    cloud.assert_not_called()
    assert record["error"] == "WeLockBleError"
    assert "command" not in record


async def test_offset_change_during_the_cloud_request_aborts_before_write(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    with (
        _patch_fresh(),
        patch(SYNC_API, return_value=SYNC_COMMAND) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, side_effect=TimeOffsetChangedError("changed")),
    ):
        with pytest.raises(HomeAssistantError):
            await _call_sync(hass, _device_id(hass), admin)
    cloud.assert_awaited_once()
    assert record["error"] == "TimeOffsetChangedError"
    assert "command" not in record


@pytest.mark.parametrize("error", [LockUnavailable("refused"), CannotConnect("offline")])
async def test_cloud_failure_is_mapped_and_never_written_or_retried(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    error: Exception,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    with (
        _patch_fresh(),
        patch(SYNC_API, side_effect=error) as cloud,
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, return_value=3600),
    ):
        with pytest.raises(HomeAssistantError):
            await _call_sync(hass, _device_id(hass), admin)
    cloud.assert_awaited_once()
    assert record["exchange_calls"] == 1
    assert record["error"] == type(error).__name__
    assert "command" not in record


async def test_unexpected_cloud_error_is_not_hidden(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    await _setup(hass, config_entry)
    admin = _admin(hass)
    record: dict = {}
    with (
        _patch_fresh(),
        patch(SYNC_API, side_effect=RuntimeError("boom")),
        patch(SYNC_EXCHANGE, side_effect=_fake_exchange(record)),
        patch(BUILD_VALUES, return_value=TIME_VALUES),
        patch(CHECK_OFFSET, return_value=3600),
    ):
        with pytest.raises(RuntimeError):
            await _call_sync(hass, _device_id(hass), admin)
    assert record["error"] == "RuntimeError"
