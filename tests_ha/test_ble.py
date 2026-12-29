"""The Bluetooth exchange with a fake lock (no radio); runs inside a real Home Assistant core (CI only)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from bleak.exc import BleakError
from homeassistant.core import HomeAssistant

from custom_components.welock_ble import ble
from custom_components.welock_ble.protocol import BATTERY_REQUEST, STATUS_REQUEST, WRITE_UUID
from custom_components.welock_ble.trace import clear_trace, recent_trace

from .conftest import ADDRESS

COMMAND = b"U1ABCDEFGHIJKLM"
STATUS = bytes((0x55, 0x30, 7, 80))
UNDECODED_STATUS = bytes.fromhex("55306484A60B6C5248B215E51427892A12DBAC")  # issue #34
# Challenge answer of the app protocol: type 0x11 at byte 2, challenge at byte 6,
# battery at byte 8 (layout from app 4.5.8, not verified against this lock yet).
APP_STATUS = bytes((0x55, 0x00, 0x11, 0, 1, 2, 42, 5, 90)) + bytes(10)
APP_COMMAND = bytes.fromhex("0201061AFF4C000215")


class FakeClient:
    """Plays the lock: answers the status request and, after an unlock command, notifies once."""

    def __init__(
        self,
        *,
        answer_status: bool = True,
        status: bytes = STATUS,
        confirm: bool = True,
        junk_first: bool = False,
        fail_stop: bool = False,
        fail_disconnect: bool = False,
        hang_disconnect: bool = False,
    ) -> None:
        self.answer_status = answer_status
        self.status = status
        self.confirm = confirm
        self.junk_first = junk_first
        self.fail_stop = fail_stop
        self.fail_disconnect = fail_disconnect
        self.hang_disconnect = hang_disconnect
        self.callback = None
        self.written: list[bytes] = []
        self.stopped = False
        self.disconnected = False

    async def start_notify(self, uuid: str, callback) -> None:
        self.callback = callback

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        self.written.append(bytes(data))
        if data == BATTERY_REQUEST:
            if self.junk_first:
                self.callback(None, bytearray(b"\x01\x02"))
            if self.answer_status:
                self.callback(None, bytearray(self.status))
        elif self.confirm:
            self.callback(None, bytearray(b"\x99\x99"))

    async def stop_notify(self, uuid: str) -> None:
        if self.fail_stop:
            raise BleakError("stop failed")
        self.stopped = True

    async def disconnect(self) -> None:
        if self.hang_disconnect:
            await asyncio.Event().wait()  # a proxy that never answers the disconnect
        if self.fail_disconnect:
            raise BleakError("disconnect failed")
        self.disconnected = True


class AppClient(FakeClient):
    """Plays a lock that follows the app protocol: battery first, then the 55 44 status."""

    def __init__(
        self,
        *,
        status: bytes = APP_STATUS,
        battery_answer: bytes = UNDECODED_STATUS,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.app_status = status
        self.battery_answer = battery_answer
        self.write_responses: list[bool] = []

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        self.written.append(bytes(data))
        self.write_responses.append(response)
        if data == BATTERY_REQUEST:
            self.callback(None, bytearray(self.battery_answer))
        elif data == STATUS_REQUEST:
            self.callback(None, bytearray(self.app_status))
        elif self.confirm:
            self.callback(None, bytearray(b"\x99\x99"))


def _patches(client: FakeClient | Exception, device: object | None = MagicMock()):
    info = SimpleNamespace(time=0.0, rssi=-65, source="proxy-source-1")
    connect = (
        MagicMock(side_effect=client)
        if isinstance(client, Exception)
        else MagicMock(return_value=client)
    )

    async def establish(*args, ble_device_callback=None, **kwargs):
        if ble_device_callback is not None:
            ble_device_callback()
        return connect()

    return (
        patch.object(ble.bluetooth, "async_ble_device_from_address", return_value=device),
        patch.object(ble.bluetooth, "async_last_service_info", return_value=info),
        patch.object(ble, "establish_connection", establish),
    )


async def _run(hass: HomeAssistant, client, **kwargs):
    a, b, c = _patches(client)
    with a, b, c:
        return await ble.async_exchange(hass, ADDRESS, confirm_timeout=0.05, timeout=0.2, **kwargs)


async def test_a_status_check_reads_battery_and_challenge_and_disconnects(
    hass: HomeAssistant,
) -> None:
    client = FakeClient(junk_first=True)
    report = ble.ExchangeReport()
    state = await _run(hass, client, report=report)
    assert (state.random_factor, state.battery) == (7, 80)
    assert client.written == [BATTERY_REQUEST]
    assert client.stopped and client.disconnected
    assert report.connect_ms is not None and report.status_ms is not None
    assert report.rssi == -65 and report.adv_age_ms is not None and report.connect_attempts == 2
    assert not report.command_written and report.teardown_ms is not None
    # the scanner is noted as a neutral label, never as the address it came from
    assert report.scanner == ble.scanner_label("proxy-source-1")
    assert report.scanner is not None and "proxy-source-1" not in report.scanner


async def test_a_status_read_retries_a_transient_gatt_unlikely_error(hass: HomeAssistant) -> None:
    class RetryClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.failures_remaining = 2

        async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST and self.failures_remaining:
                self.failures_remaining -= 1
                raise BleakError("GATT Protocol Error: Unlikely Error (14)")
            if data == BATTERY_REQUEST and self.answer_status:
                self.callback(None, bytearray(self.status))

    client = RetryClient()
    state = await _run(hass, client)
    assert state.battery == 80
    assert client.written == [BATTERY_REQUEST] * 3


async def test_other_bleak_errors_are_not_retried(hass: HomeAssistant) -> None:
    client = FakeClient()

    async def fail(uuid: str, data: bytes, response: bool = False) -> None:
        client.written.append(bytes(data))
        raise BleakError("GATT Protocol Error: Failed")

    client.write_gatt_char = fail  # type: ignore[method-assign]
    with pytest.raises(ble.WeLockBleError):
        await _run(hass, client)
    assert client.written == [BATTERY_REQUEST]
    assert client.disconnected


async def test_an_unlock_write_is_never_retried(hass: HomeAssistant) -> None:
    client = FakeClient()

    async def provider(state):
        return COMMAND

    original = client.write_gatt_char

    async def counted(uuid: str, data: bytes, response: bool = False) -> None:
        if data == COMMAND:
            client.written.append(bytes(data))
            raise BleakError("GATT Protocol Error: Unlikely Error (14)")
        await original(uuid, data, response=response)

    client.write_gatt_char = counted  # type: ignore[method-assign]
    with pytest.raises(ble.WeLockBleError):
        await _run(hass, client, command_provider=provider)
    assert client.written == [BATTERY_REQUEST, COMMAND]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("GATT Protocol Error: Unlikely Error (14)", True),
        ("GATT Protocol Error: 0x0e", True),
        ("GATT Protocol Error: Failed", False),
        ("write failed at 0xef", False),
    ],
)
def test_retryable_status_error_detection_is_narrow(message: str, expected: bool) -> None:
    assert ble._is_retryable_status_error(BleakError(message)) is expected


async def test_an_extended_status_answer_passes_model_neutral_check_without_values(
    hass: HomeAssistant,
) -> None:
    client = FakeClient(status=UNDECODED_STATUS)
    state = await _run(hass, client)
    assert (state.random_factor, state.battery) == (None, None)
    assert client.written == [BATTERY_REQUEST]
    assert client.disconnected


async def test_the_app_path_asks_55_44_and_takes_the_challenge_from_its_answer(
    hass: HomeAssistant,
) -> None:
    client = AppClient()
    report = ble.ExchangeReport()
    state = await _run(hass, client, status_request="app", report=report)
    assert client.written == [BATTERY_REQUEST, STATUS_REQUEST]
    assert client.write_responses == [False, True]
    assert (state.random_factor, state.battery) == (42, 90)
    assert state.random_factor_data == APP_STATUS.hex()
    # The verified 55 30 frame is kept for the battery sensor.
    assert state.status_frame == UNDECODED_STATUS
    assert report.status_ms is not None and client.disconnected


async def test_the_extended_status_path_never_confirms_from_55_31_01(
    hass: HomeAssistant,
) -> None:
    class SuccessClient(FakeClient):
        async def write_gatt_char(self, uuid, data, response=False):
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST:
                self.callback(None, bytearray(UNDECODED_STATUS))
            elif self.confirm:
                self.callback(None, bytearray(bytes.fromhex("553101293C")))

    client = SuccessClient(status=UNDECODED_STATUS)
    report = ble.ExchangeReport()

    async def provider(state):
        return bytes.fromhex("553177776757777767374141414175")

    await _run(hass, client, command_provider=provider, status_request="extended", report=report)
    assert report.command_written
    assert not report.confirmed


async def test_the_extended_status_path_uses_the_19_byte_frame_as_random_factor_data(
    hass: HomeAssistant,
) -> None:
    client = FakeClient(status=UNDECODED_STATUS)
    report = ble.ExchangeReport()

    async def provider(state):
        assert state.random_factor is None
        assert state.battery == 100
        assert state.random_factor_data == UNDECODED_STATUS.hex()
        return bytes.fromhex("553177776757777767374141414175")

    state = await _run(
        hass, client, command_provider=provider, status_request="extended", report=report
    )
    assert state.status_frame == UNDECODED_STATUS
    assert client.written == [BATTERY_REQUEST, bytes.fromhex("553177776757777767374141414175")]
    assert report.command_written
    assert not report.confirmed


async def test_the_app_path_waits_for_the_battery_answer_before_the_status_request(
    hass: HomeAssistant,
) -> None:
    """The app reads the battery first; 55 44 is written only after that answer."""
    client = AppClient()
    state = await _run(hass, client, status_request="app")
    assert client.written == [BATTERY_REQUEST, STATUS_REQUEST]
    assert client.write_responses == [False, True]
    assert (state.random_factor, state.battery) == (42, 90)


async def test_the_app_path_does_not_take_a_battery_frame_as_the_challenge(
    hass: HomeAssistant,
) -> None:
    # A 55 30 frame (even a 19-byte one) is no app status answer; the exchange must fail
    # instead of building an unlock command from bytes of the wrong layout.
    client = AppClient(status=UNDECODED_STATUS)
    with pytest.raises(ble.WeLockBleError):
        await _run(hass, client, status_request="app")


@pytest.mark.parametrize(
    "short_status",
    [bytes.fromhex("554400a15e"), bytes.fromhex("5544007f5e"), bytes.fromhex("554400335e")],
)
async def test_the_app_path_ignores_short_unknown_status_frames_without_cloud_request(
    hass: HomeAssistant, short_status: bytes
) -> None:
    """A 5-byte type-0x00 notification is not a challenge and must fail closed."""
    client = AppClient(status=short_status)
    provider_calls = 0

    async def provider(_state):
        nonlocal provider_calls
        provider_calls += 1
        return APP_COMMAND

    with pytest.raises(ble.WeLockBleError, match="Unknown 55 44 status reply"):
        await _run(hass, client, command_provider=provider, status_request="app")

    assert client.written == [BATTERY_REQUEST, STATUS_REQUEST]
    assert client.write_responses == [False, True]
    assert provider_calls == 0


async def test_the_app_path_writes_a_raw_cloud_command(hass: HomeAssistant) -> None:
    client = AppClient()
    report = ble.ExchangeReport()

    async def provider(state):
        assert state.random_factor_data == APP_STATUS.hex()
        return APP_COMMAND

    await _run(hass, client, command_provider=provider, status_request="app", report=report)
    assert client.written == [BATTERY_REQUEST, STATUS_REQUEST, APP_COMMAND]
    assert client.write_responses == [False, True, False]
    assert report.command_written
    assert not report.confirmed  # hardware confirmation is not yet established


async def test_the_app_path_rejects_an_unexpectedly_long_command(hass: HomeAssistant) -> None:
    async def provider(state):
        return b"x" * 41  # more than the app ever writes per command

    with pytest.raises(ble.WeLockBleError):
        await _run(hass, AppClient(), command_provider=provider, status_request="app")


async def test_an_unlock_writes_the_command_and_notes_the_confirmation(hass: HomeAssistant) -> None:
    client = FakeClient()
    report = ble.ExchangeReport()

    async def provider(state):
        assert state.random_factor == 7
        return COMMAND

    await _run(hass, client, command_provider=provider, report=report)
    assert client.written == [BATTERY_REQUEST, COMMAND]
    assert report.command_written and report.confirmed and report.confirm_ms is not None


async def test_an_unlock_reports_safe_ack_metadata_without_raw_frame_bytes(
    hass: HomeAssistant,
) -> None:
    class AckClient(FakeClient):
        async def write_gatt_char(self, uuid, data, response=False):
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST:
                self.callback(None, bytearray(self.status))
            elif self.confirm:
                self.callback(None, bytearray(bytes.fromhex("553101293C")))

    client = AckClient()
    report = ble.ExchangeReport()
    clear_trace()

    async def provider(state):
        return COMMAND

    await _run(hass, client, command_provider=provider, report=report)
    assert report.confirmed
    assert report.ack_family == "55 31"
    assert report.ack_code == 1
    assert report.ack_length == 5
    assert report.ack_mapped is False
    ack_events = [event for event in recent_trace() if event.get("step") == "ack"]
    assert ack_events and ack_events[-1]["ack_code"] == 1
    assert "553101293c" not in str(recent_trace()).lower()


async def test_the_extended_path_records_ack_metadata_but_never_confirms(
    hass: HomeAssistant,
) -> None:
    class SuccessClient(FakeClient):
        async def write_gatt_char(self, uuid, data, response=False):
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST:
                self.callback(None, bytearray(UNDECODED_STATUS))
            elif self.confirm:
                self.callback(None, bytearray(bytes.fromhex("553101293C")))

    client = SuccessClient(status=UNDECODED_STATUS)
    report = ble.ExchangeReport()

    async def provider(state):
        return bytes.fromhex("553177776757777767374141414175")

    await _run(hass, client, command_provider=provider, status_request="extended", report=report)
    assert report.command_written
    assert not report.confirmed
    assert (report.ack_family, report.ack_code, report.ack_length) == ("55 31", 1, 5)
    assert report.ack_mapped is False


async def test_disconnect_failure_is_traced_without_identifiers(hass: HomeAssistant) -> None:
    clear_trace()
    client = FakeClient(fail_disconnect=True)
    await _run(hass, client)
    events = [event for event in recent_trace() if event.get("step") == "teardown"]
    assert events and events[-1]["disconnect"] == "BleakError"
    assert events[-1]["stop_notify"] == "ok"
    assert ADDRESS not in str(recent_trace())


async def test_a_transient_status_retry_is_traced(hass: HomeAssistant) -> None:
    class RetryClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.failures_remaining = 1

        async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST and self.failures_remaining:
                self.failures_remaining -= 1
                raise BleakError("GATT Protocol Error: Unlikely Error (14)")
            if data == BATTERY_REQUEST and self.answer_status:
                self.callback(None, bytearray(self.status))

    clear_trace()
    await _run(hass, RetryClient())
    errors = [event for event in recent_trace() if event.get("step") == "gatt_write_error"]
    assert errors and errors[-1]["attempt"] == 1 and errors[-1]["retryable"] is True
    assert errors[-1]["error_type"] == "BleakError"
    written = [event for event in recent_trace() if event.get("step") == "gatt_write_ok"]
    assert written and written[-1]["attempt"] == 2


async def test_an_unconfirmed_unlock_is_not_an_error(hass: HomeAssistant) -> None:
    client = FakeClient(confirm=False)
    report = ble.ExchangeReport()

    async def provider(state):
        return COMMAND

    await _run(hass, client, command_provider=provider, report=report)
    assert report.command_written and not report.confirmed


async def test_the_teardown_can_be_handed_to_the_caller(hass: HomeAssistant) -> None:
    client = FakeClient()
    handed: list = []

    async def provider(state):
        return COMMAND

    await _run(hass, client, command_provider=provider, teardown_runner=handed.append)
    assert len(handed) == 1 and not client.disconnected
    await handed[0]
    assert client.disconnected


async def test_a_hanging_disconnect_cannot_hold_the_lock_slot(hass: HomeAssistant) -> None:
    """A disconnect that never returns must be bounded, or every later unlock is 'lock_busy'."""
    client = FakeClient(hang_disconnect=True)
    report = ble.ExchangeReport()
    with patch.object(ble, "TEARDOWN_TIMEOUT", 0.05):
        await asyncio.wait_for(_run(hass, client, report=report), 1)
    assert client.stopped
    assert not client.disconnected  # the hanging call was cancelled
    assert report.teardown_ms is not None


async def test_errors_while_closing_are_swallowed(hass: HomeAssistant) -> None:
    client = FakeClient(fail_stop=True, fail_disconnect=True)
    report = ble.ExchangeReport()
    await _run(hass, client, report=report)
    assert report.teardown_ms is not None


async def test_a_lock_that_does_not_answer_raises_and_still_disconnects(
    hass: HomeAssistant,
) -> None:
    client = FakeClient(answer_status=False)
    with pytest.raises(ble.WeLockBleError):
        await _run(hass, client)
    assert client.disconnected


async def test_a_bad_command_from_the_cloud_raises(hass: HomeAssistant) -> None:
    async def provider(state):
        return b"not a command"

    with pytest.raises(ble.WeLockBleError):
        await _run(hass, FakeClient(), command_provider=provider)


async def test_a_malformed_status_answer_raises(hass: HomeAssistant) -> None:
    class Short(FakeClient):
        async def write_gatt_char(self, uuid, data, response=False):
            self.written.append(bytes(data))
            if data == BATTERY_REQUEST:
                self.callback(None, bytearray(b"\x55\x30\x01"))

    with pytest.raises(ble.WeLockBleError):
        await _run(hass, Short())


async def test_no_path_to_the_lock_raises_not_in_range(hass: HomeAssistant) -> None:
    with (
        patch.object(ble.bluetooth, "async_ble_device_from_address", return_value=None),
        pytest.raises(ble.LockNotInRange),
    ):
        await ble.async_exchange(hass, ADDRESS)


@pytest.mark.parametrize("error", [BleakError("no"), asyncio.TimeoutError(), OSError("no")])
async def test_a_failed_connection_is_reported(hass: HomeAssistant, error: Exception) -> None:
    report = ble.ExchangeReport()
    with pytest.raises(ble.WeLockBleError):
        await _run(hass, error, report=report)
    assert report.connect_ms is not None and report.connect_attempts == 2


def test_lock_in_range_follows_the_bluetooth_cache() -> None:
    with patch.object(ble.bluetooth, "async_ble_device_from_address", return_value=object()):
        assert ble.lock_in_range(MagicMock(), ADDRESS) is True
    with patch.object(ble.bluetooth, "async_ble_device_from_address", return_value=None):
        assert ble.lock_in_range(MagicMock(), ADDRESS) is False


def test_the_write_characteristic_is_known() -> None:
    assert WRITE_UUID


SYNC_COMMAND = b"\xde\xad\xbe\xef" + bytes(range(21))  # 25 bytes -> 20 + 5 chunks
SYNC_OK = bytes.fromhex("553901293C")
SYNC_BAD = bytes.fromhex("553900293C")


class FakeSyncClient(FakeClient):
    """Plays a lock that answers the status request and sends follow-up frames."""

    def __init__(
        self,
        *,
        followup: bytes | None = SYNC_OK,
        followup_twice: bytes | None = None,
        fail_write_at: int | None = None,
        fail_command_writes: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.followup = followup
        self.followup_twice = followup_twice
        self.fail_write_at = fail_write_at
        self.fail_command_writes = fail_command_writes
        self.command_writes: list[bytes] = []

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        self.written.append(bytes(data))
        if data == BATTERY_REQUEST:
            if self.answer_status:
                self.callback(None, bytearray(self.status))
            return
        self.command_writes.append(bytes(data))
        if self.fail_write_at is not None and len(self.command_writes) == self.fail_write_at:
            raise BleakError("write failed")
        if self.fail_command_writes:
            raise OSError("adapter gone")
        if self.followup is not None:
            self.callback(None, bytearray(self.followup))
        if self.followup_twice is not None:
            self.callback(None, bytearray(self.followup_twice))


async def _run_sync(hass: HomeAssistant, client, provider=None, **kwargs):
    async def default_provider(state):
        return SYNC_COMMAND

    a, b, c = _patches(client)
    with a, b, c, patch.object(ble, "TIME_SYNC_CHUNK_DELAY", 0):
        return await ble.async_sync_time_exchange(
            hass,
            ADDRESS,
            provider or default_provider,
            timeout=0.2,
            confirm_timeout=0.05,
            **kwargs,
        )


async def test_time_sync_writes_chunks_once_and_reports_a_mapped_success(
    hass: HomeAssistant,
) -> None:
    clear_trace()
    client = FakeSyncClient()
    report = ble.TimeSyncReport()
    state = await _run_sync(hass, client, variant="v2", report=report)
    assert (state.random_factor, state.battery) == (7, 80)
    assert client.written == [BATTERY_REQUEST, SYNC_COMMAND[:20], SYNC_COMMAND[20:]]
    assert client.command_writes == [SYNC_COMMAND[:20], SYNC_COMMAND[20:]]
    assert report.variant == "v2"
    assert report.write_started and report.command_written
    assert report.status == "confirmed"
    assert (report.ack_family, report.ack_code, report.ack_length, report.ack_mapped) == (
        "55 39",
        1,
        5,
        True,
    )
    assert report.connect_ms is not None and report.teardown_ms is not None
    assert report.confirm_ms is not None and report.command_ms is not None
    assert client.stopped and client.disconnected
    text = str(recent_trace())
    assert SYNC_COMMAND.hex() not in text.lower()
    assert ADDRESS not in text
    steps = [event.get("step") for event in recent_trace()]
    assert "time_sync_write_start" in steps and "time_sync_ack" in steps
    assert "finished" not in steps  # the coordinator records the final result


async def test_time_sync_reports_a_mapped_failure_status_without_assuming_success(
    hass: HomeAssistant,
) -> None:
    report = ble.TimeSyncReport()
    await _run_sync(hass, FakeSyncClient(followup=SYNC_BAD), variant="v2", report=report)
    assert report.status == "failed"
    assert (report.ack_family, report.ack_code, report.ack_mapped) == ("55 39", 0, True)


async def test_time_sync_ignores_late_notifications_after_the_first_answer(
    hass: HomeAssistant,
) -> None:
    client = FakeSyncClient(followup=SYNC_OK, followup_twice=SYNC_BAD)
    report = ble.TimeSyncReport()
    await _run_sync(hass, client, variant="v2", report=report)
    assert report.status == "confirmed" and report.ack_code == 1
    # A notification arriving after the exchange must not touch the report.
    client.callback(None, bytearray(bytes.fromhex("55300750")))
    assert report.status == "confirmed" and report.ack_family == "55 39"


async def test_time_sync_v1_treats_a_55_30_answer_only_as_unconfirmed(hass: HomeAssistant) -> None:
    report = ble.TimeSyncReport()
    await _run_sync(hass, FakeSyncClient(followup=STATUS), variant="v1", report=report)
    assert report.status == "unconfirmed"
    assert (report.ack_family, report.ack_code, report.ack_mapped) == ("55 30", 7, False)


async def test_time_sync_v2_keeps_a_55_30_answer_as_unconfirmed_fallback(
    hass: HomeAssistant,
) -> None:
    report = ble.TimeSyncReport()
    await _run_sync(hass, FakeSyncClient(followup=STATUS), variant="v2", report=report)
    assert report.status == "unconfirmed"
    assert (report.ack_family, report.ack_mapped) == ("55 30", False)


async def test_time_sync_without_any_answer_is_unknown(hass: HomeAssistant) -> None:
    report = ble.TimeSyncReport()
    await _run_sync(hass, FakeSyncClient(followup=None), variant="v2", report=report)
    assert report.command_written and report.status == "unknown"
    assert report.ack_family is None and report.ack_mapped is None


async def test_time_sync_unrelated_followup_stays_unknown(hass: HomeAssistant) -> None:
    report = ble.TimeSyncReport()
    await _run_sync(
        hass, FakeSyncClient(followup=bytes.fromhex("553101")), variant="v2", report=report
    )
    assert report.status == "unknown"
    assert (report.ack_family, report.ack_mapped) == ("5531", False)


@pytest.mark.parametrize(
    ("kwargs", "written"),
    [
        ({"fail_write_at": 2}, 2),
        ({"fail_write_at": 1}, 1),
        ({"fail_command_writes": True}, 1),
    ],
)
async def test_time_sync_write_errors_are_unknown_and_never_retried(
    hass: HomeAssistant, kwargs: dict, written: int
) -> None:
    client = FakeSyncClient(**kwargs)
    report = ble.TimeSyncReport()
    await _run_sync(hass, client, variant="v2", report=report)
    assert report.status == "unknown"
    assert report.write_started
    assert report.command_written is (written > 1)
    assert len(client.command_writes) == written
    assert client.stopped and client.disconnected


async def test_time_sync_status_failure_raises_without_identifiers(hass: HomeAssistant) -> None:
    client = FakeSyncClient(answer_status=False)
    with pytest.raises(ble.WeLockBleError) as caught:
        await _run_sync(hass, client, variant="v2")
    assert ADDRESS not in str(caught.value)
    assert client.command_writes == []
    assert client.disconnected


@pytest.mark.parametrize("command", [b"", bytes(41), "not bytes", None])
async def test_time_sync_invalid_cloud_command_is_refused_before_write(
    hass: HomeAssistant, command
) -> None:
    async def provider(state):
        return command

    client = FakeSyncClient()
    with pytest.raises(ble.WeLockBleError):
        await _run_sync(hass, client, provider=provider, variant="v2")
    assert client.command_writes == []
    assert client.stopped and client.disconnected


async def test_time_sync_provider_error_propagates_before_write(hass: HomeAssistant) -> None:
    async def provider(state):
        raise RuntimeError("cloud boom")

    client = FakeSyncClient()
    with pytest.raises(RuntimeError):
        await _run_sync(hass, client, provider=provider, variant="v2")
    assert client.command_writes == []
    assert client.stopped and client.disconnected


async def test_time_sync_without_a_connectable_lock_raises_not_in_range(
    hass: HomeAssistant,
) -> None:
    async def provider(state):
        return SYNC_COMMAND

    with (
        patch.object(ble.bluetooth, "async_ble_device_from_address", return_value=None),
        pytest.raises(ble.LockNotInRange),
    ):
        await ble.async_sync_time_exchange(hass, ADDRESS, provider)
