"""Community reverse-engineering kit: read-only capture and local result verification.

Run it on your own lock and your own account. The kit collects only read-only
observations: GATT inventory plus status replies to the two known status
requests (`55 30` and, optionally, `55 44`). It never sends an unlock command,
never calls the cloud unlock endpoint, and stores no account or Bluetooth
identifier. Unknown frame layouts are reduced to length, header match and
position equality only; no byte values are stored.

Usage:
  python tools/welock_re_kit.py --explain
  python tools/welock_re_kit.py [--account EMAIL] [--count 8] [--status-44 0] [--out-dir DIR]
  python tools/welock_re_kit.py --analyze welock-re-result-....json
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import getpass
import importlib.util
import json
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

try:
    import welock_re_contract as contract
    from welock_analysis_inbox import MAX_BODY_BYTES
    from welock_owner_analysis import (
        CONFIRM_PHRASE,
        NoLockNearby,
        TooManyLocksNearby,
        _format_address,
        discover_welock_macs,
        fetch_devices,
        find_secrets,
        free_target_path,
        normalise_mac,
        pick_device,
        write_document,
    )
    from welock_protocol import BATTERY_REQUEST, NOTIFY_UUID, STATUS_REQUEST, WRITE_UUID
except ImportError:
    from tools import welock_re_contract as contract
    from tools.welock_analysis_inbox import MAX_BODY_BYTES
    from tools.welock_owner_analysis import (
        CONFIRM_PHRASE,
        NoLockNearby,
        TooManyLocksNearby,
        _format_address,
        discover_welock_macs,
        fetch_devices,
        find_secrets,
        free_target_path,
        normalise_mac,
        pick_device,
        write_document,
    )
    from tools.welock_protocol import BATTERY_REQUEST, NOTIFY_UUID, STATUS_REQUEST, WRITE_UUID

MIN_PYTHON = (3, 10)
STATUS_TIMEOUT_SECONDS = 6.0
STATUS_GAP_SECONDS = 2.0
SCAN_TIMEOUT_SECONDS = 15.0
SETTLE_SECONDS = 0.2
DENIED_WRITE = "Only the two read-only status requests may be written."

ALLOWED_WRITES: dict[bytes, str] = {
    bytes(BATTERY_REQUEST): "55_30",
    bytes(STATUS_REQUEST): "55_44",
}

PLAN: tuple[str, ...] = (
    "Check your terminal and the required software (bleak).",
    "Read the disclaimer and type the exact confirmation phrase.",
    "Log in to the WeLock cloud once (read-only device list; password is never stored).",
    "Find your lock nearby by listening (about 15 seconds), then match it with your account.",
    "Inspect GATT services and characteristics. No settings are changed.",
    "Send the read-only 55 30 status request (and optionally 55 44) and record notifications.",
    "Show a preview. Nothing is saved yet.",
    "You decide whether to save one redacted local JSON file. Nothing is uploaded.",
)

DISCLAIMER: tuple[str, ...] = (
    "DISCLAIMER - WeLock community reverse-engineering kit (read-only)",
    "1. You run this only on your own lock and with your own WeLock account.",
    "2. One cloud login is performed to read your model name and cloud battery level. Your "
    "password is asked hidden and is never stored. The login may end your app session.",
    "3. Over Bluetooth only GATT discovery and the read-only status requests 55 30 and "
    "(optionally) 55 44 are sent. No unlock command is sent, no cloud unlock endpoint is "
    "called, and no lock setting or Bluetooth key is changed.",
    "4. The local result file contains model, cloud battery, GATT UUIDs and status frames "
    "of known lengths. Unknown layouts are reduced to their length, whether they start with "
    "the expected header, and which byte positions stay constant or vary; no raw bytes, "
    "account data, Bluetooth address or unlock command are stored.",
    "5. The result verdict can certify a status/battery layout only. It never certifies "
    "unlock or challenge semantics; those require separate hardware and app evidence.",
    "6. Read the whole file before you share it. The automatic secret check is a safeguard, "
    "not a guarantee. Delete the local file after sharing.",
    "7. The software is provided as is, without warranty. Use it where you can operate the "
    "lock by hand.",
    f"8. To continue, type exactly: {CONFIRM_PHRASE} (capital letters, exactly as shown). "
    "Any other answer cancels the program before any network or Bluetooth request.",
)


class ReadOnlyReLock:
    """Wraps the BLE client. Only the two read-only status requests are accepted."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self.notify_stop_error = False

    async def write(self, uuid: str, data: bytes) -> str:
        key = bytes(data)
        if uuid != WRITE_UUID or key not in ALLOWED_WRITES:
            raise PermissionError(DENIED_WRITE)
        await self._client.write_gatt_char(uuid, key, response=False)
        return ALLOWED_WRITES[key]

    async def start_notify(self, uuid: str, callback: Any) -> None:
        await self._client.start_notify(uuid, callback)

    async def stop_notify(self, uuid: str) -> None:
        try:
            await self._client.stop_notify(uuid)
        except Exception:
            # Cleanup must never mask a capture result or a more useful original error.
            self.notify_stop_error = True
            return


