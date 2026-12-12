"""Read-only permission service and client tests; all cloud traffic is faked."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.core import Context, HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser

from custom_components.welock_ble.api import InvalidAuth, WeLockApiError, WeLockPermission
from custom_components.welock_ble.const import CONF_ADDRESS, CONF_DEVICE_NUMBER, DOMAIN

from .conftest import DEVICE_NUMBER, FakeLock
from .test_api_client import ENDPOINT_AUTH, LOGIN_OK, FakeResponse, _client
from .test_integration import _entity_id, _setup

ENDPOINT = "/device/PermissionList"
FETCH = "custom_components.welock_ble.api.WeLockApiClient.async_get_permissions"


async def test_client_uses_only_the_selected_device_and_drops_other_fields() -> None:
    client, session = _client(
        {
            ENDPOINT_AUTH: FakeResponse(payload=LOGIN_OK),
            ENDPOINT: FakeResponse(
                payload={
                    "code": 0,
                    "data": [
                        {
                            "account": "alice@example.test",
                            "roleID": 9,
                            "access_token": "secret",
                            "password": "hidden",
                            "mobile": "private",
                        }
                    ],
                }
            ),
        }
    )
    result = await client.async_get_permissions("123")
    assert result == [WeLockPermission(None, "alice@example.test", 9, None, None)]
    assert session.requests[1][0].endswith(ENDPOINT)
    assert session.requests[1][1] == {"deviceNumber": "123"}
    assert "authenticated=False" in repr(client)
    with pytest.raises(WeLockApiError):
        await client.async_get_permissions(" ")


def _device_id(hass: HomeAssistant) -> str:
    entity = er.async_get(hass).async_get(_entity_id(hass, "lock", "lock"))
    assert entity and entity.device_id
    return entity.device_id


async def test_service_is_admin_only_scoped_and_transient(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    with (
        patch(FETCH, return_value=[WeLockPermission("Alice", None, 2, None, None)]) as fetch,
        patch("custom_components.welock_ble.api.WeLockApiClient.async_authenticate") as login,
    ):
        await _setup(hass, config_entry)
        fetch.assert_not_called()
        login.assert_not_called()
        selected = _device_id(hass)
        admin = MockUser(is_owner=True).add_to_hass(hass)
        regular = MockUser().add_to_hass(hass)
        assert hass.services.supports_response(DOMAIN, "fetch_permissions") is SupportsResponse.ONLY
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                "fetch_permissions",
                {"device_id": selected},
                blocking=True,
                return_response=True,
                context=Context(user_id=regular.id),
            )
        fetch.assert_not_called()
        before = {state.entity_id: state.as_dict() for state in hass.states.async_all()}
        result = await hass.services.async_call(
            DOMAIN,
            "fetch_permissions",
            {"device_id": selected},
            blocking=True,
            return_response=True,
            context=Context(user_id=admin.id),
        )
        fetch.assert_awaited_once_with(DEVICE_NUMBER)
        assert result == {
            "cloud_permissions": [
                {
                    "nickname": "Alice",
                    "account": None,
                    "role_id": 2,
                    "begin_time": None,
                    "end_time": None,
                }
            ],
            "local_profiles": None,
        }
        assert {state.entity_id: state.as_dict() for state in hass.states.async_all()} == before


async def test_bad_or_foreign_device_never_triggers_a_cloud_request(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    await _setup(hass, config_entry)
    admin = MockUser(is_owner=True).add_to_hass(hass)
    foreign = dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id, identifiers={("other", "device")}
    )
    with patch(FETCH) as fetch:
        for selected in ("missing", foreign.id):
            with pytest.raises(ServiceValidationError):
                await hass.services.async_call(
                    DOMAIN,
                    "fetch_permissions",
                    {"device_id": selected},
                    blocking=True,
                    return_response=True,
                    context=Context(user_id=admin.id),
                )
        fetch.assert_not_called()


async def test_device_scope_with_two_configured_locks(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    await _setup(hass, config_entry)
    first_id = _device_id(hass)
    second = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="AA:BB:CC:DD:EE:02",
        title="Second",
        data={**config_entry.data, CONF_ADDRESS: "AA:BB:CC:DD:EE:02", CONF_DEVICE_NUMBER: "other"},
        options=config_entry.options,
    )
    await _setup(hass, second)
    admin = MockUser(is_owner=True).add_to_hass(hass)
    with patch(FETCH, return_value=[]) as fetch:
        result = await hass.services.async_call(
            DOMAIN,
            "fetch_permissions",
            {"device_id": first_id},
            blocking=True,
            return_response=True,
            context=Context(user_id=admin.id),
        )
    fetch.assert_awaited_once_with(DEVICE_NUMBER)
    assert result == {"cloud_permissions": [], "local_profiles": None}


async def test_cloud_failure_does_not_expose_exception_text(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    await _setup(hass, config_entry)
    admin = MockUser(is_owner=True).add_to_hass(hass)
    with (
        patch(FETCH, side_effect=WeLockApiError("secret-cloud-data")),
        pytest.raises(HomeAssistantError) as exc,
    ):
        await hass.services.async_call(
            DOMAIN,
            "fetch_permissions",
            {"device_id": _device_id(hass)},
            blocking=True,
            return_response=True,
            context=Context(user_id=admin.id),
        )
    assert "secret-cloud-data" not in str(exc.value)


async def test_invalid_auth_starts_reauthentication(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_lock: FakeLock
) -> None:
    await _setup(hass, config_entry)
    admin = MockUser(is_owner=True).add_to_hass(hass)
    with (
        patch(FETCH, side_effect=InvalidAuth("sensitive")),
        patch.object(type(config_entry), "async_start_reauth") as reauth,
        pytest.raises(HomeAssistantError) as exc,
    ):
        await hass.services.async_call(
            DOMAIN,
            "fetch_permissions",
            {"device_id": _device_id(hass)},
            blocking=True,
            return_response=True,
            context=Context(user_id=admin.id),
        )
    reauth.assert_called_once_with(hass)
    assert "sensitive" not in str(exc.value)
