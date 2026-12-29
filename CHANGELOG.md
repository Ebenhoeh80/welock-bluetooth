# Changelog

Deutsche Fassung: [CHANGELOG.de.md](CHANGELOG.de.md).

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Explicit, administrator-only time-sync service `welock_ble.sync_time` (`device_id`,
  explicit IANA `time_zone`) derived statically from app 4.5.8: fresh `55 30` challenge on the
  same BLE connection, cloud command from `/Command/DeviceSyncTime` (V1) or
  `/Command/DeviceSyncTimeV2` (V2, product type above 19 such as `SECBREBL01` product type 24),
  once-only 20-byte chunked write, offset-change check before writing and honest
  `confirmed`/`unconfirmed`/`unknown`/`failed` outcomes. Only `SECBREBL01` enables it
  (`cloud_time_sync`, `time_sync_product_types=(24,)`); no automatic sync, no retry, no
  host-time-zone fallback and no hardware confirmation is claimed.
- `time_sync.py` pure helpers for explicit IANA zone validation, single-instant UTC offset/DST and
  the app time formula, manufacturer-data `PcbInfo` parsing and V1/V2 variant selection (excluded
  `NO_CK` and unknown product types refused).
- Time-sync notifications reduced to safe metadata (`55 39` mapped success/failure, `55 30`
  unconfirmed, other/timeout unknown); trace events, diagnostics and translations (`strings.json`,
  `en`/`de`/`es`/`fr` services and exception keys) cover the service, refusal keys, capability flags
  and last result without time/offset values, commands or frames.
- Explicit per-model capability matrix in `models.py` (`ble_transport`, `cloud_ble_unlock`,
  `time_sync_required`, `verified`) with fail-closed construction checks. Only the
  hardware-verified `SECBREBL01` enables cloud-assisted BLE unlock; `TOUCAEBL51` remains
  fail-closed with setup and byte-2 battery intact and its `randomFactorData` full-frame research
  path kept separate; `SBR00PRO09`, `TOUCHEBL63` and `TouchEBL41` stay disabled/unverified.
- Cached-token cloud client `WeLockCloudAssistClient` for the coordinator: in-memory token cache
  bounded by TTL and JWT `exp`, deterministic one-time login refresh on HTTP 401/403, configured
  total timeout, no redirects and no secrets/tokens/accounts in logs. Config flow and permission
  service keep the single-use legacy client.
- Structured redacted trace events for auth, GATT steps, retries, ACK metadata, teardown and
  unlock outcomes; diagnostics include capability flags and the bounded redacted trace tail.
  `tools/welock_trace_bundle.py` turns diagnostics/trace JSON, JSONL or log excerpts into one
  reproducible redacted bundle for issue reports.
- Safe ACK metadata (`family`, `code`, `length`, `mapped`) for post-unlock notifications without
  exposing raw frame bytes; ambiguous `55 31` semantics stay explicitly unmapped.
- Bilingual issue exchange drafts in `docs/ISSUE_EXCHANGE_TEMPLATES.md` and
  `docs/ISSUE_EXCHANGE_TEMPLATES.de.md` for #34, #58 and #67 (no automatic issue comments).
- Bilingual evidence and status ledger (`docs/EVIDENCE.md`, `docs/EVIDENCE.de.md`) recording the
  verified repository/release state, model evidence levels, open-issue priorities, verification
  matrix and a machine-readable status snapshot. Linked from README, community RE plan and tools
  README; a unit test validates the snapshot JSON and bilingual link pair.

### Changed
- The coordinator uses the cached-token cloud client for the verified cloud-assisted BLE unlock
  and on-demand cloud calls; `experimental_unlock` stays a compatibility-only switch with no
  auto-activation, and no model enables it by default. Unlock writes are never retried; only
  read-only status requests keep the narrow GATT 14 retry. Teardown records stop/disconnect
  outcomes as class names only.
- Diagnostics additionally expose `cloud_time_sync`, `time_sync_allowed` and the last safe
  time-sync result metadata next to the capability flags and the redacted trace tail.
- Documentation now matches the fail-closed code state for TOUCAEBL51: setup and byte-2 battery
  reading remain supported, unlock stays disabled with no visible experimental opt-in for any
  model, and full-frame `randomFactorData` cloud probing is described as a research-tool path
  rather than a live integration unlock.

## [3.3.0-rc.4] - 2026-12-27

