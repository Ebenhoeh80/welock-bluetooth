# API and Interface Reference

German version: [API.de.md](API.de.md).

This page documents the interfaces implemented by the integration. The WeLock cloud API and BLE protocol are unofficial, reverse-engineered, and not vendor-documented. Only behavior observed or intentionally implemented here is described.

## 1. External boundaries

| Boundary | Transport | Purpose | Cloud/session effect |
|---|---|---|---|
| WeLock cloud | HTTPS, form-encoded POST | Authentication, device discovery, unlock command, explicit time-sync command, access log | A login may end other app sessions. |
| Home Assistant Bluetooth | Nordic UART BLE over HA stack | Status, challenge, command and notification exchange | Uses the strongest/active local scanner; no direct vendor cloud bridge. |
| Home Assistant config entry | HA storage | Credentials, identity and options | Stored locally and treated as sensitive. |
| Home Assistant storage | HA `Store` | Learned commands and unlock statistics | Command data is security-sensitive. |
| Integration services | Home Assistant service registry | Access log, command import, command clear and explicit time sync | Import/clear/time sync require administrator permissions. |

## 2. Cloud API

Base URL:

```text
https://clientapi.welock.com.cn/api
```

HTTP requests are form-encoded. Redirects are disabled. The integration timeout is 20 seconds.

### Authentication

```text
POST /Account/token/welock
```

Form fields:

| Field | Description |
|---|---|
| `account` | WeLock account email. |
| `password` | Account password. |
| `timeOffset` | Local UTC offset in seconds. |
| `platform` | Fixed app-platform value. |
| `model` | Fixed app-model value. |
| `language` | Fixed language value. |
| `Jpushid` | Derived client/application identifier. |
| `isIot` | WeLock app IOT flag. |

A successful response supplies `access_token`; it is never persisted by the integration. Two clients
share the same endpoints:

- `WeLockApiClient` is used by the config flow and permission service; it logs in for each
  authorized operation and drops the token afterwards.
- `WeLockCloudAssistClient` is used by the coordinator for verified cloud-assisted BLE unlock and
  on-demand cloud calls. It caches the token in memory only, bounded by `token_ttl` (default 300 s)
  and a parseable JWT `exp` claim, with a refresh margin (default 30 s, capped at half the
  lifetime). On HTTP 401/403 it refreshes the login once; a second rejection maps to
  `InvalidAuth`. It keeps the 20 s total timeout, disables redirects and never logs credentials,
  tokens, account identifiers or MACs.

The authorization header is the token value without a `Bearer` prefix:

```text
Authorization: <token>
```

A login may invalidate existing app sessions; the integration does not maintain an explicit logout operation.

### Device list

```text
POST /Device/GetDevices
```

Fields:

```text
pageSize=40
pageNo=1
```

The response contains lock records and BLE module records. Relevant fields include:

- `deviceNumber`;
- `deviceName`;
- BLE `deviceName`;
- BLE MAC/device identifier;
- model data;
- battery data.

### Unlock command

```text
POST /Command/UnLock
```

Fields:

| Field | Required | Description |
|---|---|---|
| `deviceNumber` | yes | Cloud lock identifier. |
| `deviceName` | yes | Cloud/BLE module name used in the app protocol. |
| `randomFactor` | yes | Challenge value from the BLE response. |
| `battery` | yes | Battery value supplied to the cloud. |
| `randomFactorData` | internal app-derived path only | Hex of a known app-status frame; no current model enables unlock through this path. |

For verified 4-byte status models, the command response is expected to be a 15-byte value beginning with `U1` and containing alphanumeric bytes.

For the internal app-derived and extended paths, raw command validation is deliberately separate: the command must be non-empty and at most 40 bytes. The implementation does not guess a 15-byte `U1` command or a hidden local algorithm, and no current model enables an unlock write through these paths.

### Access log

```text
POST /device/GetUnlockRecord
```

Fields:

| Field | Type | Constraint |
|---|---|---|
| `deviceNumber` | string | required |
| `pageNo` | integer | one-based page |
| `pageSize` | integer | 1–100 in the integration; default 20 |

This operation is on demand only. The response can contain names and account identifiers, so access-log values are personal data and must be handled as such.

### Time-sync command (explicit, admin-triggered)

Only the explicit administrator service `welock_ble.sync_time` calls these endpoints. The flow is
derived statically from the analysed app 4.5.8; no clock readback or hardware confirmation exists.

