"""Owner analysis for a WeLock lock: read-only, writes one JSON file you can share.

Run it on your own computer. Before anything happens it shows the plan, and every step with an
effect is announced first:
1. You confirm a disclaimer by typing a fixed phrase.
2. You log in to the WeLock cloud once (password asked hidden, never stored).
3. It looks for WeLock devices nearby and matches them with your account. It connects to none.
4. It connects to your lock and sends the read-only status request five times.
5. It shows you a preview. Nothing is saved yet.
6. You decide whether to save one local JSON file. Nothing is uploaded.

It never sends an unlock command. The only write to the lock is the status request.
The file contains no account data, no device number, no Bluetooth address and no unlock command.
Before writing, it checks the content for such data and refuses to write if it finds any.
Use --explain to see the plan without any network, Bluetooth or file access.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import importlib.util
import json
import os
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
MIN_PYTHON = (3, 10)
STATUS_COUNT = 5
STATUS_GAP_SECONDS = 2.0
STATUS_TIMEOUT_SECONDS = 6.0
SCAN_TIMEOUT_SECONDS = 15.0
ALLOWED_FRAME_LENGTHS = (0, 4, 19)  # 0 = no answer in time; 4 and 19 are the known layouts

CONFIRM_PHRASE = "I UNDERSTAND AND ACCEPT"
PLAN: tuple[str, ...] = (
    "Check your terminal and the required software (bleak).",
    "Read the disclaimer and type the confirmation phrase.",
    "Log in to the WeLock cloud once. This may end your WeLock app session.",
    "Look for WeLock devices nearby (about 15 seconds). It only listens, it connects to none.",
    "Connect to your lock and ask its status 5 times. This is a read-only question; it does not "
    "open the lock.",
    "Show a preview. Nothing is saved yet.",
    "You decide whether to save one local file. Nothing is uploaded.",
)

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "Bluetooth address": re.compile(r"(?i)(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2}"),
    "e-mail address": re.compile(r"[^\s@\"]+@[^\s@\"]+\.[^\s@\"]+"),
    "unlock command": re.compile(r"U1[0-9A-Za-z]{13}"),
}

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
    f"9. To continue, type exactly: {CONFIRM_PHRASE} (capital letters, exactly as shown). "
    "Any other answer cancels the program. No network request is made before that.",
)


class SecretFound(Exception):
    """The document contains data that must not leave the computer."""


class NoLockNearby(RuntimeError):
    """None of the locks of your account is in Bluetooth range."""


class TooManyLocksNearby(RuntimeError):
    """More than one lock of your account is in Bluetooth range."""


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
    progress: Callable[[int, int, bool], None] | None = None,
) -> list[bytes]:
    """Send the status request `count` times. An empty entry means no answer in time."""
    answers: asyncio.Queue[bytes] = asyncio.Queue()

    def on_notify(_sender: object, data: bytearray) -> None:
        answers.put_nowait(bytes(data))

    collected: list[bytes] = []
    await lock.start_notify(NOTIFY_UUID, on_notify)
    try:
        for index in range(1, count + 1):
            await lock.write(WRITE_UUID, BATTERY_REQUEST)
            try:
                collected.append(await asyncio.wait_for(answers.get(), timeout))
                got = True
            except asyncio.TimeoutError:
                collected.append(b"")
                got = False
            if progress is not None:
                progress(index, count, got)
            await asyncio.sleep(gap)
    finally:
        await lock.stop_notify(NOTIFY_UUID)
    return collected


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


def target_path(directory: Path, document: dict[str, Any]) -> Path:
    model = re.sub(r"[^A-Za-z0-9]", "", str(document["model"])) or "unknown"
    stamp = str(document["created"]).replace(":", "").replace("-", "")
    return directory / f"welock-analysis-{model}-{stamp}.json"


def free_target_path(directory: Path, document: dict[str, Any]) -> Path:
    """The target name, with -2, -3 ... added if a file with that name already exists."""
    base = target_path(directory, document)
    candidate, number = base, 2
    while candidate.exists():
        candidate = base.with_name(f"{base.stem}-{number}{base.suffix}")
        number += 1
    return candidate


def write_document(
    directory: Path,
    document: dict[str, Any],
    known_values: Sequence[str],
    path: Path | None = None,
) -> Path:
    """Check, then write to a temporary file, then rename. Never overwrites."""
    text = json.dumps(document, indent=2, ensure_ascii=True) + "\n"
    findings = find_secrets(text, known_values)
    if findings:
        raise SecretFound(", ".join(findings))
    final = path if path is not None else target_path(directory, document)
    if final.exists():
        raise FileExistsError(final.name)
    part = final.with_name(final.name + ".part")
    try:
        with part.open("x", encoding="ascii") as handle:
            handle.write(text)
        os.replace(part, final)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return final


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
    if not matches:
        raise NoLockNearby("No lock of your account was found nearby.")
    if len(matches) > 1:
        raise TooManyLocksNearby("More than one of your locks is nearby.")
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


async def read_lock(
    address: str,
    count: int,
    progress: Callable[[int, int, bool], None] | None = None,
) -> list[bytes]:
    from bleak import BleakClient, BleakScanner

    device = await BleakScanner.find_device_by_address(address, timeout=SCAN_TIMEOUT_SECONDS)
    if device is None:
        raise RuntimeError("The lock was not found. Move closer and try again.")
    async with BleakClient(device, timeout=SCAN_TIMEOUT_SECONDS) as client:
        return await collect_status_frames(ReadOnlyLock(client), count=count, progress=progress)


def confirm(ask: Callable[[str], str], out: TextIO | None = None) -> bool:
    out = out or sys.stdout
    """Show the disclaimer and return True only for the exact confirmation phrase."""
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
    out.write(f"The owner analysis has {len(PLAN)} steps:\n")
    for number, text in enumerate(PLAN, start=1):
        out.write(f"  {number}. {text}\n")
    out.write(
        "\n--explain only shows this plan. It does not use the internet, Bluetooth, your\n"
        "password or the disk. To run it for real, start the script without --explain.\n"
    )


def step(number: int, text: str, out: TextIO | None = None) -> None:
    out = out or sys.stdout
    out.write(f"\nStep {number}/{len(PLAN)}: {text}\n")


def preview_text(document: dict[str, Any], folder: Path) -> str:
    frames = document["status_frames"]
    answered = [frame for frame in frames if frame["length"] > 0]
    lengths: dict[int, int] = {}
    for frame in frames:
        lengths[frame["length"]] = lengths.get(frame["length"], 0) + 1
    unknown = sum(1 for frame in frames if frame["length"] not in ALLOWED_FRAME_LENGTHS)
    battery = document["cloud_battery_percent"]
    shape = ", ".join(
        "no answer" if length == 0 else f"{count} x {length} bytes"
        for length, count in sorted(lengths.items())
    )
    lines = [
        "",
        "Preview (nothing is saved yet):",
        f"  Model:            {document['model']}",
        (
            f"  Battery (cloud):  {battery} %"
            if battery is not None
            else "  Battery (cloud):  not reported"
        ),
        f"  Status answers:   {len(answered)} of {len(frames)} received",
        f"  Answer layouts:   {shape}",
    ]
    if unknown:
        lines.append(f"  Unknown layouts:  {unknown} (only their length is kept)")
    lines += [
        f"  Folder:           {folder}",
        "",
        "The file contains the raw status answers (hex). The preview does not show them on purpose.",
        "Open the file and read it before you share it.",
    ]
    return "\n".join(lines) + "\n"


def _format_address(normalised: str) -> str:
    return ":".join(normalised[i : i + 2] for i in range(0, 12, 2))


def _answer_is_yes(answer: str) -> bool:
    return answer.strip().lower() == "yes"


def run(args: argparse.Namespace, ask: Callable[[str], str]) -> int:
    total = len(PLAN)
    step(2, PLAN[1])
    if not confirm(ask, sys.stdout):
        return 1

    step(3, PLAN[2])
    account = args.account or ask("WeLock account (e-mail): ").strip()
    password = getpass.getpass("WeLock password (hidden, nothing is shown while you type): ")
    session = CloudSession()
    try:
        session.authenticate(account, password)
        del password
        devices = fetch_devices(session)
    except CloudError as exc:
        print(
            "Could not log in or load your locks. Check the e-mail and password in the WeLock "
            f"app. Details: {exc}"
        )
        return 1
    if not devices:
        print("No locks were found in your account.")
        return 1

    step(4, PLAN[3])
    try:
        nearby = asyncio.run(discover_welock_macs(SCAN_TIMEOUT_SECONDS))
        device, entry = pick_device(devices, set(nearby))
    except NoLockNearby:
        print(
            "None of your locks was found nearby. Stand next to the lock, turn on Bluetooth, "
            "close the WeLock app on the phone (it may hold the connection), then try again."
        )
        return 1
    except TooManyLocksNearby:
        print(
            "More than one of your locks is nearby. Move so that only the one you want is close, "
            "then try again."
        )
        return 1
    ble_address = next(
        mac for mac in nearby if mac == normalise_mac(str(entry.get("deviceMac", "")))
    )

    step(5, PLAN[4])

    def report(index: int, count: int, got: bool) -> None:
        state = "answer received" if got else "no answer in time"
        print(f"  status request {index} of {count}: {state}")

    try:
        frames = asyncio.run(read_lock(_format_address(ble_address), args.count, progress=report))
    except (RuntimeError, OSError) as exc:
        print(f"Bluetooth step failed: {exc}")
        return 1

    battery = entry.get("power")
    cloud_battery = (
        int(battery) if isinstance(battery, (int, str)) and str(battery).isdigit() else None
    )
    document = build_document(str(device.get("model") or ""), cloud_battery, frames, datetime.now())
    known = [
        account,
        str(device.get("deviceNumber") or ""),
        str(entry.get("deviceName") or ""),
        _format_address(ble_address),
        str(entry.get("deviceMac") or ""),
    ]

    step(6, PLAN[5])
    path = free_target_path(args.out_dir, document)
    print(preview_text(document, args.out_dir))

    step(7, PLAN[6])
    if not _answer_is_yes(
        ask(f"Save this file as {path.name}? Type yes to save, anything else cancels: ")
    ):
        print("Not saved. Nothing was written.")
        return 1
    try:
        saved = write_document(args.out_dir, document, known, path=path)
    except SecretFound as exc:
        print(f"Not saved: the content contains {exc}. Nothing was written.")
        return 1
    except OSError as exc:
        print(f"Not saved: the file could not be written ({type(exc).__name__}). Nothing was kept.")
        return 1

    print(f"\nSaved: {saved}")
    print(
        "Read all of it before you share it. Delete it after sharing. Nothing was uploaded.\n"
        "Note: your WeLock app session may have ended (presumed). Sign in to the app again."
    )
    if (
        ask("Open the file in a text editor now? Type y to open, anything else skips: ")
        .strip()
        .lower()
        == "y"
    ):
        if os.name == "nt":
            os.startfile(saved)  # type: ignore[attr-defined]
        else:
            print(f"To open it, run: open '{saved}' (macOS) or xdg-open '{saved}' (Linux)")
    print(f"Done. Step {total}/{total}.")
    return 0


def main(argv: list[str] | None = None, ask: Callable[[str], str] | None = None) -> int:
    if sys.version_info < MIN_PYTHON:
        print(
            f"This script needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer. "
            f"You have {sys.version.split()[0]}."
        )
        return 2

    parser = argparse.ArgumentParser(description="Read-only owner analysis for a WeLock lock.")
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Show the plan and stop. No network, no Bluetooth, no file.",
    )
    parser.add_argument("--account", default=None, help="WeLock account (e-mail).")
    parser.add_argument("--out-dir", type=Path, default=Path.cwd(), help="Where to save the file.")
    parser.add_argument("--count", type=int, default=STATUS_COUNT, help="Status requests to send.")
    args = parser.parse_args(argv)

    if args.explain:
        print_plan()
        return 0

    if not 1 <= args.count <= 20:
        parser.error("--count must be between 1 and 20.")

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

    step(1, PLAN[0])
    print("Checked: terminal and bleak are available.")
    try:
        return run(args, ask)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was saved.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
