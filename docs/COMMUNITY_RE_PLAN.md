# Community reverse-engineering plan, strategy and solution

German version: [COMMUNITY_RE_PLAN.de.md](COMMUNITY_RE_PLAN.de.md).
For the step-by-step contributor instructions see [COMMUNITY_RE_PLAYBOOK.md](COMMUNITY_RE_PLAYBOOK.md).
Current model evidence and open-issue priorities: [EVIDENCE.md](EVIDENCE.md).
Status: `VERIFIED` (static + local tests), 2027-01-01. **No live hardware verification** of the
collector or of the extended challenge probe is claimed.

## 1. Objective and division of work

WeLock sells many lock models and firmware variants. A single maintainer cannot physically own
and probe every one. The goal is therefore an explicit division of work:

- **Lock owners** run read-only analysis on **their own** lock, **their own** account and **their
  own** computer. They use pinned scripts, a fixed result contract and a local verifier. They do
  not need to understand the integration internals.
- **The maintainer** reviews machine-checked, redacted results, reproduces the classification from
  the observations, integrates only verified status/battery mappings in small additive changes with
  regression tests, and decides whether hardware-correlated unlock support is possible at all.

No owner is asked to send passwords, tokens, account identifiers, Bluetooth addresses, raw HCI
logs or unlock commands. No owner is asked to run an unlock or cloud unlock-command request for
this kit.

## 2. Strategy: four gates instead of guesswork

| Gate | What it establishes | Who does it | Tool / artifact |
|---|---|---|---|
| G1 Read-only capture | GATT layout, status reply shapes, cloud battery/model | Owner | `tools/welock_re_kit.py`, `docs/COMMUNITY_RE_PLAYBOOK.md` |
| G2 Local contract + redaction | Schema-valid, secret-free result with recomputed verdict | Owner's computer | `tools/welock_re_contract.py`, `welock_re_kit.py --analyze` |
| G3 Maintainer triage | GET-only inbox check, field-name-only status lines | Maintainer | `tools/welock_analysis_inbox.py`, `.github/ISSUE_TEMPLATE/community-re-result.yml` |
| G4 Integration | Additive code, regression test, CI, release gate | Maintainer | `tests/`, `tests_ha/`, `docs/ENGINEERING.md` |

The verdict produced by G2 is **recomputed** by the contract validator from the observations.
A submitter cannot certify unlock behaviour by editing the JSON: `verdict_for()` derives the
status from frame layout, NUS UUIDs and cloud-battery consistency and always sets
`challenge_field_verified` and `unlock_verified` to `false`.

## 3. Evidence tiers for lock support