| Variant | Endpoint | Selected when (static app reading) |
|---|---|---|
| V1 | `POST /Command/DeviceSyncTime` | PCB product type at most 19 (or no PCB info in the app) |
| V2 | `POST /Command/DeviceSyncTimeV2` | PCB product type greater than 19 and not excluded by `NO_CK` |

Form fields (values are sent as strings in this order):

| Field | Required | Description |
|---|---|---|
| `deviceNumber` | yes | Cloud lock identifier. |
| `deviceName` | yes | Cloud/BLE module name. |
| `randomFactor` | yes | Challenge value from the fresh 4-byte `55 30` answer of the same BLE connection. |
| `battery` | yes | Battery value from that same answer. |
| `timeOffset` | yes | UTC offset in seconds of the explicitly configured IANA time zone at one sampled UTC instant, including the applicable DST offset. |
| `time` | yes | App-derived shifted local seconds: `floor((unix_ms - 28_800_000 + offset_ms) / 1000)` using the same instant and offset. |
| `randomFactorData` | optional | Included only when present: full hex of the fresh known status frame (4-byte `55 30 rr bb` on the reviewed path; known 19-byte frames are accepted by validation but lack a decoded challenge and are refused before the cloud call). |

The response must carry `data.command` as a strict hex string whose decoded bytes are 1-40 bytes
(the app's per-command write bound). No prefix or internal command semantics are assumed: the
analysed app writes the returned bytes unchanged in 20-byte chunks with a short delay, once and
without retry. Values are never logged; trace events keep only lengths, presence flags, the cloud
variant and safe outcome metadata.

Model flags added in `models.py`: `cloud_time_sync` (enabled only for `SECBREBL01`),
`time_sync_product_types` (`(24,)` for `SECBREBL01`, product type `SECBR`) and the derived
`live_cloud_time_sync`. Construction requires `verified`, `ble_transport`, a known challenge and
expected product types, and excludes `random_factor_data_research`.

## 3. Cloud response envelope

Successful cloud responses are parsed from the following shape:

```json
{"code": 0, "data": {}}
```

Only code `0` is accepted as a success in the integration. HTTP status, malformed JSON and invalid envelopes are mapped to integration exceptions.

## 4. Cloud client exceptions

| Exception | Meaning |
|---|---|
| `WeLockApiError` | Generic WeLock API envelope or response problem. |
| `InvalidAuth` | Empty credentials, login rejection or rejected token. |
| `CannotConnect` | Network, timeout or invalid JSON. |
| `LockUnavailable` | Lock identity or cloud command input/response is unusable. |

The integration maps these exceptions to translated Home Assistant errors:

| Source | Home Assistant result |
|---|---|
| `LockNotInRange` | `lock_not_in_range` |
| `InvalidAuth` | reauthentication plus `reauth_required` |
| `CannotConnect` / `LockUnavailable` | `cloud_error` |
| `WeLockBleError` | `bluetooth_error` |
| unsupported model | `unlock_not_supported` |
| lock busy / interval not elapsed | `lock_busy` / `unlock_too_soon` |

There is no network retry loop, 429 handling or backoff policy. The single-use client logs in for
each operation and discards the token; the cached-token assist client reuses a valid token and
performs at most one deterministic login refresh after HTTP 401/403. Transport and server errors
are not replayed. The legacy single-use path remains for config flow and permissions.

## 5. BLE interface

The Nordic UART service is:

| Role | UUID |
|---|---|
| Service | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Write | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Notify | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

### Model capability matrix

| Model | `ble_transport` | `cloud_ble_unlock` | `time_sync_required` | `verified` | Live unlock | Admin time sync |
|---|---|---|---|---|---|---|
| `SECBREBL01` | true | true | false | true | enabled (cloud-assisted BLE) | enabled (`cloud_time_sync`, product type 24, statically derived and hardware-unconfirmed) |
| `TOUCAEBL51` | true | false | false | false | disabled fail-closed; setup/battery byte 2 only; `randomFactorData` research path separate | disabled fail-closed |
| `SBR00PRO09` | true | false | false | false | disabled fail-closed (5-byte `55 30` shape not decoded) | disabled fail-closed |
| `TOUCHEBL63` | true | false | false | false | disabled; layout documented but not verified here | disabled |
| `TouchEBL41` | false | false | true | false | disabled; no verified BLE layout or time-sync write path | disabled; no verified BLE time-sync write path |

Invariants enforced in `models.py`: `cloud_ble_unlock` requires `verified`, `unlock_supported` and
`ble_transport`; `unlock_supported` requires `verified`; `random_factor_data_research` can never be a
live cloud unlock. `experimental_unlock` is a compatibility-only switch that is never activated
automatically and is hidden unless a model sets `unlock_experimental` (no current model does).

### ACK and trace metadata

After an unlock write, a follow-up notification is reduced to safe metadata (`ack_family`,
`ack_code`, `ack_length`, `ack_mapped`) before it enters `ExchangeReport` or trace events. Raw frame
bytes stay in the BLE layer; the observed `55 31` family remains `mapped=false` until hardware
evidence establishes a success/failure meaning.

For the explicit time sync the follow-up notification is classified the same way: a `55 39` frame
of at least 3 bytes is mapped (status byte 1 -> `confirmed`, any other value -> `failed`), a
`55 30` frame stays `mapped=false` and yields `unconfirmed`, and anything else or a timeout yields
`unknown`. No raw frame bytes enter the report, trace or diagnostics.

Only read-only status requests retry the narrow GATT 14 (`Unlikely Error`) case, up to three
attempts. The unlock command is written exactly once and never retried. Teardown bounds
`stop_notify()` and `disconnect()` to 5 s each and records failures only as exception class names.

Structured trace events (component, step, counts, status classes, ACK metadata, exception class
names) are redacted before storage or logging. Credentials, tokens, nonces, MACs, serials, e-mails,
account/user/device IDs, raw commands/frames and `randomFactorData` are scrubbed or reduced to
lengths; configured runtime values are registered as literals during entry setup and released on
unload. The in-memory ring keeps the last 300 events.

### Observed operation families

| Family | Length/content | Evidence status |
|---|---|---|
| 4-byte status `55 30 rr bb` | 4 bytes | verified for `SECBREBL01` and documented for direct-BLE models. |
| 19-byte status `55 30 ...` | 19 bytes | setup/battery confirmed for TOUCAEBL51; unlock is disabled (fail-closed). Full-frame cloud correlation belongs to research tools, not a live unlock path. |
| app status `55 44 ...` | 30-byte write request | app-derived parser exists; not proven to be the unlock challenge for TOUCAEBL51. |
| unknown `55 44 00 ...` reply | 5 bytes in owner captures; final byte varies | unknown; fail-closed; no cloud or unlock write. |
| cloud unlock command | 15 bytes starting `U1` on verified models | 4-byte model command path verified. |
| app/raw unlock command | up to 40 bytes | only length/shape validated; format not hardware-confirmed across TOUCAEBL51. |

There is no public, hardware-confirmed separate lock-command payload in this repository. Any 55 31 observation is treated as a confirmation/status family, not as a reconstructed unlock or lock command, until paired evidence proves the mapping.

## 6. Config entry data

| Key | Purpose |
|---|---|
| `username` | WeLock account email. |
| `password` | WeLock account password. |
| `address` | Bluetooth module address. |
| `device_number` | Cloud lock identifier. |
| `ble_name` | Cloud/BLE module name. |
| `model` | Cloud model name. |

The config entry is sensitive. Account, password and lock identifiers must not be copied into logs or public issue data.

## 7. Options

| Key | Range/default | Behavior |
|---|---|---|
| `scan_interval` | 10–600 s / 60 s | Coordinator reachability/RSSI cache polling. |
| `auto_relock_delay` | 3–60 s / 10 s | Assumed unlocked display time. |
| `battery_interval` | 0–168 h / 24 h | 0 reads battery only during unlock/status work. |
| `local_unlock` | boolean / false | Learn/use cache only for supported verified models. |
| `experimental_unlock` | boolean / false | Internal compatibility switch; hidden unless a model sets `unlock_experimental`, and no current model does. Stale stored `true` data does not enable unlock. |

Static options cause entry reload. Offline unlock applies live; the internal experimental switch has no visible option for current models.

## 8. Home Assistant services

### `welock_ble.fetch_access_log`

Schema:

| Field | Range/default |
|---|---|
| `page_size` | 1–100 / 20 |

Behavior: iterates all loaded entries and performs a separate cloud login for each lock.

### `welock_ble.import_commands`

Administrator-only. Optional response fields:

```text
added
unchanged
conflicts
known
```

Constraints:

- relative path under the Home Assistant configuration directory;
- `.json` suffix;
- 1–255 characters;
- maximum 200,000 bytes;
- table must belong to a loaded lock;
- unsupported app-protocol/cache models reject imports.

### `welock_ble.clear_commands`

Administrator-only. Clears the learned command cache for every loaded lock.

### `welock_ble.sync_time`

Administrator-only. Explicit, one-shot clock synchronization of exactly one loaded WeLock lock.
There is no automatic, scheduled or retried sync.

| Field | Required | Description |
|---|---|---|
| `device_id` | yes | Configured, loaded WeLock device. |
| `time_zone` | yes | Explicit IANA zone name (for example `Europe/Berlin`, at most 64 characters). The Home Assistant host zone is never used as a fallback. |

Optional response fields:

```text
status
variant
product_type
command_written
ack_family
ack_code
ack_mapped
duration_ms
```

`status` is one of:

- `confirmed`: a mapped `55 39` answer with status byte 1 was seen after the write; no clock
  readback exists, so this is an app-derived status meaning only.
- `failed`: a mapped `55 39` answer with any other status byte was seen.
- `unconfirmed`: only a `55 30` status family answer (or none on the mapped path) was seen; not a
  clock readback.
- `unknown`: no usable answer, an unrelated notification, or an error after the write started.

Fail-closed refusals before any cloud call or write: model without `live_cloud_time_sync`, invalid
or missing IANA zone, busy BLE slot, no fresh unambiguous manufacturer data after the request
started, manufacturer tag or product type not matching the model, excluded `NO_CK` product type,
undecoded status answer, UTC offset changed before the write, or cloud/validation errors. The
command is written once in 20-byte chunks; late notifications are discarded and the connection is
released with bounded teardown.


## 9. Storage and data classification

| Data | Criticality |
|---|---|
| Password | high: credential |
| Access token | high: short-lived credential |
| Learned unlock command | high: can open a lock within BLE range |
| Device number / Bluetooth address | personal/device identifier |
| Account email and access-log user fields | personal data |
| Battery/RSSI/phase times | operational diagnostics |

The command cache stores challenge-to-command mappings for verified models. TOUCAEBL51 does not use or learn this cache.

## 10. Diagnostics

Diagnostic data redacts:

- account username;
- password;
- Bluetooth address;
- BLE name;
- device number;
- title and unique ID;
- token fields;
- challenge values.

Runtime export is allowlisted to presence, RSSI and battery. The full statistics object is filtered
so unlock-history entries omit `random_factor`. Diagnostics also include the model capability flags
(including `cloud_time_sync`, `time_sync_allowed` and effective `unlock_allowed`), the last safe
time-sync result metadata (status, variant, product type, `command_written`, ACK metadata and
duration; never time/offset values or commands) plus the last 100 redacted trace events. The standalone
`tools/welock_trace_bundle.py` turns diagnostics/trace JSON, JSONL or log excerpts into one
reproducible redacted bundle (`redacted: true`) for issue attachments without requiring Home
Assistant or Bluetooth.

## 11. Operational limits

The integration does not claim official rate limits. It does not implement a global cloud retry, queue or refresh scheduler.

Important constraints:

- one unlock every 12 seconds;
- one BLE operation at a time per lock;
- at most three BLE connection attempts in the retry helper;
- 5-second bounded notification stop and disconnect teardown;
- 100 retained unlock-history entries;
- 256 cache slots for 1-byte challenge models.

## 12. Tool-only interfaces

Tools in `tools/` are diagnostic utilities, not stable public APIs. They may authenticate directly, issue cloud command probes or read raw BLE frames.

Tools must be treated as sensitive when they support:

- `--json` or `--show-command` output;
- HCI/log extraction;
- command-table export/import;
- cross-capture cloud probing.

Public issue output should contain only redacted verdicts and field names, never raw U1 frames, Bluetooth addresses, account data or tokens.

## 13. Source map

- `custom_components/welock_ble/api.py`: cloud client and envelope handling
- `custom_components/welock_ble/cloud_client.py`: cached-token cloud client
- `custom_components/welock_ble/ble.py`: BLE transport
- `custom_components/welock_ble/protocol.py`: parsing and validation
- `custom_components/welock_ble/coordinator.py`: orchestration
- `custom_components/welock_ble/models.py`: model capabilities
- `custom_components/welock_ble/time_sync.py`: pure time-zone, offset, manufacturer-data and variant helpers for the explicit admin time sync
- `custom_components/welock_ble/trace.py`: structured redacted trace events
- `custom_components/welock_ble/cache.py`: command storage
- `custom_components/welock_ble/stats.py`: unlock history
- `custom_components/welock_ble/__init__.py`: services and lifecycle
- `custom_components/welock_ble/diagnostics.py`: redaction
- `tools/`: local reverse-analysis and diagnostics (including `welock_trace_bundle.py`)
