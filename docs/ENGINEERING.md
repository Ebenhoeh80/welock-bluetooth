# Engineering notes: architecture, failure modes, measurements, quality gates

Deutsche Fassung: [ENGINEERING.de.md](ENGINEERING.de.md).

This page records how the integration works, where its time goes, what can fail and how it
recovers, what is checked automatically, and which options were rejected and why. Numbers are
measured, with date and method; where something was not measured, it says so.
Last updated: 2026-12-15 (version 3.3.0-rc.2, release-prep draft). The measurement table retains the historical 2026-11-23 snapshot explicitly.
Documentation index: [architecture](ARCHITECTURE.md) · [API](API.md) · [operations](OPERATIONS.md) · [protocol](PROTOCOL.md).

## Cloud access record classification evidence

Static inspection of the existing Blutter output for ARM64 `libapp.so`, SHA-256
`32f26edb675bd0c7e70d5cdd4d5f4513d97a67e92cf1b26b471cf62e9bf3a106`:
`OpenRecordModel.fromJson` reads `operatingState` at `0x83fe8c` and maps value 1
at `0x83fef8` to object `OpenType@b07041`; the object pool names it `FP1`
(`pp+0x11670`), while value 6 maps to `BLE_APP6` (`pp+0x11698`). The app's
record-icon selection also associates the first object with `pv_f_s_btn.svg`.
This supports the **app's** fingerprint classification, not a physical test of
what produced a server record. Previously observed state 1 on a local/knob entry
is compatible with the legacy broad `local` field; it does not independently
prove the physical method. No new cloud or device observation was performed.
The retained Blutter assembly is generated analysis, not original Dart source.
A fresh REA Android inspection could not run because its JADX provider was not
configured; no REA evidence is claimed for this mapping.

## 1. Architecture and data flow

```
 Home Assistant                       integration "welock_ble"                       outside
 ───────────────                        ──────────────────────                     ───────
 lock.unlock  ─────────────►  lock.py ──► coordinator.async_unlock()
 switch / options ─────────►  switch.py   │  _ensure_unlock_possible()  (12 s interval, busy lock)
                                          │  _ble_lock                  (one BLE session at a time)
                                          ▼
                                    ble.async_exchange()  ───────────►  lock (Nordic UART, BLE)
                                     _async_connect → _async_read_status → _async_send_command
                                          │  command_provider(state)
                                          ▼
                              choose_unlock_command()  ──► cache (256 learned commands) ──► offline
                                          └──────────────► api.WeLockApiClient ───────────► cloud (HTTPS)
```

`choose_unlock_command()` learns a cloud answer only while the offline-unlock switch is on;
with the switch off it returns the cloud command without writing to the cache.

