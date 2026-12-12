"""Access history logic and cloud validation without Home Assistant or network."""

from __future__ import annotations

import asyncio
import copy
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock

for mod in [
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
    "homeassistant.exceptions",
    "voluptuous",
    "bleak",
    "bleak.exc",
    "bleak_retry_connector",
]:
    sys.modules.setdefault(mod, MagicMock())

from custom_components.welock_ble.access_history import LIMIT, AccessHistory
from custom_components.welock_ble.api import WeLockApiClient, WeLockApiError, parse_access_records


class Store:
    def __init__(self) -> None:
        self.data = None

    async def async_save(self, data):
        self.data = copy.deepcopy(data)

    async def async_load(self):
        return copy.deepcopy(self.data)

    async def async_remove(self):
        self.data = None


def records(*ids):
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


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.history = AccessHistory(MagicMock(), "entry")
        self.store = Store()
        self.history._store = self.store

    async def test_baseline_dedupe_restart_and_failure(self):
        history = self.history
        self.assertEqual(await history.async_accept(1, records(3, 2)), [])
        self.assertEqual(
            [x.record_id for x in await history.async_accept(1, records(4, 3, 2))], ["i:4"]
        )
        self.assertEqual(await history.async_accept(1, records(4, 3, 2)), [])
        await history.async_failure(WeLockApiError("private"))
        self.assertEqual(history.error, "WeLockApiError")
        self.assertNotIn("secret", str(self.store.data))
        self.assertNotIn("private", str({"error": history.error}))
        restored = AccessHistory(MagicMock(), "entry")
        restored._store = self.store
        await restored.async_load()
        self.assertEqual(
            [x.record_id for x in await restored.async_accept(1, records(5, 4))], ["i:5"]
        )
        self.assertIsNone(restored.error)

    async def test_gap_duplicate_missing_id_and_older_pages_never_emit(self):
        history = self.history
        await history.async_accept(1, records(3, 2))
        self.assertEqual(await history.async_accept(1, records(8, 7)), [])
        self.assertEqual(await history.async_accept(2, records(100, 8)), [])
        self.assertEqual(await history.async_accept(1, records(9, 8, 8)), [])
        self.assertEqual(await history.async_accept(1, records(10, None)), [])
        self.assertEqual(await history.async_accept(1, records(11, 10)), [])
        self.assertEqual(
            [x.record_id for x in await history.async_accept(1, records(12, 11))], ["i:12"]
        )

    async def test_bounded_pages_and_identity_without_false_content_dedupe(self):
        history = self.history
        await history.async_accept(1, records(*range(50)))
        await history.async_accept(2, records(*range(50, 100)))
        await history.async_accept(3, records(*range(100, 150)))
        self.assertLessEqual(sum(map(len, history.pages.values())), LIMIT)
        await history.async_accept(1, records(None, None))
        self.assertEqual(len(history.records), 2)
        await history.async_accept(2, records(5, 5))
        self.assertEqual(len(history.records), 3)

    async def test_typed_ids_are_not_assumed_equal(self):
        await self.history.async_accept(1, records(1))
        self.assertEqual(await self.history.async_accept(1, records("1")), [])
        self.assertEqual(len(self.history.records), 1)
        self.assertEqual(self.history.records[0].record_id, "s:1")

    async def test_previously_fetched_older_ids_do_not_emit(self):
        await self.history.async_accept(1, records(3, 2))
        await self.history.async_accept(2, records(8, 1))
        self.assertEqual(await self.history.async_accept(1, records(8, 3, 2)), [])

    async def test_empty_baseline_can_detect_a_new_entry(self):
        await self.history.async_accept(1, [])
        self.assertEqual(len(await self.history.async_accept(1, records(1))), 1)

    async def test_client_page_and_response_validation(self):
        client = WeLockApiClient("u", "p", None)
        client._authorized = AsyncMock(return_value={"bad": "data"})
        with self.assertRaises(WeLockApiError):
            await client.async_get_access_log("x")
        for page, size in [(0, 20), (1001, 20), (1, 0), (1, 101), (True, 20)]:
            with self.assertRaises(WeLockApiError):
                await client.async_get_access_log("x", page, size)
        client._authorized = AsyncMock(return_value=[{}])
        with self.assertRaises(WeLockApiError):
            await client.async_get_access_log("x")
        client._authorized = AsyncMock(
            return_value=[{"id": 1, "operatingState": 1, "unlockResult": 9}]
        )
        result = await client.async_get_access_log("x", 2, 10)
        self.assertEqual(result[0].method, "local")
        self.assertEqual(result[0].method_detail, "fingerprint")
        self.assertIsNone(result[0].success)
        self.assertEqual(client._authorized.await_args.args[1]["pageNo"], "2")

    async def test_invalid_result_and_state_are_not_guessed(self):
        for value in (True, False, 1.5, 2):
            record = parse_access_records([{"operatingState": value, "unlockResult": value}])[0]
            self.assertIsNone(record.success)
            self.assertIsNone(record.method_detail)

    async def test_authorized_calls_do_not_interleave_tokens(self):
        client = WeLockApiClient("u", "p", None)
        seen = []
        count = 0

        async def auth():
            nonlocal count
            count += 1
            client._access_token = str(count)
            await asyncio.sleep(0)

        async def post(path, form, token):
            await asyncio.sleep(0)
            seen.append((path, token))
            return 200, {"code": 0, "data": []}

        client._authenticate_unlocked = auth
        client._post = post
        await asyncio.gather(client._authorized("first", {}), client._authorized("second", {}))
        self.assertEqual(seen, [("first", "1"), ("second", "2")])
        self.assertIsNone(client._access_token)
