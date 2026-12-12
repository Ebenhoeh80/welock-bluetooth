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
        pages = data.get("pages")
        if isinstance(pages, dict):
            remaining = LIMIT
            for key, value in list(pages.items())[:LIMIT]:
                if (
                    isinstance(key, str)
                    and len(key) <= 4
                    and key.isdecimal()
                    and 1 <= int(key) <= 1000
                ):
                    page = access_records_from_attributes({"records": value})[:remaining]
                    if page:
                        self.pages[int(key)] = page
                        remaining -= len(page)
                    if not remaining:
                        break
        baseline = data.get("baseline")
        if isinstance(baseline, list) and all(
            isinstance(x, str) and 0 < len(x) <= 130 for x in baseline
        ):
            self.baseline = baseline[:LIMIT]
        seen = data.get("seen")
        if isinstance(seen, list):
            self.seen = [x for x in seen if isinstance(x, str) and 0 < len(x) <= 130][:LIMIT]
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

    async def async_accept(
        self, page: int, records: list[WeLockAccessRecord]
    ) -> list[WeLockAccessRecord]:
        """Save before publishing; only new IDs before an overlapping first-page anchor qualify."""
        new: list[WeLockAccessRecord] = []
        if page == 1:
            ids = [r.record_id for r in records]
            # Missing/duplicate IDs or a lost anchor make novelty unprovable.
            reliable = all(x is not None for x in ids) and len(set(ids)) == len(ids)
            if reliable:
                current = [x for x in ids if x is not None]
                if self.baseline is not None:
                    if not self.baseline:
                        prefix = records
                    else:
                        anchor = next(
                            (i for i, x in enumerate(current) if x in self.baseline), None
                        )
                        prefix = records[:anchor] if anchor is not None else []
                    new = [r for r in prefix if r.record_id not in self.seen]
                self.baseline = current
                self.seen = list(dict.fromkeys(current + self.seen))[:LIMIT]
            else:
                self.baseline = None
                known_ids = [x for x in ids if x is not None]
                self.seen = list(dict.fromkeys(known_ids + self.seen))[:LIMIT]
            self.pages = {}
        else:
            # Older pages can contain IDs later seen on page 1; never announce them as new.
            older_ids = [r.record_id for r in records if r.record_id is not None]
            self.seen = list(dict.fromkeys(older_ids + self.seen))[:LIMIT]
        self.pages[page] = records[:LIMIT]
        # Bound stored records as well as exposed records, even with many page requests.
        remaining = LIMIT
        for key in sorted(self.pages):
            self.pages[key] = self.pages[key][:remaining]
            remaining -= len(self.pages[key])
            if not self.pages[key]:
                del self.pages[key]
        self.last_attempt = self.last_success = _now()
        self.error = None
        await self._save()
        return new

    async def async_clear(self) -> None:
        await self._store.async_remove()
