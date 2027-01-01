# WELock Authentication Comparison

## Scope and evidence

This comparison documents only the current repository implementation and the owner-confirmed distinction
between the mobile/internal username/password API and separately issued official WELOCK OpenAPI appID/secret credentials.
Credential values are never included here. Credentials remain outside source code, Git, logs and public documentation.

Evidence status:

- **statisch belegt:** current username/password login implementation and repository endpoints.
- **owner supplied:** official appID/secret credentials are privately held by the owner and kept outside this repository.
- **lokal getestet:** contract and redaction tests for the integration.
- **live verifiziert:** no official OpenAPI account/session was called for this document.
- **unbelegt:** official OpenAPI endpoint field contract, signature/auth flow and TouchEBL41 BLE behavior.

## Executive recommendation

**Keep username/password as the compatibility fallback during migration. Add official OpenAPI appID/secret as a
separate, optional, documented integration path only after a read-only contract proof and a live owner test.**

Do not replace the current login globally without a rollback path. The username/password path is known to the
integration and already supports device discovery and the reference unlock path. The official OpenAPI path is
newer but lacks locally verified endpoint, signature, rate-limit and TouchEBL41 response semantics.

## Detailed comparison

| Kriterium | Aktueller Zugang: Username/Password + internes API | Alternative: Official WELOCK OpenAPI mit appID/secret | Bewertung |
|---|---|---|---|
| Hauptbasis | `https://clientapi.welock.com.cn/api` | Separat ausgestellte official WELOCK OpenAPI | OpenAPI klarer Herstellervertrag, User/Password-Pfad etablierter Integrationsstand |
| Credentials | Account email, Password; stored in HA config entry | appID, secret from private owner credential store | appID/secret avoids password reuse, but secret handling is more security-sensitive |
| Repository storage | Password as config entry; token process-local only | appID/secret must be stored as secrets outside source/public issue; HA Secret/secret flow required | **Recommended:** HA credential storage and diagnostics redaction |
| Login mechanism | POST `/Account/token/welock`, form fields, app-like headers/signature | Official OpenAPI authentication contract unknown until verified | Username/password is statically mapped; OpenAPI auth is unknown |
| Session effect | Login explicitly may end other app sessions | Expected isolated API credential/session behavior; not locally verified | OpenAPI likely better, but no live proof |
| Access token | `_access_token` process-local, dropped after operation | Official token format/TTL/refresh unknown | OpenAPI needs explicit TTL/refresh/401/403 tests |
| Account gate | Account serialized in process, separate per event loop | Official OpenAPI app scope and account mapping unknown | Existing gate stays useful for username/password; OpenAPI needs independent contract |
| Device discovery | `/Device/GetDevices` implemented | Official OpenAPI device endpoint unknown | Keep existing until official contract is proven |
| Unlock command | `/Command/UnLock` implemented for verified 4-byte model | Official endpoint/format unknown | Do not switch unlock path until live verified |
| Time sync V1 | `/Command/DeviceSyncTime` statically documented | No verified official contract/field mapping | Username/password branch has partial static support; official route needs live proof |
| Time sync V2 | `/Command/DeviceSyncTimeV2` statically documented | No verified official contract/field mapping | Partial static support, no live write proof |
| TouchEBL41 | No live BLE layout/write/ACK/clock readback | Owner has officially assigned appID/secret and reports own successful implementation | Potentially best route, but no safe integration contract yet |
| Credential rotation | Password change requires reauth | appID/secret rotation should be independent of account password | OpenAPI is operationally better for key rotation |
| Password leakage scope | Full account password in config entry and login form | App secret authenticates API app, not account password | OpenAPI has lower password-reuse exposure |
| Secret compromise impact | Account password + all account sessions | appID/secret scoped by manufacturer policy, unknown until contract | OpenAPI should be lower risk if permissions are narrow, but unverified |
| App/session compatibility | Ends app sessions | Presumably no mobile app session disruption; not live-verified | OpenAPI likely better for production |
| Retry behavior | One login per operation; no network retry/backoff | Unknown official API retry/rate-limit policy | No retry until contract is verified |
| Offline unlock | Local command cache remains independent | Official API may coexist, but cache semantics unchanged | No immediate regression; cache stays model-scoped |
| Diagnostics | Account/password/token redacted | appID/secret must be allowlisted and redacted | Both need strict secret redaction tests |
| Public issue safety | Username/email/password never posted | appID/secret/access token never posted | Same fail-closed rule |
| Live evidence | Historical reference lock verification | Owner test exists only as owner report | No stable release until independent clock/ACK/readback evidence |
| Migration cost | Low: current code/tests/docs | Medium/high: auth client, tests, options, reauth, migration, docs | Incremental dual-client migration is safest |

