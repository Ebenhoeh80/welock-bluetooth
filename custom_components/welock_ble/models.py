"""Known WeLock lock models and the layout of their status answer.

Only parsing rules live here. Nothing in this module talks to a lock or sends a command.
The coordinator uses ``challenge_request`` to decide whether the challenge comes from the
battery answer itself or from the separate status request of the app protocol; the rest of
these rules describe what is known per cloud model, with the source of each statement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

STATUS_HEADER = b"\x55\x30"


@dataclass(frozen=True)
class LockModel:
    """What is known about the status answer of one cloud model."""

    cloud_model: str
    status_length: int
    challenge: Literal["u8", "u16le"] | None
    challenge_index: int | None
    battery_index: int | None
    # Informational only (README, issues): True means an unlock was verified on hardware.
    # The unlock path itself does not read this field; ``challenge_request`` decides it.
    unlock_supported: bool
    source: str
    # Explicit opt-in is required for an app-derived path that is not yet hardware-confirmed.
    unlock_experimental: bool = False
    # "battery" = the 55 30 answer carries the challenge (verified models);
    # "status" = ask with the app's status request (55 44) after the battery answer.
    challenge_request: Literal["battery", "status"] = "battery"


MODELS: dict[str, LockModel] = {
    "SECBREBL01": LockModel(
        cloud_model="SECBREBL01",
        status_length=4,
        challenge="u8",
        challenge_index=2,
        battery_index=3,
        unlock_supported=True,
        source="own lock, verified in the integration",
    ),
    "TOUCAEBL51": LockModel(
        cloud_model="TOUCAEBL51",
        status_length=19,
        challenge=None,
        challenge_index=None,
        battery_index=2,
        unlock_supported=False,
        source=(
            "issue #34: byte 2 matches the cloud battery (60 % and 86 % measured); rest not "
            "decoded. APK 4.5.8 builds 55 44 for a separate _sendGetDeviceStatus operation; "
            "its parser handles response types 0x11-0x14 (challenge at byte 6, battery at byte "
            "8, frame hex as randomFactorData). A direct link from this request to _sendOpen is "
            "not established. Kept behind an explicit experimental opt-in (no hardware confirmation, "
            "no cache); observed 5-byte type-0x00 replies are rejected."
        ),
        challenge_request="status",
        unlock_experimental=True,
    ),
    "TOUCHEBL63": LockModel(
        cloud_model="TOUCHEBL63",
        status_length=4,
        challenge="u16le",
        challenge_index=2,
        battery_index=None,
        unlock_supported=False,
        source="redhunt07/welock-ble docs/PROTOCOL.md; not verified against hardware here",
    ),
}


def model_for(cloud_model: str | None) -> LockModel | None:
    """Return the known layout for a cloud model name, or None for an unknown model."""
    if cloud_model is None:
        return None
    return MODELS.get(cloud_model.strip().upper())


def challenge_from_status(model: LockModel, frame: bytes) -> int | None:
    """Read the challenge value from a status frame, or None if this model has none known."""
    if len(frame) != model.status_length or frame[:2] != STATUS_HEADER:
        raise ValueError("The status frame does not match the model's layout.")
    if model.challenge is None or model.challenge_index is None:
        return None
    index = model.challenge_index
    if model.challenge == "u8":
        return frame[index]
    return frame[index] | (frame[index + 1] << 8)


def battery_from_status(model: LockModel | None, frame: bytes | None) -> int | None:
    """Read the battery percentage from an undecoded status frame, for TOUCAEBL51 only.

    Other models and frames of another length or header give None. The value must be a
    percentage from 0 to 100; anything else is not shown.
    """
    if model is None or frame is None or model.battery_index is None:
        return None
    if model.cloud_model != "TOUCAEBL51":
        return None
    if len(frame) != model.status_length or frame[:2] != STATUS_HEADER:
        return None
    value = frame[model.battery_index]
    return value if 0 <= value <= 100 else None
