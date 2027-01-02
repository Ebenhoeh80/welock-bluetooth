"""Pure helpers for the explicit, admin-triggered WeLock time sync.

The rules mirror the statically analysed app 4.5.8 flow, without inventing
protocol meanings that are not established:

* The lock zone is an explicit IANA zone; the host time zone is never used.
* ``timeOffset`` is the UTC offset of that zone at one UTC instant (including
  the applicable DST offset). ``time`` is the app's shifted local seconds value.
* Fresh manufacturer data yields a PCB product type. The app excludes product
  types in ``NO_CK`` and selects the cloud V2 endpoint only for product
  types greater than 19. Only known product types are accepted here.
* No command bytes are written from this module; it does no I/O at all.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Actual product types (Smi-corrected from ProductType.NO_CK in app 4.5.8).
NO_CK_PRODUCT_TYPES = frozenset({12, 20, 22, 30, 31, 35, 37})
# Product type map decoded from the app (slots not listed here stay unknown).
KNOWN_PRODUCT_TYPES = frozenset(
    {
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        30,
        34,
        35,
        36,
        37,
        38,
        39,
        40,
        43,
        44,
        45,
        46,
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        128,
    }
)
V2_MIN_EXCLUSIVE = 19
# App getSecondLocal(): time = floor((unix_ms - 28_800_000 + offset_ms) / 1000).
APP_TIME_SHIFT_MS = 28_800_000
SECONDS_PER_DAY = 86_400
MAX_ZONE_NAME_LENGTH = 64
MAX_UTC_OFFSET_SECONDS = 18 * 3600


class TimeSyncError(ValueError):
    """Base class for fail-closed time-sync validation errors."""


class InvalidTimeZoneError(TimeSyncError):
    """The requested IANA time zone is missing or invalid."""


class ManufacturerDataError(TimeSyncError):
    """Fresh manufacturer data is missing, malformed or ambiguous."""


class TimeSyncNotSupportedError(TimeSyncError):
    """The product type or manufacturer cannot use the reviewed time-sync path."""


class TimeOffsetChangedError(TimeSyncError):
    """The applicable UTC offset changed before the BLE write; nothing was sent."""


@dataclass(frozen=True)
class PcbInfo:
    """The manufacturer-data fields the app's ``PcbInfo`` parses for time sync."""

    company: str
    product_type: int
    hv: int
    sv: int

    @property
    def is_ag(self) -> bool:
        """Return whether the company tag decodes to the app's ``"AG"`` flag."""
        return self.company == "AG"


@dataclass(frozen=True)
class TimeSyncValues:
    """The cloud time and offset values for one UTC instant and one zone."""

    time_zone: str
    time_offset: int
    time: int


def validate_dry_run_request(time_zone: str, dry_run: bool = True) -> dict[str, str | bool]:
    """Validate an explicit service request and return a redacted execution plan.

    This function performs no network or BLE I/O. Live execution is intentionally
    disabled until an independent live-readback gate is implemented and reviewed.
    """
    zone_name = parse_time_zone(time_zone)
    if type(dry_run) is not bool:
        raise InvalidTimeZoneError("Dry-run flag must be boolean")
    return {
        "time_zone": zone_name,
        "dry_run": dry_run,
        "live_write_allowed": False,
        "status": "unknown",
    }


def utc_now() -> datetime:
    """Return the current UTC instant (single sampling point)."""
    return datetime.now(timezone.utc)


def parse_time_zone(name: Any) -> str:
    """Validate and normalise an explicit IANA zone name, failing closed."""
    if not isinstance(name, str):
        raise InvalidTimeZoneError("Time zone must be an IANA zone name")
    value = name.strip()
    if (
        not value
        or len(value) > MAX_ZONE_NAME_LENGTH
        or value.startswith(("/", "\\"))
        or ".." in value
        or "\x00" in value
    ):
        raise InvalidTimeZoneError("Invalid IANA time zone name")
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError) as err:
        raise InvalidTimeZoneError("Unknown IANA time zone name") from err
    return value


def _epoch_milliseconds(instant: datetime) -> int:
    """Return exact integer UTC milliseconds since the Unix epoch."""
    utc = instant.astimezone(timezone.utc)
    delta = utc - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * SECONDS_PER_DAY + delta.seconds) * 1000 + delta.microseconds // 1000


def offset_seconds_at(time_zone: str, instant: datetime | None = None) -> int:
    """Return the zone's UTC offset at ``instant`` in whole seconds (DST included)."""
    zone_name = parse_time_zone(time_zone)
    moment = instant if instant is not None else utc_now()
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise InvalidTimeZoneError("Time sync needs an aware UTC instant")
    offset = moment.astimezone(ZoneInfo(zone_name)).utcoffset()
    if offset is None:
        raise InvalidTimeZoneError("The selected time zone has no UTC offset")
    seconds = int(offset.total_seconds())
    if abs(seconds) > MAX_UTC_OFFSET_SECONDS:
        raise InvalidTimeZoneError("The selected time zone offset is out of range")
    return seconds


