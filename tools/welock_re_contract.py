"""Shared result contract for the community reverse-engineering kit.

A result document is produced locally by `welock_re_kit.py` and checked by
`welock_analysis_inbox.py`. It contains only redacted observations:

- no account data, device number, e-mail or Bluetooth address;
- no unlock command and no cloud unlock request;
- no raw bytes for unknown frame layouts (length, header match and position equality only).

The verdict is never trusted from the submitter: `verdict_for()` recomputes it
from the observations. It can certify a *status/battery* layout only. Unlock
and challenge semantics always remain unconfirmed until paired hardware and
official-app evidence is reviewed by the maintainer.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

try:
    from welock_owner_analysis import find_secrets
    from welock_protocol import NOTIFY_UUID, WRITE_UUID
except ImportError:
    from tools.welock_owner_analysis import find_secrets
    from tools.welock_protocol import NOTIFY_UUID, WRITE_UUID

SCHEMA_VERSION = 3
LEGACY_SCHEMA_VERSIONS = (2,)
SUPPORTED_SCHEMA_VERSIONS = (2, 3)
TOOL_NAME = "welock_re_kit"
TOOL_VERSION = "3"
TOOL_VERSIONS = {2: ("1",), 3: ("2", "3")}

KNOWN_FRAME_LENGTHS = (0, 4, 19)
BATTERY_TOLERANCE_PERCENT = 1
REQUESTS = ("55_30", "55_44")
REQUEST_LENGTHS = {"55_30": 15, "55_44": 30}
MAX_FRAMES = 40
MAX_REQUESTS = len(REQUESTS)
MAX_GATT_ENTRIES = 20
MAX_POSITIONS = 64
STOP_REASONS = ("none", "write_error")

DOCUMENT_KEYS = {
    "schema",
    "tool",
    "tool_version",
    "created",
    "model",
    "cloud_battery_percent",
    "observation",
    "verdict",
}
OBSERVATION_KEYS = {"gatt", "requests", "frames", "frame_shapes", "unknown_shapes"}
OBSERVATION_KEYS_V3 = OBSERVATION_KEYS | {"capture"}
CAPTURE_KEYS = {
    "completed",
    "stop_reason",
    "stopped_request",
    "stopped_step",
    "notify_stop_error",
}
FRAME_KEYS = {"request", "index", "length", "hex", "classification"}
UNKNOWN_FRAME_KEYS = FRAME_KEYS | {"header_match", "position_matches"}
GATT_KEYS = {"service_uuids", "characteristics", "nus_write_uuid", "nus_notify_uuid"}
VERDICT_KEYS = {"status", "evidence", "checks", "next_action"}

READY_STATUS = "READY_FOR_STATUS_SUPPORT"
EXPERIMENTAL_STATUS = "EXPERIMENTAL_19B_FALLBACK"
NEEDS_DATA_STATUS = "NEEDS_MORE_DATA"
VALID_STATUSES = (READY_STATUS, EXPERIMENTAL_STATUS, NEEDS_DATA_STATUS)

UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HEX = re.compile(r"[0-9a-f]*")
CREDENTIAL_WORDS = re.compile(r"(?i)passw|access_token|bearer|token\s*[:=]")


def classify_frame(request: str, data: bytes) -> str:
    """Classify one notification without asserting unlock semantics."""
    if len(data) == 0:
        return "no_answer"
    if request == "55_30" and len(data) == 4 and data[:2] == b"\x55\x30":
        return "known_4b"
    if request == "55_30" and len(data) == 19 and data[:2] == b"\x55\x30":
        return "known_19b"
    if len(data) in (4, 19):
        return "unrecognised_prefix"
    return "unknown"


def allowed_hex(frame: dict[str, Any]) -> str | None:
    """Raw hex is stored only for known frame lengths; never for unknown layouts."""
    if frame["length"] == 0:
        return ""
    if frame["length"] in (4, 19):
        return frame["hex"]
    return None


def positions_by_variance(frames: Sequence[bytes], length: int) -> tuple[list[int], list[int]]:
    """Return (constant positions, varying positions) without revealing byte values."""
    if not frames or length == 0:
        return [], []
    constant = [index for index in range(length) if len({frame[index] for frame in frames}) == 1]
    varying = [index for index in range(length) if index not in constant]
    return constant, varying


def build_shapes(
    frames: Sequence[dict[str, Any]], schema: int = SCHEMA_VERSION
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Cluster recorded frames by (request, length) and report position variance only."""
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for frame in frames:
        key = (str(frame["request"]), int(frame["length"]))
        grouped.setdefault(key, []).append(frame)
    shapes: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    for (request, length), entries in sorted(grouped.items()):
        if length in KNOWN_FRAME_LENGTHS:
            known_samples: list[bytes] = []
            for frame in entries:
                text = frame.get("hex")
                if not isinstance(text, str):
                    continue
                payload = bytes.fromhex(text) if text else b""
                if length != len(payload):
                    continue
                known_samples.append(payload)
            constant, varying = positions_by_variance(known_samples, length)
            shapes.append(
                {
                    "request": request,
                    "length": length,
                    "count": len(known_samples),
                    "constant_positions": constant,
                    "varying_positions": varying,
                }
            )
        elif schema >= 3:
            # Schema 3 records only privacy-safe shape metadata: whether the frame starts
            # with the expected header and which positions equal the first frame of its
            # (request, length) group. No byte values are stored or derivable from it.
            header_matches = sum(1 for frame in entries if frame.get("header_match") is True)
            matches = [frame.get("position_matches") for frame in entries]
            constant_v3: list[int] | None
            varying_v3: list[int] | None
            if (
                length <= MAX_POSITIONS
                and matches
                and all(isinstance(item, list) for item in matches)
            ):
                varying_set: set[int] = set()
                for item in matches:
                    if not isinstance(item, list):
                        continue
                    same = set(item)
                    varying_set.update(
                        position for position in range(length) if position not in same
                    )
                varying_v3 = sorted(varying_set)
                constant_v3 = [
                    position for position in range(length) if position not in varying_set
                ]
            else:
                constant_v3, varying_v3 = None, None
            unknown.append(
                {
                    "request": request,
                    "length": length,
                    "count": len(entries),
                    "constant_positions": constant_v3,
                    "varying_positions": varying_v3,
                    "header_match_count": header_matches,
                }
            )
        else:
            # Schema 2 kept no per-frame shape metadata, so no positions can be computed.
            unknown.append(
                {
                    "request": request,
                    "length": length,
                    "count": len(entries),
                    "varying_positions": None,
                }
            )
    return shapes, unknown


