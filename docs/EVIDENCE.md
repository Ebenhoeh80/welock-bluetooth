# Evidence and Status Ledger

German version: [EVIDENCE.de.md](EVIDENCE.de.md).

Initial snapshot: **2026-12-27**; addenda up to **2027-01-02**. Repository and release states are
captured at snapshot time; this ledger itself was added to `main` in PR #74. The ledger records the verified repository, release and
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
- Issue #67 credential clarification 2027-01-01: the owner stated that the working implementation
  uses separately issued official WELOCK OpenAPI credentials (appID/secret), distinct from
  WiFiBox/mobile-app credentials. This repository has no official credential and does not store or
  publish appID/secret values. The official endpoint contract, required authorization fields,
  TouchEBL41 BLE write/chunks/ACK/notification sequence and independent clock readback remain
  **unbelegt**. No API credential or live-write integration is claimed.
- Issue #58: no new owner result after the rc.4 read-only request.
- Evidence boundary: the earlier repository state that `DeviceSyncTime` returned HTTP 404 / API
  error 10202 and no BLE time-sync path was verified remains the recorded repo history. The
  owner report does not establish a verified cloud endpoint or BLE write path for this
  integration.

### Addendum 2027-01-02 (PR #79, PR #81 and post-merge fixes)

This addendum records the 2027-01-02 repository state and the follow-up fixes on `main`.

- Live GitHub readback (2027-01-02): PR #79 (Dependabot Hassfest action bump) and PR #81
  (fail-closed time-sync contracts, pure helpers and runbooks) merged; `main`
  `ffd5c0f61618abbd1825e19e9cc9c4965a13fe0f`; draft PR #76 remains open; open issues #34, #58,
  #67 and #82; pre-release `v3.3.0-rc.4` unchanged. PR #81 adds no service registration, no
  coordinator/BLE write path and no automatic sync call site.
- Issue #58 fix (statisch belegt + lokal getestet, **not yet released**, no live hardware
  verification): a 5-byte `55 30` answer with valid header is now recognised as an **undecoded**
  status answer. Setup and read-only checks complete without failing on `Unexpected battery
  response length: 5 bytes`; random factor, battery and cloud payload stay `None`, so unlock
  remains unsupported/fail-closed. `validate_random_factor_data` deliberately rejects the
  5-byte frame. The standalone protocol helper in `tools/welock_protocol.py` mirrors the parser.
- Issue #82 owner report (2026-12-31/2027-01-02 issue readback): a Touch41 (Fingerprint) with
  cloud model `TOUHCEBL41` on integration 3.1.0 fails unlock with `undecoded status response
  (issue #34)`; setup, discovery and reachability work. No raw frames or identifiers were shared.
  The model is now registered fail-closed (no verified status layout, no battery index, no
  challenge, unlock unsupported, no cache); no unlock support is inferred.
- Model registry note: PR #81 already added fail-closed entries for `SBR00PRO09` and `TouchEBL41`;
  the 5-byte parser fix above is what lets `SBR00PRO09` pass setup without guessing fields.

## 2. Model and protocol evidence

