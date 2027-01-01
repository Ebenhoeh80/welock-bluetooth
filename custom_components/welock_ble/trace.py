"""Structured, redacted trace events for the WeLock integration.

Only small operational facts are recorded (steps, counts, status classes, ACK
shapes). Raw credentials, account identifiers, Bluetooth addresses, serials,
nonces, tokens and raw frames are never written to the ring buffer or the log.
Every value passes the redaction pass before it is stored or logged.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any

_LOGGER = logging.getLogger(__name__)

REDACTED = "**REDACTED**"
REDACTED_MAC = "XX:XX:XX:XX:XX:XX"
REDACTED_EMAIL = "REDACTED_EMAIL"
REDACTED_TOKEN = "REDACTED_TOKEN"
REDACTED_HEX = "REDACTED_HEX"
MAX_TRACE_EVENTS = 300

# Keys (normalised by lower-casing and removing separators) whose values are
# always sensitive, regardless of value type.
_SENSITIVE_KEYS = frozenset(
    {
        "token",
        "accesstoken",
        "refreshtoken",
        "idtoken",
        "password",
        "passwd",
        "authorization",
        "nonce",
        "sign",
        "signature",
        "secret",
        "apikey",
        "jpushid",
        "mac",
        "macaddress",
        "address",
        "devicemac",
        "devicenumber",
        "serial",
        "serialnumber",
        "sn",
        "username",
        "account",
        "email",
        "userid",
        "accountid",
        "openid",
        "blename",
        "devicename",
        "identifier",
        "identifierforvendor",
        "cookie",
        "setcookie",
        "randomfactordata",
        "command",
    }
)
_SENSITIVE_SUFFIXES = (
    "token",
    "password",
    "secret",
    "nonce",
    "accountid",
    "userid",
    "devicenumber",
    "serialnumber",
)

_MAC_RE = re.compile(r"(?i)\b(?:[0-9A-F]{2}[:-]){5}[0-9A-F]{2}\b")
_MAC_RAW_RE = re.compile(r"(?i)\b[0-9A-F]{12}\b")
_EMAIL_RE = re.compile(r"(?i)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_LABELED_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|access_token|refresh_token|token|authorization|nonce|"
    r"sign|signature|secret|api_key|jpushid|serial|device_number|device_id|user_id|"
    r"account_id|sn|command|payload|randomFactorData)\b"
    r"([\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}\]]+)"
)
_UNLOCK_COMMAND_RE = re.compile(r"\bU1[A-Za-z0-9]{13}\b")
_LABELED_ID_RE = re.compile(
    r"(?i)\b(deviceNumber|deviceMac|deviceName|username|account|email|serial|cookie)\b"
    r"([\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}\]]+)"
)
_HEX_RE = re.compile(r"(?i)\b[0-9A-Fa-f]{24,}\b")

_RUNTIME_LITERALS: dict[str, int] = {}
_RUNTIME_GUARD = threading.Lock()

_EVENTS: deque[dict[str, Any]] = deque(maxlen=MAX_TRACE_EVENTS)
_EVENT_GUARD = threading.Lock()


def register_sensitive_literal(value: str | None) -> None:
    """Remember an exact runtime value (e.g. configured account or address) for redaction."""
    if not isinstance(value, str) or len(value) < 3:
        return
    with _RUNTIME_GUARD:
        _RUNTIME_LITERALS[value] = _RUNTIME_LITERALS.get(value, 0) + 1


def unregister_sensitive_literal(value: str | None) -> None:
    """Drop one reference to a runtime literal (keeps values shared by other entries)."""
    if not isinstance(value, str) or len(value) < 3:
        return
    with _RUNTIME_GUARD:
        count = _RUNTIME_LITERALS.get(value, 0)
        if count <= 1:
            _RUNTIME_LITERALS.pop(value, None)
        else:
            _RUNTIME_LITERALS[value] = count - 1


def _current_literals() -> list[str]:
    with _RUNTIME_GUARD:
        values = list(_RUNTIME_LITERALS)
    return sorted(values, key=len, reverse=True)


def _normalise_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.casefold())


def _is_sensitive_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    normalised = _normalise_key(key)
    if normalised in _SENSITIVE_KEYS:
        return True
    return any(normalised.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES)


def redact_text(value: Any) -> Any:
    """Scrub identifiers, credentials and long hex values from one string."""
    if not isinstance(value, str):
        return value
    text = value
    for literal in _current_literals():
        if literal in text:
            text = text.replace(literal, REDACTED)
    text = _JWT_RE.sub(REDACTED_TOKEN, text)
    text = _BEARER_RE.sub(f"Bearer {REDACTED_TOKEN}", text)
    text = _LABELED_SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    text = _LABELED_ID_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    text = _UNLOCK_COMMAND_RE.sub(REDACTED, text)
    text = _EMAIL_RE.sub(REDACTED_EMAIL, text)
    text = _MAC_RE.sub(REDACTED_MAC, text)
    text = _MAC_RAW_RE.sub(REDACTED_MAC, text)
    return _HEX_RE.sub(REDACTED_HEX, text)


def _redact_mapping(value: dict[Any, Any], seen: set[int]) -> dict[str, Any]:
    """Redact a mapping, replacing sensitive-keyed values outright."""
    return {
        str(key): (REDACTED if _is_sensitive_key(key) else redact_value(val, _seen=seen))
        for key, val in value.items()
    }


def _redact_sequence(value: Any, seen: set[int]) -> list[Any]:
    """Redact every item of a list/tuple/set-like value."""
    return [redact_value(item, _seen=seen) for item in value]


def redact_value(value: Any, *, _seen: set[int] | None = None) -> Any:
    """Recursively redact a JSON-like value; bytes are reduced to their length."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, bytes | bytearray | memoryview):
        return f"<{len(bytes(value))} bytes redacted>"
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, BaseException):
        return {"type": type(value).__name__, "message": redact_text(str(value))}
    if _seen is None:
        _seen = set()
    if id(value) in _seen:
        return "<cycle>"
    _seen.add(id(value))
    try:
        if isinstance(value, dict):
            return _redact_mapping(value, _seen)
        if isinstance(value, (list, tuple, set, frozenset)):
            return _redact_sequence(value, _seen)
        return redact_text(repr(value))
    finally:
        _seen.discard(id(value))


def record_trace(component: str, step: str, **fields: Any) -> dict[str, Any]:
    """Store and debug-log one redacted trace event; never raises for bad fields."""
    event = redact_value(
        {
            "time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "component": component,
            "step": step,
            **fields,
        }
    )
    if not isinstance(event, dict):
        event = {"component": component, "step": step}
    with _EVENT_GUARD:
        _EVENTS.append(event)
    _LOGGER.debug("welock_trace %s", json.dumps(event, sort_keys=True, ensure_ascii=False))
    return event


def recent_trace() -> list[dict[str, Any]]:
    """Return a defensive copy of the bounded redacted trace ring."""
    with _EVENT_GUARD:
        return json.loads(json.dumps(list(_EVENTS)))


def clear_trace() -> None:
    """Clear the in-memory trace ring (for tests and explicit resets)."""
    with _EVENT_GUARD:
        _EVENTS.clear()


def export_trace_bundle(metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a reproducible, fully redacted trace bundle for local attachments."""
    return {
        "tool": "welock_trace_bundle",
        "schema_version": 1,
        "redacted": True,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metadata": redact_value(metadata or {}),
        "events": recent_trace(),
    }
