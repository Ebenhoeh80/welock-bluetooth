# Lessons Learned and Time-Sync Implementation Ledger

## Scope and evidence rule

This document separates **observed**, **static**, **local-test**, **live**, and **unknown** facts.
Static APK and repository findings do not prove runtime behavior. Live BLE/cloud/hardware behavior
requires paired device evidence.

## Objective

Build explicit, fail-closed time synchronization for the WeLock Home Assistant integration without
regressing unlock, battery, access-log, offline-cache or Community RE features.

## Findings

### APK

- APK: `WeLock_4.5.8_APKPure.apk`
- SHA-256: `7B33794FC795C6C82491E564F43C4EF3F413D87DCF5AF6BAA17E8A966717A11D`
- Package: `cn.sixpower.wlock`
- Version: `4.5.8`
- APK signing: V1+V2; source stamp absent; signer declaration and V2 digest are internally consistent.
- Flutter: arm64-v8a and armeabi-v7a, Dart 3.7.2.
- REA/JADX 0.7.1 loaded 8026 classes.

### Static time-sync protocol

- V1 cloud endpoint: `/Command/DeviceSyncTime`
- V2 cloud endpoint: `/Command/DeviceSyncTimeV2`
- App fields: `deviceNumber`, `deviceName`, `randomFactor`, `battery`, `timeOffset`, `time`; optional `randomFactorData`.
- `PcbInfo` yields company tag, product type, HV and SV.
- Company `0x4147` maps to `AG`.
- Product type 24 (`SECBR`) is not in `NO_CK` and uses V2.
- Product types 12, 20, 22, 30, 31, 35 and 37 are excluded.
- The app rejects product types 1, 3, 8 and 9 through a special SV mask only; this is not the same as NO_CK exclusion.
- The app sync command is read as a hex response and written over BLE.
- A strict 55 39 ACK means app success at the model code level only when paired with independent device/clock confirmation.

### Repository state

- `main` previously did not contain the full time-sync implementation.
- A historical feature branch contained a broad implementation, but it mixed Cloud Assist, Unlock, Trace and time-sync work.
- The port is incremental to reduce merge and capability risk.
- `SECBREBL01` is the only model that may be considered for a reviewed time-sync capability after live hardware verification.
- `TouchEBL41`, `TOUCAEBL51`, `TOUCHEBL63`, `SBR00PRO09` remain fail-closed until model-specific evidence exists.

## Implemented on this branch

- Pure DST/IANA time calculation helpers.
- Fresh manufacturer/PcbInfo parsing helpers.
- NO_CK and V1/V2 product-type selection.
- Strict cloud form construction.
- Strict 1–40-byte time-sync command response parsing.
- Mocked V1/V2 API I/O contract without live writes.
- Redacted `TimeSyncReport` and four-state result contract.
- Redacted dry-run service plan that never enables live write.
- Fail-closed model capability fields.
- Separate confirmed/unconfirmed/unknown/failed constants.

## OpenAPI credential distinction

Issue #67 clarifies that official WELOCK OpenAPI credentials (appID/secret) are distinct from
WiFiBox/mobile-app credentials. The repository has no official OpenAPI credential and must not
request, store or publish appID/secret values. All third-party integration work must remain
credential-free until the owner supplies a public, documented contract and redacted evidence.

## Explicit non-goals

- No automatic time sync.
- No hidden retry or backoff.
- No live cloud request in the pure tests.
- No BLE write in the pure tests.
- No unlock command or challenge payload activation.
- No claim that `55 39` proves the clock mechanically changed.
- No claim that the server endpoint or BLE command worked on a live lock.

## Lessons learned

1. **Branch claims are not evidence of merge state.** Commit names and branch names must be checked against `main` and live GitHub state.
2. **Broad historic diffs create high merge risk.** Port only additive units and retain independent features.
3. **A status/ACK frame is not a mechanical readback.** Keep operation status separate from independent clock/lock confirmation.
4. **APK static strings and symbols are not runtime proof.** They support contract design only.
5. **JADX is a static provider; JDK availability is the provider prerequisite.** Runtime tools require separate approval and readback.
6. **Community evidence must stay redacted.** No account, MAC, identifier, raw payload or unlock command belongs in public issues.
7. **Model enablement must be fail-closed.** A model name alone is not enough; it needs challenge, BLE transport, expected product type and live verification.

## Remaining blockers

- Live hardware test on `SECBREBL01` or another documented model.
- Independent manufacturer-data capture.
- Confirmed BLE write/chunks and notification sequence.
- Independent clock readback or mechanical confirmation.
- TouchEBL41 owner technical evidence, including the distinction between official OpenAPI credentials and internal mobile/WiFiBox credentials.
- SBR00PRO09 5-byte status layout evidence.
- TOUCAEBL51 challenge/ACK verification.
- TOUCHEBL63 hardware/ACK verification.

## Verification

- Pure time-sync tests: passing.
- Time-sync API/mock and redacted-report tests: passing.
- Ruff and Black: passing for changed pure modules.
- Dry-run plan: tested and live-write-disabled.
- Full Home Assistant runtime suite: not yet run on this partial port.
- Live Cloud/BLE/HAOS: not performed.

## Next plan

1. Add API I/O method for V1/V2 requests only; no write.
2. Add BLE write/ACK result state only after API contract tests pass.
3. Add the explicit Home Assistant admin service.
4. Add diagnostics and translations.
5. Add full unit/HA tests.
6. Run live read-only and, only with matching evidence, explicit time-sync write.
