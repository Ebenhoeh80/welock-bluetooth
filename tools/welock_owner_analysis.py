"""Owner analysis for a WeLock lock: read-only, writes one JSON file you can share.

Run it on your own computer. It does the following:
1. Logs in to the WeLock cloud once (password asked hidden, never stored) and reads the model
   and the battery level of your lock from your account.
2. Finds your lock over Bluetooth and sends the read-only status request a few times.

It never sends an unlock command. The only write to the lock is the status request.
The file it writes contains no account data, no device number, no Bluetooth address and no
unlock command. Before writing, it checks the content for such data and refuses to write if it
finds any.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import re
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

try:
    from welock_cloud_login import DEVICES_PATH, CloudError, CloudSession, parse_response, post_form
    from welock_protocol import BATTERY_REQUEST, NOTIFY_UUID, WRITE_UUID
except ImportError:
    from tools.welock_cloud_login import (
        DEVICES_PATH,
        CloudError,
        CloudSession,
        parse_response,
        post_form,
    )
    from tools.welock_protocol import BATTERY_REQUEST, NOTIFY_UUID, WRITE_UUID

TOOL_VERSION = "1"
SCHEMA_VERSION = 1
STATUS_COUNT = 5
STATUS_GAP_SECONDS = 2.0
STATUS_TIMEOUT_SECONDS = 6.0
SCAN_TIMEOUT_SECONDS = 15.0

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "Bluetooth address": re.compile(r"(?i)(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2}"),
    "e-mail address": re.compile(r"[^\s@\"]+@[^\s@\"]+\.[^\s@\"]+"),
    "unlock command": re.compile(r"U1[0-9A-Za-z]{13}"),
}


class SecretFound(Exception):
    """The document contains data that must not leave the computer."""


class ReadOnlyLock:
    """Wraps the BLE client. The only write it accepts is the status request."""

    def __init__(self, client: Any) -> None:
        self._client = client

    async def write(self, uuid: str, data: bytes) -> None:
        if uuid != WRITE_UUID or bytes(data) != BATTERY_REQUEST:
            raise PermissionError("Only the read-only status request may be written.")
        await self._client.write_gatt_char(uuid, bytes(data), response=False)

    async def start_notify(self, uuid: str, callback: Any) -> None:
        await self._client.start_notify(uuid, callback)

    async def stop_notify(self, uuid: str) -> None:
        await self._client.stop_notify(uuid)


async def collect_status_frames(
    lock: ReadOnlyLock,
    count: int = STATUS_COUNT,
    gap: float = STATUS_GAP_SECONDS,
    timeout: float = STATUS_TIMEOUT_SECONDS,
) -> list[bytes]:
    """Send the status request `count` times. An empty entry means no answer in time."""
    answers: asyncio.Queue[bytes] = asyncio.Queue()

    def on_notify(_sender: object, data: bytearray) -> None:
        answers.put_nowait(bytes(data))

    collected: list[bytes] = []
    await lock.start_notify(NOTIFY_UUID, on_notify)
    try:
        for _ in range(count):
            await lock.write(WRITE_UUID, BATTERY_REQUEST)
            try:
                collected.append(await asyncio.wait_for(answers.get(), timeout))
            except asyncio.TimeoutError:
                collected.append(b"")
            await asyncio.sleep(gap)
    finally:
        await lock.stop_notify(NOTIFY_UUID)
    return collected


ALLOWED_FRAME_LENGTHS = (0, 4, 19)  # 0 = no answer in time; 4 and 19 are the known layouts


def build_document(
    model: str,
    cloud_battery: int | None,
    frames: Sequence[bytes],
    created: datetime,
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for frame in frames:
        if len(frame) in ALLOWED_FRAME_LENGTHS:
            entries.append({"length": len(frame), "hex": frame.hex()})
        else:
            # Unknown layouts are only counted, never stored, so nothing unexpected leaves the computer.
            entries.append({"length": len(frame), "hex": None})
    return {
        "schema": SCHEMA_VERSION,
        "tool": "welock_owner_analysis",
        "tool_version": TOOL_VERSION,
        "created": created.strftime("%Y-%m-%dT%H:%M:%S"),
        "model": model,
        "cloud_battery_percent": cloud_battery,
        "status_frames": entries,
    }


def identifier_variants(value: str) -> set[str]:
    """Forms in which an identifier may show up in hex or text: as given, and for MACs also
    without separators and byte-reversed."""
    forms = {value.lower()}
    compact = re.sub(r"[^0-9a-f]", "", value.lower())
    if len(compact) == 12:
        forms.add(compact)
        reversed_bytes = "".join(compact[i : i + 2] for i in range(10, -2, -2))
        forms.add(reversed_bytes)
    return {form for form in forms if len(form) >= 6}


def find_secrets(text: str, known_values: Sequence[str]) -> list[str]:
    """Return the kinds of secret found. Never returns the secret itself."""
    findings = [label for label, pattern in SECRET_PATTERNS.items() if pattern.search(text)]
    lowered = text.lower()
    for value in known_values:
        if any(form in lowered for form in identifier_variants(value)):
            findings.append("account or device identifier")
            break
    return sorted(set(findings))


def write_document(directory: Path, document: dict[str, Any], known_values: Sequence[str]) -> Path:
    text = json.dumps(document, indent=2, ensure_ascii=True) + "\n"
    findings = find_secrets(text, known_values)
    if findings:
        raise SecretFound(", ".join(findings))
    model = re.sub(r"[^A-Za-z0-9]", "", str(document["model"])) or "unknown"
    stamp = str(document["created"]).replace(":", "").replace("-", "")
    path = directory / f"welock-analysis-{model}-{stamp}.json"
    # Mode "x": never overwrite an existing file.
    with path.open("x", encoding="ascii") as handle:
        handle.write(text)
    return path


def normalise_mac(value: str) -> str:
    return re.sub(r"[^0-9A-Fa-f]", "", value).upper()


def fetch_devices(session: CloudSession) -> list[dict[str, Any]]:
    data = parse_response(
        post_form(
            DEVICES_PATH, {"pageSize": "40", "pageNo": "1"}, session.device_id, session.access_token
        )
    )
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


def pick_device(
    devices: list[dict[str, Any]], found_macs: set[str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (device, ble_entry) for the lock whose Bluetooth address was found nearby."""
    matches: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for device in devices:
        for entry in device.get("ble") or []:
            if (
                isinstance(entry, dict)
                and normalise_mac(str(entry.get("deviceMac", ""))) in found_macs
            ):
                matches.append((device, entry))
    if len(matches) != 1:
        raise RuntimeError(
            "Could not match exactly one lock of your account to a nearby Bluetooth lock."
        )
    return matches[0]