### Added
- Community reverse-engineering kit for owners: `tools/welock_re_kit.py` reads the GATT
  inventory, sends only the known read-only status requests (`55 30` and optional `55 44`),
  redacts unknown frame layouts, previews without raw frames and saves one local JSON file only
  after the exact confirmation phrase and a separate `yes`. `tools/welock_re_contract.py`
  validates schema 3 and recomputes the verdict fail-closed without any challenge or unlock
  claim. `tools/welock_analysis_inbox.py` accepts schema 1, 2 and 3 results with GET-only access.
  A bilingual playbook, plan and `Community reverse-engineering result` issue form document the
  process. Partial captures are preserved when a later BLE write or GATT cleanup fails.
- Schema 3 shape metadata for unknown frame layouts records only whether the expected header
  matched and which byte positions stay constant or vary relative to the first frame of the
  same request/length group, plus the capture outcome (`completed`, `stop_reason`,
  `stopped_request`, `stopped_step`, `notify_stop_error`). No raw unknown bytes are stored.
  Schema 2 result files from older kit revisions remain readable by `--analyze` and the inbox.
- `tools/welock_challenge_probe.py` accepts 4-40 byte status frames starting with `55 30` or
  `55 44` and still sends nothing to the lock. The battery byte default applies only to the
  documented 19-byte and 4-byte `55 30` layouts; other layouts require an explicit `--battery`.

### Changed
- An interrupted capture or a failed notification stop now yields `NEEDS_MORE_DATA` with an
  explicit `capture_interrupted` or `notify_stop_failed` reason instead of a ready verdict.
- `--analyze` and the preview show the capture state (complete or interrupted).

## [3.3.0-rc.3] - 2026-12-25

### Added
- A battery last-read timestamp and Bluetooth source identify the age and origin of the last
  usable reading without extra connections. The value and timestamp start unknown after reload
  or restart; failed and undecodable reads retain the previous reading.
- Admin-only `welock_ble.fetch_permissions` returns a filtered, on-demand cloud permission snapshot for one selected device. Local profiles remain unknown; the action creates no sensor or Recorder state. A cloud login may end the WeLock app session.
- On-demand cloud access history supports device selection and pages, bounded persistent
  snapshots, freshness/errors and conservative `welock_ble_access` events. Existing calls
  without a device still fetch every loaded lock. First-page baselines never emit events;
  missing IDs or overlap can suppress detection. Cloud login still ends app sessions.
- The app's state-1 `FP1` classification is exposed as additional `method_detail`; the
  existing `method` remains `local`. This is not hardware verification.

### Fixed
- Linux and PowerShell diagnostic wrappers now expose `--include-raw-frames` / `-IncludeRawFrames` so an owner can collect exact read-only BLE frames with the same one-command bundle and log workflow.
- Added explicit recognition of the observed 5-byte TOUCAEBL51 `55 44 00 <varying> <varying>` status reply family; the final byte is not assumed fixed. Diagnostics now distinguish "no recognized reply" from "unknown reply received", keep it fail-closed, and never request the cloud or write an unlock command for this shape.
- Serialize cloud login and request together per account across integration clients, including setup
  and reauthentication, so concurrent operations do not invalidate each other's tokens. Tokens are
  cleared on request failure or cancellation; unlock requests are never automatically retried.
  This coordination is process-local, groups trimmed case-insensitive account names, and cannot
  prevent logins from the app, other processes, or unrecognized account aliases. After a timeout or
  cancellation, the cloud might still finish an earlier request; its outcome is unknown. Simultaneous
  use of the same account on different event loops fails closed rather than sharing an unsafe lock.
- Malformed cloud access-log responses no longer appear as successful empty histories.
- An undecodable or out-of-range battery reading now schedules the same short retry as a BLE error.

## [3.3.0-rc.2] - 2026-12-15

### Added
- Added bilingual architecture, API and operations references with command-evidence boundaries, persistence, lifecycle, diagnostics and security guidance.
- Added a hardware gate and read-only 19-byte TOUCAEBL51 capture support. No live unlock or confirmed 55-31 result is enabled until echo and suffix semantics are proved.
- Linked the technical documentation index from English and German project readmes.

### Fixed
- The `--frame-data` challenge probe now reports a safe, bounded cloud/request error detail instead of a generic failure line, so failed TOUCAEBL51 capture correlation can be diagnosed without exposing private data.

## [3.3.0-rc.1] - 2026-12-14

### Added
- TOUCAEBL51 now has an explicit experimental unlock opt-in in the integration options. It stays disabled by default, sends no local command table, and uses the 19-byte `55 30` frame as validated `randomFactorData` with the battery from byte 2.

### Fixed
- The TOUCAEBL51 experimental path no longer invents a challenge field or switches to `55 44`. It waits for a 5-byte `55 31 01 ...` reply before reporting hardware confirmation; unknown layouts remain fail-closed.


## [3.2.0-rc.2] - 2026-12-11

