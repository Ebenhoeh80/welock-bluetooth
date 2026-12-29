# Architecture

German version: [ARCHITECTURE.de.md](ARCHITECTURE.de.md).

This document describes the runtime architecture of the WeLock Smart Lock BLE Home Assistant integration. It complements [PROTOCOL.md](PROTOCOL.md), [API.md](API.md), [OPERATIONS.md](OPERATIONS.md), and [ENGINEERING.md](ENGINEERING.md).

## 1. Scope and boundaries

The integration consists of:

- a Home Assistant custom-integration package under `custom_components/welock_ble/`;
- a cloud client for account, lock-list, unlock-command and explicit time-sync operations;
- a BLE transport over the Home Assistant Bluetooth stack;
- persistent command, statistics and access-log state;
- optional standalone Python tools under `tools/`.

The integration is responsible for discovery, configuration, local polling, Bluetooth serialisation, command selection, entity state and safe failure reporting. The WeLock cloud supplies account and unlock-command operations. The Bluetooth device supplies status and unlock notifications.

The project does not claim that every lock model shares the same protocol. Model-specific layouts are represented explicitly in `models.py` and remain behind evidence gates.

## 2. System context

```mermaid
flowchart LR
    User[User / Home Assistant automation]
    HA[Home Assistant core]
    Integration[welock_ble integration]
    BT[HA Bluetooth stack]
    Adapter[Local adapter or ESPHome proxy]
    Lock[WeLock BLE lock]
    Cloud[WeLock cloud]

    User -->|config flow, services, lock.unlock| HA
    HA --> Integration
    Integration -->|Bluetooth device lookup, presence, RSSI| BT
    BT --> Adapter --> Lock
    Integration -->|HTTPS login and API operations| Cloud
    Lock -->|Nordic UART notifications| Adapter --> BT --> Integration
```

Cloud contact is not a polling mechanism. The config flow and permission service use the legacy
`WeLockApiClient`, which logs in for one operation and drops the token. The coordinator uses
`WeLockCloudAssistClient` for the verified cloud-assisted BLE unlock and on-demand cloud calls: it
caches the token in memory only, bounded by `token_ttl` and a parseable JWT `exp` claim, and
refreshes the login at most once on HTTP 401/403. Tokens are never persisted. The explicit
admin time sync is the only other cloud operation; it runs only when the service is called, never
at setup, on a timer or inside an unlock. The explicit
admin time sync is the only other cloud operation; it runs only when the service is called, never
at setup, on a timer or inside an unlock.

## 3. Runtime components

| Component | Responsibility |
|---|---|
| `__init__.py` | Integration setup, unload, migration, admin services and entry removal. |
| `config_flow.py` | Discovery, cloud login, lock selection, Bluetooth verification, reauthentication and options. |
| `coordinator.py` | Shared runtime state, polling, unlock orchestration, BLE serialisation and statistics. |
| `ble.py` | BLE connection, notifications, status reads, command writes and teardown. |
| `protocol.py` | UUIDs and pure parsing/validation helpers. No network or radio I/O. |
| `api.py` | Cloud authentication, device list, unlock command and access-log operations (single-use token client). |
| `cloud_client.py` | Cached-token cloud assist client for coordinator unlock/cloud calls, with JWT/TTL bounds and one refresh on 401/403. |
| `models.py` | Known model layouts and explicit capability matrix (`ble_transport`, `cloud_ble_unlock`, `time_sync_required`, `verified`, `cloud_time_sync`, `time_sync_product_types`) with fail-closed invariants. |
| `time_sync.py` | Pure helpers for explicit IANA zone validation, single-instant offset/DST values, manufacturer-data `PcbInfo` parsing and V1/V2 variant selection. No I/O. |
| `trace.py` | Bounded in-memory trace ring, value/key redaction, runtime literal guard and local export bundle. |
| `cache.py` | Persisted learned unlock-command cache. |
| `stats.py` | Persisted unlock totals and recent attempt history. |
| `diagnostics.py` | Redacted config and runtime diagnostics. |
| `issues.py` / `health.py` | Repair issues and connection-quality calculations. |
| `lock.py`, `sensor.py`, `binary_sensor.py`, `switch.py`, `event.py` | Home Assistant entity platforms. |

## 4. Component view