async def discover_welock_macs(timeout: float) -> dict[str, str]:
    """Nearby devices named WeLock*, as normalised MAC -> name. Only used locally."""
    from bleak import BleakScanner

    devices = await BleakScanner.discover(timeout=timeout)
    return {
        normalise_mac(device.address): device.name or ""
        for device in devices
        if device.name and "welock" in device.name.lower()
    }


async def read_lock(address: str, count: int) -> list[bytes]:
    from bleak import BleakClient, BleakScanner

    device = await BleakScanner.find_device_by_address(address, timeout=SCAN_TIMEOUT_SECONDS)
    if device is None:
        raise RuntimeError("The lock was not found. Move closer and try again.")
    async with BleakClient(device, timeout=SCAN_TIMEOUT_SECONDS) as client:
        return await collect_status_frames(ReadOnlyLock(client), count=count)


CONFIRM_PHRASE = "I UNDERSTAND AND ACCEPT"

DISCLAIMER: tuple[str, ...] = (
    "DISCLAIMER - WeLock owner analysis (read-only)",
    "1. This script logs in to the WeLock cloud with your account, once. Your password is "
    "asked for hidden and is not stored.",
    "2. The login will probably end your WeLock app session, because the cloud usually allows "
    "one active login per account (presumed, not verified).",
    "3. It finds your lock over Bluetooth and sends a read-only status request (5 times by "
    "default). It never sends an unlock command.",
    "4. It writes one local JSON file with the model, the battery level and the raw status "
    "frames. It uploads nothing and writes nothing else.",
    "5. Read the whole file before you share it. The automatic check for personal data is not "
    "a guarantee.",
    "6. Use it only with your own account, your own lock and your own file.",
    "7. The script is designed not to change your lock's settings or Bluetooth keys. This is "
    "a design goal, not a guarantee.",
    "8. The software is provided as is, without any warranty. You use it at your own risk. "
    "Bluetooth and cloud logins can briefly affect the lock and the app, so only run it where "
    "you can operate the lock by hand.",
    f"9. To continue, type exactly: {CONFIRM_PHRASE}. Any other answer cancels the program. "
    "No network request is made before that.",
)


