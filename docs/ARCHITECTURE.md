# Architecture

German version: [ARCHITECTURE.de.md](ARCHITECTURE.de.md).

This document describes the runtime architecture of the WeLock Smart Lock BLE Home Assistant integration. It complements [PROTOCOL.md](PROTOCOL.md), [API.md](API.md), [OPERATIONS.md](OPERATIONS.md), and [ENGINEERING.md](ENGINEERING.md).

## 1. Scope and boundaries

The integration consists of:

- a Home Assistant custom-integration package under `custom_components/welock_ble/`;
- a cloud client for account, lock-list and unlock-command operations;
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

Cloud contact is not a polling mechanism. The cloud client logs in and performs one operation on demand, then drops the access token from memory.

## 3. Runtime components

| Component | Responsibility |
|---|---|
| `__init__.py` | Integration setup, unload, migration, admin services and entry removal. |
| `config_flow.py` | Discovery, cloud login, lock selection, Bluetooth verification, reauthentication and options. |
| `coordinator.py` | Shared runtime state, polling, unlock orchestration, BLE serialisation and statistics. |
| `ble.py` | BLE connection, notifications, status reads, command writes and teardown. |
| `protocol.py` | UUIDs and pure parsing/validation helpers. No network or radio I/O. |
| `api.py` | Cloud authentication, device list, unlock command and access-log operations. |
| `models.py` | Known model layouts and capability/evidence markers. |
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

The coordinator is the integration's state owner. Entities read coordinator data and call coordinator methods; they do not make independent cloud or BLE calls.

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
| `SECBREBL01` | 4-byte `55 30` | verified on the owner's lock | supported | no |
| `TOUCAEBL51` | 19-byte `55 30` plus app status investigation | setup and byte-2 battery reading supported; unlock disabled fail-closed, not hardware-confirmed | disabled | no |
| `SBR00PRO09` | 5-byte `55 30`, fields undecoded | setup/read-only check passes fail-closed; no battery or challenge guessed; unlock unsupported | disabled | no |
| `TOUCHEBL63` | 4-byte u16 challenge layout | not verified against hardware in this repository | disabled | no |
| `TOUHCEBL41` | no verified layout (issue #82) | setup/read-only only when a recognised status frame is answered; unlock unsupported | disabled | no |
| `TouchEBL41` | no BLE layout; time-sync investigation only (#67) | no time-sync write or unlock implemented | disabled | no |
| Unknown model | no known layout | unsupported | disabled | no |

TOUCAEBL51, SBR00PRO09, TOUHCEBL41 and TouchEBL41 are deliberately fail-closed. No current model exposes an experimental unlock opt-in; stale stored `true` data does not enable unlock, and unknown or undecoded status replies never trigger a cloud or BLE unlock write.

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

## 11. Observability and diagnostics

The coordinator exports:

- presence;
- RSSI;
- battery;
- connection quality;
- unlock path and outcome;
- phase timing;
- repair issues.

Diagnostics use an allowlist and redaction. Account identity, Bluetooth address, device number, title, token fields and learned commands are excluded or redacted. Unlock history omits challenge values.

## 12. Security boundaries

- Cloud HTTP calls use HTTPS and reject redirects.
- Cloud access tokens exist only in memory and are dropped after the single operation.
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