```mermaid
flowchart TD
    CF[ConfigFlow]
    API[WeLockApiClient]
    Coord[WeLockCoordinator]
    BLE[async_exchange]
    Protocol[Protocol helpers]
    Cache[CommandCache]
    Stats[UnlockStats]
    Storage[(HA .storage)]
    Entities[HA entities and services]

    CF --> API
    CF --> BLE
    Entities --> Coord
    Coord --> API
    Coord --> BLE
    Coord --> Cache
    Coord --> Stats
    BLE --> Protocol
    API --> Protocol
    Cache --> Storage
    Stats --> Storage
```

The coordinator is the integration's state owner. Entities read coordinator data and call coordinator methods; they do not make independent cloud or BLE calls. All BLE/cloud/unlock steps emit structured, redacted trace events (`component`, `step`, counts, error class names, ACK metadata only) into the bounded ring; raw commands, tokens, nonces, MACs, e-mails, device/account/user IDs and frames are never stored in trace events or logs.

## 5. Setup lifecycle

```mermaid
sequenceDiagram
    participant User
    participant Flow as Config flow
    participant Cloud
    participant BLE as HA Bluetooth
    participant Lock

    User->>Flow: Start setup or accept discovery
    Flow->>Cloud: Login and list locks
    Cloud-->>Flow: Device numbers and BLE modules
    User->>Flow: Select lock
    Flow->>BLE: Resolve connectable device
    BLE->>Lock: Read status/challenge
    Lock-->>BLE: Status notification
    BLE-->>Flow: Verified response or failure
    Flow-->>User: Create config entry
```

Setup does not contact the cloud from coordinator startup. It creates the API client and loads persisted cache/statistics before the first coordinator refresh.

After setup:

1. the coordinator polls Bluetooth reachability and RSSI from Home Assistant's cache;
2. battery reads occur over BLE only at the configured interval;
3. the lock entity becomes unavailable when the model is unsupported or not reachable;
4. option changes are applied live when they only affect offline unlock or the internal experimental compatibility switch; other static options cause a reload.

## 6. Unlock data flow

```mermaid
sequenceDiagram
    participant User
    participant LockEntity as Lock entity
    participant Coord as Coordinator
    participant BLE
    participant Lock
    participant Cloud

    User->>LockEntity: lock.unlock
    LockEntity->>Coord: async_unlock()
    Coord->>Coord: rate-limit, busy and support checks
    Coord->>BLE: serialised exchange
    BLE->>Lock: status request
    Lock-->>BLE: status/challenge notification
    alt verified model and local cache hit
        BLE->>Coord: challenge state
        Coord->>Coord: select cached command
    else cloud command needed
        Coord->>Cloud: login and /Command/UnLock
        Cloud-->>Coord: unlock command
        Coord->>Coord: optionally learn verified-model command
    end
    Coord->>BLE: write command once
    BLE->>Lock: write
    Lock-->>BLE: optional confirmation notification
    BLE-->>Coord: exchange report
    Coord->>Coord: record attempt and release BLE slot
```

The Home Assistant lock state is assumed, not read from a physical-open sensor. After a successful API call and BLE exchange it shows unlocked for the configured display delay, then relocks the entity state while the outer knob returns mechanically on supported hardware.

### Explicit admin time sync (statically derived, no hardware confirmation)

```mermaid
sequenceDiagram
    participant Admin as Admin service call
    participant Coord as Coordinator
    participant Adv as HA Bluetooth advertisement cache
    participant BLE
    participant Lock
    participant Cloud

    Admin->>Coord: sync_time(device_id, time_zone)
    Coord->>Coord: model gate, explicit IANA zone, busy check
    Coord->>Adv: wait for advertisement newer than request start
    Adv-->>Coord: manufacturer data (PCB company/type)
    Coord->>Coord: validate company AG and expected product type, choose V1/V2
    Coord->>BLE: fresh connection
    BLE->>Lock: 55 30 status request
    Lock-->>BLE: fresh 55 30 answer (challenge, battery)
    BLE->>Coord: state
    Coord->>Coord: derive timeOffset and time from one UTC instant and the explicit zone
    Coord->>Cloud: DeviceSyncTime (V1) or DeviceSyncTimeV2 (V2)
    Cloud-->>Coord: command hex (1-40 bytes)
    Coord->>Coord: verify UTC offset unchanged, otherwise abort before write
    Coord->>BLE: write command once in 20-byte chunks
    Lock-->>BLE: optional 55 39 or 55 30 notification
    BLE->>BLE: classify safe ACK metadata
    BLE-->>Coord: report (confirmed/unconfirmed/unknown/failed)
    Coord->>BLE: bounded teardown releases the connection
```

