"""WeLock BLE protocol helpers (Nordic UART Service). Pure functions, no I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

BATTERY_REQUEST = bytes((0x55, 0x30)) + bytes(13)
BATTERY_RESPONSE_HEADER = bytes((0x55, 0x30))
BATTERY_RESPONSE_LENGTH = 4  # 55 30 <random_factor> <battery>
# Some locks (e.g. toucaebl51, issue #34) answer with the same header but 19 bytes.
# The layout is not decoded yet, so no value is guessed from it.
EXTENDED_STATUS_RESPONSE_LENGTH = 19
UNLOCK_COMMAND_LENGTH = 15
UNLOCK_COMMAND_PREFIX = b"U1"


@dataclass(frozen=True)
class BatteryResponse:
    """Status answer of the lock.

    ``random_factor`` and ``battery`` are ``None`` when the lock answered with a
    recognised but undecoded status frame. Such an answer proves reachability,
    but it must not be used to build an unlock command or to invent a battery
    percentage.
    """

    random_factor: int | None
    battery: int | None
    # The raw frame of an undecoded answer, kept for per-model battery reading only.
    status_frame: bytes | None = field(default=None, compare=False)


def parse_battery_response(value: bytes) -> BatteryResponse:
    """Parse a status response.

    Supported:
    - 4 bytes: ``55 30 <random_factor> <battery>`` (known format)
    - 19 bytes: ``55 30 ...`` (observed on toucaebl51, undecoded)

    For the 19-byte form the header is validated but no field is guessed.
    """
    if value[:2] != BATTERY_RESPONSE_HEADER:
        raise ValueError("Unexpected battery response header")
    if len(value) == BATTERY_RESPONSE_LENGTH:
        return BatteryResponse(random_factor=value[2], battery=value[3])
    if len(value) == EXTENDED_STATUS_RESPONSE_LENGTH:
        return BatteryResponse(random_factor=None, battery=None, status_frame=value)
    raise ValueError(f"Unexpected battery response length: {len(value)} bytes")


def is_battery_response(value: bytes) -> bool:
    """Return True if a notification looks like a status response."""
    return len(value) >= 2 and value[:2] == BATTERY_RESPONSE_HEADER


def validate_unlock_command(command: bytes) -> bytes:
    """Ensure the cloud command has the expected 15-byte ``U1...`` form."""
    if (
        len(command) != UNLOCK_COMMAND_LENGTH
        or not command.startswith(UNLOCK_COMMAND_PREFIX)
        or not command.isalnum()
    ):
        raise ValueError("Cloud command does not have the expected 15-byte U1... form")
    return command


def format_mac(value: str) -> str | None:
    """Normalise ``AABBCCDDEEFF`` / ``aa-bb-...`` to ``AA:BB:CC:DD:EE:FF``."""
    hex_only = re.sub(r"[^0-9A-Fa-f]", "", value or "")
    if len(hex_only) != 12:
        return None
    hex_only = hex_only.upper()
    return ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))