- **Coordinator** (`coordinator.py`) is the only place with state: presence/RSSI poll every 60 s (reads
  Home Assistant's Bluetooth cache, no radio traffic), battery read over BLE every 24 h, unlock
  statistics (`stats.py`, last 100 attempts), repair issues (`issues.py`, thresholds in `health.py`).
- **BLE transport** (`ble.py`) is split into small steps: `_Notifications` (what the lock sends back),
  `_note_advertisement`, `_async_connect` (retry helper, counts attempts), `_async_read_status`,
  `_async_send_command`, `_async_teardown`. The connection is closed in the background after a
  completed unlock (`teardown_runner`), so the service call returns earlier.
- **Cloud** (`api.py`): every call logs in, sends one request and drops the token (single use; a login
  ends other sessions of the account). MD5 in `md5_hex` is part of the cloud protocol (signature and a
  client identifier), not a security choice.
- **Storage:** command table and statistics use Home Assistant's versioned `Store`.

## 2. Concurrency and lifecycle

- All BLE access to one lock is serialised by `_ble_lock`; an unlock while it is held is refused
  (`lock_busy`), a second unlock within 12 s is refused (`unlock_too_soon`, the knob stays engaged for
  about 10 s).
- The background teardown keeps `_ble_lock` until the connection is closed (about 2 to 2.7 s) and then
  adds the teardown time to the already recorded attempt.
- Unloading waits (up to 10 s) for connections that are still closing (`async_shutdown`).

## 3. Failure modes and recovery

| Failure | Effect | Recovery / mitigation |
|---|---|---|
| Lock out of Bluetooth range | unlock refused with a clear message | entity unavailable; repair issue after 6 h |
| Slow or failed connection | unlock fails or takes long | up to 3 attempts in the retry helper; connection-quality sensor and repair issue |
| Cloud unreachable | no new command | with offline unlock and a stored command the cloud is not needed |
| Wrong/changed password | `InvalidAuth` | re-authentication flow starts |
| Stored command fails while being written | could fail again | the command is dropped, the next attempt asks the cloud |
| Exchange returns no status (internal) | possible uninitialised variable (found by CodeQL) | now handled explicitly as a failed attempt |
| Damaged storage | wrong numbers | tolerant loading ignores damaged parts, including a `commands` value of the wrong shape |
| Bluetooth disconnect never returns | the single per-lock slot stays reserved, later unlocks are refused | `TEARDOWN_TIMEOUT` bounds `stop_notify()` and `disconnect()` to 5 s each |
| Background teardown cannot be scheduled | connection stays open and the slot stays busy | the handoff flag is set only after scheduling; on failure the connection is closed and the lock released here |

## 4. Where the time goes (measured)

Method: the integration records phase times for every unlock; ten consecutive unlocks on the real
lock (ASUS USB-BT500 adapter, RSSI about -66 to -76 dBm) were read on 2026-11-20.

| Phase | Result |
|---|---|
| Bluetooth connection | 2.9 to 32.2 s, median 11 s (more than 95 % of the total) |
| Status request and answer | 53 to 196 ms |
| Cloud command (login and request) | 218 ms; none on the offline path |
| Wait for the lock's confirmation | about 500 ms (493 to 657 ms) on 9 of 10, 1.2 s once |
| Teardown (background, not part of the call) | 1.8 to 2.7 s |
| Software of the integration, test with a fake lock | median 0.8 ms (budget test `test_the_software_part_of_an_unlock_stays_small`, limit 250 ms) |

The connection time does not follow the age of the lock's last advertisement (6.9 s at 1.1 s age,
3.3 s at 26 s age): the radio path decides, not the strategy of the integration. Reaching an unlock
time of about 2 s therefore needs a shorter radio path (an ESP32 Bluetooth proxy close to the lock) or
a standing connection, not different code.

## 5. Quality gates

The gate results below are intentionally dated. The rows marked 2026-11-23 are historical measurements and must not be interpreted as the current 3.3.0-rc.1 result.

The gates below are enforced in CI unless a row says *manual*; manual rows are measurements, not
blocking checks.

| Judge | Gate | Historical result 2026-11-23 |
|---|---|---|
| Ruff (E, W, F, I, B, C4, UP) | no findings | pass; extended rules (SIM, RET, PL, C901, ANN) are *manual* and not configured in `pyproject.toml` (201 findings with the current tool version, deliberately not enabled) |
| black | formatting (the CI and `RELEASING.md` use black; `ruff format` would change 3 further files) | pass |
| MyPy with the real Home Assistant types | no errors | pass (19 source files checked) |
| pytest, unit tests (Python 3.10 to 3.13) | all pass | 131 passed, 1 deselected (live test, `-m "not live"`) |
| pytest in a real Home Assistant core | all pass | 87 passed |
| Coverage (both suites combined) | at least 95 % | 98.46 % |
| hassfest | valid manifest, strings, quality scale | pass |
| xenon | absolute B, modules A, average A | pass |
| CodeQL (security-and-quality) | no new alerts | pass; one rule switched off for the MD5 protocol hashing (`.github/codeql/codeql-config.yml`) |
| Diagnostics | the whole JSON contains no account, title, lock number, address, command | pass (test searches every identifier) |
| Supply chain (CI) | `contents: read`, actions pinned to SHAs, test package pinned | pass; hassfest and hacs/action deliberately stay on their documented references |

### Current local verification 2026-12-14

- Unit tests: `212 passed`, `1 deselected`, `42 subtests passed`.
- Home Assistant tests: `119 passed` in the Python 3.14 environment.
- Ruff: pass.
- Black: pass.
- Xenon: pass.

These numbers are the exact local run for this documentation update; CI coverage and real-device unlock evidence remain separate.
| Home Assistant Quality Scale | `quality_scale.yaml` | Gold; only Platinum `strict-typing` open |

