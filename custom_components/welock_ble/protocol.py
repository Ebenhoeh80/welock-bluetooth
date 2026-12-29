"""WeLock BLE protocol helpers (Nordic UART Service). Pure functions, no I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

BATTERY_REQUEST = bytes((0x55, 0x30)) + bytes(13)
BATTERY_RESPONSE_HEADER = bytes((0x55, 0x30))
BATTERY_RESPONSE_LENGTH = 4  # 55 30 <random_factor> <battery>
# Some locks (e.g. toucaebl51, issue #34) answer with the same header but 19 bytes.
# Byte 2 is the confirmed battery value for TOUCAEBL51; no challenge field is guessed.
# The complete frame is kept as randomFactorData for the explicit experimental path.
EXTENDED_STATUS_RESPONSE_LENGTH = 19
UNLOCK_COMMAND_LENGTH = 15
UNLOCK_COMMAND_PREFIX = b"U1"

# Status request found in the app (opcode 0x44, 30 bytes, on-wire 55 44 ...).
# APK 4.5.8 builds it for a separate _sendGetDeviceStatus operation. Its parser handles
# challenge-like fields in some replies, but a direct link to _sendOpen is not established.
# The TOUCAEBL51 integration path is experimental and accepts only known parser types.
# (Blutter shows SMI-tagged values 170/136 = 0x55/0x44.)
STATUS_REQUEST = bytes((0x55, 0x44)) + bytes(28)
STATUS_RESPONSE_HEADER = 0x55
# Experimental app-derived parser: for frame types 0x11..0x14, _setListenData handles
# challenge at byte 6 and battery at byte 8; the whole frame is sent as randomFactorData.
# Type 0x00 / short replies are not decoded. This parsing is not hardware-verified for
# TOUCAEBL51, and the APK call graph does not establish that 55 44 feeds _sendOpen.
STATUS_TYPES_WITH_CHALLENGE = frozenset({0x11, 0x12, 0x13, 0x14})
STATUS_MIN_LENGTH = 9
CHALLENGE_INDEX = 6
STATUS_BATTERY_INDEX = 8
# The app writes at most 40 bytes per chunk; a command from the cloud is not
# required to have the 15-byte ``U1...`` form of the verified models.
MAX_UNLOCK_COMMAND_LENGTH = 40


@dataclass(frozen=True)
class BatteryResponse:
    """Status answer of the lock.

    ``random_factor`` is ``None`` for the 19-byte TOUCAEBL51 frame. Its byte 2
    is the confirmed battery and the complete frame is kept as randomFactorData
    for the explicit experimental cloud path; no challenge field is guessed.
    """

    random_factor: int | None
    battery: int | None
    # The raw frame of an undecoded answer, kept for per-model battery reading only.
    status_frame: bytes | None = field(default=None, compare=False)
    # Hex of a known status frame. The cloud asks for it as ``randomFactorData``;
    # it is set for app-status replies and 19-byte TOUCAEBL51 frames.
    random_factor_data: str | None = field(default=None, compare=False)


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
        return BatteryResponse(
            random_factor=None,
            battery=None,
            status_frame=value,
            random_factor_data=None,
        )
    raise ValueError(f"Unexpected battery response length: {len(value)} bytes")


def is_battery_response(value: bytes) -> bool:
    """Return True if a notification looks like a status response."""
    return len(value) >= 2 and value[:2] == BATTERY_RESPONSE_HEADER


def is_status_response(value: bytes) -> bool:
    """Return True if a notification is a challenge answer of the app protocol."""
    return (
        len(value) >= STATUS_MIN_LENGTH
        and value[0] == STATUS_RESPONSE_HEADER
        and value[:2] != BATTERY_RESPONSE_HEADER
        and value[2] in STATUS_TYPES_WITH_CHALLENGE
    )


def is_unknown_status_response(value: bytes) -> bool:
    """Return True for an observed, but not decoded, 55 44 status notification.

    The 5-byte ``55 44 00 <varying> <varying>`` shape is intentionally fail-closed.
    It identifies that the lock answered, without exposing the frame or guessing fields.
    """
    return len(value) == 5 and value[:2] == b"\x55\x44" and value[2] == 0x00


def parse_status_response(value: bytes) -> BatteryResponse:
    """Parse a challenge answer of the app protocol.

    Layout taken from the app (4.5.8, ``_setListenData``): ``55 <x> <type> ...`` with
    the type code at byte 2, the challenge at byte 6 and the battery at byte 8. Only
    the types in ``STATUS_TYPES_WITH_CHALLENGE`` are decoded; the whole frame is kept
    as ``random_factor_data`` because the cloud asks for it.

    ``ValueError`` for anything else, so a frame of another type is never guessed at.
    """
    if len(value) < STATUS_MIN_LENGTH or value[0] != STATUS_RESPONSE_HEADER:
        raise ValueError("Unexpected status response header")
    if value[2] not in STATUS_TYPES_WITH_CHALLENGE:
        raise ValueError(f"Unsupported status answer type 0x{value[2]:02X}")
    battery = value[STATUS_BATTERY_INDEX]
    if battery > 100:
        raise ValueError("Status answer has no plausible battery level")
    return BatteryResponse(
        random_factor=value[CHALLENGE_INDEX],
        battery=battery,
        random_factor_data=value.hex(),
    )


def validate_unlock_command(command: bytes) -> bytes:
    """Ensure the cloud command has the expected 15-byte ``U1...`` form."""
    if (
        len(command) != UNLOCK_COMMAND_LENGTH
        or not command.startswith(UNLOCK_COMMAND_PREFIX)
        or not command.isalnum()
    ):
        raise ValueError("Cloud command does not have the expected 15-byte U1... form")
    return command


def is_valid_random_factor_data(value: str | None) -> bool:
    """Return whether a value is a known status frame supplied as hex."""
    if not isinstance(value, str):
        return False
    value = value.strip().lower()
    if len(value) < STATUS_MIN_LENGTH * 2 or len(value) % 2:
        return False
    if len(value) > MAX_UNLOCK_COMMAND_LENGTH * 2:
        return False
    if re.fullmatch(r"[0-9a-f]+", value) is None:
        return False
    raw = bytes.fromhex(value)
    is_extended_55_30 = (
        len(raw) == EXTENDED_STATUS_RESPONSE_LENGTH and raw[:2] == BATTERY_RESPONSE_HEADER
    )
    return is_status_response(raw) or is_extended_55_30


def validate_random_factor_data(value: str | None) -> str:
    """Validate status bytes supplied to the cloud as hex.

    This accepts both the separate app status frame (0x11-0x14) and a 19-byte
    TOUCAEBL51 55-30 frame. It deliberately does not accept arbitrary hex.
    """
    if not isinstance(value, str):
        raise ValueError("randomFactorData is missing")
    value = value.strip().lower()
    if len(value) < STATUS_MIN_LENGTH * 2 or len(value) % 2:
        raise ValueError("randomFactorData has an unexpected length")
    if len(value) > MAX_UNLOCK_COMMAND_LENGTH * 2:
        raise ValueError("randomFactorData is too large")
    if re.fullmatch(r"[0-9a-f]+", value) is None:
        raise ValueError("randomFactorData is not valid hex")
    raw = bytes.fromhex(value)
    is_extended_55_30 = (
        len(raw) == EXTENDED_STATUS_RESPONSE_LENGTH and raw[:2] == BATTERY_RESPONSE_HEADER
    )
    if not is_status_response(raw) and not is_extended_55_30:
        raise ValueError("randomFactorData is not a known status frame")
    return value


@dataclass(frozen=True)
class AckFrame:
    """Safe classification of a follow-up notification after an unlock command.

    Only metadata is kept: the frame family (first two bytes, e.g. ``"55 31"``), the
    optional code byte, the frame length and whether the meaning is mapped to a
    confirmed success/failure. The observed ``55 31`` family is not yet mapped to a
    lock action, so ``mapped`` stays ``False`` until hardware evidence exists. Raw
    notification bytes never leave the BLE layer.
    """

    family: str
    code: int | None
    length: int
    mapped: bool = False

    def as_trace_fields(self) -> dict[str, Any]:
        """Return the redaction-safe metadata used in structured trace events."""
        return {
            "ack_family": self.family,
            "ack_code": self.code,
            "ack_length": self.length,
            "ack_mapped": self.mapped,
        }


def classify_ack_frame(raw: bytes) -> AckFrame:
    """Classify a notification that arrived after the unlock command was written."""
    family = raw[:2].hex() if len(raw) >= 2 else raw.hex()
    if len(raw) >= 2 and raw[:2] == b"\x55\x31":
        family = "55 31"
        code = raw[2] if len(raw) > 2 else None
        return AckFrame(family=family, code=code, length=len(raw), mapped=False)
    return AckFrame(family=family, code=None, length=len(raw), mapped=False)


@dataclass(frozen=True)
class SyncTimeAck:
    """Safe classification of a notification after a time-sync command.

    ``55 39`` carries the sync status byte at index 2 (the analysed app treats 1
    as success and anything else as failure), so ``mapped`` is true only for a
    3-byte-or-longer ``55 39`` frame. ``55 30`` is the status/battery family; the
    app has a status/sync branch for it, but it does not prove a clock change, so
    it stays ``mapped=False``. Other families are recorded as unknown metadata.
    Raw bytes never leave the BLE layer.
    """

    family: str
    code: int | None
    length: int
    mapped: bool = False

    def as_trace_fields(self) -> dict[str, Any]:
        """Return the redaction-safe metadata used in structured trace events."""
        return {
            "ack_family": self.family,
            "ack_code": self.code,
            "ack_length": self.length,
            "ack_mapped": self.mapped,
        }


def classify_sync_time_ack(raw: bytes) -> SyncTimeAck:
    """Classify a follow-up notification for the explicit time-sync flow."""
    if len(raw) >= 2 and raw[:2] == b"\x55\x39":
        if len(raw) >= 3:
            return SyncTimeAck(family="55 39", code=raw[2], length=len(raw), mapped=True)
        return SyncTimeAck(family="55 39", code=None, length=len(raw), mapped=False)
    if len(raw) >= 2 and raw[:2] == b"\x55\x30":
        code = raw[2] if len(raw) > 2 else None
        return SyncTimeAck(family="55 30", code=code, length=len(raw), mapped=False)
    family = raw[:2].hex() if len(raw) >= 2 else raw.hex()
    return SyncTimeAck(family=family, code=None, length=len(raw), mapped=False)


def validate_sync_time_command(command: bytes) -> bytes:
    """Validate a cloud time-sync command before it is written.

    The analysed app writes the returned ``command`` hex bytes unchanged and does
    not check a prefix; no command prefix or internal semantics are invented
    here. Only the app's writeable length bound and non-empty bytes are enforced.
    """
    if not isinstance(command, bytes) or not 1 <= len(command) <= MAX_UNLOCK_COMMAND_LENGTH:
        raise ValueError("Time-sync cloud command has an unexpected length")
    return command


def validate_sync_random_factor_data(value: str | None) -> str | None:
    """Validate optional ``randomFactorData`` for a time-sync cloud request.

    The app sends the full status notification hex when its manufacturer flag
    requires it; for a verified 4-byte ``55 30`` answer this is the full frame.
    Only known status frames are accepted, never arbitrary hex.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("randomFactorData is not a string")
    normalized = value.strip().lower()
    if not normalized or len(normalized) % 2 or len(normalized) > MAX_UNLOCK_COMMAND_LENGTH * 2:
        raise ValueError("randomFactorData has an unexpected length")
    if re.fullmatch(r"[0-9a-f]+", normalized) is None:
        raise ValueError("randomFactorData is not valid hex")
    raw = bytes.fromhex(normalized)
    is_battery_frame = (
        len(raw) in (BATTERY_RESPONSE_LENGTH, EXTENDED_STATUS_RESPONSE_LENGTH)
        and raw[:2] == BATTERY_RESPONSE_HEADER
    )
    if not is_status_response(raw) and not is_battery_frame:
        raise ValueError("randomFactorData is not a known status frame")
    return normalized


def validate_raw_unlock_command(command: bytes) -> bytes:
    """Ensure a cloud command can be written as-is.

    Used for the app protocol, where the command is not required to be the 15-byte
    ``U1...`` form: nothing is guessed, only the length is checked against what the
    app itself can write.
    """
    if not command or len(command) > MAX_UNLOCK_COMMAND_LENGTH:
        raise ValueError("Cloud command has an unexpected length")
    return command


def format_mac(value: str) -> str | None:
    """Normalise ``AABBCCDDEEFF`` / ``aa-bb-...`` to ``AA:BB:CC:DD:EE:FF``."""
    hex_only = re.sub(r"[^0-9A-Fa-f]", "", value or "")
    if len(hex_only) != 12:
        return None
    hex_only = hex_only.upper()
    return ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))