def gatt_from_services(services: Any) -> dict[str, Any]:
    """Extract UUIDs and characteristic properties. No values are read or stored."""
    service_uuids: list[str] = []
    characteristics: list[dict[str, Any]] = []
    for service in services or []:
        uuid = str(getattr(service, "uuid", "")).lower()
        if contract.UUID.fullmatch(uuid):
            service_uuids.append(uuid)
        for char in getattr(service, "characteristics", []) or []:
            char_uuid = str(getattr(char, "uuid", "")).lower()
            if not contract.UUID.fullmatch(char_uuid):
                continue
            props = getattr(char, "properties", None) or []
            properties = sorted({str(prop).lower() for prop in props if isinstance(prop, str)})
            characteristics.append({"uuid": char_uuid, "properties": properties})
    service_uuids = sorted(set(service_uuids))
    characteristics.sort(key=lambda item: (item["uuid"], item["properties"]))
    write_uuid = next(
        (item["uuid"] for item in characteristics if item["uuid"] == WRITE_UUID.lower()), None
    )
    notify_uuid = next(
        (item["uuid"] for item in characteristics if item["uuid"] == NOTIFY_UUID.lower()), None
    )
    return {
        "service_uuids": service_uuids,
        "characteristics": characteristics,
        "nus_write_uuid": write_uuid,
        "nus_notify_uuid": notify_uuid,
    }


