"""The integration running inside a real Home Assistant core (CI only)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.welock_ble.const import (
    CONF_EXPERIMENTAL_UNLOCK,
    CONF_MODEL,
    DOMAIN,
)
from custom_components.welock_ble.coordinator import WeLockCoordinator
from custom_components.welock_ble.diagnostics import async_get_config_entry_diagnostics

from .conftest import ADDRESS, CLOUD_COMMAND, DEVICE_NUMBER, STORED_COMMAND, FakeLock


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> WeLockCoordinator:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry.runtime_data


def _entity_id(hass: HomeAssistant, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{ADDRESS}_{key}")
    assert entity_id is not None, f"no {domain} entity for {key}"
    return entity_id


async def _unlock(hass: HomeAssistant, settle: bool = True) -> None:
    """Unlock through the lock entity; ``settle`` waits for background work (teardown, relock)."""
    await hass.services.async_call(
        "lock", "unlock", {"entity_id": _entity_id(hass, "lock", "lock")}, blocking=True
    )
    if settle:
        await hass.async_block_till_done()


async def test_setup_creates_all_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    await _setup(hass, config_entry)
    for domain, key in (
        ("lock", "lock"),
        ("switch", "offline_unlock"),
        ("event", "unlock"),
        ("binary_sensor", "reachable"),
        ("sensor", "battery"),
        ("sensor", "rssi"),
        ("sensor", "learned_commands"),
        ("sensor", "last_access"),
        ("sensor", "unlocks_cloud"),
        ("sensor", "unlocks_offline"),
        ("sensor", "last_unlock"),
        ("sensor", "connection_quality"),
    ):
        assert _entity_id(hass, domain, key)
    assert hass.states.get(_entity_id(hass, "lock", "lock")).state == "locked"
    assert hass.states.get(_entity_id(hass, "binary_sensor", "reachable")).state == "on"


async def test_secbrebl01_unlock_remains_supported(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
) -> None:
    """The verified model keeps unlock enabled."""
    coordinator = await _setup(hass, config_entry)
    assert coordinator.unlock_supported
    assert hass.states.get(_entity_id(hass, "lock", "lock")).state == "locked"


async def test_unlock_through_the_cloud_is_recorded_and_learned(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await coordinator.async_set_local_unlock(True)  # commands are learned only while it is on
    await _unlock(hass, settle=False)

    # Reported as soon as the lock confirms; the connection is still being closed.
    assert hass.states.get(_entity_id(hass, "lock", "lock")).state == "unlocked"
    await hass.async_block_till_done()
    assert fake_lock.commands_written == [CLOUD_COMMAND]
    cloud = coordinator.stats.paths["cloud"]
    assert (cloud.attempts, cloud.confirmed, cloud.failed) == (1, 1, 0)
    assert coordinator.cache.get(7) == CLOUD_COMMAND  # learned from the cloud's answer
    # The teardown time is added after the connection has been closed in the background.
    assert coordinator.stats.latest.teardown_ms == 30


async def test_toucaebl51_unlock_is_disabled_fail_closed(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    """TOUCAEBL51 remains read-only until unlock is proven on hardware."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_MODEL: "TOUCAEBL51"}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator: WeLockCoordinator = config_entry.runtime_data

    assert not coordinator.unlock_supported
    assert not coordinator.offline_unlock_supported
    assert hass.states.get(_entity_id(hass, "lock", "lock")).state == "unavailable"

    with pytest.raises(HomeAssistantError):
        await coordinator.async_unlock()

    cloud_command.assert_not_called()
    assert not fake_lock.status_requests
    assert not fake_lock.commands_written