def verdict_for(doc: dict[str, Any]) -> dict[str, Any]:
    """Recompute the verdict from redacted observations. Never trusts submitter claims."""
    obs = doc["observation"]
    gatt = obs["gatt"]
    frames = [f for f in obs["frames"] if f["request"] == "55_30" and f["length"] > 0]
    known_4b = [f for f in frames if f["classification"] == "known_4b"]
    known_19b = [f for f in frames if f["classification"] == "known_19b"]
    unknown_30 = [f for f in obs["unknown_shapes"] if f["request"] == "55_30"]
    standard_nus = (
        gatt["nus_write_uuid"].lower() == WRITE_UUID
        and gatt["nus_notify_uuid"].lower() == NOTIFY_UUID
    )
    battery = doc["cloud_battery_percent"]
    battery_ok: bool | None = None
    battery_within_tolerance = False
    if battery is not None and (known_4b or known_19b):
        if known_4b:
            # Keep the 4-byte contract exact; only the extended 19-byte layout
            # may use the documented one-point tolerance in schema 3.
            battery_ok = all(bytes.fromhex(f["hex"])[3] == battery for f in known_4b)
        else:
            observed_battery = [bytes.fromhex(f["hex"])[2] for f in known_19b]
            if all(value == battery for value in observed_battery):
                battery_ok = True
            else:
                battery_ok = bool(
                    _battery_tolerance_enabled(doc)
                    and len(observed_battery) >= 2
                    and len(set(observed_battery)) == 1
                    and abs(observed_battery[0] - battery) <= BATTERY_TOLERANCE_PERCENT
                    and not unknown_30
                )
                battery_within_tolerance = battery_ok

    checks = {
        "standard_nus": standard_nus,
        "known_4b_count": len(known_4b),
        "known_19b_count": len(known_19b),
        "battery_field_matches_cloud": battery_ok,
        "challenge_field_verified": False,
        "unlock_verified": False,
    }
    evidence: list[str] = []
    reasons: list[str] = []
    if standard_nus:
        evidence.append("standard_nus_uuids")
    else:
        reasons.append("nonstandard_nus")
    capture = obs.get("capture")
    if isinstance(capture, dict):
        if capture.get("completed") is False:
            reasons.append("capture_interrupted")
        if capture.get("notify_stop_error") is True:
            reasons.append("notify_stop_failed")
    if len(known_4b) >= 2 and not known_19b and not unknown_30:
        evidence.append("known_4b_status_layout")
        if battery_ok is True:
            evidence.append("battery_byte_matches_cloud")
        elif battery_ok is False:
            reasons.append("battery_mismatch")
        if standard_nus and battery_ok is not False:
            status = READY_STATUS
            next_action = "owner_review_status_mapping"
        else:
            status, next_action = NEEDS_DATA_STATUS, "collect_more_read_only_captures"
    elif len(known_19b) >= 2 and not known_4b:
        evidence.append("known_19b_status_layout")
        evidence.append("unlock_fail_closed")
        if battery_within_tolerance:
            evidence.append("battery_byte_within_tolerance")
        if battery_ok is False:
            reasons.append("battery_mismatch")
        status = (
            EXPERIMENTAL_STATUS if standard_nus and battery_ok is not False else NEEDS_DATA_STATUS
        )
        next_action = (
            "hardware_and_app_correlation_required"
            if status == EXPERIMENTAL_STATUS
            else "collect_more_read_only_captures"
        )
    else:
        if not frames:
            reasons.append("no_status_frames")
        if len(frames) < 2:
            reasons.append("too_few_frames")
        if unknown_30:
            reasons.append("unknown_frame_shapes")
        if known_4b and known_19b:
            reasons.append("mixed_status_layouts")
        status, next_action = NEEDS_DATA_STATUS, "collect_more_read_only_captures"
    if isinstance(capture, dict) and (
        capture.get("completed") is False or capture.get("notify_stop_error") is True
    ):
        # A partial capture or failed notification cleanup must never look ready.
        status, next_action = NEEDS_DATA_STATUS, "collect_more_read_only_captures"
    return {
        "status": status,
        "evidence": evidence,
        "checks": checks,
        "next_action": next_action,
        "reasons": reasons if status == NEEDS_DATA_STATUS else [],
    }


