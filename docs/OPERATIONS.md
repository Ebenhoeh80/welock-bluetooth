# Operations Guide

German version: [OPERATIONS.de.md](OPERATIONS.de.md).

This guide covers setup, upgrades, diagnostics, backup and troubleshooting for operators. Protocol details are in [PROTOCOL.md](PROTOCOL.md); architecture and APIs are in [ARCHITECTURE.md](ARCHITECTURE.md) and [API.md](API.md).

## 1. Prerequisites

- Home Assistant with Bluetooth support;
- a local Bluetooth adapter or active ESPHome Bluetooth proxy;
- a WeLock account that contains the lock;
- direct BLE range to the lock;
- a backup before upgrades or first experimental testing.

The lock can accept one BLE client at a time. Close the WeLock app or gateway operations before Home Assistant testing where connection conflicts occur.

## 2. Setup

1. Install the integration through HACS or a manual release zip.
2. Restart Home Assistant if installing manually.
3. Start discovery or **Add integration → WeLock Smart Lock BLE**.
4. Enter the WeLock account credentials.
5. Select the lock/BLE module.
6. Confirm the read-only Bluetooth status check.

The setup check sends status requests and does not send an unlock command.

A cloud login can end other sessions of the account, including the WeLock app. Do not rely on a normal app session as an access backup during configuration.

## 3. Options

| Option | Default | Effect |
|---|---|---|
| Show as unlocked for | 10 s | Assumed state only; it does not change the cylinder. |
| Read battery every | 24 h | BLE battery read interval. |
| Check Bluetooth reachability every | 60 s | HA Bluetooth-cache polling, no direct radio scan. |
| Offline unlock | off | Enables cache use on supported verified models. |
| Experimental unlock | off | Internal compatibility switch; hidden unless a model sets `unlock_experimental`, and no current model does. Stale stored `true` data does not enable unlock. |

Setting a battery interval to `0` reads battery only during relevant status operations.

Static options require reload. Offline unlock applies live; the internal experimental switch has no visible option for current models.

## 4. Offline unlock

Offline unlock is supported only for models whose challenge layout and 256-command assumption are considered verified.

It is not enabled by setup and is not available for TOUCAEBL51 until separate hardware evidence changes that model's capability state.

A command cache:

- is stored per config entry;
- contains security-sensitive unlock commands;
- is learned only while offline unlock is enabled;
- can be imported explicitly;
- is never shown in diagnostics.

Keep backups encrypted and keep import files private. Delete import files after use.

## 5. TOUCAEBL51 status

The integration provides:

- setup with the 19-byte `55 30` status response;
- battery reading from byte 2;
- fail-closed handling for unknown `55 44` responses;
- no unlock path: unlock remains disabled and no model exposes an experimental opt-in;
- no local command cache.

The integration does not confirm:

- a successful hardware unlock;
- the app-derived `55 44` challenge layout as the real unlock challenge;
- replay safety;
- that a written app/raw command was physically confirmed.

Do not rely on this path for access; full-frame cloud correlation belongs to research tools, not a live integration unlock.

## 6. Access-log service

```yaml
action: welock_ble.fetch_access_log
data:
  page_size: 20
```

The service:

- iterates every loaded WeLock entry;
- performs a separate cloud login per lock;
- may end app sessions;
- retains fetched records in local Home Assistant state;
- can expose names or account identifiers in access-log data.

Limit on-demand runs to when the log is needed.

## 7. Command-table services

Import:

```yaml
action: welock_ble.import_commands
data:
  path: welock-oracle-table.json
```

The file must be inside the Home Assistant configuration directory, have `.json` extension and be at most 200 KB.

Import/clear actions are administrator-only. Import is rejected for model paths that do not use a local command cache.

Clear:

```yaml
action: welock_ble.clear_commands
```

Clearing commands does not change the lock or disable the integration, but it removes offline unlock capability until commands are learned or imported again.

## 8. Diagnostics

Enable integration debug logs:

```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```

Download Home Assistant diagnostics for a config entry. Diagnostic export redacts:

- account email;
- password;
- Bluetooth address;
- BLE name;
- device number;
- title and unique ID;
- token fields;
- challenge values;
- learned commands.

Do not attach raw HCI logs or complete unlock commands to public issues.

## 9. Troubleshooting

| Symptom | Check |
|---|---|
| Lock unavailable | Bluetooth reachability, lock wake state, proxy range and one-client-at-a-time limitation. |
| Slow connection | Move adapter/proxy close to lock, avoid metal and USB 3 interference. |
| Unlock too soon | Wait at least 12 seconds between attempts. |
| Lock busy | Another BLE operation or teardown is still active. |
| Reauthentication required | Cloud credentials or account assignment changed. |
| Unknown/unsupported model | Confirm model name and status format; do not guess a payload or attempt writes. |
| Cache no longer works | Confirm offline unlock and cache learning; clear and reimport only if the lock/model is verified. |
| TOUCAEBL51 unknown status | Preserve fail-closed behavior; collect only redacted cross-capture evidence. |

## 10. Backup and removal

Before changing security-sensitive options or upgrades:

1. create an encrypted Home Assistant backup;
2. know that backups contain config-entry storage and, for verified models, command cache data;
3. never store backups or import files in public repositories;
4. clear command caches before handing away a backup or storage directory;
5. remove the config entry if decommissioning the lock.

Removing a config entry removes its cache, statistics and repair issues.

## 11. Live testing

Live testing is optional and must be authorized by the lock owner.

Before any live unlock:

- maintain at least 12 seconds between attempts;
- close competing app connections;
- start with read-only status tests;
- observe the mechanical result;
- record a real confirmation only if it was observed;
- do not claim an unlock for a model that remains fail-closed.

The automated live smoke test is read-only and never runs in CI. It logs in to the cloud and reads lock lists, but blocks unlock and BLE write paths.

## 12. Upgrade process

1. create a backup;
2. review the changelog for model/evidence changes;
3. update through HACS or replace the integration package with the release archive;
4. restart Home Assistant;
5. verify entities and options;
6. run read-only status tests first;
7. perform manual hardware unlock tests only for verified models or an explicitly authorized experiment;
8. verify unlock history and diagnostics do not expose sensitive values.

## 13. Release validation

Required public checks:

- Ruff;
- Black;
- Xenon;
- unit tests;
- Home Assistant tests;
- coverage gate;
- Mypy in the HA 3.14 environment;
- Hassfest;
- HACS validation;
- CodeQL.

A passing synthetic test suite does not prove real-device unlock support.
