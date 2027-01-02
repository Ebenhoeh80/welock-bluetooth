"""Verified WELOCK BLE protocol helpers; this module does not unlock a lock."""

from dataclasses import dataclass, field

# Nordic UART Service (NUS) UUIDs used by WeLock Smart Locks
SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

BATTERY_REQUEST = bytes((0x55, 0x30)) + bytes(13)
BATTERY_RESPONSE_HEADER = bytes((0x55, 0x30))
BATTERY_RESPONSE_LENGTH = 4
EXTENDED_STATUS_RESPONSE_LENGTH = 19  # toucaebl51, issue #34; byte 2 battery confirmed, rest kept
SHORT_STATUS_RESPONSE_LENGTH = 5  # sbr00pro09, issue #58; undecoded, fail-closed

# App status/challenge request (opcode 0x44, on-wire 55 44 ...), 30 bytes.
STATUS_REQUEST = bytes((0x55, 0x44)) + bytes(28)
STATUS_RESPONSE_HEADER = 0x55
STATUS_TYPES_WITH_CHALLENGE = frozenset({0x11, 0x12, 0x13, 0x14})
STATUS_MIN_LENGTH = 9
CHALLENGE_INDEX = 6
STATUS_BATTERY_INDEX = 8
UNLOCK_COMMAND_LENGTH = 15
UNLOCK_COMMAND_PREFIX = b"U1"
MAX_UNLOCK_COMMAND_LENGTH = 40  # the app writes at most 40 bytes per chunk


@dataclass(frozen=True)
class BatteryResponse:
    random_factor: int | None
    battery: int | None
    status_frame: bytes | None = field(default=None, compare=False)
    random_factor_data: str | None = field(default=None, compare=False)


def parse_battery_response(value: bytes) -> BatteryResponse:
    """Parse the 4-byte response, or the undecoded 5-byte / 19-byte response."""
    if value[:2] != BATTERY_RESPONSE_HEADER:
        raise ValueError("Unexpected battery response header")
    if len(value) == BATTERY_RESPONSE_LENGTH:
        return BatteryResponse(random_factor=value[2], battery=value[3])
    if len(value) in (SHORT_STATUS_RESPONSE_LENGTH, EXTENDED_STATUS_RESPONSE_LENGTH):
        return BatteryResponse(
            random_factor=None,
            battery=None,
            status_frame=value,
            random_factor_data=None,
        )
    raise ValueError(f"Unexpected battery response length: {len(value)} bytes")


def is_battery_response(value: bytes) -> bool:
    return len(value) >= 2 and value[:2] == BATTERY_RESPONSE_HEADER


def is_status_response(value: bytes) -> bool:
    return (
        len(value) >= STATUS_MIN_LENGTH
        and value[0] == STATUS_RESPONSE_HEADER
        and value[:2] != BATTERY_RESPONSE_HEADER
        and value[2] in STATUS_TYPES_WITH_CHALLENGE
    )


def is_unknown_status_response(value: bytes) -> bool:
    """Recognize the observed 5-byte 55 44 / type-0x00 reply without decoding it."""
    return len(value) == 5 and value[:2] == b"\x55\x44" and value[2] == 0x00


def parse_status_response(value: bytes) -> BatteryResponse:
    """Parse an app-protocol challenge answer (55 <x> <type> ...)."""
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


def validate_raw_unlock_command(command: bytes) -> bytes:
    """Ensure a cloud command can be written as-is (app protocol, at most 40 bytes)."""
    if not command or len(command) > MAX_UNLOCK_COMMAND_LENGTH:
        raise ValueError("Cloud command has an unexpected length")
    return command
