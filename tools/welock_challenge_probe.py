"""Find which field of a 4-40 byte status answer is the challenge, locally, without a lock write.

For every candidate field the WeLock cloud is asked for an unlock command, and the answer is
compared with the official command from a local capture. Supported are 4-40 byte frames starting
with 55 30 or 55 44, so a 5-byte unknown status frame can be tested too. Only the name of the
matching field is printed. Command bytes, addresses, tokens and account data are never printed
or logged. Nothing is sent to the lock.
"""

from __future__ import annotations

import argparse
import getpass
import hmac
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

try:
    from welock_cloud_login import (
        UNLOCK_PATH,
        CloudError,
        CloudSession,
        parse_response,
        post_form,
    )
except ImportError:
    from tools.welock_cloud_login import (
        UNLOCK_PATH,
        CloudError,
        CloudSession,
        parse_response,
        post_form,
    )

STATUS_LENGTH = 19  # legacy default for the TOUCAEBL51 example
STATUS_HEADER = b"\x55\x30"
MIN_STATUS_LENGTH = 4
MAX_STATUS_LENGTH = 40
STATUS_HEADERS = (b"\x55\x30", b"\x55\x44")
BATTERY_INDEX = 2  # byte 2 matched the cloud battery level in issue #34; the battery is passed on
COMMAND_LENGTH = 15
COMMAND_PREFIX = b"U1"
# Candidate names and values are derived; private frame or command bytes are never rendered.
FIRST_CANDIDATE_INDEX = 2
_SAFE_ERROR_DETAILS = {
    "The frame has no plausible battery level.",
    "A capture battery value is outside the 0 to 100 percent range.",
    "A battery value is required for this frame layout.",
}


def safe_error_detail(exc: Exception) -> str:
    """Return a non-secret error summary safe to print locally."""
    if isinstance(exc, CloudError):
        message = str(exc)
        # CloudError text in this tool is fixed server-status/format text. Never echo
        # anything that could be a command, address, account or token.
        if (
            len(message) <= 160
            and "@" not in message
            and re.search(r"[0-9a-fA-F]{8,}", message) is None
        ):
            return message
        return "CloudError"
    if isinstance(exc, ValueError) and str(exc) in _SAFE_ERROR_DETAILS:
        return str(exc)
    return exc.__class__.__name__


class UnlockOracle(Protocol):
    def command_for(self, random_factor: int) -> bytes:
        """Return the unlock command the cloud computes for this random factor."""


def candidates(frame: bytes) -> list[tuple[str, int]]:
    """Return u8, u16le and u16be candidates (49 fields for a 19-byte frame)."""
    validate_frame(frame)
    last = len(frame) - 1
    found: list[tuple[str, int]] = []
    for index in range(FIRST_CANDIDATE_INDEX, last + 1):
        found.append((f"u8[{index}]", frame[index]))
    for index in range(FIRST_CANDIDATE_INDEX, last):
        found.append((f"u16le[{index}:{index + 2}]", frame[index] | (frame[index + 1] << 8)))
        found.append((f"u16be[{index}:{index + 2}]", (frame[index] << 8) | frame[index + 1]))
    return found


def load_hex(path: Path) -> bytes:
    """Read a hex file. Errors never repeat the file content."""
    text = "".join(path.read_text(encoding="ascii").split())
    try:
        return bytes.fromhex(text)
    except ValueError:
        raise ValueError("The file does not contain valid hex.") from None


def validate_frame(frame: bytes) -> None:
    if not MIN_STATUS_LENGTH <= len(frame) <= MAX_STATUS_LENGTH or frame[:2] not in STATUS_HEADERS:
        raise ValueError("The status frame must be 4 to 40 bytes starting with 55 30 or 55 44.")


def frame_label(frame: bytes) -> str:
    return f"{len(frame)}-Byte-{frame[:2].hex('-')}"


def default_battery_index(frame: bytes) -> int | None:
    """Return the documented battery byte for known layouts only; never guess others."""
    if frame[:2] == b"\x55\x30":
        if len(frame) == 19:
            return BATTERY_INDEX
        if len(frame) == 4:
            return 3
    return None


def capture_battery(frame: bytes, explicit: int | None) -> int:
    if explicit is not None:
        return explicit
    index = default_battery_index(frame)
    if index is None:
        raise ValueError("A battery value is required for this frame layout.")
    return frame[index]


def validate_command(command: bytes) -> None:
    if (
        len(command) != COMMAND_LENGTH
        or not command.startswith(COMMAND_PREFIX)
        or not command.isalnum()
    ):
        raise ValueError("The official command must be 15 bytes starting with U1.")


def find_match(
    oracle: UnlockOracle, official: bytes, found: Sequence[tuple[str, int]]
) -> tuple[list[str], int]:
    """Return the matching field names and the number of failed cloud requests."""
    matches: list[str] = []
    failures = 0
    for name, value in found:
        try:
            command = oracle.command_for(value)
        except Exception:  # noqa: BLE001 - only the failure is counted, never its text
            failures += 1
            continue
        if hmac.compare_digest(command, official):
            matches.append(name)
    return matches, failures


