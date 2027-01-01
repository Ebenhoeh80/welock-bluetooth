"""Redacted evidence contract for owner-provided unlock verification.

This module only validates sanitized observations. It never receives, stores,
or outputs raw commands, challenge payloads, tokens, MACs or account IDs.
"""

from __future__ import annotations

import re
from typing import Any

EVIDENCE_SCHEMA = 1
MODEL_RE = re.compile(r"[A-Za-z0-9]{3,32}")
ACK_RE = re.compile(r"(?:55 31|55 39|55 30|unmapped|none)", re.IGNORECASE)
STATUS_VALUES = {"confirmed", "unconfirmed", "unknown", "failed"}


def validate_evidence(doc: Any) -> list[str]:
    """Validate an owner evidence document and return only field names."""
    if not isinstance(doc, dict):
        return ["document"]

    problems: list[str] = []
    if doc.get("schema") != EVIDENCE_SCHEMA:
        problems.append("schema")
    model = doc.get("model")
    if not isinstance(model, str) or not MODEL_RE.fullmatch(model):
        problems.append("model")

    challenge = doc.get("challenge")
    if not isinstance(challenge, dict):
        problems.append("challenge")
    else:
        if challenge.get("field") not in {"u8", "u16le", "u16be", "full_frame", "unknown"}:
            problems.append("challenge.field")
        if type(challenge.get("repeated")) is not bool:
            problems.append("challenge.repeated")

    write = doc.get("write")
    if not isinstance(write, dict):
        problems.append("write")
    else:
        if write.get("transport") not in {"ble", "app", "cloud_ble"}:
            problems.append("write.transport")
        if type(write.get("ack_received")) is not bool:
            problems.append("write.ack_received")
        ack = write.get("ack_family")
        if not isinstance(ack, str) or not ACK_RE.fullmatch(ack):
            problems.append("write.ack_family")

    readback = doc.get("mechanical_readback")
    if not isinstance(readback, dict):
        problems.append("mechanical_readback")
    else:
        if readback.get("result") not in STATUS_VALUES:
            problems.append("mechanical_readback.result")
        if type(readback.get("independent_observation")) is not bool:
            problems.append("mechanical_readback.independent_observation")

    forbidden = (
        "raw_payload",
        "unlock_command",
        "challenge_payload",
        "token",
        "mac",
        "account",
        "device_number",
    )
    for key in forbidden:
        if key in doc:
            problems.append(key)
    return problems


def evidence_verdict(doc: dict[str, Any]) -> dict[str, Any]:
    """Compute a redacted verdict. Raw values are never inspected or stored."""
    problems = validate_evidence(doc)
    if problems:
        return {"status": "failed", "open_points": ["invalid_evidence"], "evidence": []}

    challenge = doc["challenge"]
    write = doc["write"]
    readback = doc["mechanical_readback"]

    evidence: list[str] = []
    open_points: list[str] = []

    if challenge["repeated"] and challenge["field"] != "unknown":
        evidence.append("repeated_challenge_field")
    else:
        open_points.append("challenge_not_unique")

    if write["ack_received"] and write["ack_family"] in {"55 31", "55 39"}:
        evidence.append("ack_observed")
    else:
        open_points.append("ack_not_confirmed")

    if readback["result"] == "confirmed" and readback["independent_observation"]:
        evidence.append("mechanical_unlock_confirmed")
    else:
        open_points.append("mechanical_readback_missing")

    status = "confirmed" if len(evidence) == 3 else "unconfirmed"
    return {"status": status, "open_points": open_points, "evidence": evidence}