async def collect_frames(
    lock: ReadOnlyReLock,
    count_30: int,
    count_44: int,
    timeout: float = STATUS_TIMEOUT_SECONDS,
    gap: float = STATUS_GAP_SECONDS,
    settle: float = SETTLE_SECONDS,
    progress: Callable[[str, int, int, bool], None] | None = None,
    outcome: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Send status requests and record redacted notification entries."""
    answers: asyncio.Queue[bytes] = asyncio.Queue()

    def on_notify(_sender: object, data: bytearray) -> None:
        answers.put_nowait(bytes(data))

    if outcome is not None:
        outcome.update(
            {
                "completed": True,
                "stop_reason": "none",
                "stopped_request": None,
                "stopped_step": None,
                "notify_stop_error": False,
            }
        )
    frames: list[dict[str, Any]] = []
    unknown_reference: dict[tuple[str, int], bytes] = {}
    requests: list[tuple[bytes, int]] = []
    if count_30:
        requests.append((bytes(BATTERY_REQUEST), count_30))
    if count_44:
        requests.append((bytes(STATUS_REQUEST), count_44))

    index = 0
    await lock.start_notify(NOTIFY_UUID, on_notify)
    try:
        stop_capture = False
        for payload, amount in requests:
            kind = "55_30" if payload == bytes(BATTERY_REQUEST) else "55_44"
            try:
                kind = await lock.write(WRITE_UUID, payload)
            except Exception:
                if progress is not None:
                    progress(kind, 1, amount, False)
                if outcome is not None:
                    outcome.update(
                        {
                            "completed": False,
                            "stop_reason": "write_error",
                            "stopped_request": kind,
                            "stopped_step": 1,
                        }
                    )
                stop_capture = True
                break
            for step in range(1, amount + 1):
                if step > 1:
                    try:
                        kind = await lock.write(WRITE_UUID, payload)
                    except Exception:
                        if progress is not None:
                            progress(kind, step, amount, False)
                        if outcome is not None:
                            outcome.update(
                                {
                                    "completed": False,
                                    "stop_reason": "write_error",
                                    "stopped_request": kind,
                                    "stopped_step": step,
                                }
                            )
                        stop_capture = True
                        break
                try:
                    data = await asyncio.wait_for(answers.get(), timeout)
                    got = True
                except asyncio.TimeoutError:
                    data = b""
                    got = False
                if settle > 0:
                    await asyncio.sleep(settle)
                    while not answers.empty():
                        extra = answers.get_nowait()
                        if not data:
                            data, got = extra, True
                index += 1
                classification = contract.classify_frame(kind, data)
                frame: dict[str, Any] = {
                    "request": kind,
                    "index": index,
                    "length": len(data),
                    "hex": contract.allowed_hex(
                        {
                            "length": len(data),
                            "hex": data.hex() if classification != "unknown" else None,
                        }
                    ),
                    "classification": classification,
                }
                if classification == "unknown":
                    header = (
                        bytes(BATTERY_REQUEST[:2]) if kind == "55_30" else bytes(STATUS_REQUEST[:2])
                    )
                    frame["header_match"] = len(data) >= 2 and data[:2] == header
                    reference = unknown_reference.setdefault((kind, len(data)), data)
                    if len(data) <= contract.MAX_POSITIONS:
                        frame["position_matches"] = [
                            position
                            for position in range(len(data))
                            if data[position] == reference[position]
                        ]
                    else:
                        frame["position_matches"] = None
                frames.append(frame)
                if progress is not None:
                    progress(kind, step, amount, got)
                if gap > 0:
                    await asyncio.sleep(gap)
            if stop_capture:
                break
    finally:
        await lock.stop_notify(NOTIFY_UUID)
        if outcome is not None:
            outcome["notify_stop_error"] = bool(getattr(lock, "notify_stop_error", False))
    return frames


def build_document(
    model: str,
    cloud_battery: int | None,
    gatt: dict[str, Any],
    requests: Sequence[dict[str, Any]],
    frames: Sequence[dict[str, Any]],
    created: datetime,
    capture: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a contract-compliant document and recompute its verdict."""
    shapes, unknown = contract.build_shapes(frames)
    capture_state = {
        "completed": True,
        "stop_reason": "none",
        "stopped_request": None,
        "stopped_step": None,
        "notify_stop_error": False,
    }
    if capture is not None:
        capture_state.update(copy.deepcopy(capture))
    document: dict[str, Any] = {
        "schema": contract.SCHEMA_VERSION,
        "tool": contract.TOOL_NAME,
        "tool_version": contract.TOOL_VERSION,
        "created": created.strftime("%Y-%m-%dT%H:%M:%S"),
        "model": model,
        "cloud_battery_percent": cloud_battery,
        "observation": {
            "gatt": copy.deepcopy(gatt),
            "requests": copy.deepcopy(list(requests)),
            "frames": copy.deepcopy(list(frames)),
            "frame_shapes": shapes,
            "unknown_shapes": unknown,
            "capture": capture_state,
        },
        "verdict": {},
    }
    document["verdict"] = contract.verdict_for(document)
    return document


def confirm_disclaimer(ask: Callable[[str], str], out: TextIO | None = None) -> bool:
    out = out or sys.stdout
    for line in DISCLAIMER:
        out.write(line + "\n")
    try:
        answer = ask(f"To continue, type exactly {CONFIRM_PHRASE}: ")
    except (EOFError, KeyboardInterrupt):
        out.write("\nNo confirmation given. Cancelled. Nothing was done.\n")
        return False
    if answer.strip() == CONFIRM_PHRASE:
        return True
    out.write("Confirmation not given. Cancelled. Nothing was done.\n")
    return False


def print_plan(out: TextIO | None = None) -> None:
    out = out or sys.stdout
    out.write(f"The community reverse-engineering kit has {len(PLAN)} steps:\n")
    for number, text in enumerate(PLAN, start=1):
        out.write(f"  {number}. {text}\n")
    out.write(
        "\n--explain only shows this plan. It does not use the internet, Bluetooth, your\n"
        "password or the disk. Run without --explain to capture; --analyze checks a file.\n"
    )


def capture_summary(document: dict[str, Any]) -> str:
    capture = document.get("observation", {}).get("capture")
    if not isinstance(capture, dict):
        return "not recorded"
    if capture.get("completed"):
        text = "complete"
    else:
        text = (
            f"interrupted ({capture.get('stop_reason')} at "
            f"{capture.get('stopped_request')} step {capture.get('stopped_step')})"
        )
    if capture.get("notify_stop_error"):
        text += "; notification stop failed"
    return text


def preview_text(document: dict[str, Any], folder: Path) -> str:
    return (
        "\nPreview (nothing is saved yet):\n"
        f"  Model:            {document['model']}\n"
        f"  Battery (cloud):  {document['cloud_battery_percent']} %\n"
        f"  Capture:          {capture_summary(document)}\n"
        f"  Verdict:          {document['verdict']['status']}\n"
        f"  Next action:      {document['verdict']['next_action']}\n"
        f"  Folder:           {folder}\n\n"
        "The preview does not show raw frames on purpose. Read the whole file before sharing it.\n"
    )


def fetch_owner_context(
    account: str | None, ask: Callable[[str], str]
) -> tuple[str, int | None, str, list[str]]:
    """Read-only cloud device match. Returns (model, cloud_battery, ble_address, known_values)."""
    from tools.welock_cloud_login import CloudError, CloudSession

    login = account or ask("WeLock account (e-mail): ").strip()
    password = getpass.getpass("WeLock password (hidden, nothing is shown while you type): ")
    session = CloudSession()
    try:
        session.authenticate(login, password)
        del password
        devices = fetch_devices(session)
    except CloudError as exc:
        raise RuntimeError(f"Could not log in or load your locks. Details: {exc}") from None
    if not devices:
        raise RuntimeError("No locks were found in your account.")
    nearby = asyncio.run(discover_welock_macs(SCAN_TIMEOUT_SECONDS))
    device, entry = pick_device(devices, set(nearby))
    address = next(mac for mac in nearby if mac == normalise_mac(str(entry.get("deviceMac", ""))))
    battery = entry.get("power")
    cloud_battery = (
        int(battery) if isinstance(battery, (int, str)) and str(battery).isdigit() else None
    )
    known = [
        login,
        str(device.get("deviceNumber") or ""),
        str(entry.get("deviceName") or ""),
        _format_address(address),
        str(entry.get("deviceMac") or ""),
    ]
    return str(device.get("model") or ""), cloud_battery, _format_address(address), known


async def capture(
    address: str, count_30: int, count_44: int
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Connect to the lock, inspect GATT, and capture status notifications."""
    from bleak import BleakClient, BleakScanner

    device = await BleakScanner.find_device_by_address(address, timeout=SCAN_TIMEOUT_SECONDS)
    if device is None:
        raise RuntimeError("The lock was not found. Move closer and try again.")

    client = BleakClient(device, timeout=SCAN_TIMEOUT_SECONDS)
    gatt: dict[str, Any] = gatt_from_services(None)
    frames: list[dict[str, Any]] = []
    outcome: dict[str, Any] = {}
    try:
        try:
            await client.connect()
        except Exception:
            raise RuntimeError("Bluetooth connection failed. Move closer and try again.") from None
        gatt = gatt_from_services(getattr(client, "services", None))
        lock = ReadOnlyReLock(client)
        frames = await collect_frames(
            lock,
            count_30,
            count_44,
            progress=lambda kind, step, amount, got: print(
                f"  {kind} {step} of {amount}: "
                + ("notification received" if got else "no answer in time or write was interrupted")
            ),
            outcome=outcome,
        )
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
    return gatt, frames, outcome


def save_checked(document: dict[str, Any], known: Sequence[str], out_dir: Path) -> Path:
    """Validate contract + secrets before writing one non-overwriting local file."""
    text = json.dumps(document, indent=2, ensure_ascii=True) + "\n"
    if len(text.encode("ascii")) > MAX_BODY_BYTES:
        raise ValueError("document too large")
    findings = contract.recheck_secrets(text) + find_secrets(text, known)
    if findings:
        raise PermissionError("secret check failed: " + ", ".join(sorted(set(findings))))
    problems = contract.validate_document(document)
    if problems:
        raise ValueError("contract check failed: " + ", ".join(problems))
    return write_document(out_dir, document, known)


def analyze(path: Path, out: TextIO | None = None) -> int:
    """Offline verification of an existing result document. No BLE, cloud or writes."""
    out = out or sys.stdout
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        out.write("Could not read the file.\n")
        return 1
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        out.write("Refused: file too large.\n")
        return 1
    findings = contract.recheck_secrets(raw)
    if findings:
        # Never print finding categories or matched values.
        out.write("Refused: secret suspicion. Review the file locally.\n")
        return 1
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError:
        out.write("Refused: invalid JSON.\n")
        return 1
    problems = contract.validate_document(doc)
    if problems:
        out.write("Contract failure (" + ", ".join(problems) + ").\n")
        return 1
    out.write(contract.summarise(doc) + "\n")
    out.write("Capture: " + capture_summary(doc) + "\n")
    out.write("Evidence: " + ", ".join(doc["verdict"]["evidence"]) + "\n")
    if doc["verdict"]["reasons"]:
        out.write("Open points: " + ", ".join(doc["verdict"]["reasons"]) + "\n")
    out.write("Next action: " + doc["verdict"]["next_action"] + "\n")
    out.write("Unlock and challenge semantics are not certified by this kit.\n")
    return 0


def run(args: argparse.Namespace, ask: Callable[[str], str]) -> int:
    step = 0
    total = len(PLAN)

    def announce(number: int) -> None:
        print(f"\nStep {number}/{total}: {PLAN[number - 1]}")

    step = 2
    announce(step)
    if not confirm_disclaimer(ask, sys.stdout):
        return 1

    step = 3
    announce(step)
    try:
        model, battery, address, known = fetch_owner_context(args.account, ask)
    except (NoLockNearby, TooManyLocksNearby, RuntimeError, OSError) as exc:
        print(f"Cloud or device match failed: {exc}")
        return 1

    step = 4
    announce(step)
    print("One of your locks was matched by its Bluetooth advertisement. No other lock is touched.")

    step = 5
    announce(step)
    step = 6
    announce(step)
    try:
        gatt, frames, outcome = asyncio.run(capture(address, args.count, args.status_44))
    except Exception as exc:
        print(f"Bluetooth step failed: {type(exc).__name__}")
        return 1
    requests = [
        {"kind": kind, "length": contract.REQUEST_LENGTHS[kind], "count": amount}
        for kind, amount in (("55_30", args.count), ("55_44", args.status_44))
        if amount
    ]
    document = build_document(
        model, battery, gatt, requests, frames, datetime.now(), capture=outcome
    )

    step = 7
    announce(step)
    path = free_target_path(args.out_dir, document)
    print(preview_text(document, args.out_dir))

    step = 8
    announce(step)
    if (
        ask(f"Save this file as {path.name}? Type yes to save, anything else cancels: ")
        .strip()
        .lower()
        != "yes"
    ):
        print("Not saved. Nothing was written.")
        return 1
    try:
        saved = save_checked(document, known, args.out_dir)
    except (PermissionError, ValueError, OSError) as exc:
        print(f"Not saved: {exc}. Nothing was kept.")
        return 1
    print(f"\nSaved: {saved}")
    print(
        "Read all of it before you share it, then delete it after sharing. Nothing was uploaded.\n"
        "Note: your WeLock app session may have ended. Sign in to the app again."
    )
    return 0


def main(argv: list[str] | None = None, ask: Callable[[str], str] | None = None) -> int:
    if sys.version_info < MIN_PYTHON:
        print(
            f"This script needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer. "
            f"You have {sys.version.split()[0]}."
        )
        return 2
    parser = argparse.ArgumentParser(description="Read-only community reverse-engineering kit.")
    parser.add_argument(
        "--explain", action="store_true", help="Show the plan and stop. No I/O at all."
    )
    parser.add_argument(
        "--analyze",
        type=Path,
        default=None,
        metavar="FILE",
        help="Validate and summarise an existing result file offline.",
    )
    parser.add_argument("--account", default=None, help="WeLock account (e-mail).")
    parser.add_argument(
        "--count", type=int, default=8, help="Number of read-only 55 30 status requests (1..20)."
    )
    parser.add_argument(
        "--status-44",
        type=int,
        default=0,
        help="Number of optional read-only 55 44 status requests (0..10).",
    )
    parser.add_argument("--out-dir", type=Path, default=Path.cwd(), help="Where to save the file.")
    args = parser.parse_args(argv)

    if args.explain:
        print_plan()
        return 0
    if args.analyze is not None:
        return analyze(args.analyze)
    if not 1 <= args.count <= 20 or not 0 <= args.status_44 <= 10:
        parser.error("--count must be 1..20 and --status-44 must be 0..10.")
    if importlib.util.find_spec("bleak") is None:
        print("Missing software: bleak. Install it once, then start this script again:")
        print(f'  "{sys.executable}" -m pip install --user bleak')
        return 2
    if ask is None:
        if not sys.stdin.isatty():
            print(
                "Error: start this script from a terminal window (PowerShell, Windows Terminal "
                "or the Terminal app), not from a pipe or an IDE run button."
            )
            return 1
        ask = input
    try:
        return run(args, ask)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was saved.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