def verdict(matches: list[str], failures: int, total: int) -> str:
    if failures == total:
        return "Fehler: alle Cloud-Anfragen sind gescheitert"
    if len(matches) == 1:
        return f"Treffer: {matches[0]}"
    if not matches:
        return "kein Treffer"
    return "mehrdeutig: " + ", ".join(matches)


def cross_capture_matches(
    pairs: Sequence[tuple[bytes, bytes]], oracle_factory
) -> tuple[list[str], int]:
    """Keep a candidate only if it produces each pair's official command exactly.

    One oracle is deliberately not assumed to survive capture-specific battery values.
    ``oracle_factory`` receives the frame and returns an oracle for that pair.
    """
    if not pairs:
        raise ValueError("At least one capture pair is required.")

    initial = candidates(pairs[0][0])
    surviving = {name for name, _ in initial}
    failures = 0

    for frame, official in pairs:
        validate_frame(frame)
        validate_command(official)
        frame_candidates = dict(candidates(frame))
        oracle = oracle_factory(frame)
        pair_matches: set[str] = set()
        for name in surviving:
            if name not in frame_candidates:
                continue
            value = frame_candidates[name]
            try:
                command = oracle.command_for(value)
            except Exception:  # noqa: BLE001 - privacy-preserving aggregate only
                failures += 1
                continue
            if hmac.compare_digest(command, official):
                pair_matches.add(name)
        surviving = pair_matches
        if not surviving:
            break

    return list(surviving), failures


def frame_data_matches(
    pairs: Sequence[tuple[bytes, bytes]], oracle_factory
) -> tuple[bool, int, str | None]:
    """Test the complete status frame as the cloud's randomFactorData, without guessing fields."""
    if not pairs:
        raise ValueError("At least one capture pair is required.")
    matched = True
    failures = 0
    first_error: str | None = None
    for frame, official in pairs:
        validate_frame(frame)
        validate_command(official)
        try:
            oracle = oracle_factory(frame)
            command = oracle.command_for_frame(frame)
        except Exception as exc:  # noqa: BLE001 - keep only a safe, non-secret summary
            failures += 1
            matched = False
            if first_error is None:
                first_error = safe_error_detail(exc)
            continue
        if not hmac.compare_digest(command, official):
            matched = False
    return matched, failures, first_error


def frame_data_verdict(
    matched: bool,
    failures: int,
    first_error: str | None = None,
    frame: bytes | None = None,
) -> str:
    if failures:
        detail = f" ({first_error})" if first_error else ""
        return f"Fehler: Cloud-Anfrage oder -Antwort fehlgeschlagen{detail}"
    if matched:
        label = frame_label(frame) if frame is not None else "19-Byte-55-30"
        return f"Treffer: randomFactorData ({label})"
    return "kein Treffer"


def cross_capture_verdict(matches: list[str], failures: int, pair_count: int) -> str:
    if failures:
        if not matches:
            return "kein Treffer"
        return "mehrdeutig: " + ", ".join(matches)
    if len(matches) == 1:
        return f"Cross-Capture: Treffer: {matches[0]}\neindeutig: {matches[0]}"
    if not matches:
        return "kein Treffer"
    return "mehrdeutig: " + ", ".join(matches)