Pre-release. TOUCAEBL51 unlocking remains experimental and has **not** been confirmed on hardware.
The existing app-derived path only accepts status types `0x11`–`0x14` (at least 9 bytes). The owner's
three observed 5-byte `55 44` replies have type `0x00`; they are ignored and the attempt stops before
any cloud request or unlock-command write. Their meaning is unknown. Other models are unchanged.

### Changed
- The 30-byte `55 44` app status request uses a GATT write with response, matching the owner's
  successful read-only transmission. This confirms only ATT transport, not lock-level processing.
- Clarified in the documentation that the APK's separate `55 44` status operation is not proven to
  be the TOUCAEBL51 unlock challenge path.

### Fixed
- Regression tests cover the owner's three read-only 5-byte `55 44` replies (`type 0x00`). They do
  not match the app-derived parser; they are ignored, and the exchange fails closed before any cloud
  request or unlock command. Their fields remain unknown.

## [3.2.0-rc.1] - 2026-12-10

Pre-release. Unlocking TOUCAEBL51 is an **experiment**: the reply layout is not confirmed on
hardware, so an unlock may fail, and the cloud login ends the WeLock app session as usual.
Other models are unchanged.

### Added
- Experimental unlock for TOUCAEBL51 with the app's two-step exchange: the `55 30` battery answer
  is read first, then the lock is asked with `55 44`, and challenge, battery and frame hex from that
  reply go to the cloud command (`randomFactorData`). The frame layout comes from the analysis of
  app version 4.5.8 (reply types `0x11`-`0x14`, challenge at byte 6, battery at byte 8) and is not
  confirmed on hardware yet. The battery sensor keeps using the verified `55 30` frame.
- The local command table is not used for this model: it is hidden in the options and refused on
  import, because the model always asks the cloud.

### Changed
- `tools/ble_battery.py --status` is read-only: it sends `55 30` and `55 44` and prints every
  answer frame with the decoded fields. `tools/welock_command_probe.py --app-status` reads the
  challenge through the app status request; it still writes no command in probe mode.

## [3.1.0] - 2026-12-09

### Added
- Battery level for TOUCAEBL51 locks, read from byte 2 of the 19-byte status answer (0–100 %). Issue #34 measured it against the cloud value (60 % and 86 %). The low-battery warning (below 20 %) applies to these locks as well. Other models are unchanged, and unlocking TOUCAEBL51 stays unavailable.
- Owner analysis script `tools/welock_owner_analysis.py` (with `tools/welock_cloud_login.py` and
  `tools/welock_protocol.py`). It reads your lock and writes one JSON file for a support request. It
  shows the plan with `--explain`, asks for a confirmation, shows a preview, and saves only after
  you confirm. Guide: [docs/OWNER_ANALYSIS.md](docs/OWNER_ANALYSIS.md).
- "Owner Analysis" issue form, and the read-only checker `tools/welock_analysis_inbox.py` for the
  maintainer.
- A registry of known lock models (SECBREBL01, TOUCAEBL51, TOUCHEBL63) with their status layouts. It
  is not used in the connection flow yet.

### Fixed
- The challenge probe `tools/welock_challenge_probe.py` also tests byte 2 as a challenge candidate, so
  it no longer assumes that byte 2 is the battery.

## [3.0.3] - 2026-12-08

### Added
- French (`README.fr.md`) and Spanish (`README.es.md`) READMEs. The language bars of all README versions list English, Deutsch, Français and Español, and the project documentation sentence in the English and German READMEs names all four.