Rules (static app 4.5.8 analysis plus local tests):

- only the explicit administrator service triggers it; there is no automatic or scheduled sync and
  no retry;
- the zone must be an explicit IANA name; the Home Assistant host zone is never a fallback;
- `timeOffset` is the zone's UTC offset at one UTC instant including DST, and `time` uses the app's
  `floor((unix_ms - 28_800_000 + offset_ms) / 1000)` formula with the same instant;
- after the request starts, a fresh advertisement supplies the manufacturer data (`PcbInfo`:
  company tag and product type). Product type 24 (`SECBR`, `SECBREBL01`) selects V2; excluded
  `NO_CK` product types and unknown or ambiguous data are refused before cloud contact or write;
- the cloud command comes from the fresh challenge of the same BLE connection; the offset is
  checked again before the write and a changed offset aborts the operation without writing;
- outcomes: `confirmed` only when a mapped `55 39` status byte equals 1; a `55 39` with any other
  status is `failed`; `55 30` is `unconfirmed` (status answer, not a clock readback); timeout,
  unrelated notifications or an error after the write started are `unknown`;
- late notifications are discarded and the connection is always released with bounded teardown;
- there is no clock readback and no hardware-confirmed write/ACK path yet; only `SECBREBL01`
  enables the service (`cloud_time_sync`, product type 24) and all other models refuse it.

### Explicit admin time sync (statically derived, no hardware confirmation)

```mermaid
sequenceDiagram
    participant Admin as Admin service call
    participant Coord as Coordinator
    participant Adv as HA Bluetooth advertisement cache
    participant BLE
    participant Lock
    participant Cloud

    Admin->>Coord: sync_time(device_id, time_zone)
    Coord->>Coord: model gate, explicit IANA zone, busy check
    Coord->>Adv: wait for advertisement newer than request start
    Adv-->>Coord: manufacturer data (PCB company/type)
    Coord->>Coord: validate company AG and expected product type, choose V1/V2
    Coord->>BLE: fresh connection
    BLE->>Lock: 55 30 status request
    Lock-->>BLE: fresh 55 30 answer (challenge, battery)
    BLE->>Coord: state
    Coord->>Coord: derive timeOffset and time from one UTC instant and the explicit zone
    Coord->>Cloud: DeviceSyncTime (V1) or DeviceSyncTimeV2 (V2)
    Cloud-->>Coord: command hex (1-40 bytes)
    Coord->>Coord: verify UTC offset unchanged, otherwise abort before write
    Coord->>BLE: write command once in 20-byte chunks
    Lock-->>BLE: optional 55 39 or 55 30 notification
    BLE->>BLE: classify safe ACK metadata
    BLE-->>Coord: report (confirmed/unconfirmed/unknown/failed)
    Coord->>BLE: bounded teardown releases the connection
```

Rules (static app 4.5.8 analysis plus local tests):

- only the explicit administrator service triggers it; there is no automatic or scheduled sync and
  no retry;
- the zone must be an explicit IANA name; the Home Assistant host zone is never a fallback;
- `timeOffset` is the zone's UTC offset at one UTC instant including DST, and `time` uses the app's
  `floor((unix_ms - 28_800_000 + offset_ms) / 1000)` formula with the same instant;
- after the request starts, a fresh advertisement supplies the manufacturer data (`PcbInfo`:
  company tag and product type). Product type 24 (`SECBR`, `SECBREBL01`) selects V2; excluded
  `NO_CK` product types and unknown or ambiguous data are refused before cloud contact or write;
- the cloud command comes from the fresh challenge of the same BLE connection; the offset is
  checked again before the write and a changed offset aborts the operation without writing;
- outcomes: `confirmed` only when a mapped `55 39` status byte equals 1; a `55 39` with any other
  status is `failed`; `55 30` is `unconfirmed` (status answer, not a clock readback); timeout,
  unrelated notifications or an error after the write started are `unknown`;
- late notifications are discarded and the connection is always released with bounded teardown;
- there is no clock readback and no hardware-confirmed write/ACK path yet; only `SECBREBL01`
  enables the service (`cloud_time_sync`, product type 24) and all other models refuse it.

## 7. Concurrency and timing