class CloudOracle:
    """Asks the cloud for a command, reusing the token of one login."""

    def __init__(
        self, session: CloudSession, device_number: str, device_name: str, battery: int
    ) -> None:
        self._session = session
        self._device_number = device_number
        self._device_name = device_name
        self._battery = battery

    def command_for(self, random_factor: int) -> bytes:
        if self._session.access_token is None:
            raise CloudError("No active cloud login.")
        form = {
            "deviceNumber": self._device_number,
            "deviceName": self._device_name,
            "randomFactor": str(random_factor),
            "battery": str(self._battery),
        }
        data = parse_response(
            post_form(UNLOCK_PATH, form, self._session.device_id, self._session.access_token)
        )
        return self._command_from_data(data)

    def command_for_frame(self, frame: bytes) -> bytes:
        """Ask the cloud with the complete status frame, as randomFactorData."""
        if self._session.access_token is None:
            raise CloudError("No active cloud login.")
        validate_frame(frame)
        battery = self._battery
        if not 0 <= battery <= 100:
            raise CloudError("The frame has no plausible battery level.")
        form = {
            "deviceNumber": self._device_number,
            "deviceName": self._device_name,
            "battery": str(battery),
            "randomFactorData": frame.hex(),
        }
        data = parse_response(
            post_form(UNLOCK_PATH, form, self._session.device_id, self._session.access_token)
        )
        return self._command_from_data(data)

    @staticmethod
    def _command_from_data(data: object) -> bytes:

        command = data.get("command") if isinstance(data, dict) else None
        if not isinstance(command, str) or not command or len(command) % 2:
            raise CloudError("The command field is not a hex string.")
        try:
            return bytes.fromhex(command)
        except ValueError:
            raise CloudError("The command field is not a hex string.") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Local challenge-field finder. Sends nothing to the lock."
    )
    parser.add_argument(
        "frame_file",
        type=Path,
        nargs="?",
        help="File with one 4-40 byte status frame (hex) starting with 55 30 or 55 44.",
    )
    parser.add_argument(
        "official_file",
        type=Path,
        nargs="?",
        help="File with the official 15-byte U1 command (hex).",
    )
    parser.add_argument(
        "--capture",
        action="append",
        metavar="FRAME|U1",
        default=[],
        help="Repeatable capture pair: frame hex file and official U1 hex file separated by '|'.",
    )
    parser.add_argument(
        "--number",
        "--device-number",
        dest="number",
        required=True,
        help="Device number of the lock.",
    )
    parser.add_argument(
        "--name",
        "--device-name",
        dest="name",
        required=True,
        help="BLE name of the lock in the cloud.",
    )
    parser.add_argument(
        "--battery",
        type=int,
        default=None,
        help=(
            "Battery value sent to the cloud (default: known layout byte; "
            "required for other layouts)."
        ),
    )
    parser.add_argument(
        "--frame-data",
        action="store_true",
        help="Send the complete status frame as randomFactorData, without guessing a field.",
    )
    parser.add_argument(
        "--account",
        "--username",
        dest="account",
        default=None,
        help="WeLock account (e-mail).",
    )
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt.")
    args = parser.parse_args(argv)

    pairs: list[tuple[bytes, bytes]] = []
    try:
        if args.capture:
            if args.frame_file is not None or args.official_file is not None:
                raise ValueError("Use either positional files or --capture pairs, not both.")
            for capture in args.capture:
                if "|" in capture:
                    frame_name, official_name = capture.split("|", 1)
                elif capture.count(":") == 1:
                    frame_name, official_name = capture.split(":", 1)
                else:
                    parts = re.split(r":(?=[A-Za-z]:[\\\/])", capture, maxsplit=1)
                    if len(parts) != 2:
                        raise ValueError("A --capture pair must use FRAME:U1 or FRAME|U1 format.")
                    frame_name, official_name = parts
                pairs.append((load_hex(Path(frame_name)), load_hex(Path(official_name))))
        else:
            if args.frame_file is None or args.official_file is None:
                raise ValueError("Provide one frame and U1 file pair.")
            pairs.append((load_hex(args.frame_file), load_hex(args.official_file)))

        for frame, official in pairs:
            validate_frame(frame)
            validate_command(official)
    except (OSError, ValueError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1

    explicit_battery = args.battery
    if explicit_battery is not None and not 0 <= explicit_battery <= 100:
        print("Error: --battery must be between 0 and 100.", file=sys.stderr)
        return 1
    for capture_frame, _ in pairs:
        try:
            resolved = capture_battery(capture_frame, explicit_battery)
        except ValueError:
            print(
                "Error: this frame layout has no known battery byte; pass --battery (0-100).",
                file=sys.stderr,
            )
            return 1
        if not 0 <= resolved <= 100:
            print("Error: --battery must be between 0 and 100.", file=sys.stderr)
            return 1

    if not args.yes:
        print("This logs the WeLock app out of your account. No lock is contacted.")
        if input("Type YES to continue: ").strip() != "YES":
            print("Cancelled.")
            return 1

    account = args.account or input("WeLock account (e-mail): ").strip()
    session = CloudSession()
    try:
        password = getpass.getpass("WeLock password (hidden): ")
        session.authenticate(account, password)
        del password
    except CloudError as exc:
        print(f"Login failed: {exc}", file=sys.stderr)
        return 1

    if args.frame_data:

        def frame_oracle_factory(capture_frame: bytes):
            value = capture_battery(capture_frame, explicit_battery)
            if not 0 <= value <= 100:
                raise ValueError("A capture battery value is outside the 0 to 100 percent range.")
            return CloudOracle(session, args.number, args.name, value)

        matched, failures, first_error = frame_data_matches(pairs, frame_oracle_factory)
        print(frame_data_verdict(matched, failures, first_error, frame=pairs[0][0]))
    elif len(pairs) == 1:
        found = candidates(pairs[0][0])
        battery = capture_battery(pairs[0][0], explicit_battery)
        oracle = CloudOracle(session, args.number, args.name, battery)
        matches, failures = find_match(oracle, pairs[0][1], found)
        print(verdict(matches, failures, len(found)))
    else:

        def oracle_factory(capture_frame: bytes):
            value = capture_battery(capture_frame, explicit_battery)
            if not 0 <= value <= 100:
                raise ValueError("A capture battery value is outside the 0 to 100 percent range.")
            return CloudOracle(session, args.number, args.name, value)

        matches, failures = cross_capture_matches(pairs, oracle_factory)
        print(cross_capture_verdict(matches, failures, len(pairs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
