# Evidence and Status Ledger

German version: [EVIDENCE.de.md](EVIDENCE.de.md).

Snapshot date: **2026-12-27**. Repository and release states are captured at snapshot time; this
ledger itself was added to `main` in PR #74. The ledger records the verified repository, release and
protocol state for the open WeLock models and issues. It distinguishes evidence levels instead
of turning observations or unit tests into hardware or unlock claims.

Evidence labels used in this document:

- **statisch belegt** (statically proven): source, contract, CI result or repository state inspected directly.
- **lokal getestet** (locally tested): lint/unit tests executed on a maintainer workstation.
- **live verifiziert** (live verified): observed through live GitHub state (release, CI, PR, issue readback)
  or on real hardware; the exact system is always named.
- **unbelegt** (unproven): hypothesis or missing hardware confirmation.

Public documents and issue comments never contain secrets, account identifiers, MAC/Bluetooth
addresses, raw HCI dumps, full `U1...` commands, command tables or raw unknown frame bytes.

## 1. Current repository and release state

| Item | Verified state | Evidence level |
|---|---|---|
| `main` commit (snapshot basis, before this ledger) | `bf26faf4174449a2acee8e7d52092c392f0f945a` (PR #73 documentation alignment) | live verifiziert (GitHub readback) |
| Pre-release | [`v3.3.0-rc.4`](https://github.com/Ebenhoeh80/welock-bluetooth/releases/tag/v3.3.0-rc.4) at `057e82764a677d5b929a8bc23733da69e90a38e2`; `prerelease: true`, no stable tag | live verifiziert (GitHub release readback) |
| Release asset | `welock_ble.zip`, 82,139 bytes, SHA256 `91074382bc46ae621aeb2e4d46fdfb82794e6079c71d473ae4e3c00013f1320b` | live verifiziert + local ZIP check |
| Integration in ZIP | `manifest.json` version `3.3.0-rc.4` | locally verified (unzipped asset) |
| Merged PRs | #70 `d8114ef` (RE kit), #71 `57087a3` (partial captures), #72 `057e827` (schema 3), #73 `bf26faf` (fail-closed docs) | live verifiziert |
| Main CI on `bf26faf` | CI, Hassfest, HACS Validation and CodeQL successful | live verifiziert |
| Open pull requests | none | live verifiziert |
| Open issues | #34 (`TOUCAEBL51`), #58 (`SBR00PRO09`), #67 (`TouchEBL41`) | live verifiziert |
| Local test limitation | Home Assistant pytest plugin requires Linux (`fcntl`); local Windows run used `-p no:homeassistant -p no:cacheprovider`; Linux CI `ha-tests` and mypy cover HA runtime | statisch belegt + live verifiziert (CI) |

### Pre-release v3.3.0-rc.4 content

- Community RE kit schema 3: privacy-safe shape metadata for unknown frame layouts
  (`header_match`, `position_matches`, `constant_positions`, `varying_positions`,
  `header_match_count`) without raw unknown bytes.
- Partial capture preservation: interrupted BLE writes, `stop_notify()`/disconnect failures keep
  collected observations and record `completed`, `stop_reason`, `stopped_request`, `stopped_step`,
  `notify_stop_error`; interrupted capture or failed cleanup yields `NEEDS_MORE_DATA` with
  `capture_interrupted` or `notify_stop_failed`.
- Schema 2 files remain readable by `--analyze` and `welock_analysis_inbox.py`.
- `welock_challenge_probe.py` accepts 4–40 byte frames with header `55 30` or `55 44`; battery
  defaults only for documented 19-byte/4-byte `55 30` frames, otherwise explicit `--battery`.
  It sends nothing to the lock but can issue up to 112 cloud unlock-command requests per capture
  pair and can end the app session.
- Kit safety boundary: writes only the two known read-only status requests (`55 30`, optional
  `55 44`), raises `PermissionError` for any other write, never calls a cloud unlock endpoint,
  requires `I UNDERSTAND AND ACCEPT` and a separate `yes`, and rejects documents with secrets.
- Verification on `057e827`: Ruff, Black, local unit suite and Linux CI (unit matrix, `ha-tests`,
  mypy, Hassfest, HACS Validation, CodeQL) succeeded; release ZIP integrity checked locally.

### Addendum 2027-01-01 (PR #77, not yet released)

This addendum supplements the 2026-12-27 snapshot without changing its snapshot basis `bf26faf`.

- Live GitHub readback (2027-01-01): `main` `49b310cc4e81274e2b3f8543adc9f33a83acf610` (PR #75
  merged), open draft PR #76, open issues #34, #58 and #67; pre-release `v3.3.0-rc.4` unchanged.
- RE-kit contract change in PR #77 (based on `49b310c`, **not yet released**): for schema 3
  known 19-byte `55 30` captures only, the battery check accepts a difference of at most 1
  percentage point when at least two frames are consistent (same byte-2 value), no 4-byte frame
  is present and no unknown `55 30` shape is present. The evidence list adds
  `battery_byte_within_tolerance`; `battery_field_matches_cloud` stays boolean. The contract
  keeps schema 3 and advances the kit `tool_version` to `"3"`; existing schema-3 files from
  `tool_version "2"` (rc.4) remain readable with their original exact battery semantics, and the
  4-byte path, schema 2 and tool_version `"2"` remain exact. An interrupted capture still forces
  `NEEDS_MORE_DATA`. Verified **statisch belegt** + **lokal getestet**; no live hardware
  verification is claimed.
- Issue #34 owner report 2026-12-27: rc.4 capture with 8×19-byte `55 30`, byte 2 = 60 % and
  cloud battery 61 % produced `NEEDS_MORE_DATA` with `battery_mismatch`; the owner asked whether
  ±1 percentage point tolerance is reasonable with multiple consistent responses. This is
  owner-supplied issue evidence; the redacted schema-3 JSON has not yet been received. The new
  tolerance is locally tested only (`lokal getestet`), not live-hardware-verified.
- Issue #67 owner report 2026-12-31: the owner reports that WELOCK corrected the functional
  configuration server-side for all TouchEBL41 devices and that they implemented manual,
  weekly and pre-unlock time sync using the official WELOCK OpenAPI plus local BLE without
  WiFiBox2; winter time was confirmed against RFID unlock events (~1 s), summer transition is
  pending March. This is **owner report only (`unbelegt` in this repository)**: no technical
  details are available, no live verification was performed here, and no integration time-sync
  write was added or enabled. Next read-only action: request sanitized technical details
  (endpoint, request/response fields, BLE write/chunks/ACK/notification, confirmation method).
- Issue #58: no new owner result after the rc.4 read-only request.
- Evidence boundary: the earlier repository state that `DeviceSyncTime` returned HTTP 404 / API
  error 10202 and no BLE time-sync path was verified remains the recorded repo history. The
  owner report does not establish a verified cloud endpoint or BLE write path for this
  integration.

## 2. Model and protocol evidence

| Model / issue | Observed layout | Supported integration behavior | Unlock state | Evidence level | Open question |
|---|---|---|---|---|---|
| `SECBREBL01` | 4-byte `55 30 rr bb` (challenge byte 2, battery byte 3) | setup, battery, cloud unlock, optional learned offline cache | enabled | hardware-verified on owner's lock (live verifiziert on reference device) | none for the documented path |
| `TOUCAEBL51` (#34) | 19-byte `55 30 ...`; battery from byte 2; observed 5-byte `55 44 00 <varying> <varying>` reply family | read-only setup and battery reading; unknown `55 44` shape recognized and rejected fail-closed | **disabled fail-closed**; no visible experimental opt-in; stale stored `true` data enables nothing; no local cache | battery byte 2 matched cloud values 60 %/86 % (owner-observed); setup/battery supported (static + tests); unlock semantics **unbelegt** | challenge field and real unlock semantics remain unproven; app-derived 30-byte `55 44` request and 5-byte replies are not decoded |
| `SBR00PRO09` (#58) | 5-byte `55 30 ...` reported with matching header, no raw frames shared | not in the model register; unexpected length stops fail-closed without guessing battery/challenge; bounded read-only GATT 14 retry exists (max 3 attempts, unlock write never retried) | not supported (fail-closed) | owner report on rc.3; GATT 14 did not recur in that report; byte fields **unbelegt** | rc.4 read-only kit rerun pending to capture shape metadata and partial-capture behavior |
| `TOUCHEBL63` | 4-byte `55 30` with little-endian u16 challenge at bytes 2–3 | model layout documented from `redhunt07/welock-ble` notes; integration has parser mapping | disabled | app/documentation-derived; **not hardware-verified** in this repository | hardware confirmation of challenge/battery layout |
| `TouchEBL41` (#67) | no BLE layout in this integration; time-sync feature request | none; no time-sync write implemented | not applicable | cloud `DeviceSyncTime` HTTP 404 / API error 10202 reported; BLE time-sync write/ack **unbelegt** | sanitized manufacturer/support answer or capture details needed before any write implementation |

Notes:

- Full-frame `randomFactorData` cloud correlation for the 19-byte `TOUCAEBL51` layout belongs to
  `tools/welock_challenge_probe.py --frame-data`, not to a live integration unlock.
- A status capture or shape classification is never proof of unlock command, challenge offset,
  echo/suffix semantics or a local command table.
- WiFiBox2 offline for `TouchEBL41`: no local time-sync write is invented without hardware and
  manufacturer evidence.

## 3. Open issue priorities and next read-only actions

| Priority | Issue | Status | Next action (one read-only step) | Return form | Privacy boundary |
|---|---|---|---|---|---|
| 1 | #34 `TOUCAEBL51` | waiting for owner rerun | Owner runs `python welock_re_kit.py --account <redacted-email> --count 8` from commit `057e82764a677d5b929a8bc23733da69e90a38e2` / `v3.3.0-rc.4` | complete generated `welock-re-result-*.json` as one ```json``` block or issue form | no e-mail/account/device IDs, MAC/Bluetooth addresses, tokens, passwords, HCI/raw dumps, `U1...` payloads |
| 2 | #58 `SBR00PRO09` | waiting for owner rerun | Owner runs the same read-only kit command from `057e827` / `v3.3.0-rc.4` | same redacted result JSON | same privacy boundary |
| 3 | #67 `TouchEBL41` | waiting for external evidence | Share the sanitized manufacturer/support answer about a supported TouchEBL41 time-sync method without WiFiBox (or state there is none) | short plain-text summary/excerpt | no tokens, account/device IDs, MAC/Bluetooth addresses, raw payloads/HCI dumps |

Communication rules for follow-up:

- No duplicate owner comments without new evidence.
- Read live issue/PR state before any public action; post a live readback after any comment.
- At most one next read-only action per owner comment: one pinned commit/release, one command,
  one return form, one privacy boundary.
- A status capture cannot certify unlock behavior; no live unlock write is requested from owners.

## 4. Verification matrix

| Claim | Evidence status | Source |
|---|---|---|
| `TOUCAEBL51` unlock disabled / fail-closed | statisch belegt + lokal getestet + live verifiziert (CI) | `models.py` (`unlock_experimental=False`, `unlock_supported=False`), `coordinator.py` gate, tests on `main`, CI on `bf26faf` |
| `TOUCAEBL51` setup and byte-2 battery | statisch belegt + lokal getestet; owner-observed values | model/protocol code, tests, issue #34 report |
| 5-byte `55 44 00 ...` recognition and fail-closed stop | statisch belegt + lokal getestet + live verifiziert (CI) | `protocol.py`, `ble.py`, tests, issue #34 reports |
| Schema-3 shape metadata and partial-capture handling | statisch belegt + lokal getestet + live verifiziert (CI) | `tools/welock_re_contract.py`, `tools/welock_re_kit.py`, tests, `v3.3.0-rc.4` CI |
| Release asset hash and manifest version | live verifiziert + locally verified | GitHub release metadata, downloaded ZIP check |
| Repository documentation alignment | statisch belegt + lokal getestet + live verifiziert (CI/readback) | PR #73, main `bf26faf` |
| `TOUCAEBL51` unlock or challenge semantics | **unbelegt** | hardware correlation missing; fail-closed |
| `SBR00PRO09` 5-byte `55 30` byte meanings | **unbelegt** | only length/header owner report; rc.4 capture pending |
| `TouchEBL41` cloud/BLE time-sync write path | **unbelegt** | no verified write + ack path; manufacturer evidence pending |

## 5. Machine-readable snapshot

```json
{
  "snapshot_date": "2026-12-27",
  "main_commit": "bf26faf4174449a2acee8e7d52092c392f0f945a",
  "main_commit_note": "snapshot basis before this ledger merged in PR #74",
  "release": {
    "tag": "v3.3.0-rc.4",
    "commit": "057e82764a677d5b929a8bc23733da69e90a38e2",
    "prerelease": true,
    "asset": "welock_ble.zip",
    "asset_bytes": 82139,
    "asset_sha256": "91074382bc46ae621aeb2e4d46fdfb82794e6079c71d473ae4e3c00013f1320b"
  },
  "open_pull_requests": [],
  "open_issues": [34, 58, 67],
  "model_status": {
    "SECBREBL01": {
      "status": "verified",
      "unlock": "enabled",
      "evidence": "hardware-verified on owner lock"
    },
    "TOUCAEBL51": {
      "status": "read_only_setup_battery_supported",
      "unlock": "fail_closed",
      "evidence": "static, local tests, CI, owner observations",
      "unlock_semantics": "unproven"
    },
    "SBR00PRO09": {
      "status": "needs_more_data",
      "unlock": "fail_closed",
      "evidence": "owner report rc.3; rc.4 rerun pending"
    },
    "TOUCHEBL63": {
      "status": "documented_unverified",
      "unlock": "disabled",
      "evidence": "external protocol notes; not hardware-verified here"
    },
    "TouchEBL41": {
      "status": "needs_external_evidence",
      "unlock": "not_applicable",
      "evidence": "manufacturer/support answer pending"
    }
  },
  "next_actions": [
    {
      "issue": 34,
      "action": "owner read-only kit rerun on 057e827 with --count 8",
      "return": "redacted welock-re-result JSON",
      "privacy": "no identifiers, MACs, tokens, raw frames or U1 payloads"
    },
    {
      "issue": 58,
      "action": "owner read-only kit rerun on 057e827 with --count 8",
      "return": "redacted welock-re-result JSON",
      "privacy": "no identifiers, MACs, tokens, raw frames or U1 payloads"
    },
    {
      "issue": 67,
      "action": "sanitized manufacturer/support answer on TouchEBL41 time sync without WiFiBox",
      "return": "short plain-text summary",
      "privacy": "no tokens, identifiers, MACs, raw payloads or HCI dumps"
    }
  ]
}
```

## 6. Feature-branch addendum (2026-12-28, unmerged)

The snapshot above remains the verified `main`/`v3.3.0-rc.4` basis. Feature branch
`feat/cloud-ble-unlock` adds the explicit capability matrix (`ble_transport`, `cloud_ble_unlock`,
`time_sync_required`, `verified`), the cached-token `WeLockCloudAssistClient`, redacted trace
events with diagnostics export, `tools/welock_trace_bundle.py` and the redacted issue exchange
templates (`docs/ISSUE_EXCHANGE_TEMPLATES.md`/`.de.md`). Only `SECBREBL01` enables live
cloud-assisted BLE unlock; `TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` and `TouchEBL41` stay
fail-closed. New behavior is covered by local unit tests (statisch belegt + lokal getestet);
Linux CI result is pending until the branch is pushed. No new hardware verification is claimed.

### 6.1 Explicit admin time sync (2026-12-29, unmerged)

Static evidence from the analysed app 4.5.8 (Blutter) and local tests; **no hardware verification**
exists for the time-sync write or its answer semantics:

- `syncTime` / `_sendSyncTime` / `_isSupportSyncTime` (statisch belegt): a status exchange runs
  first, the cloud endpoint is V1 `/Command/DeviceSyncTime` or V2 `/Command/DeviceSyncTimeV2`
  depending on the PCB product type from fresh manufacturer data; the returned `command` hex is
  written unchanged; errors are not retried.
- Smi-corrected constants (statisch belegt): `NO_CK` contains the actual product types
  `[12, 20, 22, 30, 31, 35, 37]`; `SECBR` is product type 24 and is not in `NO_CK`; the V2 gate is
  product type `> 19`, so `SECBREBL01` (product type 24) uses **V2** when fresh `PcbInfo` is
  present. Older research notes that listed product type 24 under V1 are corrected by this static
  reading; no hardware capture confirms the variant choice yet.
- `PcbInfo` (statisch belegt): company tag decoded from the 16-bit manufacturer-data key
  (`0x4147` -> `"AG"`), `product_type = data[0]`, `hv = data[1]`, `sv = data[2]` (masked with
  `0x3f` for product types 1, 3, 8, 9).
- Cloud request fields (statisch belegt): `deviceNumber`, `deviceName`, `randomFactor`, `battery`,
  `timeOffset` (local UTC offset seconds), `time` (app `getSecondLocal` as
  `floor((unix_ms - 28_800_000 + offset_ms) / 1000)`), optional `randomFactorData`; response
  `data.command` is parsed as strict hex in the app.
- Answer semantics (statisch belegt, hardware unbestätigt): a `55 39` notification with status
  byte 1 is treated as success by the app (any other value as failure); the `55 30` branch is a
  status/sync notification that does not prove a clock change.
- Implementation (lokal getestet, Linux-CI im PR #76): `time_sync.py`, protocol/API/ble/coordinator
  support, admin-only service `welock_ble.sync_time` with explicit IANA zone, fresh manufacturer
  data after request start, offset-change abort before write, one-shot 20-byte chunked write,
  honest `confirmed`/`unconfirmed`/`unknown`/`failed` outcomes and redacted trace/diagnostics
  metadata.
- Model scope: only `SECBREBL01` enables `cloud_time_sync` / `live_cloud_time_sync` (product type
  24); `TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` and `TouchEBL41` stay fail-closed for time sync.
  Owner observation (app reported connection success, second equal-length write with changed tail,
  second notification identical to the first status answer) remains **unbelegt** as a successful
  clock write; no clock readback exists.
