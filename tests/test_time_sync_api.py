"""Mocked API tests for time sync. No live network or Bluetooth."""

from __future__ import annotations

import asyncio
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock

for mod in (
    "homeassistant",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.service",
    "homeassistant.helpers.storage",
    "homeassistant.helpers.update_coordinator",
    "homeassistant.components",
    "homeassistant.components.bluetooth",
    "homeassistant.components.diagnostics",
    "homeassistant.exceptions",
    "voluptuous",
    "bleak",
    "bleak.exc",
    "bleak_retry_connector",
):
    sys.modules.setdefault(mod, MagicMock())

import aiohttp  # noqa: E402

from custom_components.welock_ble.api import WeLockApiClient  # noqa: E402
from custom_components.welock_ble.const import (  # noqa: E402
    ENDPOINT_SYNC_TIME_V1,
    ENDPOINT_SYNC_TIME_V2,
)


class SyncTimeApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session = MagicMock(spec=aiohttp.ClientSession)
        self.client = WeLockApiClient("owner@example.invalid", "secret", self.session)

    def test_v1_and_v2_select_the_documented_endpoint(self) -> None:
        async def run() -> None:
            async def authorized_response(endpoint: str, form: dict) -> dict:
                return {"command": "553901"}

            self.client._authorized = AsyncMock(side_effect=authorized_response)

            await self.client.async_request_sync_time_command(
                "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v1"
            )
            v1_call = self.client._authorized.await_args
            self.assertEqual(v1_call.args[0], ENDPOINT_SYNC_TIME_V1)

            await self.client.async_request_sync_time_command(
                "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v2"
            )
            v2_call = self.client._authorized.await_args
            self.assertEqual(v2_call.args[0], ENDPOINT_SYNC_TIME_V2)

        asyncio.run(run())

    def test_unknown_variant_is_rejected_before_authorized_request(self) -> None:
        async def run() -> None:
            self.client._authorized = AsyncMock()
            with self.assertRaises(ValueError):
                await self.client.async_request_sync_time_command(
                    "22231059", "WeLockTEST", 7, 80, 3600, 123456, variant="v3"
                )
            self.client._authorized.assert_not_awaited()

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
