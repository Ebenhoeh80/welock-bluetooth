# Issue Exchange Templates (Redacted Drafts)

German version: [ISSUE_EXCHANGE_TEMPLATES.de.md](ISSUE_EXCHANGE_TEMPLATES.de.md).

These are **draft texts and posted-comment records**. Nothing here is posted automatically. Before
posting any comment in #34, #58 or #67, verify the live issue/PR state and branch/release state,
then perform a live post-readback after publishing. Each draft contains at most one next read-only
action for the owner: one pinned commit/release, one command (where applicable), one return form
and one privacy boundary. None of the drafts requests an unlock write, a time-sync write or raw
frame bytes.

Evidence labels used: **VERIFIED** (repository/release/CI state inspected directly), **UNKNOWN**
(hardware or protocol semantics not proven; fail-closed).

## Issue #78 - TOUCAEBL51 (submitted rc.4 schema-3 capture)

A complete read-only capture is now live in issue #78: 8/8 `55 30` notifications, 8×19-byte
`known_19b` frames, standard NUS UUIDs, byte 2 consistently 60 %, cloud battery 61 %, and no
unlock/write. The submitted file is `tool_version "2"`; it retains `NEEDS_MORE_DATA`/`battery_mismatch`
and is not retroactively covered by the PR #77 `tool_version "3"` tolerance.

Posted and live-read-back on 2027-01-01: no rerun is required; the next request is for sanitized
official-app unlock/ACK evidence and independent mechanical confirmation, not another status
capture. Unlock/challenge/ACK semantics remain disabled.

## Issue #34 - TOUCAEBL51 (19-byte `55 30` battery tolerance)

Missing protocol information to resolve: the challenge field/offset of the 19-byte `55 30` frame,
the meaning of the 5-byte `55 44` reply family, and the real unlock/ACK echo or suffix semantics.
The model remains fail-closed; setup and byte-2 battery reading stay supported; the full-frame
`randomFactorData` correlation remains a separate research-tool path. Owner report 2026-12-27:
8 consistent 19-byte `55 30` frames with byte 2 = 60 % and cloud = 61 % previously produced
`NEEDS_MORE_DATA` / `battery_mismatch`; owner offered the redacted schema-3 JSON via the issue form.
PR #77 (`613327b` on `main`) adds the bounded schema-3 tolerance for new `tool_version "3"` captures
(not yet released); existing `tool_version "2"` files keep the exact rule.

Posted comment (English with German `<details>` section, 2027-01-01; live readback verified):

```markdown
**VERIFIED** (repository state, 2027-01-01): `main` now includes PR #77 (`613327bd4122b2d903979c4e660e9dbe0fc29d6d`). For schema-3 `known_19b` captures, the RE-kit contract accepts a difference of at most 1 percentage point between the 19-byte `55 30` byte-2 value and the cloud battery value only when the capture is complete, at least two 19-byte responses share the same byte-2 value, no 4-byte status frame is present and no unknown `55 30` shape is present. Interrupted captures still require more data. Unlock and challenge semantics remain fail-closed.
**UNKNOWN:** whether the 60 % vs 61 % difference comes from rounding, update timing or both; the capture cannot prove the mechanism. The change is on `main`, not yet in a published release. Existing rc.4 schema-3 files use `tool_version "2"` and keep their original exact battery rule, so past verdicts do not change silently; new captures use `tool_version "3"`.

Yes, a bounded ±1 percentage point tolerance is reasonable for consistent repeated 19-byte status reads, because the guardrails keep it from hiding larger errors or unstable frames.

One next read-only action is open:

1. Share the existing redacted schema-3 JSON from your rc.4 capture through the `Community RE Result` issue form (unchanged; no rerun is needed for this step).
2. Return form: the complete generated `welock-re-result-*.json` inside the single JSON code block of that form.
3. Privacy boundary: no e-mail/account/device IDs, MAC/Bluetooth addresses, tokens, passwords, HCI/raw dumps, `U1...` payloads or raw unknown frame bytes.

<details>
<summary>Deutsch</summary>

**VERIFIED** (Repository-Stand, 01.01.2027): `main` enthält jetzt PR #77 (`613327bd4122b2d903979c4e660e9dbe0fc29d6d`). Für Schema-3-`known_19b`-Aufnahmen akzeptiert der RE-Kit-Vertrag höchstens 1 Prozentpunkt Abweichung zwischen dem 19-Byte-`55 30`-Byte-2-Wert und dem Cloud-Akkustand nur dann, wenn die Aufnahme vollständig ist, mindestens zwei 19-Byte-Antworten denselben Byte-2-Wert haben, kein 4-Byte-Statusframe und keine unbekannte `55 30`-Form vorliegt. Abgebrochene Aufnahmen erfordern weiterhin mehr Daten. Unlock- und Challenge-Semantik bleiben fail-closed.
**UNKNOWN:** ob die 60 %-zu-61 %-Abweichung aus Rundung, Aktualisierungszeitpunkt oder beidem stammt; die Aufnahme belegt den Mechanismus nicht. Die Änderung ist auf `main`, aber noch nicht in einem veröffentlichten Release. Bestehende rc.4-Schema-3-Dateien nutzen `tool_version "2"` und behalten ihre ursprüngliche exakte Akku-Regel, damit frühere Verdikte nicht stillschweigend wechseln; neue Aufnahmen nutzen `tool_version "3"`.

Ja, eine begrenzte Toleranz von ±1 Prozentpunkt ist bei konsistenten wiederholten 19-Byte-Statusantworten sinnvoll, weil die Randbedingungen größere Fehler oder instabile Frames nicht verdecken.

Eine nächste rein lesende Aktion ist offen:

1. Die bestehende redigierte Schema-3-JSON aus der rc.4-Aufnahme über das Issue-Formular `Community RE Result` teilen (unverändert; für diesen Schritt ist kein erneuter Lauf nötig).
2. Rückgabeform: die vollständige erzeugte `welock-re-result-*.json` im einzelnen JSON-Codeblock des Formulars.
3. Datenschutzgrenze: keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter, HCI-/Roh-Dumps, `U1...`-Payloads oder unbekannte Roh-Frame-Bytes.

</details>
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

Missing protocol information to resolve: the owner reports (2026-12-31) that WELOCK corrected
the TouchEBL41 functional configuration server-side and that an official OpenAPI + local BLE
time-sync flow worked in the owner's own integration without WiFiBox2 (winter time verified
against independent RFID unlock events, ~1 s; summer transition pending March). This is an
owner report only; the exact endpoint, request/response fields, BLE write/chunk/ACK or
notification boundary and independent confirmation method are still unknown here.

Posted comment (English with German `<details>` section, 2027-01-01; live readback verified):

```markdown
**VERIFIED** (live issue readback only): @piitr64 reported on 2026-12-31 that WELOCK corrected the TouchEBL41 functional configuration server-side and that a local OpenAPI + BLE time-sync flow worked in their own integration (winter time confirmed against independent RFID unlock events, ~1 s difference; summer transition pending March).
**UNKNOWN** in this repository: the exact OpenAPI endpoint and request/response fields, the local BLE write/chunk/ACK or notification boundary, and whether this integration can safely support the same path. This is an owner report, not live verification here; no integration time-sync write is added or enabled by this message.

