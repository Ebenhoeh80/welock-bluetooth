"""Unit tests for the pure time-sync helpers (no network, no HA, no Bluetooth)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

# The integration package imports Home Assistant in __init__; stub it for pure-logic tests.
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
    "homeassistant.components.diagnostics",
    "homeassistant.exceptions",
    "voluptuous",
    "bleak",
    "bleak.exc",
    "bleak_retry_connector",
]:
    sys.modules.setdefault(mod, MagicMock())

from custom_components.welock_ble.time_sync import (  # noqa: E402
    APP_TIME_SHIFT_MS,
    KNOWN_PRODUCT_TYPES,
    MAX_UTC_OFFSET_SECONDS,
    MAX_ZONE_NAME_LENGTH,
    NO_CK_PRODUCT_TYPES,
    InvalidTimeZoneError,
    ManufacturerDataError,
    PcbInfo,
    TimeOffsetChangedError,
    TimeSyncNotSupportedError,
    build_time_sync_values,
    check_offset_unchanged,
    offset_seconds_at,
    parse_pcb_info,
    parse_time_zone,
    utc_now,
    validate_dry_run_request,
    validate_time_sync_target,
    variant_for_product_type,
)

UTC = timezone.utc


def _expected_time(moment: datetime, offset: int) -> int:
    """Independent expression of the analysed app's getSecondLocal formula."""
    epoch_seconds = (moment - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(seconds=1)
    return epoch_seconds + offset - APP_TIME_SHIFT_MS // 1000


class TimeZoneParsingTests(unittest.TestCase):
    def test_valid_zone_is_stripped_and_kept(self) -> None:
        self.assertEqual(parse_time_zone("Europe/Berlin"), "Europe/Berlin")
        self.assertEqual(parse_time_zone("  Europe/Berlin  "), "Europe/Berlin")
        self.assertEqual(parse_time_zone("UTC"), "UTC")

    def test_missing_or_invalid_zone_fails_closed(self) -> None:
        for bad in (
            None,
            24,
            "",
            "   ",
            "/etc/passwd",
            "\\Europe\\Berlin",
            "../Europe/Berlin",
            "Europe/Berlin\x00",
            "a" * (MAX_ZONE_NAME_LENGTH + 1),
            "Mars/Olympus",
            "Europe/Berlin " * 5,
        ):
            with self.subTest(bad=bad), self.assertRaises(InvalidTimeZoneError):
                parse_time_zone(bad)

    def test_utc_now_is_aware_utc(self) -> None:
        now = utc_now()
        self.assertIsNotNone(now.tzinfo)
        self.assertEqual(now.utcoffset(), timedelta(0))


class OffsetAndTimeValueTests(unittest.TestCase):
    def test_offsets_include_dst_and_non_hour_zones(self) -> None:
        cases = (
            ("Europe/Berlin", datetime(2026, 1, 15, 12, tzinfo=UTC), 3600),
            ("Europe/Berlin", datetime(2026, 7, 15, 12, tzinfo=UTC), 7200),
            ("Asia/Kathmandu", datetime(2026, 1, 15, 12, tzinfo=UTC), 20700),
            ("Australia/Eucla", datetime(2026, 1, 15, 12, tzinfo=UTC), 31500),
            ("America/St_Johns", datetime(2026, 1, 15, 12, tzinfo=UTC), -12600),
            ("America/St_Johns", datetime(2026, 7, 15, 12, tzinfo=UTC), -9000),
            ("Pacific/Chatham", datetime(2026, 7, 15, 12, tzinfo=UTC), 45900),
            ("Pacific/Chatham", datetime(2026, 1, 15, 12, tzinfo=UTC), 49500),
            ("America/New_York", datetime(2026, 1, 15, 12, tzinfo=UTC), -18000),
            ("America/New_York", datetime(2026, 7, 15, 12, tzinfo=UTC), -14400),
            ("Pacific/Kiritimati", datetime(2026, 1, 15, 12, tzinfo=UTC), 50400),
        )
        for zone, moment, expected_offset in cases:
            with self.subTest(zone=zone, moment=moment):
                self.assertEqual(offset_seconds_at(zone, moment), expected_offset)
                values = build_time_sync_values(zone, moment)
                self.assertEqual(values.time_zone, zone)
                self.assertEqual(values.time_offset, expected_offset)
                self.assertEqual(values.time, _expected_time(moment, expected_offset))

    def test_dst_transitions_switch_at_the_utc_boundary(self) -> None:
        before_spring = datetime(2026, 3, 29, 0, 59, 59, tzinfo=UTC)
        after_spring = before_spring + timedelta(seconds=1)
        self.assertEqual(build_time_sync_values("Europe/Berlin", before_spring).time_offset, 3600)
        self.assertEqual(build_time_sync_values("Europe/Berlin", after_spring).time_offset, 7200)

        before_autumn = datetime(2026, 10, 25, 0, 59, 59, tzinfo=UTC)
        after_autumn = before_autumn + timedelta(seconds=1)
        self.assertEqual(build_time_sync_values("Europe/Berlin", before_autumn).time_offset, 7200)
        self.assertEqual(build_time_sync_values("Europe/Berlin", after_autumn).time_offset, 3600)
        # Both values use one instant and therefore the same DST state.
        for moment in (before_spring, after_spring, before_autumn, after_autumn):
            values = build_time_sync_values("Europe/Berlin", moment)
            self.assertEqual(values.time, _expected_time(moment, values.time_offset))

    def test_non_whole_second_instants_use_floor_division(self) -> None:
        moment = datetime(2026, 1, 15, 12, 0, 0, 999999, tzinfo=UTC)
        values = build_time_sync_values("Europe/Berlin", moment)
        self.assertEqual(values.time_offset, 3600)
        self.assertEqual(values.time, _expected_time(moment, 3600))
        self.assertEqual(values.time % 1, 0)

    def test_instant_is_converted_from_any_aware_zone(self) -> None:
        utc_moment = datetime(2026, 1, 15, 12, tzinfo=UTC)
        other_zone = utc_moment.astimezone(timezone(timedelta(hours=5, minutes=30)))
        self.assertEqual(
            build_time_sync_values("Europe/Berlin", other_zone),
            build_time_sync_values("Europe/Berlin", utc_moment),
        )

    def test_naive_or_non_datetime_instant_fails_closed(self) -> None:
        for bad in (datetime(2026, 1, 15, 12), "2026-01-15T12:00:00Z"):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidTimeZoneError):
                    offset_seconds_at("Europe/Berlin", bad)  # type: ignore[arg-type]
                with self.assertRaises(InvalidTimeZoneError):
                    build_time_sync_values("Europe/Berlin", bad)  # type: ignore[arg-type]

    def test_offset_range_constant_covers_real_zones(self) -> None:
        self.assertEqual(MAX_UTC_OFFSET_SECONDS, 18 * 3600)
        self.assertLessEqual(50400, MAX_UTC_OFFSET_SECONDS)

    def test_offset_change_before_write_is_detected(self) -> None:
        before = datetime(2026, 10, 25, 0, 59, 59, tzinfo=UTC)
        after = before + timedelta(seconds=2)
        self.assertEqual(check_offset_unchanged("Europe/Berlin", 7200, before), 7200)
        with self.assertRaises(TimeOffsetChangedError):
            check_offset_unchanged("Europe/Berlin", 7200, after)
        with self.assertRaises(TimeOffsetChangedError):
            check_offset_unchanged("Europe/Berlin", 3600, before)


