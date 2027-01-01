"""Tests for redacted unlock-evidence intake. No network or BLE."""

import unittest

from tools import welock_evidence_contract as evidence


def complete_document() -> dict:
    return {
        "schema": 1,
        "model": "TOUCAEBL51",
        "challenge": {"field": "u8", "repeated": True},
        "write": {"transport": "cloud_ble", "ack_received": True, "ack_family": "55 31"},
        "mechanical_readback": {"result": "confirmed", "independent_observation": True},
    }


class EvidenceContractTests(unittest.TestCase):
    def test_complete_evidence_is_confirmed(self) -> None:
        verdict = evidence.evidence_verdict(complete_document())
        self.assertEqual(verdict["status"], "confirmed")
        self.assertEqual(
            verdict["evidence"],
            ["repeated_challenge_field", "ack_observed", "mechanical_unlock_confirmed"],
        )

    def test_unknown_challenge_is_not_confirmed(self) -> None:
        doc = complete_document()
        doc["challenge"] = {"field": "unknown", "repeated": True}
        verdict = evidence.evidence_verdict(doc)
        self.assertEqual(verdict["status"], "unconfirmed")
        self.assertIn("challenge_not_unique", verdict["open_points"])

    def test_ack_alone_does_not_confirm_unlock(self) -> None:
        doc = complete_document()
        doc["mechanical_readback"] = {"result": "unconfirmed", "independent_observation": False}
        verdict = evidence.evidence_verdict(doc)
        self.assertEqual(verdict["status"], "unconfirmed")
        self.assertIn("mechanical_readback_missing", verdict["open_points"])

    def test_forbidden_raw_fields_are_rejected_by_field_name_only(self) -> None:
        doc = complete_document()
        doc["raw_payload"] = "5531secret"
        problems = evidence.validate_evidence(doc)
        self.assertIn("raw_payload", problems)

    def test_no_mechanical_confirmation_remains_fail_closed(self) -> None:
        doc = complete_document()
        doc["mechanical_readback"] = {"result": "failed", "independent_observation": True}
        verdict = evidence.evidence_verdict(doc)
        self.assertEqual(verdict["status"], "unconfirmed")
        self.assertNotIn("mechanical_unlock_confirmed", verdict["evidence"])
        self.assertIn("mechanical_readback_missing", verdict["open_points"])


if __name__ == "__main__":
    unittest.main()