| Model / issue | Observed layout | Supported integration behavior | Unlock state | Evidence level | Open question |
|---|---|---|---|---|---|
| `SECBREBL01` | 4-byte `55 30 rr bb` (challenge byte 2, battery byte 3) | setup, battery, cloud unlock, optional learned offline cache | enabled | hardware-verified on owner's lock (live verifiziert on reference device) | none for the documented path |
| `TOUCAEBL51` (#34) | 19-byte `55 30 ...`; battery from byte 2; observed 5-byte `55 44 00 <varying> <varying>` reply family | read-only setup and battery reading; unknown `55 44` shape recognized and rejected fail-closed | **disabled fail-closed**; no visible experimental opt-in; stale stored `true` data enables nothing; no local cache | battery byte 2 matched cloud values 60 %/86 % (owner-observed); setup/battery supported (static + tests); unlock semantics **unbelegt** | challenge field and real unlock semantics remain unproven; app-derived 30-byte `55 44` request and 5-byte replies are not decoded |
| `SBR00PRO09` (#58) | 5-byte `55 30 ...` reported with matching header, no raw frames shared | registered fail-closed; the 5-byte answer is recognised as undecoded, setup/read-only passes without guessing battery/challenge; bounded read-only GATT 14 retry exists (max 3 attempts, unlock write never retried) | not supported (fail-closed) | owner report on rc.3; GATT 14 did not recur; byte fields **unbelegt**; parser fix locally tested | rc.4 read-only kit rerun pending to capture shape metadata and partial-capture behavior |
| `TOUHCEBL41` (#82) | Touch41 (Fingerprint); owner reported unlock error on 3.1.0; no raw frames or layout shared | registered fail-closed without status layout, battery index or challenge; setup/read-only requires a recognised status answer | not supported (fail-closed) | owner report only; layout and unlock semantics **unbelegt** | redacted read-only kit capture needed before any layout or unlock support |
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
| 4 | #82 `TOUHCEBL41` | waiting for owner rerun | Owner runs `python welock_re_kit.py --account <redacted-email> --count 8` from commit `057e82764a677d5b929a8bc23733da69e90a38e2` / `v3.3.0-rc.4` | complete generated `welock-re-result-*.json` as one ```json``` block or issue form | no e-mail/account/device IDs, MAC/Bluetooth addresses, tokens, passwords, HCI/raw dumps, `U1...` payloads |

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
| 5-byte `55 30 ...` recognition (undecoded, fail-closed) and setup continuation | statisch belegt + lokal getestet | `protocol.py`, `ble.py`, `tools/welock_protocol.py`, tests; issue #58 report; not yet released or live-hardware-verified |
| `TOUHCEBL41` registered fail-closed | statisch belegt + lokal getestet | `models.py`, tests; issue #82 owner report only |
| Fail-closed time-sync contracts and runbooks (no live write/service) | statisch belegt + lokal getestet + live verifiziert (CI) | PR #81, `time_sync.py`, `api.py` contracts, tests, merged `ffd5c0f` |
| Schema-3 shape metadata and partial-capture handling | statisch belegt + lokal getestet + live verifiziert (CI) | `tools/welock_re_contract.py`, `tools/welock_re_kit.py`, tests, `v3.3.0-rc.4` CI |
| Release asset hash and manifest version | live verifiziert + locally verified | GitHub release metadata, downloaded ZIP check |
| Repository documentation alignment | statisch belegt + lokal getestet + live verifiziert (CI/readback) | PR #73, main `bf26faf` |
| `TOUCAEBL51` unlock or challenge semantics | **unbelegt** | hardware correlation missing; fail-closed |
| `SBR00PRO09` 5-byte `55 30` byte meanings | **unbelegt** | only length/header owner report; rc.4 capture pending |
| `TOUHCEBL41` status layout and unlock semantics | **unbelegt** | owner report only; no frames or layout shared |
| `TouchEBL41` cloud/BLE time-sync write path | **unbelegt** | no verified write + ack path; manufacturer evidence pending |

## 5. Machine-readable snapshot

```json
{
  "snapshot_date": "2027-01-02",
  "main_commit": "ffd5c0f61618abbd1825e19e9cc9c4965a13fe0f",
  "main_commit_note": "snapshot basis at 2027-01-02 after PR #79 and PR #81 merge",
  "release": {
    "tag": "v3.3.0-rc.4",
    "commit": "057e82764a677d5b929a8bc23733da69e90a38e2",
    "prerelease": true,
    "asset": "welock_ble.zip",
    "asset_bytes": 82139,
    "asset_sha256": "91074382bc46ae621aeb2e4d46fdfb82794e6079c71d473ae4e3c00013f1320b"
  },
  "open_pull_requests": [76],
  "open_issues": [34, 58, 67, 82],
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
      "status": "recognized_undecoded_fail_closed",
      "unlock": "fail_closed",
      "evidence": "owner report rc.3; 5-byte parser fix locally tested; rc.4 rerun pending"
    },
    "TOUCHEBL63": {
      "status": "documented_unverified",
      "unlock": "disabled",
      "evidence": "external protocol notes; not hardware-verified here"
    },
    "TOUHCEBL41": {
      "status": "needs_more_data",
      "unlock": "fail_closed",
      "evidence": "owner report only; status layout not verified"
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
    },
    {
      "issue": 82,
      "action": "owner read-only kit rerun on 057e827 with --count 8",
      "return": "redacted welock-re-result JSON",
      "privacy": "no identifiers, MACs, tokens, raw frames or U1 payloads"
    }
  ]
}
```
