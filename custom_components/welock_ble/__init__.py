"""The WeLock Smart Lock integration.

One config entry = one BLE module of a lock. Unlocking follows the WeLock workflow:
BLE status/challenge -> cloud unlock command -> BLE write. The cloud is not polled.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .access_history import AccessHistory
from .api import InvalidAuth, WeLockApiClient, WeLockApiError
from .cache import CommandCache, parse_command_table
from .cloud_client import WeLockCloudAssistClient
from .const import (
    CONF_ADDRESS,
    CONF_BLE_NAME,
    CONF_DEVICE_NUMBER,
    CONF_PASSWORD,
    CONF_USERNAME,
    DEFAULT_ACCESS_LOG_PAGE_SIZE,
    DEFAULT_IMPORT_FILE,
    DOMAIN,
    MAX_IMPORT_FILE_BYTES,
    SERVICE_CLEAR_COMMANDS,
    SERVICE_FETCH_ACCESS_LOG,
    SERVICE_FETCH_PERMISSIONS,
    SERVICE_IMPORT_COMMANDS,
    SERVICE_SYNC_TIME,
)
from .coordinator import WeLockConfigEntry, WeLockCoordinator
from .identity import is_generated_title, lock_title
from .issues import clear_issues
from .stats import UnlockStats

if TYPE_CHECKING:
    from homeassistant.helpers.typing import ConfigType

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.LOCK,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.EVENT,
]

_FETCH_ACCESS_LOG_SCHEMA = vol.Schema(
    {
        vol.Optional("page_size", default=DEFAULT_ACCESS_LOG_PAGE_SIZE): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=100)
        ),
        vol.Optional("page_no", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=1000)),
        vol.Optional("device_id"): vol.All(str, vol.Length(min=1)),
    }
)


_IMPORT_COMMANDS_SCHEMA = vol.Schema(
    {vol.Optional("path", default=DEFAULT_IMPORT_FILE): vol.All(str, vol.Length(min=1, max=255))}
)

_SYNC_TIME_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("time_zone"): vol.All(str, vol.Length(min=1, max=64)),
    }
)


class _PathNotAllowed(Exception):
    """The requested file is not a .json file inside the configuration folder."""


def _read_table_file(config_dir: str, name: str) -> Any:
    """Read and parse a JSON file inside the config folder (runs in the executor)."""
    base = Path(config_dir).resolve()
    file = (base / name).resolve()  # follows symlinks; an absolute name replaces base
    if not file.is_relative_to(base) or file.suffix.lower() != ".json":
        raise _PathNotAllowed
    if file.stat().st_size > MAX_IMPORT_FILE_BYTES:
        raise ValueError("file too large")
    return json.loads(file.read_text(encoding="utf-8"))


async def _async_fetch_access_log(hass: HomeAssistant, call: ServiceCall) -> None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if device_id := call.data.get("device_id"):
        device = dr.async_get(hass).async_get(device_id)
        entries = [
            entry
            for entry in entries
            if device is not None
            and (
                device.config_entry_id == entry.entry_id
                if hasattr(device, "config_entry_id")
                else entry.entry_id in device.config_entries
            )
            and (DOMAIN, entry.runtime_data.address) in device.identifiers
        ]
        if not entries:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="access_wrong_device"
            )
    # Without a device selector the original all-locks behaviour is preserved.
    for entry in entries:
        count = await entry.runtime_data.async_fetch_access_log(
            call.data["page_size"], call.data["page_no"]
        )
        _LOGGER.debug("Fetched %d access-log entries", count)


async def _async_fetch_permissions(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Return a filtered snapshot for exactly one selected, loaded device."""
    device = dr.async_get(hass).async_get(call.data["device_id"])
    matches = [
        entry
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if device is not None
        and entry.entry_id in device.config_entries
        and (DOMAIN, entry.data[CONF_ADDRESS]) in device.identifiers
    ]
    if len(matches) != 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="permissions_device"
        )
    entry = matches[0]
    # A separate client prevents this request from sharing an in-flight token with unlocks.
    api = WeLockApiClient(
        entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD], async_get_clientsession(hass)
    )
    try:
        permissions = await api.async_get_permissions(entry.data[CONF_DEVICE_NUMBER])
    except InvalidAuth:
        entry.async_start_reauth(hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="reauth_required"
        ) from None
    except WeLockApiError:
        # Never pass cloud messages or response contents into logs or service errors.
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="permissions_failed"
        ) from None
    return {
        "cloud_permissions": [asdict(permission) for permission in permissions],
        "local_profiles": None,
    }