- One `_ble_lock` is held per config entry during BLE access.
- A second unlock is rejected while the lock is busy.
- Unlock attempts are held back for at least 12 seconds, with 10 seconds of assumed engaged-knob behavior.
- A completed exchange hands connection teardown to a bounded background task.
- Teardown waits at most 5 seconds for notification stop and 5 seconds for disconnect.
- Offline command selection and cache writes are local operations once a verified challenge is known.

## 8. Persistence

| Store | Contents | Privacy/safety implication |
|---|---|---|
| Config entry | account username, password, Bluetooth address, device number, BLE name and model | Account and lock identity remain in Home Assistant storage. |
| Command cache | challenge-to-command mapping for verified offline models | Commands are credentials for a physical lock; diagnostics never export them. |
| Unlock statistics | totals and at most 100 recent attempts | Challenge values are omitted from diagnostics. |
| Access-log cache | the latest on-demand access records | Cloud records are retained in Home Assistant only after a user-requested refresh. |

Command and statistics stores are removed when the config entry is deleted. The password and access token are not written by the command-cache or diagnostics paths.

## 9. Model capability model

| Model | Status layout | Unlock evidence | Cache | Experimental opt-in |
|---|---|---|---|---|
| `SECBREBL01` | 4-byte `55 30` | verified on the owner's lock; `ble_transport=true`, `cloud_ble_unlock=true`, `time_sync_required=false`, `verified=true` | supported | no |
| `TOUCAEBL51` | 19-byte `55 30` plus app status investigation | setup and byte-2 battery reading supported; unlock disabled fail-closed, not hardware-confirmed; `ble_transport=true`, `cloud_ble_unlock=false`, `time_sync_required=false`, `verified=false`; `randomFactorData` research path separate | disabled | no |
| `SBR00PRO09` | 5-byte `55 30` shape reported (bytes undecoded) | not verified; `ble_transport=true`, `cloud_ble_unlock=false`, `time_sync_required=false`, `verified=false` | disabled | no |
| `TOUCHEBL63` | 4-byte u16 challenge layout | not verified against hardware in this repository; `ble_transport=true`, `cloud_ble_unlock=false`, `time_sync_required=false`, `verified=false` | disabled | no |
| `TouchEBL41` | no BLE layout in this integration; time-sync request | not verified; no time-sync write path; `ble_transport=false`, `cloud_ble_unlock=false`, `time_sync_required=true`, `verified=false` | disabled | no |
| Unknown model | no known layout | unsupported | disabled | no |

`models.py` enforces fail-closed invariants at construction time: `unlock_supported` requires
`verified=true`; `cloud_ble_unlock` requires `verified`, `unlock_supported` and `ble_transport`;
a `randomFactorData` research path can never be a live cloud unlock. TOUCAEBL51 is deliberately
fail-closed. `experimental_unlock` remains a compatibility-only switch that is never activated
automatically and is hidden unless a model sets `unlock_experimental` (no current model does).
Stale stored `true` data does not enable unlock, and unknown status replies never trigger a cloud
or BLE unlock write. Only read-only status requests retry the narrow GATT 14 error (max 3
attempts); the unlock write is sent exactly once and never retried.

The explicit admin time sync is gated by `cloud_time_sync` plus `time_sync_product_types` and
reported through the derived `live_cloud_time_sync` flag. Construction requires `verified`,
`ble_transport`, a known challenge and expected product types, and excludes
`random_factor_data_research`. Only `SECBREBL01` enables it with product type 24 (`SECBR`). All
other models, including `TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` and `TouchEBL41`, refuse the
service before any cloud or BLE action. The service is always triggered explicitly and never runs
from setup, timers or unlock flows.

The explicit admin time sync is gated by `cloud_time_sync` plus `time_sync_product_types` and
reported through the derived `live_cloud_time_sync` flag. Construction requires `verified`,
`ble_transport`, a known challenge and expected product types, and excludes
`random_factor_data_research`. Only `SECBREBL01` enables it with product type 24 (`SECBR`). All
other models, including `TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` and `TouchEBL41`, refuse the
service before any cloud or BLE action. The service is always triggered explicitly and never runs
from setup, timers or unlock flows.

## 10. Failure handling