### Fixed
- Locks that answer the status request with a 19-byte frame instead of the known 4-byte one
  (toucaebl51, [issue #34](https://github.com/Ebenhoeh80/welock-bluetooth/issues/34)) can be set up
  again. The status check accepts this answer without reading a battery level or challenge value
  from it. Unlocking with this format is refused until its layout is known, so no command is ever
  built from guessed values.

## [3.0.2] - 2026-11-29

Documentation and maintenance release. The unlock protocol, entities and runtime behaviour are unchanged.

### Added
- German protocol notes ([`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)) with reciprocal links in
  both protocol pages and both READMEs.
- German changelog (`CHANGELOG.de.md`) and German releasing guide (`RELEASING.de.md`). The release
  workflow now appends the German changelog section to the GitHub release notes, and the tests
  check that both changelogs have a non-empty section for the current version.
- German engineering notes ([`docs/ENGINEERING.de.md`](docs/ENGINEERING.de.md)), merged shortly
  after 3.0.1, are part of this release.

### Changed
- CI dependencies: `actions/checkout` v7, CodeQL actions v4 (grouped in Dependabot so `init` and
  `analyze` always move together), and the hassfest checkout.

## [3.0.1] - 2026-11-26

Security fix for the HACS default-repository review. The unlock protocol is unchanged.

### Security
- `welock_ble.import_commands` and `welock_ble.clear_commands` are now registered with
  `async_register_admin_service`. Stored unlock commands are credentials for a physical lock, so
  only Home Assistant administrators may import or wipe the table. The import still returns its
  summary (`added`, `unchanged`, `conflicts`, `known`) and never returns command bytes.

### Changed
- Minimum Home Assistant version is now 2025.7.0: that is the first release whose
  `async_register_admin_service` accepts `supports_response`, which is needed to keep the import
  result. The HACS installation instructions now lead with searching the default catalog and keep
  the custom-repository steps as a fallback.

## [3.0.0] - 2026-11-24

Breaking release for the HACS default-repository review. The unlock protocol itself is unchanged.

### Changed
- **Integration domain is now `welock_ble`** (was `welock`). The `welock` domain belongs to the cloud/WIFIBOX integration already in the HACS catalog; both installed into `custom_components/welock` and overwrote each other. The install folder, manifest domain, services (`welock_ble.fetch_access_log`, `welock_ble.import_commands`, `welock_ble.clear_commands`), device identifier, diagnostics, entity IDs and release zip (`welock_ble.zip`) follow the new domain. Existing installations must remove the old integration and add it again; re-import a command table if you used one.
- **Unlock commands are learned only while Offline unlock is on.** Previously every cloud answer was written to the table even with the switch off (up to 256 commands per lock in `.storage` and in every backup). With the switch off the cloud is still asked, but nothing is stored; an explicit table import is unaffected. README (en/de), SECURITY.md, protocol/engineering notes, tool docs, option/service texts and all four translations were updated.
- The HACS submission and the release workflow now use the new domain and zip asset name.

### Added
- Regression tests for "no learning with the switch off", both in the unit tests and in the real Home Assistant core tests.

## [2.6.1] - 2026-11-23

Patch release. The unlock command path, entity IDs, entry identity and learned command table are unchanged.

### Fixed
- **A stuck Bluetooth disconnect can no longer block the lock.** Closing the connection is time-limited (5 s per step). Before, a proxy that never answered a disconnect left the single per-lock slot reserved, so later unlocks were refused as `lock_busy` and battery reads were skipped.
- **A failed teardown handoff releases the slot again.** When Home Assistant cannot schedule the background task that closes the connection, the connection is closed synchronously and the BLE lock is released. Before, the slot stayed busy until the entry was reloaded.
- **Damaged command storage no longer prevents setup.** A `commands` value of the wrong shape (list, string, number) is ignored during load instead of raising an `AttributeError` and failing the whole entry.
- **Repairs issues disappear on unload.** They are explicitly cleared when the entry is unloaded, so they no longer describe a lock that is no longer loaded.
- **The WeLock account is no longer written to debug logs** during cloud login. Diagnostics already redact it.

### Added
- **Release consistency checks:** the tests now fail when the manifest version, `pyproject.toml` and `EXPECTED_VERSION` disagree or when `CHANGELOG.md` has no non-empty section for the version. `RELEASING.md` lists all CI gates.
- **Regression tests** for the bounded teardown, the failed handoff, damaged storage, issue cleanup on unload and the login log.

### Changed
- `scripts/check.sh` and `scripts/check.ps1` now use the same pytest command as CI (`-m "not live"`) and describe themselves as a local subset of the CI checks.

## [2.6.0] - 2026-11-21

Maintenance release. The unlock path, the command cache, the identity of the entry, entity IDs and
device names are unchanged.

### Security
- **Diagnostics redact more.** The entry title (it contains the lock number since 2.5.1), the unique id, the
  lock number, the Bluetooth address, the account and the password are redacted. The runtime state is an
  allowlist (presence, signal strength, battery) and the challenge value of each attempt is left out. A test
  searches the whole diagnostics JSON for every identifier.
- **Import errors never echo table keys.** A command table whose keys were commands (a mix-up) put the first
  characters of each key into the error message; the label of a bad entry is now only a number or `?`.
- **`SECURITY.md`:** supported versions (2.6.x, 2.5.x) and a threat model: the learned commands (up to 256) live in
  `.storage` and in backups, a copy of the table plus Bluetooth range can open the lock, delete the import file
  `welock-oracle-table.json` after importing, encrypt backups. The README points to it.

### Added
- **Key figures in diagnostics** from the existing statistics: unlock attempts, successes and failures, median and
  maximum connect time, how many connection attempts were needed, failures by error class. Nothing new is
  measured in the unlock path.
- **Scanner label per attempt (observation only).** Each recorded attempt notes which adapter or proxy heard the
  lock, as a neutral label (a hash, never the address), next to the age and signal strength of the advertisement.
  It appears in the statistics and in diagnostics and does not influence the connection.
- **`scripts/check.sh` and `scripts/check.ps1`** run the CI steps locally.
- **Tests:** setup, reload, unload and stop of Home Assistant leave no task or listener behind; an entry from
  before 2.5 (titled with the module name) gets `WeLock (<number>)` while unique id and entity IDs stay the same.

### Changed
- The password is entered in a password field (login and re-authentication).
- The offline unlock is no longer called "experimental": it is described as learned and verified on a single lock
  (45 of 45 offline unlocks). It stays off by default. Strings, translations (en, de, es, fr), README and
  `docs/PROTOCOL.md` were updated.
- The lock list in the setup dialog takes its words (lock, battery per cloud, in range, out of range) from the
  translations instead of hard-coded English.
- CI: `permissions: contents: read`, actions pinned to commit SHAs (hassfest and hacs/action stay on their documented
  references), the shared release workflow pinned to the commit of `v1`, the Home Assistant test package pinned in
  `requirements_test.txt`. `RELEASING.md` asks for `black --check` like the CI. Job names and the Python matrix are
  unchanged. `pyproject.toml` version brought in line with the manifest.

## [2.5.1] - 2026-11-20

### Changed
- **The entry title shows the lock number in parentheses** ("WeLock (22231059)") instead of the name of the Bluetooth
  module ("WeLockFMHAE"), which says nothing to a person. An entry with a generated title is renamed at the next start;
  a title you chose stays. Entities, entity ids, areas and the identity of the entry are not touched.

## [2.5.0] - 2026-11-20

The code behind the unlock was split into smaller functions. Behaviour is unchanged; after the
release candidate 2.5.0-rc.1 the unlock was tried on the real lock and works.

### Added
- **Home Assistant Integration Quality Scale: Gold.** `quality_scale.yaml` records every rule;
  `icons.json` replaces icons set in code, `PARALLEL_UPDATES` on all platforms, descriptions for all
  dialog fields, and new README sections (supported devices and functions, data updates, known
  limitations, removal).
- **Much broader tests inside a real Home Assistant core:** setup, Bluetooth discovery,
  re-authentication and options dialogs, the Bluetooth exchange with a fake lock, the cloud client,
  services, error paths, migration and removal. Coverage rose from 65 % to 98 %, the CI fails below 95 %.
- **More automatic checks in CI:** MyPy with the real Home Assistant types, a complexity limit (xenon),
  CodeQL and black/ruff on the tests. [`docs/ENGINEERING.md`](docs/ENGINEERING.md) documents the
  architecture, failure modes, measurements and decisions.

### Changed
- The Bluetooth exchange, the unlock flow, the service handlers and the parsers are split into small
  functions (no function above complexity B), `async_exchange` takes its options as keyword arguments only.
- Config flows return `ConfigFlowResult`; the typed phase times of an attempt replace an untyped dict.

### Fixed
- The unlock flow can no longer use a possibly uninitialised status (found by CodeQL); an exchange
  without a status is recorded as a failed attempt.

## [2.4.0] - 2026-11-20

### Added
- **Connection quality sensor.** `sensor.<name>_connection_quality` rates how well Home Assistant
  reaches the lock (good / fair / poor, or unknown until three unlock attempts exist) from the
  latest unlock attempts: connect times, failures and signal strength. Its attributes show the
  attempts considered, the failures, the median connect time and a suggestion (move the adapter or
  a Bluetooth proxy closer when the signal is weak).
- **Repairs hints.** Home Assistant now shows a repairs issue when the lock has been out of
  Bluetooth range for more than 6 hours, when the battery is below 20 % (cleared above 25 %), and
  when the connection is clearly poor (at least five attempts, median connect time of 15 s or more
  or two failures). They clear themselves when the condition ends.
- **Service `welock.clear_commands`** forgets all stored unlock commands (the table fills again
  from the cloud's answers).
- **Tests inside a real Home Assistant core** (`tests_ha/`, own CI job with
  `pytest-homeassistant-custom-component`): setup and entities, unlock through the cloud and with
  the stored command, the live offline switch, the minimum interval, failures, the repairs issue,
  both services, diagnostics without secrets, and unloading.

## [2.3.0] - 2026-11-20

Offline unlocking (a command from the local table instead of a cloud request) is kept, and
has now been verified on a real lock: in a series of 30 offline unlocks the cylinder released
every time (checked by eye) and the lock confirmed all of them (45 of 45 offline unlocks
counted, none failed). It stays **off** by default, and any problem falls back to the cloud.

### Added
- **Offline-unlock switch.** `switch.<name>_offline_unlock` turns the local command cache on
  or off from the UI or an automation. It takes effect immediately (no reload) and is
  remembered across restarts. It is the same setting as the option in the *Configure*
  dialog; the default stays off.
- **Unlock statistics.** Counters per path, `sensor.<name>_unlocks_via_cloud` and
  `sensor.<name>_unlocks_offline`, split into confirmed / unconfirmed / failed with the
  average duration. They survive restarts.
- **Unlock history.** An event entity fires one event per unlock attempt (`unlock_cloud`,
  `unlock_offline`, `unlock_failed`), visible in the logbook, and
  `sensor.<name>_last_unlock_attempt` keeps the last attempts. Both are also part of the
  diagnostics download. No commands, account data or addresses are stored.
- **Where the unlock time goes.** Every attempt records the time of each phase in
  milliseconds (`connect_ms`, `status_ms`, `command_ms`, `confirm_ms`, `teardown_ms`) and
  how the connection started (age of the lock's last advertisement, signal strength, number
  of connection attempts). This tells "the lock was not heard" apart from "the adapter could
  not connect". Retries use the newest Bluetooth device object.
- **Import a command table.** The service `welock.import_commands` adds unlock commands from
  a JSON table file in the Home Assistant configuration folder (default
  `welock-oracle-table.json`) to the local command cache of the lock the file belongs to
  (matched by device number). Every entry is validated, the whole file is rejected if any
  entry is invalid, existing commands are never overwritten (differences are reported as
  conflicts) and offline unlocking is not switched on. The result (added / unchanged /
  conflicts / known) is returned as the service response.
- **`tools/welock_bench.py`:** measures scan, connect, status and teardown against the lock
  from a PC and rates the result, to find out whether slow unlocks are the lock, the
  adapter or Home Assistant.
- Tests for where the unlock command comes from (stored table or cloud) and for the
  statistics, the import and the background teardown.

### Changed
- **Unlock is reported as soon as the lock confirms.** The connection is now closed in the
  background afterwards (about 2 s in Home Assistant), so the lock shows *unlocked* sooner.
  The Bluetooth connection stays reserved until it is closed, and the teardown time is added
  to the unlock history afterwards.
- **Shorter wait between two unlocks: 12 s instead of 30 s.** The knob stays engaged for 10 s
  (measured) and the lock takes no command meanwhile, so a short pause is enough. The default
  for *Show as unlocked for* is now 10 s (was 7 s).
- **Faster unlock state.** After writing the unlock command the integration waited up to 15 s
  for a confirmation from the lock before showing "unlocked". The lock normally answers within
  about half a second, so the wait is now 3 s. The lock itself already opens as soon as the
  command is written; only the displayed state is faster.
- A stored command that fails while being written to the lock is dropped from the cache, so
  the next unlock for that challenge value asks the cloud again.
- **Release zip.** `hacs.json` now uses `zip_release`, and a workflow attaches `welock.zip`
  to every release.
- **Documentation.** The reverse-engineering notes in `docs/` were replaced by a short
  description of the Bluetooth exchange and the cloud request (`docs/PROTOCOL.md`). The
  README (en/de) states what has been verified on the lock, the measured 10 s knob window
  and the 12 s minimum between unlocks, and how to verify offline unlocking on your own lock.

### Fixed
- **Last access sensor keeps its value across restarts.** The sensor is only filled by the
  on-demand `welock.fetch_access_log` service, so it used to fall back to `unknown` after
  every restart or reload of the entry. The last fetched entries are now restored from the
  previous state. It still stays `unknown` until the service has been run once (it is never
  polled, because a cloud login ends other sessions of the account).
- The unlock history counts the connection attempts correctly (the first attempt was
  missing).

## [2.2.0] - 2026-11-16

### Changed
- **Modernised to `ConfigEntry.runtime_data`.** The coordinator is stored on the
  config entry instead of `hass.data[DOMAIN]`, and the access-log service is now
  registered in `async_setup` (the Home Assistant `action-setup` pattern).
- **Translated exceptions.** Unlock and service errors use `translation_key`
  entries (added to `strings.json` and all four languages) instead of hard-coded
  English strings.
- Synced the `pyproject.toml` version (was stuck at `2.0.0`) with the
  integration version.

### Fixed
- **Battery stays current after a failed read.** A failed Bluetooth battery read
  is now retried after 5 minutes instead of waiting a full battery interval
  (which can be hours).
- **A failing BLE `disconnect()` no longer masks the real error** during the
  exchange teardown.
- **Diagnostics now redact the lock identity** (BLE MAC, serial / device number
  and BLE name), not just the account credentials.
- Corrected the README security note: an intercepted command is **not**
  replay-proof, because the challenge is a single byte (256 possible values).

### Added
- Python 3.13 to the CI test matrix.

## [2.1.4] - 2026-11-15

### Fixed
- **Hassfest compliance for HACS Marketplace submission:** removed
  `aiohttp>=3.9.0` from the manifest requirements. `aiohttp` is a dependency of
  Home Assistant itself and must not be listed by a custom integration; it
  remains available at runtime. Added a hassfest GitHub Action workflow.

## [2.1.3] - 2026-11-13

### Added
- Brand icon for Home Assistant: the integration now ships
  `custom_components/welock/brand/icon.png`, so Home Assistant 2026.3+ shows the
  WeLock icon automatically. Local brand images take priority over the brands
  CDN, so no separate `home-assistant/brands` PR is needed.

### Removed
- Obsolete `archiv/` directory (historical/superseded scripts that were fully
  integrated into `tools/`), plus its references in the READMEs, `pyproject.toml`
  and `tools/README.md`.

## [2.1.2] - 2026-11-13

### Changed
- Renamed the repository from `welock-aistudio` to `welock-bluetooth`; all
  GitHub URLs (documentation, issue tracker, badges, clone paths) now point to
  the new name. GitHub redirects the old URL, so existing links keep working.
- Renamed the integration from "WeLock Smart Lock" to **"WeLock Smart Lock BLE"**
  (`manifest.json` and `hacs.json` `name`), so the local Bluetooth integration is
  distinguishable by name when adding it in Home Assistant and in the HACS store.
- Documentation: English is now the primary `README.md`; the German version moved
  to `README.de.md`, with a language switcher in both and a dynamic release badge.
- CI: bumped `actions/checkout` (v4) and `actions/setup-python` (v5) to v7, off
  the deprecated Node 20 runtime and onto the current major versions.

## [2.1.1] - 2026-11-12

### Fixed
- Corrected the manifest `iot_class` from `cloud_polling` to `local_polling`:
  the integration never polls the cloud; its entity states (Bluetooth presence,
  RSSI, battery) are polled locally over BLE.
- Unified the remaining user-facing runtime strings to English (unlock/access-log
  error messages and the lock-selection labels in the config flow), matching the
  English base language. German, Spanish and French stay available via the
  translation files.

## [2.1.0] - 2026-11-12

### Added
- **Local offline unlocking (experimental, opt-in).** The cloud unlock command
  depends only on the one-byte `randomFactor` of the BLE challenge, so there are
  at most 256 distinct commands per lock. Each command the cloud returns is now
  learned and persisted per config entry (`cache.py`); with the new
  **"Build and use the local command cache"** option enabled, a known challenge
  is answered locally without a cloud round-trip. A cached command is
  byte-identical to the cloud's and is re-validated before every use. The table
  fills itself during normal use even while the option is off (shadow filling).
- Diagnostic sensor **"Learned offline commands"** (count out of 256 and
  coverage), disabled by default.
- **Access log.** New service `welock.fetch_access_log` fetches who opened the
  lock, when and how, into a **"Last access"** diagnostic sensor
  (`/device/GetUnlockRecord`, read-only). Fetched on demand only, because each
  cloud login ends other sessions of the account; the phone number in the raw
  record is intentionally dropped.

### Notes
- Local unlocking is not yet mechanically verified on hardware; it is therefore
  opt-in and the cloud remains the default unlock path.

## [2.0.0] - 2026-11-11

> **Breaking change:** config entries from 1.x cannot be migrated. Remove them and add the integration again. Minimum Home Assistant version is now 2024.11.0.

### Added
- Bluetooth discovery for `WeLock*` BLE modules (`manifest.json` `bluetooth` matcher, dependency `bluetooth_adapters`).
- New modules `ble.py` (BLE transport via HA Bluetooth / `bleak-retry-connector`), `protocol.py` (Nordic UART protocol helpers), `coordinator.py`, `entity.py`.
- "Bluetooth reachable" binary sensor, RSSI sensor from HA Bluetooth advertisements, battery read directly from the lock.
- Options for the relock display time, the BLE battery read interval and the reachability check interval.
- Optional read-only live smoke test against the real WELOCK cloud (`tests/test_live_smoke.py`, marker `live`, opt-in via `WELOCK_LIVE_TEST=1`, never in CI).
- Documentation: setup workflow, entities, options, troubleshooting, upgrade guide, privacy notes and live test in `README.md`; updated `info.md`, `CONTRIBUTING.md`, `SECURITY.md`.

### Changed
- **Config flow follows the WeLock workflow**: cloud login (with warning that it ends app sessions) → lock/BLE module selection from `/Device/GetDevices` → Bluetooth reachability and status/challenge check (no unlock). One config entry per BLE module (unique id = BLE address). Bluetooth discovery for `WeLock*` devices. Proper reauth step.
- **Unlocking works via BLE**: challenge `55 30` → cloud `/Command/UnLock` with `deviceNumber`, `deviceName`, `randomFactor`, `battery` → 15-byte `U1…` command written over the Nordic UART service through the Home Assistant Bluetooth stack (adapters / ESPHome proxies). Minimum 30 s between unlocks.
- **No cloud polling**: presence and RSSI from HA Bluetooth, battery read over BLE (configurable interval). The cloud is only contacted during setup/reauth and for unlock.
- Password is no longer stored twice (`client_id`/`client_secret` aliases removed) and no longer stripped.
- Minimum Home Assistant version raised to 2024.11.0.
- CI runs `pytest -m "not live"`.

### Removed
- WiFiBox gateway sensor, last-unlock-type sensor and the cloud-only unlock call (not supported by the WeLock cloud).
- Legacy `client_id` / `client_secret` configuration keys.

### Migration
- Config entries from 1.3.0 and earlier have no lock selection and must be removed and added again.

## [1.3.0] - 2026-11-11

### Changed
- **License Migration**: Converted the entire project license from Apache 2.0 to the **MIT License** for maximum compatibility with Home Assistant and the HACS open source ecosystem.
- **Eliminated Wake-Up / Manual Touch Assumptions**: Removed all outdated requirements and prompts assuming the lock needs to be manually touched or woken up. WeLock smart locks continuously broadcast standard BLE advertisements. Updated all error handling and documentation to focus on actual connection diagnostics (advertising intervals, single-client Nordic UART Service limitations, RF attenuation through metal doors, and OS Bluetooth permissions).
- **PowerShell Wrapper Argument Splatting**: Fixed all `.ps1` wrappers under `tools/` to transparently pass positional parameters, short options (`-a`, `-u`, `-t`), and long flags (`--address`, `--timeout`, `--json`) without PowerShell parameter binder errors.
- **HACS Action Validation**: Updated `.github/workflows/hacs.yml` to use `hacs/action@main` with `category: integration`.

### Added
- **Consolidated Tools Collection**: Unified `/toolsdev` and `/tools` into a cohesive, standardized CLI suite under `/tools/` with uniform parameter handling and dependency checking. Historical and superseded scripts safely archived under `/archiv/`.
- **Extended Cloud Diagnostics**: Enhanced `tools/welock_cloud_login.py` with `--show-data` (`-s`) and JSON `login_response_data` to inspect raw cloud server payloads without storing credentials.
- **CI Matrix Resiliency**: Added `strategy: fail-fast: false` to `.github/workflows/ci.yml` so that all Python versions (3.10, 3.11, 3.12) execute independently.
- **Diagnostic Tool Unit Tests**: Added unit test suite in `tests/test_tools.py` covering CLI argument parsing, Bluetooth system checks, and device identification heuristics.

### Fixed
- **Fatal NameError in `lock.py`**: Resolved `F821 Undefined name 'model'` in `custom_components/welock/lock.py`.
- **CI Linter & Formatter Compliance**: Fixed all Ruff (E402, F401, I001) and Black formatting checks across `custom_components/`, `tools/`, and `tests/`, strictly adhering to PEP 8 and 100-character line lengths.
- **Cleaned Up Dependencies**: Removed unused protocol imports from `tests/test_tools.py`.

## [1.2.0] - 2026-11-09

### Added
- Complete Home Assistant HACS integration under `custom_components/welock`.
- Config flow with setup UI (`config_flow.py`) and option flow for scan interval and auto-relock delay.
- Entity platforms for `lock`, `sensor` (battery, signal strength, last unlock method), and `binary_sensor` (lock & gateway connectivity).
- Full 4-language localization: German (`de`), English (`en`), Spanish (`es`), and French (`fr`).
- Diagnostics support (`diagnostics.py`) with automatic redaction of sensitive tokens and credentials.
- Local BLE and Cloud diagnostic tool suite under `tools/`:
  - `ble_probe.py`: Non-intrusive Nordic UART GATT inspection.
  - `welock_protocol.py`: Verified challenge-response parsing and battery request protocol.
  - `welock_cloud_login.py`: Zero-dependency cloud authentication and device mapper.
  - `welock_command_probe.py`: Hybrid BLE challenge reading with cloud command acquisition.
  - `welock_unlock_experiment.py`: Safe on-site physical unlock verification.
- Cross-platform launcher scripts:
  - Bash scripts (`run_*.sh`, `welock_tools.sh`) for Linux and macOS.
  - PowerShell scripts (`run_*.ps1`, `welock_tools.ps1`) for Windows.
- GitHub Actions CI workflow for linting (Ruff, Black) and unit tests (Pytest).
- Dependabot configuration and GitHub issue templates.

## [1.0.0] - Initial Release
- Basic prototype for WeLock communication.