def _battery_tolerance_enabled(doc: dict[str, Any]) -> bool:
    """Keep schema-3 tool_version 2 and legacy schema 2 on exact battery checks."""
    schema = doc.get("schema", SCHEMA_VERSION)
    if not isinstance(schema, int) or isinstance(schema, bool) or schema < 3:
        return False
    tool_version = doc.get("tool_version")
    return isinstance(tool_version, str) and tool_version.isdigit() and int(tool_version) >= 3


def validate_document(doc: Any) -> list[str]:
    """Return field names that violate the contract. Never returns values."""
    if not isinstance(doc, dict):
        return ["document"]
    problems: list[str] = []
    if set(doc) != DOCUMENT_KEYS:
        problems.append("keys")
    schema = doc.get("schema")
    if type(schema) is not int or schema not in SUPPORTED_SCHEMA_VERSIONS:
        problems.append("schema")
        return problems
    if doc.get("tool") != TOOL_NAME:
        problems.append("tool")
    if doc.get("tool_version") not in TOOL_VERSIONS[schema]:
        problems.append("tool_version")
    if not isinstance(doc.get("model"), str) or not re.fullmatch(
        r"[A-Za-z0-9]{3,32}", doc["model"]
    ):
        problems.append("model")
    battery = doc.get("cloud_battery_percent")
    if battery is not None and (type(battery) is not int or not 0 <= battery <= 100):
        problems.append("cloud_battery_percent")
    created = doc.get("created")
    try:
        datetime.strptime(str(created), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        problems.append("created")

    obs = doc.get("observation")
    expected_obs = OBSERVATION_KEYS_V3 if schema >= 3 else OBSERVATION_KEYS
    if not isinstance(obs, dict) or set(obs) != expected_obs:
        problems.append("observation")
        return problems
    problems.extend(_gatt_problems(obs["gatt"]))
    problems.extend(_requests_problems(obs["requests"]))
    problems.extend(_frames_problems(obs["frames"], schema))
    problems.extend(
        _shapes_problems(obs["frame_shapes"], obs["unknown_shapes"], obs["frames"], schema)
    )
    if schema >= 3:
        problems.extend(_capture_problems(obs["capture"], obs["requests"]))
    if not problems:
        problems.extend(_verdict_problems(doc.get("verdict"), doc))
    return problems


def _uuid_list_problems(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_GATT_ENTRIES:
        return [name]
    if not all(isinstance(item, str) and UUID.fullmatch(item) for item in value):
        return [name + ".uuid"]
    return []


def _gatt_problems(gatt: Any) -> list[str]:
    if not isinstance(gatt, dict) or set(gatt) != GATT_KEYS:
        return ["observation.gatt"]
    problems = _uuid_list_problems(gatt["service_uuids"], "observation.gatt.service_uuids")
    for field in ("nus_write_uuid", "nus_notify_uuid"):
        value = gatt[field]
        if value is not None and not (isinstance(value, str) and UUID.fullmatch(value)):
            problems.append("observation.gatt." + field)
    chars = gatt["characteristics"]
    if not isinstance(chars, list) or len(chars) > MAX_GATT_ENTRIES:
        problems.append("observation.gatt.characteristics")
    else:
        for index, char in enumerate(chars):
            key = f"observation.gatt.characteristics[{index}]"
            if not isinstance(char, dict) or set(char) != {"uuid", "properties"}:
                problems.append(key)
                continue
            if not (isinstance(char["uuid"], str) and UUID.fullmatch(char["uuid"])):
                problems.append(key + ".uuid")
            props = char["properties"]
            if (
                not isinstance(props, list)
                or len(props) > 16
                or not all(isinstance(p, str) and re.fullmatch(r"[a-z_-]{1,24}", p) for p in props)
            ):
                problems.append(key + ".properties")
    return problems


def _requests_problems(requests: Any) -> list[str]:
    if not isinstance(requests, list) or not 1 <= len(requests) <= MAX_REQUESTS:
        return ["observation.requests"]
    problems: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(requests):
        name = f"observation.requests[{index}]"
        if not isinstance(item, dict) or set(item) != {"kind", "length", "count"}:
            problems.append(name)
            continue
        kind = item["kind"]
        if kind not in REQUESTS or kind in seen:
            problems.append(name + ".kind")
        seen.add(kind)
        if type(item["length"]) is not int or item["length"] != REQUEST_LENGTHS.get(kind):
            problems.append(name + ".length")
        if type(item["count"]) is not int or not 1 <= item["count"] <= 20:
            problems.append(name + ".count")
    return problems


def _capture_problems(capture: Any, requests: Any) -> list[str]:
    if not isinstance(capture, dict) or set(capture) != CAPTURE_KEYS:
        return ["observation.capture"]
    problems: list[str] = []
    if type(capture["completed"]) is not bool:
        problems.append("observation.capture.completed")
    if capture["stop_reason"] not in STOP_REASONS:
        problems.append("observation.capture.stop_reason")
    if capture["stop_reason"] == "none":
        if capture["completed"] is not True:
            problems.append("observation.capture.completed")
        if capture["stopped_request"] is not None:
            problems.append("observation.capture.stopped_request")
        if capture["stopped_step"] is not None:
            problems.append("observation.capture.stopped_step")
    elif capture["stop_reason"] == "write_error":
        if capture["completed"] is not False:
            problems.append("observation.capture.completed")
        stopped_request = capture["stopped_request"]
        if stopped_request not in REQUESTS:
            problems.append("observation.capture.stopped_request")
        step = capture["stopped_step"]
        if type(step) is not int or not 1 <= step <= 20:
            problems.append("observation.capture.stopped_step")
        elif isinstance(requests, list) and stopped_request in REQUESTS:
            requested = [
                item["count"]
                for item in requests
                if isinstance(item, dict) and item.get("kind") == stopped_request
            ]
            if not requested or step > requested[0]:
                problems.append("observation.capture.stopped_step")
    if type(capture["notify_stop_error"]) is not bool:
        problems.append("observation.capture.notify_stop_error")
    return problems


def _frames_problems(frames: Any, schema: int) -> list[str]:
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        return ["observation.frames"]
    problems: list[str] = []
    seen_unknown: set[tuple[str, int]] = set()
    for index, frame in enumerate(frames):
        name = f"observation.frames[{index}]"
        if not isinstance(frame, dict):
            problems.append(name)
            continue
        classification = frame.get("classification")
        expected_keys = (
            UNKNOWN_FRAME_KEYS if schema >= 3 and classification == "unknown" else FRAME_KEYS
        )
        if set(frame) != expected_keys:
            problems.append(name)
            continue
        if frame["request"] not in REQUESTS:
            problems.append(name + ".request")
        if type(frame["index"]) is not int or not 1 <= frame["index"] <= MAX_FRAMES:
            problems.append(name + ".index")
        length = frame["length"]
        if type(length) is not int or not 0 <= length <= 1024:
            problems.append(name + ".length")
            continue
        if length not in KNOWN_FRAME_LENGTHS:
            if frame["hex"] is not None:
                problems.append(name + ".hex")
            if frame["classification"] != "unknown":
                problems.append(name + ".classification")
            if schema >= 3:
                problems.extend(_unknown_metadata_problems(name, frame, length, seen_unknown))
            continue
        text = frame["hex"]
        if not isinstance(text, str) or len(text) != 2 * length or not HEX.fullmatch(text):
            problems.append(name + ".hex")
            continue
        expected_class = classify_frame(frame["request"], bytes.fromhex(text))
        if frame["classification"] != expected_class:
            problems.append(name + ".classification")
    return problems


def _unknown_metadata_problems(
    name: str,
    frame: dict[str, Any],
    length: int,
    seen_unknown: set[tuple[str, int]],
) -> list[str]:
    problems: list[str] = []
    if type(frame.get("header_match")) is not bool:
        problems.append(name + ".header_match")
    matches = frame.get("position_matches")
    key = (frame["request"], length)
    first = key not in seen_unknown
    seen_unknown.add(key)
    if length > MAX_POSITIONS:
        if matches is not None:
            problems.append(name + ".position_matches")
        return problems
    if (
        not isinstance(matches, list)
        or not all(type(item) is int for item in matches)
        or matches != sorted(set(matches))
        or any(not 0 <= item < length for item in matches)
    ):
        problems.append(name + ".position_matches")
        return problems
    if first and matches != list(range(length)):
        problems.append(name + ".position_matches")
    return problems


def _shapes_problems(
    shapes: Any,
    unknown: Any,
    frames: Sequence[dict[str, Any]],
    schema: int,
) -> list[str]:
    if not isinstance(shapes, list) or not isinstance(unknown, list):
        return ["observation.frame_shapes", "observation.unknown_shapes"]
    expected_shapes, expected_unknown = build_shapes(frames, schema)
    if shapes != expected_shapes:
        return ["observation.frame_shapes"]
    if unknown != expected_unknown:
        return ["observation.unknown_shapes"]
    return []


def _verdict_problems(verdict: Any, doc: dict[str, Any]) -> list[str]:
    if not isinstance(verdict, dict) or set(verdict) != VERDICT_KEYS | {"reasons"}:
        return ["verdict"]
    if verdict["status"] not in VALID_STATUSES:
        return ["verdict.status"]
    recomputed = verdict_for(doc)
    if verdict["status"] != recomputed["status"]:
        return ["verdict.status"]
    if verdict["checks"] != recomputed["checks"]:
        return ["verdict.checks"]
    if verdict["evidence"] != recomputed["evidence"] or verdict["reasons"] != recomputed["reasons"]:
        return ["verdict.evidence"]
    if not isinstance(verdict["next_action"], str):
        return ["verdict.next_action"]
    return []


def recheck_secrets(text: str) -> list[str]:
    """Pattern check on a submitted document; returns finding categories only."""
    findings = find_secrets(text, [])
    findings += [label for label, pattern in _patterns().items() if pattern.search(text)]
    if CREDENTIAL_WORDS.search(text):
        findings.append("credential word")
    return sorted(set(findings))


def _patterns() -> dict[str, re.Pattern[str]]:
    from tools import welock_owner_analysis as owner

    return owner.SECRET_PATTERNS


def summarise(doc: dict[str, Any]) -> str:
    """One-line summary with counts and verdict only, never raw bytes."""
    shapes = ", ".join(
        f"{s['count']}x{s['request']}:{s['length']}B" for s in doc["observation"]["frame_shapes"]
    )
    unknown = ", ".join(
        f"{s['count']}x{s['request']}:{s['length']}B" for s in doc["observation"]["unknown_shapes"]
    )
    nus = "standard" if doc["verdict"]["checks"]["standard_nus"] else "other"
    parts = [
        f"model={doc['model']}",
        f"battery={doc['cloud_battery_percent']}%",
        f"nus={nus}",
        f"shapes=[{shapes}]",
    ]
    if unknown:
        parts.append(f"unknown=[{unknown}]")
    parts.append("verdict=" + doc["verdict"]["status"])
    return " ".join(parts)