async def _async_import_commands(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Import a command table into the cache of the lock it belongs to."""
    try:
        data = await hass.async_add_executor_job(
            _read_table_file, hass.config.config_dir, call.data["path"]
        )
    except _PathNotAllowed as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="import_path_not_allowed"
        ) from err
    except (OSError, ValueError) as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="import_file_unreadable",
            translation_placeholders={"error": type(err).__name__},
        ) from err
    try:
        device_number, table = parse_command_table(data)
    except ValueError as err:
        # The message is fixed text plus counts and challenge numbers, never a command
        # (see parse_command_table and its test), so it may be shown to the user.
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="import_invalid_table",
            translation_placeholders={"error": str(err)},
        ) from err
    # The table belongs to one lock; never import it into another one.
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coordinator = entry.runtime_data
        if coordinator.device_number != device_number:
            continue
        if not coordinator.offline_unlock_supported:
            # App-protocol models (e.g. TOUCAEBL51) always ask the cloud; a stored
            # table would never be used, so a silent "success" would be misleading.
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="import_not_supported"
            )
        result = await coordinator.cache.async_import(table)
        coordinator.async_update_listeners()
        return {
            "added": result.added,
            "unchanged": result.unchanged,
            "conflicts": result.conflicts,
            "known": coordinator.cache.count,
        }
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="import_wrong_lock")


async def _async_sync_time(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Run one explicit administrator-triggered time sync for exactly one lock."""
    device = dr.async_get(hass).async_get(call.data["device_id"])
    matches = [
        entry
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if device is not None
        and device.config_entry_id == entry.entry_id
        and (DOMAIN, entry.data[CONF_ADDRESS]) in device.identifiers
    ]
    if len(matches) != 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="time_sync_wrong_device"
        )
    return await matches[0].runtime_data.async_sync_time(call.data["time_zone"])


async def _async_clear_commands(hass: HomeAssistant, call: ServiceCall) -> None:
    """Forget the stored unlock commands of every configured lock."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coordinator = entry.runtime_data
        await coordinator.cache.async_clear()
        coordinator.async_update_listeners()
        _LOGGER.info("Cleared the stored unlock commands of %s", entry.title)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration-wide services once."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_FETCH_ACCESS_LOG,
        partial(_async_fetch_access_log, hass),
        schema=_FETCH_ACCESS_LOG_SCHEMA,
    )
    # Permission data identifies people and is only returned to an administrator.
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_FETCH_PERMISSIONS,
        partial(_async_fetch_permissions, hass),
        schema=vol.Schema({vol.Required("device_id"): vol.All(str, vol.Length(min=1, max=64))}),
        supports_response=SupportsResponse.ONLY,
    )
    # Both services change the table of stored unlock commands, i.e. credentials for a
    # physical lock. Only administrators may import or wipe them.
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_IMPORT_COMMANDS,
        partial(_async_import_commands, hass),
        schema=_IMPORT_COMMANDS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_CLEAR_COMMANDS,
        partial(_async_clear_commands, hass),
        schema=vol.Schema({}),
    )
    # Time sync writes to a physical lock and asks the cloud for a one-time
    # command; only an administrator may trigger it explicitly.
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_SYNC_TIME,
        partial(_async_sync_time, hass),
        schema=_SYNC_TIME_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WeLockConfigEntry) -> bool:
    """Set up a WeLock lock from a config entry (no cloud login at startup)."""
    _async_heal_title(hass, entry)
    # The coordinator uses the cached-token client for cloud-assisted BLE unlock
    # and on-demand cloud calls. Config flow and permission queries keep the
    # single-login legacy client.
    api = WeLockCloudAssistClient(
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        session=async_get_clientsession(hass),
    )
    cache = CommandCache(hass, entry.entry_id)
    await cache.async_load()
    stats = UnlockStats(hass, entry.entry_id)
    await stats.async_load()
    coordinator = WeLockCoordinator(hass, entry, api, cache, stats)
    await coordinator.access_history.async_load()
    coordinator.access_records = coordinator.access_history.records
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


def _async_heal_title(hass: HomeAssistant, entry: WeLockConfigEntry) -> None:
    """Show the lock number instead of the Bluetooth module name (a title the user chose stays)."""
    title = lock_title(entry.data[CONF_DEVICE_NUMBER])
    if entry.title != title and is_generated_title(entry.title, entry.data[CONF_BLE_NAME]):
        hass.config_entries.async_update_entry(entry, title=title)


async def async_unload_entry(hass: HomeAssistant, entry: WeLockConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # Issues from older versions were created without a config entry link.
        clear_issues(hass, entry.entry_id)
        entry.runtime_data.release_redaction_literals()
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 entries had no lock selection; they must be set up again."""
    if entry.version == 1 or CONF_ADDRESS not in entry.data:
        _LOGGER.error(
            "WeLock entry '%s' was created by an older version without lock selection. "
            "Please delete it and add the integration again",
            entry.title,
        )
        return False
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the command cache, statistics and access history when the entry is deleted."""
    await CommandCache(hass, entry.entry_id).async_clear()
    await UnlockStats(hass, entry.entry_id).async_clear()
    await AccessHistory(hass, entry.entry_id).async_clear()
    clear_issues(hass, entry.entry_id)


async def _async_reload_entry(hass: HomeAssistant, entry: WeLockConfigEntry) -> None:
    """Apply changed options: the offline switch live, anything else by reloading."""
    if entry.runtime_data.apply_options(entry.options):
        return
    await hass.config_entries.async_reload(entry.entry_id)