def confirm(ask: Callable[[str], str], out: TextIO) -> bool:
    """Show the disclaimer and return True only for the exact confirmation phrase."""
    for line in DISCLAIMER:
        out.write(line + "\n")
    try:
        answer = ask(f"To continue, type exactly {CONFIRM_PHRASE}: ")
    except (EOFError, KeyboardInterrupt):
        out.write("\nNo confirmation given. Cancelled.\n")
        return False
    if answer.strip() == CONFIRM_PHRASE:
        return True
    out.write("Confirmation not given. Cancelled.\n")
    return False


def main(argv: list[str] | None = None, ask: Callable[[str], str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only owner analysis for a WeLock lock.")
    parser.add_argument("--account", default=None, help="WeLock account (e-mail).")
    parser.add_argument("--out-dir", type=Path, default=Path.cwd(), help="Where to write the file.")
    parser.add_argument("--count", type=int, default=STATUS_COUNT, help="Status requests to send.")
    args = parser.parse_args(argv)

    if not 1 <= args.count <= 20:
        parser.error("--count must be between 1 and 20.")

    if ask is None:
        if not sys.stdin.isatty():
            print("Error: the confirmation needs an interactive terminal.", file=sys.stderr)
            return 1
        ask = input
    if not confirm(ask, sys.stdout):
        return 1

    account = args.account or input("WeLock account (e-mail): ").strip()
    session = CloudSession()
    try:
        session.authenticate(account, getpass.getpass("WeLock password (hidden): "))
        devices = fetch_devices(session)
    except CloudError as exc:
        print(f"Cloud error: {exc}", file=sys.stderr)
        return 1

    try:
        nearby = asyncio.run(discover_welock_macs(SCAN_TIMEOUT_SECONDS))
        device, entry = pick_device(devices, set(nearby))
        ble_address = next(
            mac for mac in nearby if mac == normalise_mac(str(entry.get("deviceMac", "")))
        )
        frames = asyncio.run(read_lock(_format_address(ble_address), args.count))
    except (RuntimeError, OSError) as exc:
        print(f"Bluetooth step failed: {exc}", file=sys.stderr)
        return 1

    model = str(device.get("model") or "")
    battery = entry.get("power")
    cloud_battery = (
        int(battery) if isinstance(battery, (int, str)) and str(battery).isdigit() else None
    )
    document = build_document(model, cloud_battery, frames, datetime.now())
    known = [
        account,
        str(device.get("deviceNumber") or ""),
        str(entry.get("deviceName") or ""),
        _format_address(ble_address),
        str(entry.get("deviceMac") or ""),
    ]
    try:
        path = write_document(args.out_dir, document, known)
    except SecretFound as exc:
        print(f"Not written: the content contains {exc}. Nothing was saved.", file=sys.stderr)
        return 1

    print(f"Written: {path}")
    print(
        "The file contains the model name, the battery level and the raw status frames of your "
        "lock. Read all of it before you share it. The automatic check is not a guarantee. "
        "The file is not uploaded anywhere. Delete it after sharing."
    )
    print(
        "Note: the cloud usually allows one active login per account, so your WeLock app session "
        "may have ended (presumed, not verified). Sign in to the app again. The script is "
        "designed not to change your lock's settings or Bluetooth keys; this is not a guarantee."
    )
    return 0


def _format_address(normalised: str) -> str:
    return ":".join(normalised[i : i + 2] for i in range(0, 12, 2))


if __name__ == "__main__":
    raise SystemExit(main())
