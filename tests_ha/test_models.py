"""Known lock models: layouts, challenge parsing and the unlock guard. No Bluetooth, no cloud."""

import pytest

from custom_components.welock_ble.models import (
    MODELS,
    battery_from_status,
    challenge_from_status,
    model_for,
)
from custom_components.welock_ble.protocol import parse_battery_response

# Status frames from the public protocol notes of redhunt07/welock-ble (TOUCHEBL63).
TOUCHEBL63_FRAMES = {
    bytes.fromhex("55305a2f"): 12122,  # 0x2f5a
    bytes.fromhex("5530a744"): 17575,  # 0x44a7
    bytes.fromhex("5530f631"): 12790,  # 0x31f6
}

# Undecoded 19-byte answer of a TOUCAEBL51 (issue #34).
TOUCAEBL51_FRAME = bytes((0x55, 0x30)) + bytes((0x10, 0x20, 0x2A, 0x5A)) + bytes(13)


def test_model_names_are_matched_case_insensitively() -> None:
    assert model_for("touchebl63") is MODELS["TOUCHEBL63"]
    assert model_for(" SECBREBL01 ") is MODELS["SECBREBL01"]


def test_an_unknown_or_missing_model_has_no_layout() -> None:
    assert model_for(None) is None
    assert model_for("NOSUCHMODEL") is None


@pytest.mark.parametrize("frame, expected", TOUCHEBL63_FRAMES.items())
def test_touchebl63_challenge_is_little_endian_of_bytes_two_and_three(
    frame: bytes, expected: int
) -> None:
    assert challenge_from_status(MODELS["TOUCHEBL63"], frame) == expected


def test_secbrebl01_challenge_is_byte_two() -> None:
    assert challenge_from_status(MODELS["SECBREBL01"], bytes((0x55, 0x30, 0x7A, 0x58))) == 0x7A


def test_toucaebl51_experimental_challenge_is_byte_three() -> None:
    assert challenge_from_status(MODELS["TOUCAEBL51"], TOUCAEBL51_FRAME) == 0x79


def test_a_frame_of_the_wrong_length_is_rejected() -> None:
    with pytest.raises(ValueError):
        challenge_from_status(MODELS["TOUCHEBL63"], TOUCAEBL51_FRAME)


def test_toucaebl51_battery_is_byte_2_of_the_status_frame() -> None:
    # Issue #34: byte 2 was 0x3C (60 %) with the old batteries, matching the cloud value.
    assert battery_from_status(MODELS["TOUCAEBL51"], TOUCAEBL51_FRAME) == 60


def test_touca_status_frame_is_kept_as_random_factor_data() -> None:
    parsed = parse_battery_response(TOUCAEBL51_FRAME)
    assert parsed.battery == 60
    assert parsed.random_factor == 0x79
    assert parsed.status_frame == TOUCAEBL51_FRAME
    assert parsed.random_factor_data == TOUCAEBL51_FRAME.hex()


def test_battery_is_only_read_for_toucaebl51() -> None:
    assert battery_from_status(MODELS["SECBREBL01"], TOUCAEBL51_FRAME) is None
    assert battery_from_status(MODELS["TOUCHEBL63"], TOUCAEBL51_FRAME) is None
    assert battery_from_status(None, TOUCAEBL51_FRAME) is None


def test_battery_rejects_missing_frames_wrong_headers_and_out_of_range_values() -> None:
    model = MODELS["TOUCAEBL51"]
    assert battery_from_status(model, None) is None
    assert battery_from_status(model, TOUCAEBL51_FRAME[:18]) is None
    assert battery_from_status(model, b"\x55\x31" + TOUCAEBL51_FRAME[2:]) is None
    out_of_range = TOUCAEBL51_FRAME[:2] + bytes((0xFF,)) + TOUCAEBL51_FRAME[3:]
    assert battery_from_status(model, out_of_range) is None


def test_touca_and_verified_model_enable_unlock() -> None:
    enabled = {name for name, model in MODELS.items() if model.unlock_supported}
    assert enabled == {"SECBREBL01", "TOUCAEBL51"}


def test_only_toucaebl51_uses_the_experimental_touca_status_request() -> None:
    assert MODELS["TOUCAEBL51"].challenge_request == "touca"
    touca_path = {name for name, model in MODELS.items() if model.challenge_request == "touca"}
    assert touca_path == {"TOUCAEBL51"}
