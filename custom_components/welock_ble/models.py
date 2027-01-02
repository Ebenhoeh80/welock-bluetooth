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


def live_time_sync_gate(model: LockModel) -> bool:
    """Return whether a model is fully eligible for explicit time sync."""
    return bool(
        model.cloud_time_sync
        and model.verified
        and model.ble_transport
        and model.challenge is not None
        and model.challenge_index is not None
        and model.time_sync_product_types
    )


def is_valid_time_sync_gate(model: LockModel) -> bool:
    """Allow disabled sync freely; reject an invalid enabled sync declaration."""
    return not model.cloud_time_sync or live_time_sync_gate(model)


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
    # "status" = ask with the app's separate 55 44 status request;
    # "extended" = use the 19-byte 55 30 frame and its full randomFactorData for TOUCAEBL51.
    challenge_request: Literal["battery", "status", "extended", "none"] = "battery"
    ble_transport: bool = False
    cloud_ble_unlock: bool = False
    time_sync_required: bool = False
    verified: bool = False
    cloud_time_sync: bool = False
    time_sync_product_types: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not is_valid_time_sync_gate(self):
            raise ValueError(f"{self.cloud_model}: invalid time-sync capability gate")

    @property
    def live_cloud_time_sync(self) -> bool:
        """Return whether explicit, reviewed cloud-assisted time sync is enabled."""
        return live_time_sync_gate(self)


MODELS: dict[str, LockModel] = {
    "SECBREBL01": LockModel(
        cloud_model="SECBREBL01",
        status_length=4,
        challenge="u8",
        challenge_index=2,
        battery_index=3,
        unlock_supported=True,
        source="own lock, verified in the integration",
        ble_transport=True,
        cloud_ble_unlock=True,
        verified=True,
        cloud_time_sync=True,
        time_sync_product_types=(24,),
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
            "decoded. APK 4.5.8 stores a 19-byte 55-30 answer as randomFactorData and byte 2 as "
            "battery in the _sendOpen request. Unlock remains hardware-gated; no cache."
        ),
        challenge_request="extended",
        unlock_experimental=False,
    ),
    "TOUCHEBL63": LockModel(
        cloud_model="TOUCHEBL63",
        status_length=4,
        challenge="u16le",
        challenge_index=2,
        battery_index=None,
        unlock_supported=False,
        source="redhunt07/welock-ble docs/PROTOCOL.md; not verified against hardware here",
        ble_transport=True,
    ),
    "SBR00PRO09": LockModel(
        cloud_model="SBR00PRO09",
        status_length=5,
        challenge=None,
        challenge_index=None,
        battery_index=None,
        unlock_supported=False,
        source="issue #58: 5-byte 55 30 response; byte meaning unknown",
        ble_transport=True,
    ),
    "TouchEBL41": LockModel(
        cloud_model="TouchEBL41",
        status_length=0,
        challenge=None,
        challenge_index=None,
        battery_index=None,
        unlock_supported=False,
        source="issue #67: owner report only; no verified BLE layout or time-sync write/ack path",
        challenge_request="none",
        ble_transport=False,
        time_sync_required=True,
        verified=False,
    ),
    "TOUHCEBL41": LockModel(
        cloud_model="TOUHCEBL41",
        status_length=0,
        challenge=None,
        challenge_index=None,
        battery_index=None,
        unlock_supported=False,
        source=(
            "issue #82: Touch41 (Fingerprint) owner report; status layout and unlock "
            "semantics not hardware-verified"
        ),
        challenge_request="none",
        ble_transport=False,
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
