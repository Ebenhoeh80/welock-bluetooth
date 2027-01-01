"""Tests for the community reverse-engineering result contract."""

import copy
import json
import unittest

from tools import welock_re_contract as contract
from tools import welock_re_kit as kit

STANDARD_GATT = kit.gatt_from_services(
    [
        type(
            "Service",
            (),
            {
                "uuid": "6e400001-b5a3-f393-e0a9-e50e24dcca9e",
                "characteristics": [
                    type(
                        "Char",
                        (),
                        {
                            "uuid": "6e400002-b5a3-f393-e0a9-e50e24dcca9e",
                            "properties": ["write", "write-without-response"],
                        },
                    )(),
                    type(
                        "Char",
                        (),
                        {
                            "uuid": "6e400003-b5a3-f393-e0a9-e50e24dcca9e",
                            "properties": ["notify"],
                        },
                    )(),
                ],
            },
        )()
    ]
)


def sample_document() -> dict:
    frames = [
        {
            "request": "55_30",
            "index": 1,
            "length": 4,
            "hex": "5530013c",
            "classification": "known_4b",
        },
        {
            "request": "55_30",
            "index": 2,
            "length": 4,
            "hex": "55309a3c",
            "classification": "known_4b",
        },
        {"request": "55_30", "index": 3, "length": 0, "hex": "", "classification": "no_answer"},
        {
            "request": "55_44",
            "index": 4,
            "length": 5,
            "hex": None,
            "classification": "unknown",
            "header_match": True,
            "position_matches": [0, 1, 2, 3, 4],
        },
    ]
    requests = [
        {"kind": "55_30", "length": 15, "count": 3},
        {"kind": "55_44", "length": 30, "count": 1},
    ]
    return kit.build_document(
        "TOUCAEBL51",
        60,
        STANDARD_GATT,
        requests,
        frames,
        __import__("datetime").datetime(2026, 12, 25, 10, 0, 0),
    )


def extended_19b_document(battery_values: list[int], cloud_battery: int) -> dict:
    frames = [
        {
            "request": "55_30",
            "index": index,
            "length": 19,
            "hex": f"5530{value:02x}" + f"{index:02x}" * 16,
            "classification": "known_19b",
        }
        for index, value in enumerate(battery_values, start=1)
    ]
    return kit.build_document(
        "TOUCAEBL51",
        cloud_battery,
        STANDARD_GATT,
        [{"kind": "55_30", "length": 15, "count": len(frames)}],
        frames,
        __import__("datetime").datetime(2026, 12, 27, 10, 0, 0),
    )


def legacy_schema2_document() -> dict:
    doc = sample_document()
    doc["schema"] = 2
    doc["tool_version"] = "1"
    del doc["observation"]["capture"]
    for frame in doc["observation"]["frames"]:
        frame.pop("header_match", None)
        frame.pop("position_matches", None)
    doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
        contract.build_shapes(doc["observation"]["frames"], 2)
    )
    doc["verdict"] = contract.verdict_for(doc)
    return doc


