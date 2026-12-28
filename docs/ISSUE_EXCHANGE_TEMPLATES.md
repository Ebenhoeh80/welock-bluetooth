# Issue Exchange Templates (Redacted Drafts)

German version: [ISSUE_EXCHANGE_TEMPLATES.de.md](ISSUE_EXCHANGE_TEMPLATES.de.md).

These are **draft texts only**. Nothing here is posted automatically. Before posting any comment in
#34, #58 or #67, verify the live issue/PR state and branch/release state, then perform a live
post-readback after publishing. Each draft contains at most one next read-only action for the
owner: one pinned commit/release, one command (where applicable), one return form and one privacy
boundary. None of the drafts requests an unlock write, a time-sync write or raw frame bytes.

Evidence labels used: **VERIFIED** (repository/release/CI state inspected directly), **UNKNOWN**
(hardware or protocol semantics not proven; fail-closed).

## Issue #34 - TOUCAEBL51 (v3.3.0-rc.4 / 057e827, `--count 8`)

Missing protocol information to resolve: the challenge field/offset of the 19-byte `55 30` frame,
the meaning of the 5-byte `55 44` reply family, and the real unlock/ACK echo or suffix semantics.
The model remains fail-closed; setup and byte-2 battery reading stay supported; the full-frame
`randomFactorData` correlation remains a separate research-tool path.

Draft comment (English):

```markdown
**VERIFIED:** `v3.3.0-rc.4` (`057e827`) is published with the read-only kit schema 3
(privacy-safe shape metadata, partial-capture preservation, no raw unknown bytes).
**UNKNOWN:** TOUCAEBL51 unlock, challenge and `55 44` reply semantics; the model remains
fail-closed with setup and byte-2 battery only.

One next read-only step is open:

1. Use commit `057e82764a677d5b929a8bc23733da69e90a38e2` (`v3.3.0-rc.4`).
2. Run exactly: `python welock_re_kit.py --account <your-account-email> --count 8`
3. Return the complete generated `welock-re-result-*.json` as one JSON code block.

Privacy boundary: no e-mail/account/device IDs, MAC/Bluetooth addresses, tokens, passwords,
HCI/raw dumps, `U1...` payloads or raw unknown frame bytes. The kit sends only the known
read-only `55 30` (optional `55 44`) status requests, never an unlock. A status shape is not
proof of unlock or challenge semantics.
```

## Issue #58 - SBR00PRO09 (5-byte `55 30`, schema 3, `--count 8`)

Missing protocol information to resolve: the byte meanings of the reported 5-byte `55 30` frame
(stable length/header match, constant vs varying positions across repeated reads); the byte
layout is not decoded and no raw frames were shared.

Draft comment (English):

```markdown
**VERIFIED:** `v3.3.0-rc.4` (`057e827`) includes kit schema 3, which classifies unknown layouts
by length, header match and constant/varying byte positions and preserves partial captures.
**UNKNOWN:** the byte meanings of the 5-byte `55 30` reply for SBR00PRO09; the model remains
fail-closed.

One next read-only step is open:

1. Use commit `057e82764a677d5b929a8bc23733da69e90a38e2` (`v3.3.0-rc.4`).
2. Run exactly: `python welock_re_kit.py --account <your-account-email> --count 8`
3. Return the complete generated `welock-re-result-*.json` as one JSON code block.

Privacy boundary: no e-mail/account/device IDs, MAC/Bluetooth addresses, tokens, passwords,
HCI/raw dumps, `U1...` payloads or raw unknown frame bytes. The kit sends only read-only status
requests and never unlocks. The result shows whether the 5-byte `55 30` shape is stable and
whether a capture was partial; it does not establish battery/challenge offsets or unlock.
```

## Issue #67 - TouchEBL41 (time sync without WiFiBox)

Missing protocol information to resolve: whether TouchEBL41 supports time sync without a WiFiBox
at all and, if so, the documented transport/method (BLE write plus ACK shape or a cloud endpoint),
including required authentication. The cloud `DeviceSyncTime` endpoint answered HTTP 404 / API
error 10202; no BLE time-sync write/ack path is verified in this integration, and no write is
implemented.

Draft comment (English):

```markdown
**UNKNOWN:** TouchEBL41 time sync without a WiFiBox. No verified BLE time-sync write/ack path or
cloud method is known here; `DeviceSyncTime` answered HTTP 404 / API error 10202, and the
integration implements no time-sync write.

One next read-only step is open: share a short plain-text summary/excerpt of the sanitized
manufacturer/support answer stating whether TouchEBL41 supports time sync without a WiFiBox and,
if yes, which method/transport (BLE command/ack shape or cloud endpoint) is documented.

Privacy boundary: no tokens, account/device IDs, MAC/Bluetooth addresses, raw payloads or HCI
dumps. No unlock or time-sync write is requested from you.
```
