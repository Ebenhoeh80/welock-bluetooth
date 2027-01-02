# API and Interface Reference

German version: [API.de.md](API.de.md).

This page documents the interfaces implemented by the integration. The WeLock cloud API and BLE protocol are unofficial, reverse-engineered, and not vendor-documented. Only behavior observed or intentionally implemented here is described.

## 1. External boundaries

| Boundary | Transport | Purpose | Cloud/session effect |
|---|---|---|---|
| WeLock cloud | HTTPS, form-encoded POST | Authentication, device discovery, unlock command, time-sync contract, access log, cloud permissions | A login may end other app sessions. |
| Home Assistant Bluetooth | Nordic UART BLE over HA stack | Status, challenge, command and notification exchange | Uses the strongest/active local scanner; no direct vendor cloud bridge. |
| Home Assistant config entry | HA storage | Credentials, identity and options | Stored locally and treated as sensitive. |
| Home Assistant storage | HA `Store` | Learned commands and unlock statistics | Command data is security-sensitive. |
| Integration services | Home Assistant service registry | Access log, command import and command clear | Import/clear require administrator permissions. |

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

A successful response supplies `access_token`. The token is kept only until one authorized operation has completed, then dropped. It is never persisted by the integration.

The authorization header is the token value without a `Bearer` prefix:

```text
Authorization: <token>
```

Each request also carries app-style client headers: `identifierForVendor` (a random per-client UUID),
`requestClientTimestamp`, `nonce`, `sign` (derived from timestamp and identifier), `appVersion`,
`deviceModel`, `operatingSystem`, `isPhysicalDevice` and a fixed `User-Agent`. The integration
derives `Jpushid` from the account and identifier; these values are implementation details and not
official API contract.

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

### Time synchronization (statistically reviewed, live write not implemented)

```text
POST /Command/DeviceSyncTime
POST /Command/DeviceSyncTimeV2
```

V1 is used for PCB product types below or equal to 19; V2 is used for reviewed types above 19
and not listed in `NO_CK`. The integration does not infer the model from a name alone and does
not send a write until fresh manufacturer data, challenge, IANA zone and offset are valid.

Fields:

| Field | Type | Constraint |
|---|---|---|
| `deviceNumber` | string | required cloud lock identifier |
| `deviceName` | string | required BLE/module name |
| `randomFactor` | integer | 0–255 |
| `battery` | integer | 0–100 |
| `timeOffset` | integer | zone UTC offset in seconds, ±18 hours |
| `time` | integer | app-style shifted local seconds |
| `randomFactorData` | hex string | optional, 4-byte or 19-byte known status frame only |

The cloud response must contain a non-empty even-length hexadecimal `command`. Decoded command
length must be 1–40 bytes. The integration does not assume a `U1` prefix or a 55 39 ACK meaning
before hardware review.

The operation is not yet live-enabled: no service, auto-sync, retry, BLE write or clock readback
is claimed. Result states remain `confirmed`, `unconfirmed`, `unknown` or `failed` and must be
independent of HTTP success.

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

### Cloud permissions

```text
POST /device/PermissionList
```

Form field:

| Field | Type | Constraint |
|---|---|---|
| `deviceNumber` | string | required cloud lock identifier |

On demand only, called by the administrator-only `welock_ble.fetch_permissions` service. Only
allowlisted fields are parsed (`nickName`, `account`, `roleID`, `beginTime`, `endTime`); unknown or
malformed list/entry shapes raise a cloud error instead of appearing empty. Role and validity
semantics are not interpreted and local profiles are not represented (`local_profiles: null` in the
service response). The data identifies people and is returned only to the calling administrator;
it is never written to entity state or diagnostics.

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

The integration has no cloud retry loop or 429/backoff policy. A cloud login is attempted for each operation and then discarded.

## 5. BLE interface

The Nordic UART service is:

| Role | UUID |
|---|---|
| Service | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Write | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Notify | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

### Observed operation families