class ContractTests(unittest.TestCase):
    def test_a_good_document_passes_and_is_ready_for_status_support(self) -> None:
        doc = sample_document()
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.READY_STATUS)
        self.assertFalse(doc["verdict"]["checks"]["challenge_field_verified"])
        self.assertFalse(doc["verdict"]["checks"]["unlock_verified"])

    def test_summary_never_contains_raw_frame_bytes(self) -> None:
        line = contract.summarise(sample_document())
        self.assertNotIn("5530013c", line)
        self.assertIn("verdict=" + contract.READY_STATUS, line)
        self.assertIn("unknown=[1x55_44:5B]", line)

    def test_unknown_frame_lengths_cannot_carry_hex(self) -> None:
        doc = sample_document()
        doc["observation"]["frames"][3]["hex"] = "5544001234"
        problems = contract.validate_document(doc)
        self.assertTrue(any(p.startswith("observation.frames[3]") for p in problems))

    def test_a_forged_verdict_is_rejected(self) -> None:
        doc = sample_document()
        doc["observation"]["frames"][0]["hex"] = "5530013b"
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"])
        )
        problems = contract.validate_document(doc)
        self.assertIn("verdict.status", problems)

    def test_wrong_shapes_are_rejected(self) -> None:
        doc = sample_document()
        doc["observation"]["frame_shapes"][0]["count"] = 99
        self.assertIn("observation.frame_shapes", contract.validate_document(doc))

    def test_19_byte_frames_only_reach_experimental_status(self) -> None:
        frames = [
            {
                "request": "55_30",
                "index": index,
                "length": 19,
                "hex": "55303c" + ("a1" if index == 1 else "b2") + "00" * 15,
                "classification": "known_19b",
            }
            for index in (1, 2)
        ]
        doc = kit.build_document(
            "TOUCAEBL51",
            60,
            STANDARD_GATT,
            [{"kind": "55_30", "length": 15, "count": 2}],
            frames,
            __import__("datetime").datetime(2026, 12, 25, 10, 0, 0),
        )
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.EXPERIMENTAL_STATUS)

    def test_no_frames_leads_to_needs_more_data(self) -> None:
        doc = sample_document()
        doc["observation"]["frames"] = [
            {"request": "55_30", "index": 1, "length": 0, "hex": "", "classification": "no_answer"}
        ]
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"])
        )
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertEqual(contract.validate_document(doc), [])

    def test_battery_mismatch_blocks_ready_status(self) -> None:
        doc = sample_document()
        doc["cloud_battery_percent"] = 20
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_4b_battery_match_stays_exact_near_cloud_value(self) -> None:
        doc = sample_document()
        doc["cloud_battery_percent"] = 61
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_19b_consistent_battery_within_one_point_is_experimental(self) -> None:
        doc = extended_19b_document([60] * 8, 61)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.EXPERIMENTAL_STATUS)
        self.assertTrue(doc["verdict"]["checks"]["battery_field_matches_cloud"])
        self.assertIn("battery_byte_within_tolerance", doc["verdict"]["evidence"])
        self.assertEqual(doc["verdict"]["reasons"], [])

    def test_19b_exact_battery_does_not_add_tolerance_evidence(self) -> None:
        doc = extended_19b_document([60, 60], 60)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.EXPERIMENTAL_STATUS)
        self.assertNotIn("battery_byte_within_tolerance", doc["verdict"]["evidence"])

    def test_19b_tolerance_requires_consistent_battery_values(self) -> None:
        doc = extended_19b_document([60, 61], 61)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertFalse(doc["verdict"]["checks"]["battery_field_matches_cloud"])
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_19b_battery_difference_above_one_point_stays_mismatch(self) -> None:
        doc = extended_19b_document([60, 60], 62)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_19b_tolerance_does_not_apply_with_unknown_status_shapes(self) -> None:
        doc = extended_19b_document([60, 60], 61)
        doc["observation"]["frames"].append(
            {
                "request": "55_30",
                "index": 3,
                "length": 5,
                "hex": None,
                "classification": "unknown",
                "header_match": True,
                "position_matches": [0, 1, 2, 3, 4],
            }
        )
        doc["observation"]["requests"][0]["count"] = 3
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"])
        )
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_19b_tolerance_does_not_override_partial_capture_guard(self) -> None:
        doc = extended_19b_document([60, 60], 61)
        doc["observation"]["capture"] = {
            "completed": False,
            "stop_reason": "write_error",
            "stopped_request": "55_30",
            "stopped_step": 2,
            "notify_stop_error": False,
        }
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("capture_interrupted", doc["verdict"]["reasons"])

    def test_legacy_schema3_tool_version_2_keeps_exact_semantics_and_validates(self) -> None:
        doc = extended_19b_document([60] * 8, 61)
        doc["tool_version"] = "2"
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_schema3_rejects_unknown_tool_version(self) -> None:
        doc = extended_19b_document([60] * 8, 61)
        doc["tool_version"] = "99"
        self.assertIn("tool_version", contract.validate_document(doc))

    def test_schema2_19b_validation_keeps_exact_battery_semantics(self) -> None:
        doc = extended_19b_document([60, 60], 61)
        doc["schema"] = 2
        doc["tool_version"] = "1"
        del doc["observation"]["capture"]
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"], 2)
        )
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("battery_mismatch", doc["verdict"]["reasons"])

    def test_secret_recheck_reports_categories_only(self) -> None:
        text = json.dumps({"model": "aa:bb:cc:dd:ee:ff", "note": "password: x"})
        findings = contract.recheck_secrets(text)
        self.assertIn("Bluetooth address", findings)
        self.assertIn("credential word", findings)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", " ".join(findings))

    def test_copy_cannot_change_verdict_without_validation_failure(self) -> None:
        doc = copy.deepcopy(sample_document())
        doc["verdict"]["checks"]["unlock_verified"] = True
        self.assertIn("verdict.checks", contract.validate_document(doc))

    def test_schema2_document_is_still_validated(self) -> None:
        doc = legacy_schema2_document()
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.READY_STATUS)
        self.assertEqual(
            doc["observation"]["unknown_shapes"],
            [{"request": "55_44", "length": 5, "count": 1, "varying_positions": None}],
        )

    def test_schema2_rejects_schema3_metadata_and_capture(self) -> None:
        doc = legacy_schema2_document()
        doc["observation"]["capture"] = sample_document()["observation"]["capture"]
        self.assertIn("observation", contract.validate_document(doc))

    def test_unknown_frames_report_constant_and_varying_positions(self) -> None:
        frames = [
            {
                "request": "55_30",
                "index": 1,
                "length": 5,
                "hex": None,
                "classification": "unknown",
                "header_match": True,
                "position_matches": [0, 1, 2, 3, 4],
            },
            {
                "request": "55_30",
                "index": 2,
                "length": 5,
                "hex": None,
                "classification": "unknown",
                "header_match": True,
                "position_matches": [0, 1, 2],
            },
        ]
        doc = kit.build_document(
            "SBR00PRO09",
            80,
            STANDARD_GATT,
            [{"kind": "55_30", "length": 15, "count": 2}],
            frames,
            __import__("datetime").datetime(2026, 12, 27, 10, 0, 0),
        )
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(
            doc["observation"]["unknown_shapes"],
            [
                {
                    "request": "55_30",
                    "length": 5,
                    "count": 2,
                    "constant_positions": [0, 1, 2],
                    "varying_positions": [3, 4],
                    "header_match_count": 2,
                }
            ],
        )
        self.assertIsNone(doc["observation"]["frames"][0]["hex"])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("unknown_frame_shapes", doc["verdict"]["reasons"])

    def test_unknown_header_match_false_is_kept_as_count_only(self) -> None:
        frames = [
            {
                "request": "55_30",
                "index": 1,
                "length": 5,
                "hex": None,
                "classification": "unknown",
                "header_match": False,
                "position_matches": [0, 1, 2, 3, 4],
            }
        ]
        doc = kit.build_document(
            "SBR00PRO09",
            80,
            STANDARD_GATT,
            [{"kind": "55_30", "length": 15, "count": 1}],
            frames,
            __import__("datetime").datetime(2026, 12, 27, 10, 0, 0),
        )
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["observation"]["unknown_shapes"][0]["header_match_count"], 0)

    def test_unknown_frame_without_shape_metadata_is_rejected(self) -> None:
        doc = sample_document()
        del doc["observation"]["frames"][3]["position_matches"]
        problems = contract.validate_document(doc)
        self.assertIn("observation.frames[3]", problems)

    def test_first_unknown_frame_must_match_itself_at_every_position(self) -> None:
        doc = sample_document()
        doc["observation"]["frames"][3]["position_matches"] = [0, 1, 2, 3]
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"])
        )
        problems = contract.validate_document(doc)
        self.assertIn("observation.frames[3].position_matches", problems)

    def test_capture_interruption_is_validated_and_noted_for_needs_more_data(self) -> None:
        doc = sample_document()
        doc["observation"]["frames"] = [
            {"request": "55_30", "index": 1, "length": 0, "hex": "", "classification": "no_answer"}
        ]
        doc["observation"]["frame_shapes"], doc["observation"]["unknown_shapes"] = (
            contract.build_shapes(doc["observation"]["frames"])
        )
        doc["observation"]["capture"] = {
            "completed": False,
            "stop_reason": "write_error",
            "stopped_request": "55_30",
            "stopped_step": 2,
            "notify_stop_error": False,
        }
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("capture_interrupted", doc["verdict"]["reasons"])

    def test_inconsistent_capture_metadata_is_rejected(self) -> None:
        doc = sample_document()
        doc["observation"]["capture"]["stop_reason"] = "write_error"
        self.assertIn("observation.capture.completed", contract.validate_document(doc))

    def test_interrupted_capture_cannot_report_ready(self) -> None:
        doc = sample_document()
        doc["observation"]["capture"] = {
            "completed": False,
            "stop_reason": "write_error",
            "stopped_request": "55_44",
            "stopped_step": 1,
            "notify_stop_error": False,
        }
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertEqual(doc["verdict"]["next_action"], "collect_more_read_only_captures")
        self.assertIn("capture_interrupted", doc["verdict"]["reasons"])

    def test_notify_stop_failure_cannot_report_ready(self) -> None:
        doc = sample_document()
        doc["observation"]["capture"]["notify_stop_error"] = True
        doc["verdict"] = contract.verdict_for(doc)
        self.assertEqual(contract.validate_document(doc), [])
        self.assertEqual(doc["verdict"]["status"], contract.NEEDS_DATA_STATUS)
        self.assertIn("notify_stop_failed", doc["verdict"]["reasons"])

    def test_capture_must_stop_at_a_requested_request(self) -> None:
        doc = sample_document()
        del doc["observation"]["requests"][1]
        doc["observation"]["capture"] = {
            "completed": False,
            "stop_reason": "write_error",
            "stopped_request": "55_44",
            "stopped_step": 1,
            "notify_stop_error": False,
        }
        self.assertIn("observation.capture.stopped_step", contract.validate_document(doc))


if __name__ == "__main__":
    unittest.main()
