"""Capability matrix tests for the supported WeLock model families."""

from __future__ import annotations

import sys
import unittest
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

from custom_components.welock_ble.models import (  # noqa: E402
    MODELS,
    LockModel,
    battery_from_status,
    model_for,
)

TOUCAEBL51_FRAME = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")


class CapabilityMatrixTests(unittest.TestCase):
    """Each model carries explicit transport/cloud/time-sync/verified flags."""

    def test_all_five_models_are_present_and_case_insensitive(self) -> None:
        for name in ("SECBREBL01", "TOUCAEBL51", "SBR00PRO09", "TOUCHEBL63", "TouchEBL41"):
            with self.subTest(model=name):
                model = model_for(name)
                self.assertIsNotNone(model)
                assert model is not None
                self.assertIs(model_for(name.lower()), model)
                self.assertIs(model_for(f"  {name.upper()}  "), model)
        self.assertEqual(len(MODELS), 5)
        self.assertIsNone(model_for(""))
        self.assertIsNone(model_for("NOSUCHMODEL"))

    def test_only_verified_secbrebl01_has_live_cloud_ble_unlock(self) -> None:
        model = MODELS["SECBREBL01"]
        self.assertTrue(model.ble_transport)
        self.assertTrue(model.cloud_ble_unlock)
        self.assertTrue(model.verified)
        self.assertFalse(model.time_sync_required)
        self.assertTrue(model.live_cloud_ble_unlock)
        self.assertTrue(model.unlock_allowed())
        self.assertTrue(model.unlock_allowed(experimental_opt_in=True))
        self.assertTrue(model.cloud_time_sync)
        self.assertTrue(model.live_cloud_time_sync)
        self.assertEqual(model.time_sync_product_types, (24,))

    def test_toucaebl51_stays_fail_closed_and_keeps_battery_byte_two(self) -> None:
        model = MODELS["TOUCAEBL51"]
        self.assertTrue(model.ble_transport)
        self.assertFalse(model.cloud_ble_unlock)
        self.assertFalse(model.verified)
        self.assertTrue(model.random_factor_data_research)
        self.assertFalse(model.unlock_supported)
        self.assertFalse(model.unlock_experimental)
        self.assertFalse(model.live_cloud_ble_unlock)
        self.assertFalse(model.unlock_allowed())
        self.assertFalse(model.unlock_allowed(experimental_opt_in=True))
        self.assertEqual(model.challenge_request, "extended")
        self.assertEqual(battery_from_status(model, TOUCAEBL51_FRAME), 60)

    def test_research_path_is_separated_from_live_cloud_unlock(self) -> None:
        self.assertTrue(MODELS["TOUCAEBL51"].random_factor_data_research)
        for name, model in MODELS.items():
            if name == "TOUCAEBL51":
                assert model.random_factor_data_research
            else:
                self.assertFalse(model.random_factor_data_research, name)
            self.assertFalse(
                model.random_factor_data_research and model.live_cloud_ble_unlock, name
            )

    def test_unverified_models_never_enable_cloud_or_time_sync_paths(self) -> None:
        for name in ("SBR00PRO09", "TOUCHEBL63", "TouchEBL41"):
            with self.subTest(model=name):
                model = model_for(name)
                assert model is not None
                self.assertFalse(model.verified)
                self.assertFalse(model.cloud_ble_unlock)
                self.assertFalse(model.live_cloud_ble_unlock)
                self.assertFalse(model.cloud_time_sync)
                self.assertFalse(model.live_cloud_time_sync)
                self.assertFalse(model.unlock_supported)
                self.assertFalse(model.unlock_experimental)
                self.assertFalse(model.unlock_allowed(experimental_opt_in=True))
        self.assertTrue(MODELS["TouchEBL41"].time_sync_required)
        self.assertFalse(MODELS["SBR00PRO09"].time_sync_required)
        self.assertEqual(MODELS["SBR00PRO09"].status_length, 5)

    def test_unknown_model_for_cloud_name_is_none(self) -> None:
        self.assertIsNone(model_for(None))
        self.assertIsNone(model_for("   "))

    def test_invalid_capability_combinations_fail_closed_at_construction(self) -> None:
        common = {
            "cloud_model": "TEST",
            "status_length": 4,
            "challenge": "u8",
            "challenge_index": 2,
            "battery_index": 3,
            "source": "test",
        }
        with self.assertRaises(ValueError):
            LockModel(**common, unlock_supported=True, verified=False)
        with self.assertRaises(ValueError):
            LockModel(
                **common,
                unlock_supported=True,
                verified=False,
                ble_transport=True,
                cloud_ble_unlock=True,
            )
        with self.assertRaises(ValueError):
            LockModel(
                **common,
                unlock_supported=True,
                verified=True,
                ble_transport=True,
                cloud_ble_unlock=True,
                random_factor_data_research=True,
            )

    def test_time_sync_requires_a_verified_ble_challenge_and_product_types(self) -> None:
        verified_common = {
            "cloud_model": "TEST",
            "status_length": 4,
            "challenge": "u8",
            "challenge_index": 2,
            "battery_index": 3,
            "source": "test",
            "unlock_supported": False,
            "verified": True,
            "ble_transport": True,
        }
        enabled = LockModel(**verified_common, cloud_time_sync=True, time_sync_product_types=(24,))
        self.assertTrue(enabled.live_cloud_time_sync)
        bad_variants = (
            {"verified": False},
            {"ble_transport": False},
            {"challenge": None, "challenge_index": None},
            {"challenge_index": None},
            {"time_sync_product_types": ()},
            {"random_factor_data_research": True},
        )
        for override in bad_variants:
            with self.subTest(override=override), self.assertRaises(ValueError):
                LockModel(
                    **{
                        **verified_common,
                        "cloud_time_sync": True,
                        "time_sync_product_types": (24,),
                        **override,
                    }
                )
        for name in ("TOUCAEBL51", "SBR00PRO09", "TOUCHEBL63", "TouchEBL41"):
            self.assertFalse(MODELS[name].live_cloud_time_sync, name)
            self.assertFalse(MODELS[name].cloud_time_sync, name)

    def test_experimental_switch_is_compatibility_only(self) -> None:
        no_default_models = {name for name, model in MODELS.items() if model.unlock_experimental}
        self.assertEqual(no_default_models, set())
        compatibility = LockModel(
            cloud_model="TEST",
            status_length=4,
            challenge="u8",
            challenge_index=2,
            battery_index=3,
            unlock_supported=False,
            source="test",
            unlock_experimental=True,
            ble_transport=True,
            verified=False,
        )
        self.assertFalse(compatibility.unlock_allowed())
        self.assertFalse(compatibility.live_cloud_ble_unlock)
        self.assertTrue(compatibility.unlock_allowed(experimental_opt_in=True))
