# Issue-Austauschvorlagen (redigierte Entwürfe)

Englische Fassung: [ISSUE_EXCHANGE_TEMPLATES.md](ISSUE_EXCHANGE_TEMPLATES.md).

Dies sind **Entwurfstexte und Aufzeichnungen veröffentlichter Kommentare**. Nichts wird
automatisch gepostet. Vor jedem Kommentar in #34, #58 oder #67 den Live-Stand von Issue/PR sowie
Branch/Release verifizieren und nach dem Veröffentlichen ein Live-Post-Readback durchführen. Jeder
Entwurf enthält höchstens eine nächste rein lesende Aktion für den Besitzer: einen gepinnten
Commit/ein Release, genau einen Befehl (sofern zutreffend), eine Rückgabeform und eine
Datenschutzgrenze. Kein Entwurf verlangt einen Unlock-Write, einen Zeitsync-Write oder
Roh-Frame-Bytes.

Verwendete Evidenzstufen: **VERIFIED** (Repository-/Release-/CI-Stand direkt geprüft), **UNKNOWN**
(Hardware- oder Protokollsemantik nicht belegt; fail-closed).

## Issue #78 - TOUCAEBL51 (eingereichte rc.4-Schema-3-Aufnahme)

Eine vollständige rein lesende Aufnahme liegt jetzt in Issue #78 vor: 8/8 `55 30`-Benachrichtigungen,
8×19-Byte-`known_19b`-Frames, standardmäßige NUS-UUIDs, durchgehend Byte 2 = 60 %, Cloud-Akku
61 % und kein Unlock/Write. Die eingereichte Datei nutzt `tool_version "2"`; sie behält
`NEEDS_MORE_DATA`/`battery_mismatch` und wird nicht rückwirkend von der PR-77-Toleranz für
`tool_version "3"` erfasst.

Am 01.01.2027 veröffentlicht und live gelesen: Keine erneute Aufnahme nötig; die nächste read-only
Anfrage betrifft sanitisierte Unlock-/ACK-Evidenz aus der offiziellen App und unabhängige mechanische
Bestätigung, nicht eine weitere Statusaufnahme. Unlock-/Challenge-/ACK-Semantik bleibt deaktiviert.

## Issue #34 - TOUCAEBL51 (19-Byte-`55 30`-Akkutoleranz)

Fehlende Protokoll-Infos zur Klärung: Challenge-Feld/-Offset des 19-Byte-`55 30`-Frames, Bedeutung
der 5-Byte-`55 44`-Antwortfamilie sowie echte Unlock-/ACK-Echo- oder Suffix-Semantik. Das Modell
bleibt fail-closed; Setup und Akkustand aus Byte 2 bleiben unterstützt; die vollständige
`randomFactorData`-Korrelation bleibt ein getrennter Forschungswerkzeug-Pfad. Besitzerbericht
27.12.2026: 8 konsistente 19-Byte-`55 30`-Frames mit Byte 2 = 60 % und Cloud = 61 % ergaben zuvor
`NEEDS_MORE_DATA` / `battery_mismatch`; der Besitzer bot die redigierte Schema-3-JSON über das
Issue-Formular an. PR #77 (`613327b` auf `main`) ergänzt die begrenzte Schema-3-Toleranz für neue
Aufnahmen mit `tool_version "3"` (noch nicht veröffentlicht); bestehende Dateien mit
`tool_version "2"` behalten die exakte Regel.

Veröffentlichter Kommentar (01.01.2027; Live-Readback geprüft; im Issue Englisch mit deutschem `<details>`-Abschnitt):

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

## Issue #58 - SBR00PRO09 (5-Byte-`55 30`, Schema 3, `--count 8`)

Fehlende Protokoll-Infos zur Klärung: Byte-Bedeutungen des gemeldeten 5-Byte-`55 30`-Frames
(stabile Länge/Header-Treffer, konstante vs. wechselnde Positionen bei wiederholten Reads); das
Byte-Layout ist nicht decodiert und es wurden keine Rohframes geteilt.

Kommentar-Entwurf (Deutsch):

```markdown
**VERIFIED:** `v3.3.0-rc.4` (`057e827`) enthält Kit-Schema 3, das unbekannte Layouts über Länge,
Header-Treffer und konstante/wechselnde Byte-Positionen klassifiziert und Teilcaptures erhält.
**UNKNOWN:** die Byte-Bedeutungen der 5-Byte-`55 30`-Antwort für SBR00PRO09; das Modell bleibt
fail-closed.

Eine nächste rein lesende Aktion ist offen:

1. Commit `057e82764a677d5b929a8bc23733da69e90a38e2` (`v3.3.0-rc.4`) verwenden.
2. Genau ausführen: `python welock_re_kit.py --account <deine-konto-e-mail> --count 8`
3. Die erzeugte vollständige `welock-re-result-*.json` als einen JSON-Codeblock zurückgeben.

Datenschutzgrenze: keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter,
HCI-/Roh-Dumps, `U1...`-Payloads oder unbekannten Roh-Frame-Bytes. Das Kit sendet nur rein
lesende Statusanfragen und entsperrt nie. Das Ergebnis zeigt, ob die 5-Byte-`55 30`-Shape stabil
ist und ob ein Capture unvollständig war; es belegt keine Batterie-/Challenge-Offsets oder Unlock.
```

## Issue #67 - TouchEBL41 (Zeitsync ohne WiFiBox)

Fehlende Protokoll-Infos zur Klärung: Der Besitzer berichtet (31.12.2026), dass WELOCK die
funktionale TouchEBL41-Konfiguration serverseitig korrigiert hat und ein offizieller
OpenAPI- + lokales BLE-Zeitsync-Ablauf in seiner eigenen Integration ohne WiFiBox2 funktioniert
(Winterzeit gegen unabhängige RFID-Entsperrereignisse bestätigt, ~1 s; Sommerzeitwechsel im März
offen). Das ist nur ein Besitzerbericht; der genaue Endpunkt, Request-/Response-Felder, die
BLE-Write-/Chunk-/ACK- bzw. Notification-Grenze und die unabhängige Bestätigungsmethode sind hier
weiterhin unbekannt.

Veröffentlichter Kommentar (01.01.2027; Live-Readback geprüft; im Issue Englisch mit deutschem `<details>`-Abschnitt):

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
