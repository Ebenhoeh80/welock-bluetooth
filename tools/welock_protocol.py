"""Verified WELOCK battery exchange; this module does not unlock the lock."""

from dataclasses import dataclass

# Nordic UART Service (NUS) UUIDs used by WeLock Smart Locks
SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

BATTERY_REQUEST = bytes((0x55, 0x30)) + bytes(13)
BATTERY_RESPONSE_HEADER = bytes((0x55, 0x30))
BATTERY_RESPONSE_LENGTH = 4
EXTENDED_STATUS_RESPONSE_LENGTH = 19  # toucaebl51, issue #34; layout not decoded


@dataclass(frozen=True)
class BatteryResponse:
    random_factor: int | None
    battery: int | None


def parse_battery_response(value: bytes) -> BatteryResponse:
    """Parse the 4-byte response, or the undecoded 19-byte response."""
    if value[:2] != BATTERY_RESPONSE_HEADER:
        raise ValueError("Unexpected battery response header")
    if len(value) == BATTERY_RESPONSE_LENGTH:
        return BatteryResponse(random_factor=value[2], battery=value[3])
    if len(value) == EXTENDED_STATUS_RESPONSE_LENGTH:
        return BatteryResponse(random_factor=None, battery=None)
    raise ValueError(f"Unexpected battery response length: {len(value)} bytes")
