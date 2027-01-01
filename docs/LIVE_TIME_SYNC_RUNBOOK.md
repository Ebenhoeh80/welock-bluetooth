# Live Time-Sync Runbook

## Status

This runbook is preparation only. It does not enable or execute a live time-sync write.
A live run requires explicit owner authorization, the owner's own lock/account, and a reviewed
change containing the write and ACK implementation.

## Hardware gate

Every item is mandatory:

1. Fresh advertisement manufacturer data:
   - exactly one entry;
   - company tag `AG` (`0x4147`);
   - product type, HV and SV present;
   - product type is not in `NO_CK`;
   - model has the expected product type and challenge layout.
2. Current IANA zone supplied explicitly; host timezone is never used.
3. UTC offset captured once and checked immediately before BLE write.
4. Fresh BLE challenge and battery values captured on the same connection.
5. Cloud V1 or V2 response contains a valid hex command of 1–40 bytes.
6. Exactly one BLE write is attempted.
7. No network or BLE retry is active.
8. A post-write notification is classified only as safe metadata:
   - confirmed/unconfirmed/unknown/failed;
   - ACK family/code/length/mapped only;
   - no raw frame or command.
9. Independent confirmation proves the lock clock changed:
   - RFID/event timestamp;
   - separate lock clock readback; or
   - independently verified unlock history.
10. A 55 39 ACK is not, by itself, proof of clock application.

## Stop conditions

Stop immediately for:

- missing or ambiguous manufacturer data;
- company tag not `AG`;
- product type unknown or in `NO_CK`;
- no matching model/product-type gate;
- missing IANA zone;
- offset changed between request and write;
- late cloud result after offset changed;
- malformed/odd-length/non-hex cloud command;
- command longer than 40 bytes;
- write transport unavailable;
- notification timeout with no independent readback;
- any mismatch between UI status and independent clock evidence.

## Result states

| State | Meaning |
|---|---|
| `confirmed` | write completed, safe ACK observed and independent clock/readback confirmation exists |
| `unconfirmed` | write may have completed but ACK or independent readback is missing |
| `unknown` | state cannot be classified safely |
| `failed` | validated precondition, cloud request or write failed |

Never convert `unconfirmed` or `unknown` into `confirmed` automatically.

## Owner evidence return

Only safe data:

- model and firmware/app version;
- product type and variant v1/v2;
- ACK family/code/length/mapped where available;
- independent confirmation method and time difference;
- capture timestamp and no private values.

Never return:

- account/password/token;
- device number/name, MAC or Bluetooth address;
- raw cloud command;
- raw BLE frame/HCI dump;
- challenge payload;
- unlock payload;
- screenshots with visible identifiers.

## Local preflight

```text
python -m pytest tests/test_time_sync.py tests/test_time_sync_contract.py tests/test_time_sync_api.py tests/test_time_sync_report.py -q -p no:homeassistant -p no:cacheprovider
python -m ruff check custom_components/welock_ble tests
python -m black --check custom_components/welock_ble tests
python -m xenon --max-absolute B --max-modules A --max-average A custom_components
```

## Live readback

Before calling the live operation:

1. inspect the correct PR/head;
2. verify CI green;
3. verify owner/model/device scope;
4. verify product type and IANA zone;
5. verify no auto-sync or retry setting is active.

After the live operation:

1. return only redacted report fields;
2. distinguish `ack` from independent clock evidence;
3. correct any UI/status mismatch;
4. update the evidence ledger;
5. if no independent readback exists, keep `unconfirmed`.