class ManufacturerDataTests(unittest.TestCase):
    def test_ag_company_and_product_type_are_parsed(self) -> None:
        pcb = parse_pcb_info({0x4147: bytes((24, 1, 2, 9, 8, 7))})
        self.assertEqual(pcb, PcbInfo(company="AG", product_type=24, hv=1, sv=2))
        self.assertTrue(pcb.is_ag)

    def test_other_company_is_not_ag(self) -> None:
        # The app turns the key into four hex characters and decodes those as bytes.
        pcb = parse_pcb_info({0x1234: (24, 1, 2)})
        self.assertEqual(pcb.company, "\x124")
        self.assertFalse(pcb.is_ag)
        self.assertFalse(parse_pcb_info({0x4148: (24, 1, 2)}).is_ag)

    def test_sv_is_masked_only_for_listed_product_types(self) -> None:
        for product_type in (1, 3, 8, 9):
            with self.subTest(product_type=product_type):
                pcb = parse_pcb_info({0x4147: [product_type, 1, 0xFF]})
                self.assertEqual(pcb.sv, 0x3F)
        for product_type in (2, 24, 39):
            with self.subTest(product_type=product_type):
                pcb = parse_pcb_info({0x4147: [product_type, 1, 0xFF]})
                self.assertEqual(pcb.sv, 0xFF)

    def test_malformed_manufacturer_data_fails_closed(self) -> None:
        invalid = (
            None,
            [],
            {},
            {0x4147: (24, 1)},
            {0x4147: (24, 1, 2), 0x1234: (24, 1, 2)},
            {-1: (24, 1, 2)},
            {0x10000: (24, 1, 2)},
            {"4147": (24, 1, 2)},
            {True: (24, 1, 2)},
            {0xABCD: (24, 1, 2)},
            {0x4147: "2412"},
            {0x4147: (24, "x", 2)},
            {0x4147: (24, 1, 300)},
            {0x4147: (24, 1, -1)},
        )
        for bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ManufacturerDataError):
                parse_pcb_info(bad)

    def test_bytearray_and_tuple_payloads_are_accepted(self) -> None:
        for payload in ((24, 1, 2), [24, 1, 2], bytearray((24, 1, 2))):
            with self.subTest(payload=payload):
                self.assertEqual(parse_pcb_info({0x4147: payload}).product_type, 24)