Thank you for the update and for sharing the practical result. We will not implement or schedule a cloud/BLE time-sync write based only on this summary; the protocol and confirmation boundary need to be documented and testable first.

One next read-only action is open:

1. Share a sanitized technical summary (plain text) of the working TouchEBL41 flow: the OpenAPI endpoint path/method and request/response field names, the local BLE write/chunks and ACK/notification confirmation, and how the applied time was independently verified.
2. Return form: a short sanitized plain-text summary or excerpt in this issue.
3. Privacy boundary: no tokens, account/device IDs, MAC/Bluetooth addresses, raw payloads, HCI dumps or complete commands.

<details>
<summary>Deutsch</summary>

**VERIFIED** (nur Live-Issue-Readback): @piitr64 hat am 31.12.2026 berichtet, dass WELOCK die funktionale Konfiguration von TouchEBL41 serverseitig korrigiert hat und in seiner eigenen Integration ein lokaler OpenAPI- + BLE-Zeitsync-Ablauf funktioniert (Winterzeit gegen unabhängige RFID-Entsperrereignisse bestätigt, ~1 s Abweichung; Sommerzeitwechsel im März offen).
**UNKNOWN** in diesem Repository: der genaue OpenAPI-Endpunkt und die Request-/Response-Felder, die lokale BLE-Write-/Chunk-/ACK- bzw. Notification-Grenze und ob diese Integration denselben Weg sicher unterstützen kann. Das ist ein Besitzerbericht, kein Live-Nachweis hier; durch diese Nachricht wird kein Zeitsync-Write in die Integration aufgenommen oder aktiviert.

Danke für das Update und das praktische Ergebnis. Wir implementieren oder planen keinen Cloud-/BLE-Zeitsync-Write nur auf Basis dieser Zusammenfassung; Protokoll und Bestätigungsgrenze müssen zuerst dokumentiert und prüfbar sein.

Eine nächste rein lesende Aktion ist offen:

1. Teile eine sanitisierte technische Zusammenfassung (Plain Text) des funktionierenden TouchEBL41-Ablaufs: OpenAPI-Endpunktpfad/-methode und Request-/Response-Feldnamen, die lokalen BLE-Writes/Chunks und die ACK-/Notification-Bestätigung sowie die unabhängige Prüfung der angewendeten Zeit.
2. Rückgabeform: kurze sanitisierte Plain-Text-Zusammenfassung bzw. ein Auszug in diesem Issue.
3. Datenschutzgrenze: keine Tokens, Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Roh-Payloads, HCI-Dumps oder vollständigen Befehle.

</details>
```
