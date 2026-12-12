"""Battery values and freshness are based only on usable local readings."""

from __future__ import annotations

import time
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.welock_ble.ble import WeLockBleError
from custom_components.welock_ble.const import CONF_MODEL
from custom_components.welock_ble.coordinator import BATTERY_RETRY_INTERVAL
from custom_components.welock_ble.protocol import BatteryResponse

from .conftest import FakeLock
from .test_integration import _entity_id, _setup, _unlock


async def test_scheduled_reads_preserve_last_usable_value_and_time(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    battery_id = _entity_id(hass, "sensor", "battery")
    time_id = _entity_id(hass, "sensor", "battery_last_read")
    assert hass.states.get(battery_id).state == "unknown"
    assert hass.states.get(battery_id).attributes["source"] is None
    assert hass.states.get(time_id).state == "unknown"

    coordinator._next_battery_read = 0
    await coordinator.async_refresh()
    stamp = coordinator.battery_last_read
    assert stamp is not None and stamp.utcoffset() is not None
    assert hass.states.get(battery_id).state == "80"
    assert hass.states.get(battery_id).attributes["source"] == "bluetooth"
    assert datetime.fromisoformat(hass.states.get(time_id).state) == stamp.replace(microsecond=0)

    for answer in (
        WeLockBleError("failed"),
        BatteryResponse(random_factor=None, battery=None),
        BatteryResponse(random_factor=7, battery=101),
    ):
        coordinator._next_battery_read = 0
        exchange = (
            AsyncMock(side_effect=answer)
            if isinstance(answer, Exception)
            else AsyncMock(return_value=answer)
        )
        before = time.monotonic()
        with patch("custom_components.welock_ble.coordinator.async_exchange", exchange):
            await coordinator.async_refresh()
        retry = min(BATTERY_RETRY_INTERVAL, coordinator._battery_interval)
        assert before + retry <= coordinator._next_battery_read <= time.monotonic() + retry
        assert coordinator.battery == 80
        assert coordinator.battery_last_read == stamp
        assert hass.states.get(battery_id).state == "80"
        assert datetime.fromisoformat(hass.states.get(time_id).state) == stamp.replace(
            microsecond=0
        )

    fake_lock.battery = 0  # zero is a valid percentage
    coordinator._next_battery_read = 0
    await coordinator.async_refresh()
    assert coordinator.battery == 0
    assert coordinator.battery_last_read >= stamp


async def test_successful_unlock_updates_battery_and_timestamp(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await _unlock(hass)
    assert coordinator.battery == 80
    assert coordinator.battery_last_read is not None
    assert hass.states.get(_entity_id(hass, "sensor", "battery")).state == "80"
    assert hass.states.get(_entity_id(hass, "sensor", "battery_last_read")).state != "unknown"


async def test_unlock_read_is_recorded_even_if_cloud_command_fails_and_reload_resets(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    cloud_command.side_effect = WeLockBleError("command failed")
    with pytest.raises(HomeAssistantError):
        await _unlock(hass)
    assert coordinator.battery == 80
    assert coordinator.battery_last_read is not None
    time_id = _entity_id(hass, "sensor", "battery_last_read")
    assert datetime.fromisoformat(hass.states.get(time_id).state) == (
        coordinator.battery_last_read.replace(microsecond=0)
    )

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.runtime_data.battery is None
    assert config_entry.runtime_data.battery_last_read is None
    assert hass.states.get(time_id).state == "unknown"
    assert hass.states.get(_entity_id(hass, "sensor", "battery")).state == "unknown"


async def test_model_specific_frame_and_disabled_polling(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry,
        data={**config_entry.data, CONF_MODEL: "TOUCAEBL51"},
        options={**config_entry.options, "battery_interval": 0},
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data
    coordinator._next_battery_read = 0
    with patch(
        "custom_components.welock_ble.coordinator.async_exchange", new_callable=AsyncMock
    ) as exchange:
        await coordinator.async_refresh()
    exchange.assert_not_called()
    assert coordinator.battery_last_read is None

    frame = bytes((0x55, 0x30, 60)) + bytes(16)
    assert coordinator._record_battery(BatteryResponse(None, None, status_frame=frame))
    assert coordinator.battery == 60
    stamp = coordinator.battery_last_read
    invalid = bytes((0x55, 0x30, 101)) + bytes(16)
    assert not coordinator._record_battery(BatteryResponse(None, None, status_frame=invalid))
    assert coordinator.battery == 60 and coordinator.battery_last_read == stamp