| Family | Length/content | Evidence status |
|---|---|---|
| 4-byte status `55 30 rr bb` | 4 bytes | verified for `SECBREBL01` and documented for direct-BLE models. |
| 5-byte status `55 30 ...` | 5 bytes | reported for SBR00PRO09 (#58); recognised fail-closed, fields undecoded, no cloud or unlock payload from this frame. |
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
| `page_size` | 1-100 / 20 |
| `page_no` | 1-1000 / 1 |
| `device_id` | optional Home Assistant device selector for one configured lock |

Behavior: without `device_id`, iterates all loaded entries and performs a separate cloud login for
each lock. With `device_id`, fetches only the selected lock. Page 1 starts a new snapshot; later
pages can extend it. The newest page-1 entries can emit `welock_ble_access` bus events after the
first baseline; event payloads omit names, phone numbers and record IDs.

### `welock_ble.fetch_permissions`

Administrator-only with response enabled (`SupportsResponse.ONLY`). Schema:

| Field | Range |
|---|---|
| `device_id` | required Home Assistant device selector for one loaded lock |

Returns `{"cloud_permissions": [...], "local_profiles": null}`. Each permission contains
`nickname`, `account`, `role_id`, `begin_time` and `end_time`. Invalid auth starts reauthentication;
other cloud errors map to `permissions_failed`.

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

Service validation errors are translated and never include cloud response bodies, tokens or
commands: for example `access_wrong_device`, `permissions_device`, `import_path_not_allowed`,
`import_file_unreadable`, `import_invalid_table`, `import_not_supported` and `import_wrong_lock`.

## 9. Entities

All entities belong to one device per config entry and are unavailable when the lock has no
connectable Bluetooth path, except read-only diagnostic entities that retain their last values.

| Platform | Translation key | Notes |
|---|---|---|
| Lock | default device name | Assumed state; unlock only for verified/offline-capable models. Auto-relock display after `auto_relock_delay`; `lock` resets the display only. |
| Sensor | `battery` | Diagnostic, percentage from BLE status; source attribute `bluetooth` after a usable BLE read. |
| Sensor | `battery_last_read` | Diagnostic timestamp of the last usable BLE battery value. |
| Sensor | `signal_strength` | Diagnostic RSSI in dBm, disabled by default. |
| Sensor | `learned_commands` | Diagnostic count/coverage of the local command cache, disabled by default. |
| Sensor | `last_access` | Diagnostic latest access-log entry with recent attributes, disabled by default, restored after restart. |
| Sensor | `unlocks_cloud` / `unlocks_offline` | Delivered unlock counters with confirmed/unconfirmed/failed split and average duration. |
| Sensor | `last_unlock` | Diagnostic timestamp of the last attempt plus ten recent attempts. |
| Sensor | `connection_quality` | Diagnostic enum `good`, `fair`, `poor` or `unknown`, with sample size and suggestion. |
| Binary sensor | `connectivity` | Diagnostic; on while a connectable adapter/proxy sees the lock. |
| Switch | `offline_unlock` | Config; only available for verified offline-capable models; immediate effect. |
| Event | `unlock` | Event types `unlock_cloud`, `unlock_offline`, `unlock_failed` with path, result, timings and challenge value. |

## 10. Storage and data classification

| Data | Criticality |
|---|---|
| Password | high: credential |
| Access token | high: short-lived credential, memory only |
| Learned unlock command | high: can open a lock within BLE range |
| Device number / Bluetooth address | personal/device identifier |
| Account email and access-log user fields | personal data |
| Battery/RSSI/phase times | operational diagnostics |

Per-entry HA stores: learned commands (`welock_ble.<entry_id>.commands`), unlock statistics/history
(100 attempts, store keyed per entry) and access-log history (at most 100 entries, deduplicated by
usable cloud ID). The command cache is used only for verified models. TOUCAEBL51, `SBR00PRO09`,
`TOUHCEBL41`, `TouchEBL41` and unknown models do not use or learn this cache.

## 11. Diagnostics

Diagnostic export redacts:

- account username, password, Bluetooth address, BLE name and device number;
- title and unique ID;
- token fields (`access_token`, `refresh_token`, `token`) and `deviceMac`;
- challenge values (`random_factor`) in every unlock-history entry.

Runtime state is an explicit allowlist (`present`, `rssi`, `battery`); a new coordinator field is
not exported until added to the allowlist. Options are exported as stored. Learned commands and
challenge values are never part of diagnostics.

## 12. Operational limits

The integration does not claim official rate limits. It does not implement a global cloud retry, queue or refresh scheduler.

Important constraints:

- one unlock every 12 seconds;
- one BLE operation at a time per lock;
- at most three BLE connection attempts in the retry helper;
- 5-second bounded notification stop and disconnect teardown;
- 100 retained unlock-history entries;
- 256 cache slots for 1-byte challenge models.

## 13. Tool-only interfaces

Tools in `tools/` are diagnostic utilities, not stable public APIs. They may authenticate directly, issue cloud command probes or read raw BLE frames.

Tools must be treated as sensitive when they support:

- `--json` or `--show-command` output;
- HCI/log extraction;
- command-table export/import;
- cross-capture cloud probing.

Public issue output should contain only redacted verdicts and field names, never raw U1 frames, Bluetooth addresses, account data or tokens.

## 14. Source map

- `custom_components/welock_ble/api.py`: cloud client and envelope handling
- `custom_components/welock_ble/ble.py`: BLE transport
- `custom_components/welock_ble/protocol.py`: parsing and validation
- `custom_components/welock_ble/coordinator.py`: orchestration
- `custom_components/welock_ble/models.py`: model capabilities
- `custom_components/welock_ble/time_sync.py`: fail-closed time-sync contracts/helpers
- `custom_components/welock_ble/cache.py`: command storage
- `custom_components/welock_ble/stats.py`: unlock history
- `custom_components/welock_ble/access_history.py`: access-log storage
- `custom_components/welock_ble/health.py`, `issues.py`: connection quality and repair issues
- `custom_components/welock_ble/__init__.py`: services and lifecycle
- `custom_components/welock_ble/diagnostics.py`: redaction
- `tools/`: local reverse-analysis and diagnostics