| Failure | Handling |
|---|---|
| No connectable BLE device | `LockNotInRange`; entity unavailable where applicable. |
| BLE timeout or malformed status | `WeLockBleError`; attempt recorded as failed. |
| Wrong or expired cloud credentials | reauthentication flow. |
| Cloud unavailable | `LockUnavailable` / cloud error mapping. |
| Locked-out interval or busy BLE slot | translated Home Assistant error. |
| Stored command write failure | verified-model cache entry is discarded. |
| Damaged persisted cache/statistics | tolerant loading ignores invalid entries. |
| Teardown cannot be completed | best-effort stop/disconnect with bounded waits. |
| Time sync for a model without `cloud_time_sync` | translated `time_sync_not_supported` before any BLE or cloud action. |
| Invalid or missing time-sync IANA zone | translated `time_sync_invalid_zone` before any BLE or cloud action. |
| No fresh unambiguous manufacturer data after request start | translated `time_sync_no_fresh_manufacturer_data`; nothing sent. |
| Manufacturer tag or product type mismatch / excluded `NO_CK` type | translated `time_sync_not_supported`; nothing sent. |
| UTC offset changed before the time-sync write | translated `time_sync_offset_changed`; command discarded without writing. |
| Time-sync cloud or command validation error | mapped cloud error; nothing written and no retry. |
| Time-sync error after the write started or no usable answer | returned `status: unknown` (never `confirmed` or `failed`). |
| Time sync for a model without `cloud_time_sync` | translated `time_sync_not_supported` before any BLE or cloud action. |
| Invalid or missing time-sync IANA zone | translated `time_sync_invalid_zone` before any BLE or cloud action. |
| No fresh unambiguous manufacturer data after request start | translated `time_sync_no_fresh_manufacturer_data`; nothing sent. |
| Manufacturer tag or product type mismatch / excluded `NO_CK` type | translated `time_sync_not_supported`; nothing sent. |
| UTC offset changed before the time-sync write | translated `time_sync_offset_changed`; command discarded without writing. |
| Time-sync cloud or command validation error | mapped cloud error; nothing written and no retry. |
| Time-sync error after the write started or no usable answer | returned `status: unknown` (never `confirmed` or `failed`). |

## 11. Observability and diagnostics

The coordinator exports:

- presence;
- RSSI;
- battery;
- connection quality;
- unlock path and outcome;
- phase timing;
- repair issues.

Diagnostics use an allowlist and redaction. Account identity, Bluetooth address, device number, title, token fields and learned commands are excluded or redacted. Unlock history omits challenge values. Diagnostics also include the capability flags for the entry's model (including `cloud_time_sync`, `time_sync_allowed` and effective `unlock_allowed`), the last safe time-sync result metadata (status, variant, product type, `command_written`, ACK metadata and duration; never time/offset values or commands) and the last 100 redacted trace events. The last 300 events stay in memory only; runtime values of the configured entry (e-mail, address, device number, BLE name, title, entry ID) are registered as redaction literals during setup and released on unload. `tools/welock_trace_bundle.py` builds a reproducible redacted bundle from diagnostics/trace JSON, JSONL or log excerpts for issue attachments.

## 12. Security boundaries

- Cloud HTTP calls use HTTPS and reject redirects.
- Cloud access tokens exist only in memory. The single-use client drops the token after one operation; the coordinator's cached-token assist client bounds its in-memory lifetime by TTL and JWT `exp`, and performs at most one login refresh after HTTP 401/403. Tokens are never persisted or logged.
- Passwords remain in config-entry storage and are never written to logs.
- Command-cache operations require a matching lock and, for import/clear operations, administrator permissions.
- Raw command tables are constrained to the configuration directory and a maximum size.
- Diagnostics are redacted and use an allowlist.
- HCI traces and U1 commands must remain outside public issue data and repository history.

## 13. Testing strategy

- Pure unit tests cover protocol parsing, cache validation and cloud response handling.
- Home Assistant tests cover config flow, lifecycle, entities, options, services and coordinator behavior.
- BLE and cloud I/O are stubbed in automated tests; the live smoke test is read-only and opt-in.
- Release-quality gates include Ruff, Black, unit tests, HA tests, coverage, Xenon, Hassfest and HACS validation.
- Real-device unlock validation is a manual release step and must not be inferred from synthetic tests.

## 14. Public documentation index

- [Protocol](PROTOCOL.md)
- [API](API.md)
- [Operations](OPERATIONS.md)
- [Engineering](ENGINEERING.md)
- [Security](../SECURITY.md)
- [Releasing](../RELEASING.md)
