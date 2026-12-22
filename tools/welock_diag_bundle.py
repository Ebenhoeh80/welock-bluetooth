"""Collect a sanitized, read-only WeLock BLE diagnostic bundle for GitHub issues.

No unlock commands are sent. The bundle redacts the device address by default and
stores only status frames/metadata needed to debug connection or protocol issues.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from bleak import BleakClient, BleakScanner
except ImportError:  # pragma: no cover - handled at runtime
    BleakClient = None  # type: ignore[assignment,misc]
    BleakScanner = None  # type: ignore[assignment,misc]

try:
    import bleak

    BLEAK_VERSION = getattr(bleak, "__version__", "unknown")
except Exception:  # pragma: no cover
    BLEAK_VERSION = "missing"

try:
    from dependency_check import check_bleak_installed
    from welock_protocol import (
        BATTERY_REQUEST,
        NOTIFY_UUID,
        SERVICE_UUID,
        STATUS_REQUEST,
        WRITE_UUID,
        is_battery_response,
        is_status_response,
        is_unknown_status_response,
        parse_battery_response,
        parse_status_response,
    )
except ImportError:
    from tools.dependency_check import check_bleak_installed
    from tools.welock_protocol import (
        BATTERY_REQUEST,
        NOTIFY_UUID,
        SERVICE_UUID,
        STATUS_REQUEST,
        WRITE_UUID,
        is_battery_response,
        is_status_response,
        is_unknown_status_response,
        parse_battery_response,
        parse_status_response,
    )


def _redact_address(address: str) -> str:
    parts = [p for p in address.replace("-", ":").split(":") if p]
    if len(parts) == 6:
        return "XX:XX:XX:XX:XX:XX"
    return "REDACTED"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


_MAC_RE = re.compile(r"(?i)\b(?:[0-9A-F]{2}[:-]){5}[0-9A-F]{2}\b")
_EMAIL_RE = re.compile(
    r"(?i)\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"
)
_SECRET_RE = re.compile(
    r"(?i)(password|token|access_token|refresh_token|authorization|api_key|secret)"
    r"([\"'\s:=]+)([^\"'\s,}]+)"
)
_HEX_RE = re.compile(r"(?i)\b[0-9A-Fa-f]{32,}\b")


def _redact_text(value: Any) -> Any:
    """Scrub MACs, accounts and secrets from free-form exception data."""
    if isinstance(value, str):
        text = _MAC_RE.sub("XX:XX:XX:XX:XX:XX", value)
        text = _EMAIL_RE.sub(r"\1***@\2", text)
        text = _SECRET_RE.sub(r"\1\2REDACTED", text)
        return _HEX_RE.sub("REDACTED_HEX", text)
    if isinstance(value, dict):
        return {str(k): _redact_text(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_text(v) for v in value]
    return value


def _exc_details(exc: BaseException) -> dict[str, Any]:
    details: dict[str, Any] = {
        "type": type(exc).__name__,
        "module": type(exc).__module__,
        "message": _redact_text(str(exc)),
        "args": _redact_text(_json_safe(exc.args)),
    }
    for attr in ("reason", "code", "name", "description", "char_specifier", "request"):
        if hasattr(exc, attr):
            details[attr] = _redact_text(_json_safe(getattr(exc, attr)))
    return details


async def _collect(
    address: str, timeout: float, include_app_status: bool, include_raw_frames: bool
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "tool": "welock_diag_bundle",
        "version": 1,
        "created_utc": _now(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "python": sys.version.split()[0],
            "bleak": BLEAK_VERSION,
        },
        "input": {
            "address_redacted": _redact_address(address),
            "timeout_s": timeout,
            "include_app_status_request": include_app_status,
            "include_raw_frames": include_raw_frames,
        },
        "steps": [],
        "frames": [],
        "errors": [],
        "advice": [],
    }

    def step(name: str, ok: bool, **extra: Any) -> None:
        report["steps"].append({"name": name, "ok": ok, **_json_safe(extra)})

    if BleakScanner is None or BleakClient is None:
        ok, msg = check_bleak_installed()
        step("dependency", False, message=msg)
        report["errors"].append({"phase": "dependency", "message": msg})
        return report
    step("dependency", True, bleak=BLEAK_VERSION)

    device = await BleakScanner.find_device_by_address(address, timeout=timeout)
    if device is None:
        step("scan", False, message="device not found")
        report["errors"].append({"phase": "scan", "type": "NotFound"})
        report["advice"].append(
            "Wake the lock (touch knob), move adapter/proxy closer, close WeLock app, retry."
        )
        return report
    step(
        "scan", True, device_name=getattr(device, "name", None), rssi=getattr(device, "rssi", None)
    )

    try:
        async with BleakClient(device, timeout=timeout) as client:
            step("connect", True)
            service = client.services.get_service(SERVICE_UUID)
            if service is None:
                step("service", False, message="Nordic UART service missing")
                return report
            chars = {c.uuid.lower(): c for c in service.characteristics}
            step(
                "service",
                True,
                has_write=WRITE_UUID in chars,
                has_notify=NOTIFY_UUID in chars,
                char_count=len(chars),
            )
            if WRITE_UUID not in chars or NOTIFY_UUID not in chars:
                report["errors"].append({"phase": "service", "type": "MissingCharacteristic"})
                return report

            battery_seen = asyncio.Event()

            def on_notify(_sender: object, data: bytearray) -> None:
                raw = bytes(data)
                entry: dict[str, Any] = {
                    "ts_utc": _now(),
                    "len": len(raw),
                    "header": raw[:2].hex(),
                    "is_battery_response": is_battery_response(raw),
                    "is_status_response": is_status_response(raw),
                    "is_unknown_status_response": is_unknown_status_response(raw),
                }
                if include_raw_frames:
                    entry["hex"] = raw.hex()
                if is_battery_response(raw):
                    try:
                        parsed = parse_battery_response(raw)
                        entry["parsed"] = {
                            "random_factor_present": parsed.random_factor is not None,
                            "battery_present": parsed.battery is not None,
                            "battery": parsed.battery,
                            "has_status_frame": parsed.status_frame is not None,
                        }
                        if include_raw_frames and parsed.random_factor is not None:
                            entry["parsed"]["random_factor"] = parsed.random_factor
                    except Exception as exc:  # noqa: BLE001
                        entry["parse_error"] = _exc_details(exc)
                    battery_seen.set()
                elif is_status_response(raw):
                    try:
                        parsed = parse_status_response(raw)
                        entry["parsed"] = {
                            "random_factor_present": parsed.random_factor is not None,
                            "battery_present": parsed.battery is not None,
                            "battery": parsed.battery,
                            "has_random_factor_data": parsed.random_factor_data is not None,
                        }
                    except Exception as exc:  # noqa: BLE001
                        entry["parse_error"] = _exc_details(exc)
                elif is_unknown_status_response(raw):
                    entry["unknown_status"] = {
                        "shape": "5-byte 55 44 / type 0x00",
                        "decoded": False,
                        "cloud_request_allowed": False,
                        "unlock_write_allowed": False,
                    }
                    advice = (
                        "The lock returned an observed 5-byte 55 44 / type-0x00 status reply. "
                        "It is not decoded or used for cloud/unlock writes."
                    )
                    if advice not in report["advice"]:
                        report["advice"].append(advice)
                report["frames"].append(entry)

            await client.start_notify(chars[NOTIFY_UUID], on_notify)
            step("notify", True)

            try:
                await client.write_gatt_char(chars[WRITE_UUID], BATTERY_REQUEST, response=False)
                step("write_battery_request", True, hex=BATTERY_REQUEST.hex(), response=False)
            except Exception as exc:  # noqa: BLE001
                step("write_battery_request", False, **_exc_details(exc))
                report["errors"].append({"phase": "write_battery_request", **_exc_details(exc)})
                await client.stop_notify(chars[NOTIFY_UUID])
                return report

            try:
                await asyncio.wait_for(battery_seen.wait(), timeout=min(timeout, 8.0))
                step("battery_response", True)
            except Exception as exc:  # noqa: BLE001
                step("battery_response", False, **_exc_details(exc))
                report["errors"].append({"phase": "battery_response", **_exc_details(exc)})

            if include_app_status:
                try:
                    await client.write_gatt_char(chars[WRITE_UUID], STATUS_REQUEST, response=True)
                    step("write_status_request", True, hex=STATUS_REQUEST.hex(), response=True)
                    await asyncio.sleep(1.0)
                except Exception as exc:  # noqa: BLE001
                    step("write_status_request", False, **_exc_details(exc))
                    report["errors"].append({"phase": "write_status_request", **_exc_details(exc)})

            await client.stop_notify(chars[NOTIFY_UUID])
            step("stop_notify", True)
    except Exception as exc:  # noqa: BLE001
        report["errors"].append({"phase": "connection_or_exchange", **_exc_details(exc)})
        step("connect_or_exchange", False, **_exc_details(exc))
        msg = str(exc)
        if "Unlikely" in msg or "14" in msg:
            report["advice"].append(
                "GATT error 14/Unlikely Error: wake lock, close WeLock app, retry; try another adapter/proxy/HA host; attach this JSON."
            )

    return report


def _default_out() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path("diagnostics") / f"welock-diag-{stamp}.json"


async def main_async() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only WeLock BLE diagnostic bundle (no unlock)."
    )
    parser.add_argument("address", help="BLE MAC/address of the lock (redacted in output).")
    parser.add_argument("--timeout", type=float, default=20.0, help="Scan/connect timeout seconds.")
    parser.add_argument(
        "--include-app-status",
        action="store_true",
        help="Also send 55 44 status request (read-only).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output JSON path (default: diagnostics/welock-diag-<ts>.json).",
    )
    parser.add_argument(
        "--include-full-address",
        action="store_true",
        help="Keep full address in local file (NOT recommended for GitHub uploads).",
    )
    parser.add_argument(
        "--include-raw-frames",
        action="store_true",
        help="Include raw frame hex in local file. Use only when maintainer asks; may contain sensitive protocol bytes.",
    )
    args = parser.parse_args()

    report = await _collect(
        args.address, args.timeout, args.include_app_status, args.include_raw_frames
    )
    if args.include_full_address:
        report["input"]["address_full_local_only"] = args.address
    out = args.out or _default_out()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Diagnostic bundle written: {out}")
    print("No unlock command was sent.")
    if not args.include_raw_frames:
        print(
            "Raw frame hex omitted by default. Re-run with --include-raw-frames only if requested."
        )
    if report["errors"]:
        print(f"Errors: {len(report['errors'])} (see JSON).")
        return 1
    print("No errors recorded.")
    return 0


def main() -> int:
    try:
        return asyncio.run(main_async())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