| Tier | Meaning | Required evidence | Integration policy |
|---|---|---|---|
| **S0 — status/battery ready** | Standard NUS UUIDs, >=2 identical `55 30` 4-byte reply layouts, battery byte matches the cloud value | G1 + G2 + G3, `READY_FOR_STATUS_SUPPORT` | Small additive model/parser mapping + regression test. No unlock change. |
| **S1 - experimental extended status** | `55 30` 19-byte reply family, byte 2 matches cloud battery; schema 3 also accepts at most 1 percentage point difference when at least two consistent 19-byte responses share byte 2 and no unknown `55 30` shape is present | G1 + G2 + G3, `EXPERIMENTAL_19B_FALLBACK` | Read-only setup/battery with a documented evidence note; unlock stays fail-closed. Current TOUCAEBL51 exposes no experimental unlock opt-in (issue #34). |
| **S2 — unknown / variant status** | 5-byte `55 44 00 ...` family, timeouts, nonstandard GATT or mixed layouts | G1 + G2 + G3, `NEEDS_MORE_DATA` | Recognise explicitly and stop before cloud/unlock; no payload invention. |
| **U — unlock** | Mechanical unlock correlated with a model-specific command source | Separate paired official-app + hardware capture, mechanical check, maintainer review | Never inferred from a status capture; no public unlock payloads or challenge guesses. |

This separation is deliberate: a status-frame classification is **not** proof of an unlock
command, challenge offset or local command table.

## 4. Tool map and safety boundaries

The repository already contains a large tool suite; the kit reuses its proven parts instead of
duplicating them:

- **Reused as-is (read-only status intake):** `tools/welock_owner_analysis.py` (disclaimer,
  `ReadOnlyLock`, `SECRET_PATTERNS`, atomic non-overwriting `write_document`),
  `tools/welock_protocol.py` (`BATTERY_REQUEST`, `STATUS_REQUEST`, NUS UUIDs),
  read-only cloud endpoints in `tools/welock_cloud_login.py` (`DEVICES_PATH`).
- **New in this kit:** `tools/welock_re_kit.py` (GATT inventory, `55 30`/optional `55 44`
  capture, capture outcome, shape clustering, preview, `--analyze`), `tools/welock_re_contract.py`
  (schema 3, schema 2 legacy validation, recomputed verdict, redaction recheck).
- **Extended additively:** `tools/welock_analysis_inbox.py` accepts schema 1
  (`welock_owner_analysis`), schema 2 and schema 3 (`welock_re_kit`) issues with GET-only
  `gh api`. `tools/welock_challenge_probe.py` accepts 4-40 byte status frames starting with
  `55 30` or `55 44`; it still sends nothing to the lock and asks the cloud unlock-command
  endpoint for candidate fields (up to 112 requests for a 40-byte frame).
- **New form:** `.github/ISSUE_TEMPLATE/community-re-result.yml`.

Hard safety rules in code, not just in prose:

1. `ReadOnlyReLock.write()` accepts **only** `BATTERY_REQUEST` (`55 30` + 13 zero bytes) and
   `STATUS_REQUEST` (`55 44` + 28 zero bytes) on `WRITE_UUID`. Every other payload, including any
   `U1...` command, raises `PermissionError`.
2. The kit never imports or calls `request_unlock_command()` or any cloud unlock endpoint.
3. There is no `--yes` switch and no non-interactive save. The exact phrase
   `I UNDERSTAND AND ACCEPT` and a separate `yes` before saving are required.
4. Frames of unknown length are never stored as raw hex. Schema 3 records only privacy-safe
   shape metadata: `header_match` (whether the frame starts with the request header) and
   `position_matches` (positions equal to the first frame of the same request/length group).
   Shapes report `constant_positions`, `varying_positions` and `header_match_count`; no byte
   values or cross-position equality are derivable. Frames longer than 64 bytes keep length and
   count only. Known lengths (0, 4, 19 bytes) follow the existing owner-analysis policy.
   `capture` records `completed`, `stop_reason`, `stopped_request`, `stopped_step` and
   `notify_stop_error`, so interrupted partial captures stay explicit and schema-valid.
   In schema 3 with kit `tool_version "3"`, the 19-byte battery check allows a difference of at
   most 1 percentage point only when at least two consistent 19-byte responses agree on byte 2
   and no unknown `55 30` shape is present; the 4-byte path, schema 2 and existing schema 3
   `tool_version "2"` files remain exact.
5. `save_checked()` rejects the document if `find_secrets()` finds a Bluetooth address, e-mail,
   `U1...` command or known owner identifier, or if the contract validator finds any problem.

## 5. Roadmap

### Phase 1 — Publish the kit (this change)
- [x] Contract schema 2 with recomputed verdict and strict redaction.
- [x] Read-only collector + offline `--analyze` verifier.
- [x] Additive maintainer inbox support for schema 2.
- [x] Bilingual plan, playbook, issue form and index links.
- [x] Regression tests for contract, collector gate, redaction and inbox.
- [x] PR review, CI green, merge to `main` (#70, #71).

### Phase 2 — First real owner results (schema 3)
- Owners of open hardware-blocked issues (#34 TOUCAEBL51, #58 SBR00PRO09, #67 TouchEBL41) run
  the kit on their own devices and submit the redacted JSON via the new form.
- Issue #58 reported a 5-byte `55 30` answer whose byte positions were previously lost; issue
  #34 reported a write interruption after partial `55 30` frames. Schema 3 keeps header match,
  constant/varying positions and the capture outcome for exactly these cases; the challenge probe
  can now test 4-40 byte `55 30`/`55 44` frames.
- Maintainer runs `welock_analysis_inbox.py` and records `READY_FOR_STATUS_SUPPORT` /
  `EXPERIMENTAL_19B_FALLBACK` / `NEEDS_MORE_DATA` per issue, with evidence level.
- Zero new unlock claims without paired hardware + app evidence.

### Phase 3 — Additive integration per verified model
- For `READY_FOR_STATUS_SUPPORT`: add the model to status/battery support with a unit test based
  on the redacted frame shape and a documented evidence note (date, model, verdict).
- For `EXPERIMENTAL_19B_FALLBACK`: keep the fail-closed boundary (no visible unlock opt-in);
  do not widen the offline command table until challenge semantics are independently proven.
- For `NEEDS_MORE_DATA`: publish precise next read-only collection steps; never guess a payload.

### Phase 4 — Continuous quality gate
- Every new model mapping must keep existing entity/device/unique-ID paths, add a regression test,
  and pass Ruff, Black, pytest, HA tests, Hassfest, HACS and secret/redaction checks.
- No stable release tag without the four-perspective review (integration, live/HA maturity,
  security/API, overall picture) and explicit live evidence.

## 6. Known limits and non-goals

- **Not live-verified:** the collector has unit tests with fake BLE/cloud clients only. Real
  hardware captures are expected from owners in Phase 2.
- **No claim about app-side protocols:** the kit does not reconstruct HCI snoops, cloud keys,
  reset/activation opcodes or unlock payloads.
- **Existing tool risks remain out of scope:** `welock_unlock.py`, `welock_offline_oracle.py`,
  `welock_challenge_probe.py` and other legacy research tools can send writes or many cloud
  unlock-command requests (the extended challenge probe issues up to 112 cloud requests per
  40-byte frame and capture, can end the app session and never sends to the lock). Owners
  following this playbook never need to run them. Narrowing those legacy gates is a separate task.
- **No access to third-party devices or accounts:** running the kit against someone else's lock
  is out of scope and prohibited by the disclaimer and issue confirmations.

## 7. Related documents

- [Community playbook](COMMUNITY_RE_PLAYBOOK.md) · [Deutsch](COMMUNITY_RE_PLAYBOOK.de.md)
- [Owner analysis](OWNER_ANALYSIS.md) (previous minimal 5-frame path, still supported)
- [Protocol](PROTOCOL.md) · [Engineering](ENGINEERING.md) · [Operations](OPERATIONS.md)
- [Diagnostic tools](../tools/README.md) · [Security policy](../SECURITY.md)