## Security assessment

| Risk | Username/Password | appID/secret | Mitigation |
|---|---|---|---|
| Credential exposure | Account password exposed in HA config storage; diagnostics redacted | app secret exposed in API config; may be narrower but still critical | Use HA secret storage, never source/config/log/public issue |
| Session disruption | Verified repository behavior: login may end app sessions | Unknown/live-unverified | Live contract proof before default switch |
| Authorization scope | Account-wide app login | Scope determined by official WELOCK OpenAPI | Require least privilege and explicit endpoint allowlist |
| Replay | Access token short-lived/process-local | Token or signature format unknown | Contract must define nonce/timestamp/replay handling |
| Rotation | Password rotation plus reauth | app secret rotation independent of user password | Implement separate credential validation/reauth |
| Revocation | Account login invalidation | app/secret revocation unknown | Implement clear invalid-auth mapping and operator guidance |
| Leakage impact | Full account compromise risk | Secret compromise risk scoped by official API | Store outside source, redact diagnostics/logs, rotate on suspicion |
| Code supply risk | One API client and hidden app-like headers | Separate official SDK/protocol dependency or hand-built HTTP client | Prefer official contract and pinned implementation; no SDK secret logging |

## Operational assessment

| Dimension | Username/Password | appID/secret | Recommendation |
|---|---|---|---|
| Setup complexity | Familiar account login | Requires obtaining and protecting appID/secret | Keep password fallback; show OpenAPI as advanced optional path |
| Reauth | Password update on invalid auth | app credential validation + access token refresh | Separate reauth flows |
| Error handling | Existing InvalidAuth/CannotConnect/LockUnavailable mapping | Unknown official error envelopes | Add strict parser and safe error categories only |
| Rate limits | Existing behavior undocumented | Official limits unknown | Start no retry; collect live contract evidence |
| Time sync | V1/V2 statically modelled | Potential owner implementation, live behavior unknown | Use official route only after BLE/ACK/clock proof |
| Unlock | Verified reference-model path exists | Official unlock contract unknown | Never migrate unlock until independent hardware confirmation |
| Diagnostics | Account/MAC/token redaction exists | app secret must enter redaction allowlist | Add redaction regression tests before implementation |

## Migration phases

| Phase | Change | Evidence required | Outcome |
|---|---|---|---|
| 0. Isolation | Create separate OpenAPI client, no fallback switch | Credential names/field contract redacted | No behavior change |
| 1. Read-only proof | Official device/list/endpoints in fake + live owner test | Endpoint, auth, response envelope, token TTL, 401/403 behavior | Read-only dual-client option |
| 2. Time-sync contract | TouchEBL41 official endpoint + response command | Request/response fields, BLE write/chunks/ACK, independent clock readback | One model enabled |
| 3. Additive service | Explicit admin-only manual time sync | Dry-run, confirmed/unconfirmed/unknown/failed states | No auto-sync |
| 4. Unlock evaluation | Official Unlock endpoint only if proven | Challenge, command, write, ACK and mechanical unlock | Separate model gate |
| 5. Default migration | Optional switch/credential migration | stable live evidence, rollback, documentation, reauth | Never forced without green evidence |

## Freezing rules

- Never include appID/secret or access tokens in source, git, issue, PR, logs or diagnostics.
- Keep owner credentials outside source and public documentation; use the project's approved secret path.
- Add separate HA config fields for appID/secret only after official auth contract is verified.
- Do not silently replace username/password; provide explicit selection and rollback.
- Do not enable auto time-sync or scheduled sync until independent clock verification exists.
- Do not enable cloud unlock by endpoint availability alone.
- If official API revokes credentials or returns unknown error state, remain fail-closed and preserve existing path.

## Final rating

| Option | Gold-Standard fit | Security | Stability | Migration risk | Overall |
|---|---|---|---|---|---|
| Username/password | Good current compatibility, live reference path | Medium; account password/session impact | High locally for existing models | Low | **Keep as fallback** |
| Official appID/secret | Better credential separation and manufacturer relationship, if contract is valid | Potentially high if scoped and redacted | Unknown until live proof | Medium/high | **Preferred target after contract proof** |
| Dual-client migration | Highest long-term fit | Highest if credential redaction and fallback are strict | Highest if rollback is preserved | Medium | **Recommended architecture** |

## Bottom line

The username/password route is the reliable compatibility baseline, not automatically the wrong security model.
The official appID/secret route is the better future target for TouchEBL41 and long-term manufacturer support,
but it is not safe to activate merely because credentials exist. Gold standard requires a dual-client migration,
read-only first, live protocol proof second, independent clock/ACK/Unlock readback third, and only then default/Stable promotion.