Not run: SonarQube, Semgrep (not available on the development machine), py-spy and Scalene (the
numbers above come from the integration's own phase times and a benchmark with a fake lock).

## 6. Decisions and rejected options

- **Cloud login in parallel with the Bluetooth connection** rejected: the cloud step is 218 ms of
  about 11 s; the gain is below 2 %.
- **Reporting success before the lock's confirmation** not done yet: it would save about 0.5 s (5 %) but
  changes the recording of the attempt on the safety-relevant path; it needs a test at the lock first.
- **Standing Bluetooth connection / connect on arrival** not done: battery drain and untestable without
  the lock; remains a strategic option.
- **Identity of the entry = Bluetooth address of the module** (kept). Home Assistant's Bluetooth discovery
  reports exactly this address, and the address of a lock module is fixed (unlike an IP address). Using the lock
  number instead would rebuild discovery and the unlock path for a case that hardly happens (a replaced module)
  and carries the risk of losing entities of a safety-relevant device. The title shows the lock number in
  parentheses (`WeLock (22231059)`); the module name (`WeLockFMHAE`) is only what the cloud needs to unlock.
- **Voluptuous to probatio:** Home Assistant's type hints already name another schema library; mypy
  reports it for three modules (`pyproject.toml`, documented override). Watch Home Assistant release notes.

## 7. Open items and evidence boundaries

- Platinum rule `strict-typing` remains open.
- **TOUCAEBL51:** setup and battery reading (byte 2 of the 19-byte `55 30` answer) are supported; unlock stays disabled fail-closed, no current model exposes an experimental opt-in, and no hardware unlock is confirmed.
- **TOUCAEBL51 challenge decoding:** a cross-capture result does not establish a unique challenge field. Additional independent capture pairs are needed before an unlock implementation is reconsidered.
- **TOUCAEBL51 confirmation:** an ATT write or 5-byte notification does not prove mechanical unlock or a safe replay format.
- **Real-device release validation:** every hardware-touching change must be checked at an owned lock before an unlock claim is made.
- **Standing connection:** not implemented; battery, slot lifetime and failure behavior remain unmeasured.

Historical field measurements remain:

- 2.5.0-rc.1 was tested on the owner's lock on 2026-11-20 and released as 2.5.0.
- 2.6.1 had to be distinguished from later 3.x changes; it must not be cited as a current quality gate or hardware-evidence result.

## 8. Verification environment and state semantics (reviewed 2027-01-02)

- **Local unit run on Windows 2027-01-02:** `tests` suite passed (one live smoke test skipped); Ruff, Black and mypy (WSL HA environment) passed. This is a `lokal getestet` result for unit/static layers only, not a hardware or Home Assistant runtime result.
- **Home Assistant Core run in WSL Debian:** the `tests_ha` suite ran in the Linux HA environment and passed, including the model gate, BLE exchange and service tests. Linux is required because Home Assistant imports `fcntl`; a Windows-only run cannot substitute for this gate.
- **Published state (2027-01-02 readback):** latest stable release `v3.1.0`; newest pre-release `v3.3.0-rc.4` at `057e827`; `main` carries post-rc.4 fixes under Unreleased. No tag or release was created for the Unreleased changes.
- **State semantics:** the Home Assistant lock state is an assumed state after a successful cloud call and BLE exchange. It does not prove that the cylinder mechanically unlocked. Automation documentation must keep "displayed as unlocked" separate from "physically confirmed".
- **Fail-closed models:** `TOUCAEBL51` (setup/battery supported), `SBR00PRO09` (5-byte status recognised undecoded), `TOUHCEBL41` and `TouchEBL41` do not expose unlock; no model exposes an experimental unlock opt-in. Unknown status layouts never trigger a cloud or BLE unlock write.
- **Diagnostics:** the allowlist excludes account identity, Bluetooth address, device number, title, token fields and learned commands. New coordinator fields require the allowlist test to be extended before they are exported.
- **Bilingual documentation:** `SUPPORT.md`/`SUPPORT.de.md`, `docs/README.md`/`README.de.md` and the API reference are checked by the manifest test pair so links cannot drift silently.
