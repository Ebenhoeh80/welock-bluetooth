"""Known WeLock lock models and their capability matrix.

Only declarative parsing and capability rules live here. Nothing in this module
talks to a lock or sends a command. Every model carries the explicit flags
``ble_transport``, ``cloud_ble_unlock``, ``time_sync_required`` and ``verified``.
Fail-closed invariants prevent an unverified or research-only model from
enabling a live cloud-assisted BLE unlock by accident.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

STATUS_HEADER = b"\x55\x30"


@dataclass(frozen=True)
class LockModel:
    """What is known about one cloud model and which capabilities are enabled."""

    cloud_model: str
    status_length: int
    challenge: Literal["u8", "u16le"] | None
    challenge_index: int | None
    battery_index: int | None
    # Informational only (README, issues): True means an unlock was verified on hardware.
    # The unlock path itself does not read this field; the gating helpers below do.
    unlock_supported: bool
    source: str
    # Explicit opt-in is required for an app-derived path that is not yet hardware-confirmed.
    # Kept as a compatibility switch only; no current model activates it.
    unlock_experimental: bool = False
    # "battery" = the 55 30 answer carries the challenge (verified models);
    # "status" = ask with the app's separate 55 44 status request;
    # "extended" = use the 19-byte 55 30 frame and its full randomFactorData for TOUCAEBL51;
    # "none" = no model-specific BLE status path is implemented (e.g. TouchEBL41).
    challenge_request: Literal["battery", "status", "extended", "none"] = "battery"
    # Capability matrix (required flags).
    ble_transport: bool = False
    cloud_ble_unlock: bool = False
    time_sync_required: bool = False
    verified: bool = False
    # Explicit admin-triggered cloud-assisted time sync (app-derived, reviewed
    # statically; confirmation semantics are reported per operation).
    cloud_time_sync: bool = False
    # Expected PCB product types from fresh manufacturer data for time sync.
    time_sync_product_types: tuple[int, ...] = ()
    # Full-frame randomFactorData cloud correlation is a separate research path
    # (welock_challenge_probe.py) and must never feed a live integration unlock.
    random_factor_data_research: bool = False

    def __post_init__(self) -> None:
        """Enforce fail-closed capability combinations at construction time."""
        self._require_verified_unlock()
        self._require_verified_cloud_ble_path()
        self._require_reviewed_time_sync_path()
        self._forbid_research_live_unlock()

    def _require_verified_unlock(self) -> None:
        """Reject an unlock capability that is not marked verified."""
        if self.unlock_supported and not self.verified:
            raise ValueError(f"{self.cloud_model}: unlock_supported requires verified=True")

    def _require_verified_cloud_ble_path(self) -> None:
        """Only a verified unlock model with a BLE transport may enable cloud BLE unlock."""
        if self.cloud_ble_unlock and not (
            self.verified and self.unlock_supported and self.ble_transport
        ):
            raise ValueError(
                f"{self.cloud_model}: cloud_ble_unlock requires a verified BLE unlock path"
            )

    def _require_reviewed_time_sync_path(self) -> None:
        """Only a verified BLE model with a known challenge may enable time sync."""
        if self.cloud_time_sync and not (
            self.verified
            and self.ble_transport
            and self.challenge is not None
            and self.challenge_index is not None
            and self.time_sync_product_types
            and not self.random_factor_data_research
        ):
            raise ValueError(
                f"{self.cloud_model}: cloud_time_sync requires a verified BLE challenge path"
            )

    def _forbid_research_live_unlock(self) -> None:
        """Keep the randomFactorData research path separate from any live unlock."""
        if self.random_factor_data_research and self.cloud_ble_unlock:
            raise ValueError(
                f"{self.cloud_model}: research randomFactorData path cannot be a live unlock"
            )

    @property
    def live_cloud_ble_unlock(self) -> bool:
        """Return whether the verified cloud-assisted BLE unlock is live by default."""
        return bool(
            self.cloud_ble_unlock
            and self.verified
            and self.unlock_supported
            and self.ble_transport
            and not self.random_factor_data_research
        )

    @property
    def live_cloud_time_sync(self) -> bool:
        """Return whether explicit, admin-triggered cloud-assisted time sync is enabled."""
        return bool(
            self.cloud_time_sync
            and self.verified
            and self.ble_transport
            and self.challenge is not None
            and self.challenge_index is not None
            and self.time_sync_product_types
            and not self.random_factor_data_research
        )

    def unlock_allowed(self, *, experimental_opt_in: bool = False) -> bool:
        """Return whether unlock is allowed for this model and option state."""
        if self.live_cloud_ble_unlock:
            return True
        # Compatibility switch for a future explicit opt-in model; none is set today.
        return bool(self.unlock_experimental and experimental_opt_in)


MODELS: dict[str, LockModel] = {
    "SECBREBL01": LockModel(
        cloud_model="SECBREBL01",
        status_length=4,
        challenge="u8",
        challenge_index=2,
        battery_index=3,
        unlock_supported=True,
        source="own lock, verified in the integration",
        challenge_request="battery",
        ble_transport=True,
        cloud_ble_unlock=True,
        time_sync_required=False,
        verified=True,
        cloud_time_sync=True,
        time_sync_product_types=(24,),  # SECBR; product type from fresh manufacturer data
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
        ble_transport=True,
        cloud_ble_unlock=False,
        time_sync_required=False,
        verified=False,
        random_factor_data_research=True,
    ),
    "SBR00PRO09": LockModel(
        cloud_model="SBR00PRO09",
        status_length=5,
        challenge=None,
        challenge_index=None,
        battery_index=None,
        unlock_supported=False,
        source=(
            "issue #58: owner reported a 5-byte 55 30 reply with matching header; byte fields "
            "are not decoded and no raw frames were shared. Fail-closed until read-only shape "
            "metadata is reviewed."
        ),
        challenge_request="battery",
        ble_transport=True,
        cloud_ble_unlock=False,
        time_sync_required=False,
        verified=False,
    ),
    "TOUCHEBL63": LockModel(
        cloud_model="TOUCHEBL63",
        status_length=4,
        challenge="u16le",
        challenge_index=2,
        battery_index=None,
        unlock_supported=False,
        source="redhunt07/welock-ble docs/PROTOCOL.md; not verified against hardware here",
        challenge_request="battery",
        ble_transport=True,
        cloud_ble_unlock=False,
        time_sync_required=False,
        verified=False,
    ),
    "TouchEBL41": LockModel(
        cloud_model="TouchEBL41",
        status_length=0,
        challenge=None,
        challenge_index=None,
        battery_index=None,
        unlock_supported=False,
        source=(
            "issue #67: time-sync feature request; no BLE layout in this integration and no "
            "verified time-sync write/ack path (cloud DeviceSyncTime 404 / API error 10202)."
        ),
        challenge_request="none",
        ble_transport=False,
        cloud_ble_unlock=False,
        time_sync_required=True,
        verified=False,
    ),
}


_MODEL_ALIASES: dict[str, LockModel] = {}
for _key, _model in MODELS.items():
    _MODEL_ALIASES.setdefault(_key.casefold(), _model)
    _MODEL_ALIASES.setdefault(_model.cloud_model.casefold(), _model)


def model_for(cloud_model: str | None) -> LockModel | None:
    """Return the known layout for a cloud model name, or None for an unknown model.

    Matching is case-insensitive and accepts the model name as well as the key of
    ``MODELS`` (so ``TouchEBL41`` and other spellings resolve identically).
    """
    if not cloud_model:
        return None
    name = cloud_model.strip()
    if not name:
        return None
    return MODELS.get(name) or _MODEL_ALIASES.get(name.casefold())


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