class VariantSelectionTests(unittest.TestCase):
    def test_product_type_above_19_selects_v2(self) -> None:
        self.assertEqual(variant_for_product_type(19), "v1")
        self.assertEqual(variant_for_product_type(24), "v2")
        self.assertEqual(variant_for_product_type(25), "v2")
        self.assertEqual(variant_for_product_type(1), "v1")

    def test_no_ck_product_types_are_rejected(self) -> None:
        self.assertEqual(NO_CK_PRODUCT_TYPES, frozenset({12, 20, 22, 30, 31, 35, 37}))
        for product_type in sorted(NO_CK_PRODUCT_TYPES):
            with self.subTest(product_type=product_type):
                if product_type != 31:  # slot 31 is not in the decoded product map
                    self.assertIn(product_type, KNOWN_PRODUCT_TYPES)
                with self.assertRaises(TimeSyncNotSupportedError):
                    variant_for_product_type(product_type)

    def test_unknown_or_untyped_product_types_are_rejected(self) -> None:
        for bad in (0, 32, 56, 255, 999, -1, True, "24", 24.0, None):
            with self.subTest(bad=bad), self.assertRaises(TimeSyncNotSupportedError):
                variant_for_product_type(bad)  # type: ignore[arg-type]

    def test_target_requires_ag_company_and_expected_product_type(self) -> None:
        pcb = PcbInfo(company="AG", product_type=24, hv=1, sv=2)
        self.assertEqual(validate_time_sync_target(pcb, allowed_product_types=(24,)), "v2")
        with self.assertRaises(TimeSyncNotSupportedError):
            validate_time_sync_target(PcbInfo("XX", 24, 1, 2), allowed_product_types=(24,))
        with self.assertRaises(TimeSyncNotSupportedError):
            validate_time_sync_target(pcb, allowed_product_types=(19,))
        with self.assertRaises(TimeSyncNotSupportedError):
            validate_time_sync_target(pcb, allowed_product_types=())
        with self.assertRaises(TimeSyncNotSupportedError):
            validate_time_sync_target(PcbInfo("AG", 20, 1, 2), allowed_product_types=(20,))


class DryRunRequestTests(unittest.TestCase):
    def test_dry_run_is_redacted_and_never_allows_live_write(self) -> None:
        plan = validate_dry_run_request("Europe/Berlin", True)
        self.assertEqual(
            plan,
            {
                "time_zone": "Europe/Berlin",
                "dry_run": True,
                "live_write_allowed": False,
                "status": "unknown",
            },
        )

    def test_live_write_flag_is_not_accepted_as_truthy(self) -> None:
        for bad in (1, "true", None):
            with self.subTest(bad=bad), self.assertRaises(InvalidTimeZoneError):
                validate_dry_run_request("Europe/Berlin", bad)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
