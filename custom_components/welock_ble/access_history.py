"""Bounded, on-demand cloud access history; no authentication or polling here."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .api import WeLockAccessRecord, access_records_from_attributes
from .const import DOMAIN

LIMIT = 100


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _valid_page_key(key: object) -> bool:
    return isinstance(key, str) and len(key) <= 4 and key.isdecimal() and 1 <= int(key) <= 1000


def _valid_saved_id(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 130


class AccessHistory:
    """Store snapshots and an ID-only baseline separately from unlock attempts."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry_id}.access_history")
        self.pages: dict[int, list[WeLockAccessRecord]] = {}
        self.baseline: list[str] | None = None
        self.seen: list[str] = []
        self.last_success: str | None = None
        self.last_attempt: str | None = None
        self.error: str | None = None

    @property
    def records(self) -> list[WeLockAccessRecord]:
        """Keep distinct ID-less records; their fields are not a safe identity."""
        result: list[WeLockAccessRecord] = []
        ids: set[str] = set()
        for page in sorted(self.pages):
            for record in self.pages[page]:
                if record.record_id is not None:
                    if record.record_id in ids:
                        continue
                    ids.add(record.record_id)
                result.append(record)
                if len(result) == LIMIT:
                    return result
        return result

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if not isinstance(data, dict):
            return
        self._load_pages(data.get("pages"))
        self._load_metadata(data)

    def _load_pages(self, pages: object) -> None:
        """Restore no more than the maximum number of valid stored records."""
        if not isinstance(pages, dict):
            return
        remaining = LIMIT
        for key, value in list(pages.items())[:LIMIT]:
            if not _valid_page_key(key):
                continue
            page = access_records_from_attributes({"records": value})[:remaining]
            if page:
                self.pages[int(key)] = page
                remaining -= len(page)
            if not remaining:
                break

    def _load_metadata(self, data: dict) -> None:
        baseline = data.get("baseline")
        if isinstance(baseline, list) and all(_valid_saved_id(x) for x in baseline):
            self.baseline = baseline[:LIMIT]
        seen = data.get("seen")
        if isinstance(seen, list):
            self.seen = [x for x in seen if _valid_saved_id(x)][:LIMIT]
        for key in ("last_success", "last_attempt", "error"):
            value = data.get(key)
            if isinstance(value, str) and len(value) <= 64:
                setattr(self, key, value)

    async def _save(self) -> None:
        await self._store.async_save(
            {
                "pages": {
                    str(page): [asdict(r) for r in records] for page, records in self.pages.items()
                },
                "baseline": self.baseline,
                "seen": self.seen,
                "last_success": self.last_success,
                "last_attempt": self.last_attempt,
                "error": self.error,
            }
        )

    async def async_failure(self, error: Exception) -> None:
        self.last_attempt = _now()
        self.error = type(error).__name__
        await self._save()

    def _novel_prefix(
        self, records: list[WeLockAccessRecord], current: list[str]
    ) -> list[WeLockAccessRecord]:
        if self.baseline is None:
            return []
        if not self.baseline:
            return [record for record in records if record.record_id not in self.seen]
        anchor = next((i for i, item in enumerate(current) if item in self.baseline), None)
        if anchor is None:
            return []
        return [record for record in records[:anchor] if record.record_id not in self.seen]

    def _first_page_events(self, records: list[WeLockAccessRecord]) -> list[WeLockAccessRecord]:
        """Identify new entries only when the previous page has a reliable anchor."""
        ids = [r.record_id for r in records]
        reliable = all(x is not None for x in ids) and len(set(ids)) == len(ids)
        current = [x for x in ids if x is not None]
        new = self._novel_prefix(records, current) if reliable else []
        self.baseline = current if reliable else None
        self.seen = list(dict.fromkeys(current + self.seen))[:LIMIT]
        return new

    def _bound_pages(self) -> None:
        """Limit retained records even after many separate page requests."""
        remaining = LIMIT
        for key in sorted(self.pages):
            self.pages[key] = self.pages[key][:remaining]
            remaining -= len(self.pages[key])
            if not self.pages[key]:
                del self.pages[key]

    async def async_accept(
        self, page: int, records: list[WeLockAccessRecord]
    ) -> list[WeLockAccessRecord]:
        """Save before publishing; only new IDs before an overlapping first-page anchor qualify."""
        new: list[WeLockAccessRecord] = []
        if page == 1:
            new = self._first_page_events(records)
            self.pages = {}
        else:
            # Older pages can contain IDs later seen on page 1; never announce them as new.
            older_ids = [r.record_id for r in records if r.record_id is not None]
            self.seen = list(dict.fromkeys(older_ids + self.seen))[:LIMIT]
        self.pages[page] = records[:LIMIT]
        self._bound_pages()
        self.last_attempt = self.last_success = _now()
        self.error = None
        await self._save()
        return new

    async def async_clear(self) -> None:
        await self._store.async_remove()
