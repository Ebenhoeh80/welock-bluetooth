# Next Step Preparation

## Status

This document prepares the first live time-sync gate. It does not enable live writes.

## Selected strategy

Port the historical implementation in independent stages:

1. Pure protocol contract — complete.
2. Mocked API contract — complete.
3. Redacted report structure — complete.
4. Admin service schema and dry-run plan — next.
5. Fake-BLE ACK/notification tests — next.
6. Live read-only preflight — blocked by available hardware evidence.
7. Explicit live write with independent clock readback — blocked.

## Planned service

`welock_ble.sync_time`

Fields:

- `device_id`: configured Home Assistant device
- `time_zone`: explicit IANA zone
- `dry_run`: optional; default `true` until live implementation is reviewed

Constraints:

- administrator only;
- one loaded entry exactly;
- model-specific time-sync capability enabled;
- current zone and offset valid;
- fresh manufacturer data;
- offset unchanged immediately before write;
- one write only;
- no auto-repeat;
- no network retry;
- no write on dry run.

## Result contract

- `confirmed`: write + safe ACK + independent clock readback
- `unconfirmed`: write or readback incomplete
- `unknown`: state cannot be classified safely
- `failed`: precondition/cloud/BLE write failed

## Redaction

Never expose account, password, token, device number/name, MAC/Bluetooth address, raw command,
raw frame, HCI dump or challenge payload.

## Remaining live blocker

A real device/run is required for:

- fresh PcbInfo;
- cloud response;
- BLE write/chunks;
- notification/ACK;
- independent clock readback.

No live call is made without explicit owner/device authorization and the full preflight gate.