async def test_toucaebl51_experimental_opt_in_unlocks_via_app_status(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    """An explicit opt-in enables the app-derived cloud+BLE path without a cache."""
    fake_lock.random_factor = 42
    fake_lock.battery = 90
    fake_lock.random_factor_data = "5500110000002a005a"
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry,
        data={**config_entry.data, CONF_MODEL: "TOUCAEBL51"},
        options={**config_entry.options, CONF_EXPERIMENTAL_UNLOCK: True},
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator: WeLockCoordinator = config_entry.runtime_data

    assert coordinator.unlock_supported
    assert not coordinator.offline_unlock_supported
    await _unlock(hass)

    assert fake_lock.status_requests == ["app"]
    assert fake_lock.commands_written == [CLOUD_COMMAND]
    cloud_command.assert_called_once()
    assert cloud_command.call_args.kwargs["random_factor_data"] == fake_lock.random_factor_data
    assert cloud_command.call_args.kwargs["require_random_factor_data"] is True


async def test_a_failed_teardown_handoff_does_not_leave_the_lock_busy(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    """If the background task cannot be scheduled, the lock slot must be released."""
    coordinator = await _setup(hass, config_entry)
    with (
        patch.object(hass, "async_create_background_task", side_effect=RuntimeError("shutdown")),
        pytest.raises(RuntimeError),
    ):
        await _unlock(hass, settle=False)
    assert not coordinator._ble_lock.locked()


async def test_offline_switch_uses_the_stored_command_without_the_cloud(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await coordinator.cache.async_put(7, STORED_COMMAND)

    with patch.object(hass.config_entries, "async_reload") as reload:
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": _entity_id(hass, "switch", "offline_unlock")},
            blocking=True,
        )
        await hass.async_block_till_done()
    reload.assert_not_called()  # the switch applies live, without reloading the entry
    assert config_entry.options["local_unlock"] is True

    await _unlock(hass)
    assert fake_lock.commands_written == [STORED_COMMAND]
    cloud_command.assert_not_called()
    offline = coordinator.stats.paths["offline"]
    assert (offline.attempts, offline.confirmed) == (1, 1)


async def test_switch_off_ignores_the_stored_command(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await coordinator.cache.async_put(7, STORED_COMMAND)
    await _unlock(hass)
    assert fake_lock.commands_written == [CLOUD_COMMAND]
    cloud_command.assert_called_once()
    assert coordinator.cache.get(7) == STORED_COMMAND  # the cloud answer is not learned


async def test_a_second_unlock_is_held_back_for_a_moment(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    await _setup(hass, config_entry)
    await _unlock(hass)
    with pytest.raises(HomeAssistantError):
        await _unlock(hass)
    assert len(fake_lock.commands_written) == 1


async def test_a_failed_connection_is_reported_and_counted(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    fake_lock.fail_to_connect = True
    with pytest.raises(HomeAssistantError):
        await _unlock(hass)
    assert hass.states.get(_entity_id(hass, "lock", "lock")).state == "locked"
    none = coordinator.stats.paths["none"]
    assert (none.attempts, none.failed) == (1, 1)


async def test_low_battery_raises_a_repairs_issue(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    await _setup(hass, config_entry)
    fake_lock.battery = 10
    await _unlock(hass)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"battery_low_{config_entry.entry_id}")
    assert issue is not None
    assert issue.translation_key == "battery_low"
    assert issue.is_fixable is False


async def test_repairs_issue_is_cleared_on_unload(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    await _setup(hass, config_entry)
    fake_lock.battery = 10
    await _unlock(hass)
    issue_id = f"battery_low_{config_entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_clear_commands_forgets_the_table(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await coordinator.async_set_local_unlock(True)  # commands are learned only while it is on
    await _unlock(hass)
    assert coordinator.cache.count == 1
    await hass.services.async_call(DOMAIN, "clear_commands", {}, blocking=True)
    assert coordinator.cache.count == 0


async def test_import_commands_adds_a_table_for_the_matching_lock(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    name = "welock-test-table.json"
    table = {
        "device_number": DEVICE_NUMBER,
        "table": {"1": "U1IMPORTEDCMD01", "2": "U1IMPORTEDCMD02"},
    }
    path = Path(hass.config.path(name))
    await hass.async_add_executor_job(path.write_text, json.dumps(table), "utf-8")
    try:
        result = await hass.services.async_call(
            DOMAIN, "import_commands", {"path": name}, blocking=True, return_response=True
        )
    finally:
        await hass.async_add_executor_job(path.unlink)
    assert result["added"] == 2
    assert coordinator.cache.count == 2


async def test_import_commands_refuses_a_table_of_another_lock(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    coordinator = await _setup(hass, config_entry)
    name = "welock-other-table.json"
    table = {"device_number": "99999999", "table": {"1": "U1IMPORTEDCMD01"}}
    path = Path(hass.config.path(name))
    await hass.async_add_executor_job(path.write_text, json.dumps(table), "utf-8")
    try:
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, "import_commands", {"path": name}, blocking=True, return_response=True
            )
    finally:
        await hass.async_add_executor_job(path.unlink)
    assert coordinator.cache.count == 0


async def test_diagnostics_contain_no_secrets_or_commands(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, title="WeLockTEST")  # the module name
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    await _unlock(hass)
    # The title shows the lock number after setup; it must be part of what is searched for.
    assert DEVICE_NUMBER in config_entry.title
    text = json.dumps(await async_get_config_entry_diagnostics(hass, config_entry), default=str)
    identifiers = (
        "secret-password",
        "user@example.com",
        ADDRESS,
        ADDRESS.lower(),
        ADDRESS.replace(":", ""),
        ADDRESS.replace(":", "-"),
        DEVICE_NUMBER,
        config_entry.title,
        "WeLockTEST",
        "WeLockTest",
        config_entry.entry_id,
        CLOUD_COMMAND.decode(),
        CLOUD_COMMAND.hex(),
    )
    for identifier in identifiers:
        assert identifier not in text, identifier


async def test_diagnostics_export_only_the_allowlisted_state(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    coordinator = await _setup(hass, config_entry)
    await _unlock(hass)
    coordinator.data = {**coordinator.data, "address": ADDRESS, "future_field": DEVICE_NUMBER}
    result = await async_get_config_entry_diagnostics(hass, config_entry)
    assert set(result["state"]) <= {"present", "rssi", "battery"}
    assert DEVICE_NUMBER not in json.dumps(result, default=str)
    assert result["entry"]["title"] == "**REDACTED**"
    assert result["entry"]["unique_id"] == "**REDACTED**"
    # the challenge value of an attempt is not exported either
    assert all("random_factor" not in a for a in result["offline_unlock"]["statistics"]["history"])
    figures = result["offline_unlock"]["key_figures"]
    assert figures["unlock_attempts"] == 1 and figures["unlock_successes"] == 1
    assert figures["success_rate"] == 1.0 and figures["connect_ms_max"] is not None


async def test_entry_unloads_cleanly_after_an_unlock(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_lock: FakeLock,
    cloud_command: MagicMock,
) -> None:
    await _setup(hass, config_entry)
    await _unlock(hass)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_a_title_made_of_the_module_name_shows_the_lock_number(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, title="WeLockTEST")  # the module name
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.title == "WeLock (22231059)"
    # nothing else moved: same unique id, entities still found by it
    assert config_entry.unique_id == ADDRESS
    _entity_id(hass, "lock", "lock")


async def test_a_title_chosen_by_the_user_stays(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, title="Haustür")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.title == "Haustür"


def test_the_generated_titles_are_recognised() -> None:
    from custom_components.welock_ble.identity import is_generated_title, lock_title

    assert lock_title("22231059") == "WeLock (22231059)"
    for title in ("WeLockFMHAE", "WeLock", "WeLock (22231059)"):
        assert is_generated_title(title, "WeLockFMHAE")
    for title in ("Haustür", "WeLock Keller", "my WeLock (1)", ""):
        assert not is_generated_title(title, "WeLockFMHAE")