def build_time_sync_values(time_zone: str, instant: datetime | None = None) -> TimeSyncValues:
    """Derive both cloud values from one UTC instant and the explicit zone.

    ``timeOffset`` is the zone offset at ``instant``; ``time`` follows the app's
    floor((unix_ms - 28_800_000 + offset_ms) / 1000). Both values use the same
    instant and therefore the same DST state.
    """
    zone_name = parse_time_zone(time_zone)
    moment = instant if instant is not None else utc_now()
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise InvalidTimeZoneError("Time sync needs an aware UTC instant")
    offset = offset_seconds_at(zone_name, moment)
    epoch_ms = _epoch_milliseconds(moment)
    shifted = epoch_ms - APP_TIME_SHIFT_MS + offset * 1000
    # Python's // on ints is floor division, also for negative timestamps.
    time_value = shifted // 1000
    return TimeSyncValues(time_zone=zone_name, time_offset=offset, time=time_value)


def check_offset_unchanged(
    time_zone: str, expected_offset: int, instant: datetime | None = None
) -> int:
    """Abort if the zone offset differs from the request time (e.g. DST flip)."""
    current = offset_seconds_at(time_zone, instant)
    if current != expected_offset:
        raise TimeOffsetChangedError(
            "The UTC offset of the selected time zone changed before the write"
        )
    return current


def _company_from_key(key: Any) -> str:
    """Mirror the app: 16-bit company key -> 4 hex chars -> ASCII bytes."""
    if type(key) is not int or not 0 <= key <= 0xFFFF:
        raise ManufacturerDataError("Manufacturer data has an invalid company key")
    try:
        return bytes.fromhex(f"{key:04X}").decode("ascii")
    except UnicodeDecodeError as err:
        raise ManufacturerDataError("Manufacturer company tag is not ASCII") from err


def _manufacturer_bytes(value: Any) -> bytes:
    """Convert a manufacturer-data payload into bytes and validate its length."""
    if not isinstance(value, (bytes, bytearray, list, tuple)):
        raise ManufacturerDataError("Manufacturer data payload has an invalid type")
    try:
        raw = bytes(value)
    except (TypeError, ValueError) as err:
        raise ManufacturerDataError("Manufacturer data payload has an invalid value") from err
    if len(raw) < 3:
        raise ManufacturerDataError("Manufacturer data payload is too short")
    return raw


def parse_pcb_info(manufacturer_data: Any) -> PcbInfo:
    """Parse fresh advertisement manufacturer data into the app's PcbInfo fields.

    The app iterates ``Map<int, List<int>>`` manufacturer data; for an
    unambiguous capability decision exactly one entry is required. The key is
    rendered as 4 hex characters and decoded as ASCII (``0x4147`` -> ``"AG"``).
    ``data[0]`` is the product type, ``data[1]`` hv, ``data[2]`` sv (masked with
    ``0x3f`` for product types 1, 3, 8 and 9). Further bytes exist in the app's
    frame but are ignored here and never logged.
    """
    if not isinstance(manufacturer_data, Mapping) or len(manufacturer_data) != 1:
        raise ManufacturerDataError("Fresh manufacturer data must contain exactly one entry")
    key, value = next(iter(manufacturer_data.items()))
    company = _company_from_key(key)
    raw = _manufacturer_bytes(value)
    product_type = raw[0]
    hv = raw[1]
    sv = raw[2]
    if product_type in {1, 3, 8, 9}:
        sv &= 0x3F
    return PcbInfo(company=company, product_type=product_type, hv=hv, sv=sv)


def variant_for_product_type(product_type: int) -> str:
    """Return ``"v2"`` above 19, else ``"v1"``; reject excluded/unknown types."""
    if type(product_type) is not int:
        raise TimeSyncNotSupportedError("Product type is not an integer")
    if product_type not in KNOWN_PRODUCT_TYPES:
        raise TimeSyncNotSupportedError("Unknown PCB product type")
    if product_type in NO_CK_PRODUCT_TYPES:
        raise TimeSyncNotSupportedError("Product type does not support time sync")
    return "v2" if product_type > V2_MIN_EXCLUSIVE else "v1"


def validate_time_sync_target(pcb: PcbInfo, *, allowed_product_types: tuple[int, ...] = ()) -> str:
    """Validate company/product data for this model and return the cloud variant."""
    if not pcb.is_ag:
        raise TimeSyncNotSupportedError("Manufacturer company is not the reviewed AG tag")
    if not allowed_product_types or pcb.product_type not in allowed_product_types:
        raise TimeSyncNotSupportedError("Manufacturer product type does not match the model")
    return variant_for_product_type(pcb.product_type)
