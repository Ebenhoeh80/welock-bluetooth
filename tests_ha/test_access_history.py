"""On-demand history service, event and error flow in Home Assistant (fake cloud)."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.welock_ble.api import CannotConnect, parse_access_records
from custom_components.welock_ble.const import DOMAIN

from .conftest import FakeLock
from .test_integration import _entity_id, _setup

ACCESS_LOG = "custom_components.welock_ble.api.WeLockApiClient.async_get_access_log"


def _records(*ids):
    return parse_access_records(
        [
            {
                "id": i,
                "unlockingTime": "2026-01-01",
                "operatingState": 1,
                "unlockResult": 1,
                "nickName": "private",
                "mobile": "secret",
            }
            for i in ids
        ]
    )


async def test_events_baseline_race_reload_and_errors(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    sensor = _entity_id(hass, "sensor", "last_access")
    er.async_get(hass).async_update_entity(sensor, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data
    events = []
    hass.bus.async_listen(f"{DOMAIN}_access", events.append)
    with patch(ACCESS_LOG, return_value=_records(2, 1)):
        await hass.services.async_call(DOMAIN, "fetch_access_log", {}, blocking=True)
    await hass.async_block_till_done()
    assert not events
    with patch(ACCESS_LOG, return_value=_records(3, 2, 1)):
        await asyncio.gather(*(coordinator.async_fetch_access_log(20) for _ in range(2)))
    await hass.async_block_till_done()
    assert len(events) == 1
    assert events[0].data["source"] == "cloud_access_log"
    assert events[0].data["method_detail"] == "fingerprint"
    assert "private" not in str(events[0].data) and "secret" not in str(events[0].data)
    success = hass.states.get(sensor).attributes["last_success"]
    with (
        patch(ACCESS_LOG, side_effect=CannotConnect("safe error")),
        pytest.raises(HomeAssistantError),
    ):
        await coordinator.async_fetch_access_log(20)
    await hass.async_block_till_done()
    state = hass.states.get(sensor)
    assert state.attributes["last_error"] == "CannotConnect"
    assert state.attributes["last_success"] == success
    assert state.attributes["records"][0]["user"] == "private"
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.runtime_data.access_history.error == "CannotConnect"
    with patch(ACCESS_LOG, return_value=_records(3, 2, 1)):
        await config_entry.runtime_data.async_fetch_access_log(20)
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_device_selection_page_and_bad_selection(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    entity = er.async_get(hass).async_get(_entity_id(hass, "lock", "lock"))
    assert entity is not None and entity.device_id is not None
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device is not None
    with patch(ACCESS_LOG, return_value=_records(1)) as api:
        await hass.services.async_call(
            DOMAIN,
            "fetch_access_log",
            {"device_id": device.id, "page_no": 2, "page_size": 5},
            blocking=True,
        )
        api.assert_awaited_once_with(coordinator.device_number, page_no=2, page_size=5)
    assert coordinator.access_history.baseline is None
    with patch(ACCESS_LOG) as api, pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "fetch_access_log", {"device_id": "invalid"}, blocking=True
        )
    api.assert_not_called()


async def test_selected_lock_only_and_legacy_all_locks(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    first = await _setup(hass, config_entry)
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="C4:43:4A:03:42:AA",
        title="Other lock",
        data={**config_entry.data, "address": "C4:43:4A:03:42:AA", "device_number": "other"},
    )
    second = await _setup(hass, second_entry)
    # Use the first entry's own entity rather than relying on registry iteration order.
    entity = next(
        item
        for item in er.async_get(hass).entities.values()
        if item.config_entry_id == config_entry.entry_id and item.domain == "lock"
    )
    with patch(ACCESS_LOG, return_value=[]) as api:
        await hass.services.async_call(
            DOMAIN, "fetch_access_log", {"device_id": entity.device_id}, blocking=True
        )
        api.assert_awaited_once_with(first.device_number, page_no=1, page_size=20)
    with patch(ACCESS_LOG, return_value=[]) as api:
        await hass.services.async_call(DOMAIN, "fetch_access_log", {}, blocking=True)
        assert {call.args[0] for call in api.await_args_list} == {
            first.device_number,
            second.device_number,
        }
