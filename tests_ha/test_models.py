"""Known lock models: layouts, challenge parsing and the unlock guard. No Bluetooth, no cloud."""

import pytest

from custom_components.welock_ble.models import MODELS, challenge_from_status, model_for

# Status frames from the public protocol notes of redhunt07/welock-ble (TOUCHEBL63).
TOUCHEBL63_FRAMES = {
    bytes.fromhex("55305a2f"): 12122,  # 0x2f5a
    bytes.fromhex("5530a744"): 17575,  # 0x44a7
    bytes.fromhex("5530f631"): 12790,  # 0x31f6
}

# Undecoded 19-byte answer of a TOUCAEBL51 (issue #34).
TOUCAEBL51_FRAME = bytes.fromhex("55303C79B76C8F3D920F265554CF36A3F6690D")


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


def test_toucaebl51_has_no_challenge_because_its_layout_is_not_decoded() -> None:
    assert challenge_from_status(MODELS["TOUCAEBL51"], TOUCAEBL51_FRAME) is None


def test_a_frame_of_the_wrong_length_is_rejected() -> None:
    with pytest.raises(ValueError):
        challenge_from_status(MODELS["TOUCHEBL63"], TOUCAEBL51_FRAME)


def test_no_model_enables_unlock_except_the_verified_one() -> None:
    enabled = {name for name, model in MODELS.items() if model.unlock_supported}
    assert enabled == {"SECBREBL01"}
