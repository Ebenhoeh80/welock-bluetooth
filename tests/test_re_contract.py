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
        {"request": "55_44", "index": 4, "length": 5, "hex": None, "classification": "unknown"},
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


if __name__ == "__main__":
    unittest.main()
