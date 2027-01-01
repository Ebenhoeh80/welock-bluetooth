"""Export a reproducible, fully redacted WeLock debug trace bundle.

The helper works locally without Home Assistant or Bluetooth access. It accepts
either the redacted trace list from the integration diagnostics, a JSON/JSONL
trace file or a plain text log excerpt, runs every value through the same
redaction rules as the integration trace log and writes one predictable JSON
bundle for issue reports. Raw secrets, tokens, nonces, MACs, serials, e-mails,
account/user IDs and long hex blocks are scrubbed by default.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REDACTED = "**REDACTED**"
REDACTED_MAC = "XX:XX:XX:XX:XX:XX"
REDACTED_EMAIL = "REDACTED_EMAIL"
REDACTED_TOKEN = "REDACTED_TOKEN"
REDACTED_HEX = "REDACTED_HEX"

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
        "payload",
        "raw",
        "frame",
        "hex",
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
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~/+= -]+?(?=\s|$|[,;\"'])")
_LABELED_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|access_token|refresh_token|token|authorization|nonce|"
    r"sign|signature|secret|api_key|jpushid|serial|device_number|device_id|user_id|"
    r"account_id|sn|randomFactorData|command|payload)\b([\"']?\s*[:=]\s*[\"']?)"
    r"([^\"'\s,;}\]]+)"
)
_UNLOCK_COMMAND_RE = re.compile(r"\bU1[A-Za-z0-9]{13}\b")
_LABELED_ID_RE = re.compile(
    r"(?i)\b(deviceNumber|deviceMac|deviceName|username|account|email|serial|cookie)\b"
    r"([\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}\]]+)"
)
_HEX_RE = re.compile(r"(?i)\b[0-9A-Fa-f]{24,}\b")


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
    text = _JWT_RE.sub(REDACTED_TOKEN, value)
    text = _BEARER_RE.sub(f"Bearer {REDACTED_TOKEN}", text)
    text = _LABELED_SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    text = _LABELED_ID_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    text = _UNLOCK_COMMAND_RE.sub(REDACTED, text)
    text = _EMAIL_RE.sub(REDACTED_EMAIL, text)
    text = _MAC_RE.sub(REDACTED_MAC, text)
    text = _MAC_RAW_RE.sub(REDACTED_MAC, text)
    return _HEX_RE.sub(REDACTED_HEX, text)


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
            return {
                str(key): (REDACTED if _is_sensitive_key(key) else redact_value(val, _seen=_seen))
                for key, val in value.items()
            }
        if isinstance(value, (list, tuple, set, frozenset)):
            return [redact_value(item, _seen=_seen) for item in value]
        return redact_text(repr(value))
    finally:
        _seen.discard(id(value))


def build_bundle(
    events: list[Any] | dict[str, Any],
    metadata: dict[str, Any] | None = None,
    *,
    max_events: int = 300,
) -> dict[str, Any]:
    """Build the redacted bundle from events and optional metadata."""
    if isinstance(events, dict):
        raw_events = events.get("events", [events])
        merged: dict[str, Any] = {}
        for source in (events.get("metadata"), metadata):
            if isinstance(source, dict):
                merged.update(source)
        metadata = merged
    else:
        raw_events = events
    if not isinstance(raw_events, list):
        raw_events = [raw_events]
    if max_events >= 0:
        raw_events = raw_events[-max_events:] if max_events else []
    redacted_events = redact_value(raw_events)
    if not isinstance(redacted_events, list):
        redacted_events = []
    redacted_metadata = redact_value(metadata or {})
    if not isinstance(redacted_metadata, dict):
        redacted_metadata = {}
    return {
        "tool": "welock_trace_bundle",
        "schema_version": 1,
        "redacted": True,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metadata": redacted_metadata,
        "events": redacted_events,
    }


def _parse_events(text: str) -> list[Any] | dict[str, Any]:
    """Parse a JSON trace, JSON lines or a plain log excerpt into events."""
    stripped = text.strip()
    if not stripped:
        return []
    try:
        loaded = json.loads(stripped)
    except json.JSONDecodeError:
        loaded = None
    if isinstance(loaded, (list, dict)):
        return loaded
    events: list[Any] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            events.append({"line": line})
        else:
            events.append(item)
    return events


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8", errors="replace")


def _default_out() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path("diagnostics") / f"welock-trace-{stamp}.json"


def build_arg_parser() -> argparse.ArgumentParser:
    """Return the CLI argument parser (also used by tests)."""
    parser = argparse.ArgumentParser(
        description="Create a redacted WeLock trace bundle from JSON events or a log excerpt."
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Input JSON/JSONL/text file, or '-' for stdin (default: stdin).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output JSON path (default: diagnostics/welock-trace-<ts>.json).",
    )
    parser.add_argument(
        "--model", default=None, help="Optional model label for the bundle metadata."
    )
    parser.add_argument("--note", default=None, help="Optional free-text note for the metadata.")
    parser.add_argument(
        "--max-events",
        type=int,
        default=300,
        help="Keep only the most recent N events (default: 300, 0 = none).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and write one redacted JSON bundle."""
    args = build_arg_parser().parse_args(argv)
    try:
        raw = _read_input(args.input)
    except OSError as err:
        print(f"Cannot read input: {type(err).__name__}", file=sys.stderr)
        return 2
    metadata: dict[str, Any] = {}
    if args.model:
        metadata["model"] = args.model
    if args.note:
        metadata["note"] = args.note
    bundle = build_bundle(_parse_events(raw), metadata, max_events=args.max_events)
    out = args.out or _default_out()
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as err:
        print(f"Cannot write output: {type(err).__name__}", file=sys.stderr)
        return 2
    print(f"Redacted trace bundle written: {out}")
    print(f"Events: {len(bundle['events'])}; secrets/identifiers are redacted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
