# Evidenz- und Statusregister

Englische Fassung: [EVIDENCE.md](EVIDENCE.md).

Erster Stand: **2026-12-27**; Nachträge bis **2027-01-02**. Repository- und Releasestand sind zum
Aufnahmezeitpunkt erfasst; dieses Register selbst wurde in PR #74 auf `main` übernommen. Das Register dokumentiert den verifizierten Repository-, Release- und
Protokollstand für die offenen WeLock-Modelle und Issues. Es trennt Evidenzstufen, statt aus
Beobachtungen oder Unit-Tests Hardware- oder Unlock-Behauptungen abzuleiten.

Verwendete Evidenzstufen:

- **statisch belegt:** Quellcode, Vertrag, CI-Ergebnis oder Repositorystand direkt geprüft.
- **lokal getestet:** Lint-/Unit-Tests auf einem Maintainer-Arbeitsplatz ausgeführt.
- **live verifiziert:** über Live-GitHub-Stand (Release, CI, PR, Issue-Readback) oder an realer
  Hardware beobachtet; das konkrete System ist immer genannt.
- **unbelegt:** Hypothese oder fehlende Hardwarebestätigung.

Öffentliche Dokumente und Issue-Kommentare enthalten niemals Secrets, Konto-IDs,
MAC-/Bluetooth-Adressen, rohe HCI-Dumps, vollständige `U1...`-Befehle, Befehlstabellen oder rohe
unbekannte Frame-Bytes.

## 1. Aktueller Repository- und Releasestand

| Punkt | Verifizierter Stand | Evidenzstufe |
|---|---|---|
| `main`-Commit (Aufnahmebasis, vor diesem Register) | `bf26faf4174449a2acee8e7d52092c392f0f945a` (PR #73 Doku-Abgleich) | live verifiziert (GitHub-Readback) |
| Pre-Release | [`v3.3.0-rc.4`](https://github.com/Ebenhoeh80/welock-bluetooth/releases/tag/v3.3.0-rc.4) auf `057e82764a677d5b929a8bc23733da69e90a38e2`; `prerelease: true`, kein Stable-Tag | live verifiziert (GitHub-Release-Readback) |
| Release-Asset | `welock_ble.zip`, 82.139 Bytes, SHA256 `91074382bc46ae621aeb2e4d46fdfb82794e6079c71d473ae4e3c00013f1320b` | live verifiziert + lokale ZIP-Prüfung |
| Integration im ZIP | `manifest.json` Version `3.3.0-rc.4` | lokal verifiziert (entpacktes Asset) |
| Gemergte PRs | #70 `d8114ef` (RE-Kit), #71 `57087a3` (Teilerfassungen), #72 `057e827` (Schema 3), #73 `bf26faf` (Fail-Closed-Doku) | live verifiziert |
| Main-CI auf `bf26faf` | CI, Hassfest, HACS Validation und CodeQL erfolgreich | live verifiziert |
| Offene Pull Requests | keine | live verifiziert |
| Offene Issues | #34 (`TOUCAEBL51`), #58 (`SBR00PRO09`), #67 (`TouchEBL41`) | live verifiziert |
| Lokale Testgrenze | HA-Pytest-Plugin benötigt Linux (`fcntl`); lokaler Windows-Lauf nutzte `-p no:homeassistant -p no:cacheprovider`; Linux-CI `ha-tests` und mypy decken HA-Laufzeit ab | statisch belegt + live verifiziert (CI) |

### Inhalt von Pre-Release v3.3.0-rc.4

- Community-RE-Kit Schema 3: datenschutzsichere Form-Metadaten für unbekannte Frame-Layouts
  (`header_match`, `position_matches`, `constant_positions`, `varying_positions`,
  `header_match_count`) ohne rohe unbekannte Bytes.
- Erhalt von Teilerfassungen: abgebrochene BLE-Writes, `stop_notify()`-/Disconnect-Fehler bewahren
  gesammelte Beobachtungen und erfassen `completed`, `stop_reason`, `stopped_request`,
  `stopped_step`, `notify_stop_error`; abgebrochene Erfassung oder fehlgeschlagenes Cleanup
  liefert `NEEDS_MORE_DATA` mit `capture_interrupted` oder `notify_stop_failed`.
- Schema-2-Dateien bleiben mit `--analyze` und `welock_analysis_inbox.py` lesbar.
- `welock_challenge_probe.py` akzeptiert 4–40-Byte-Frames mit Header `55 30` oder `55 44`;
  Akku-Standard nur für dokumentierte 19-Byte-/4-Byte-`55 30`-Frames, sonst explizites
  `--battery`. Es sendet nichts an das Schloss, kann aber bis zu 112 Cloud-Unlock-Command-Anfragen
  pro Capture-Paar auslösen und die App-Sitzung beenden.
- Kit-Sicherheitsgrenze: schreibt nur die zwei bekannten rein lesenden Statusanfragen (`55 30`,
  optional `55 44`), wirft `PermissionError` bei jedem anderen Write, ruft keinen
  Cloud-Unlock-Endpunkt auf, verlangt `I UNDERSTAND AND ACCEPT` und ein separates `yes` und weist
  Dokumente mit Secrets zurück.
- Verifikation auf `057e827`: Ruff, Black, lokale Unit-Suite und Linux-CI (Unit-Matrix,
  `ha-tests`, mypy, Hassfest, HACS Validation, CodeQL) erfolgreich; Release-ZIP-Integrität lokal
  geprüft.

### Nachtrag 01.01.2027 (PR #77, noch nicht veröffentlicht)

Dieser Nachtrag ergänzt den Schnappschuss vom 27.12.2026, ohne dessen Aufnahmebasis `bf26faf`
zu verändern.

- Live-GitHub-Readback (01.01.2027): `main` `49b310cc4e81274e2b3f8543adc9f33a83acf610` (PR #75
  gemergt), offener Draft-PR #76, offene Issues #34, #58 und #67; Pre-Release `v3.3.0-rc.4`
  unverändert.
- RE-Kit-Vertragsänderung in PR #77 (Basis `49b310c`, **noch nicht veröffentlicht**): nur für
  bekannte 19-Byte-`55 30`-Aufnahmen in Schema 3 akzeptiert die Akkuprüfung eine Abweichung von
  höchstens 1 Prozentpunkt, wenn mindestens zwei Frames konsistent sind (gleicher Byte-2-Wert),
  kein 4-Byte-Frame und keine unbekannte `55 30`-Form vorliegt. Die Evidenzliste ergänzt
  `battery_byte_within_tolerance`; `battery_field_matches_cloud` bleibt boolesch. Der Vertrag
  behält Schema 3 und erhöht die Kit-`tool_version` auf `"3"`; bestehende Schema-3-Dateien mit
  `tool_version "2"` (rc.4) bleiben mit ihren ursprünglichen exakten Akkuregeln lesbar, und der
  4-Byte-Pfad, Schema 2 sowie `tool_version "2"` bleiben exakt. Eine abgebrochene Erfassung
  erzwingt weiterhin `NEEDS_MORE_DATA`. Belegt als **statisch belegt** + **lokal getestet**;
  keine Live-Hardware-Verifikation behauptet.
- Issue-#34-Besitzerbericht 27.12.2026: rc.4-Aufnahme mit 8×19-Byte-`55 30`, Byte 2 = 60 % und
  Cloud-Akku 61 % ergab `NEEDS_MORE_DATA` mit `battery_mismatch`; der Besitzer fragte, ob
  ±1 Prozentpunkt Toleranz bei mehreren konsistenten Antworten sinnvoll ist. Das ist
  Besitzerangabe im Issue; das redigierte Schema-3-JSON liegt noch nicht vor. Die neue Toleranz
  ist nur lokal getestet (`lokal getestet`), nicht live am Gerät verifiziert.
- Issue-#67-Besitzerbericht 31.12.2026: Der Besitzer meldet, WELOCK habe die funktionale
  Konfiguration serverseitig für alle TouchEBL41-Geräte korrigiert, und er habe manuellen,
  wöchentlichen und Zeitsync vor dem Entsperren über die offizielle WELOCK-OpenAPI plus lokales
  BLE ohne WiFiBox2 implementiert; Winterzeit sei gegen unabhängige RFID-Entsperrereignisse
  (~1 s) bestätigt, der Sommerzeitwechsel stehe im März aus. Das ist **nur ein Besitzerbericht
  (`unbelegt` in diesem Repository)**: Es liegen keine technischen Details vor, es gab hier
  keine Live-Verifikation, und es wurde kein Zeitsync-Write in die Integration aufgenommen oder
  aktiviert. Nächste rein lesende Aktion: sanitisierte technische Details anfragen (Endpunkt,
  Request-/Response-Felder, BLE-Write/Chunks/ACK/Notification, Bestätigungsmethode).
- Issue-67-Credential-Klärung 01.01.2027: Der Besitzer meldete, dass die funktionierende
  Implementierung offiziell separat ausgegebene WELOCK-OpenAPI-Credentials (appID/secret) nutzt,
  getrennt von WiFiBox-/Mobile-App-Credentials. Dieses Repository besitzt kein offizielles
  Credential und speichert oder veröffentlicht keine appID-/secret-Werte. Offizieller Endpunktvertrag,
  erforderliche Authorisierungsfelder, TouchEBL41-BLE-Write-/Chunk-/ACK-/Notification-Sequenz und
  unabhängiger Clock-Readback bleiben **unbelegt**. Keine API-Credential- oder Live-Write-Integration
  wird behauptet.
- Issue #58: kein neues Besitzerergebnis nach der rc.4-Anfrage.
- Evidenzgrenze: Der zuvor dokumentierte Repository-Stand, dass `DeviceSyncTime` HTTP 404 /
  API error 10202 lieferte und kein BLE-Zeitsync-Pfad verifiziert war, bleibt die erfasste
  Repo-Historie. Der Besitzerbericht belegt keinen verifizierten Cloud-Endpunkt oder
  BLE-Write-Pfad für diese Integration.

### Nachtrag 02.01.2027 (PR #79, PR #81 und Folgefixes)

Dieser Nachtrag erfasst den Repositorystand vom 02.01.2027 und die Folgefixes auf `main`.

- Live-GitHub-Readback (02.01.2027): PR #79 (Dependabot-Hassfest-Action-Bump) und PR #81
  (fail-closed Zeitsync-Verträge, reine Helfer und Runbooks) gemergt; `main`
  `ffd5c0f61618abbd1825e19e9cc9c4965a13fe0f`; Draft-PR #76 bleibt offen; offene Issues #34, #58,
  #67 und #82; Pre-Release `v3.3.0-rc.4` unverändert. PR #81 fügt keine Service-Registrierung,
  keinen Coordinator-/BLE-Write-Pfad und keinen Auto-Sync-Aufruf hinzu.
- Issue-#58-Fix (statisch belegt + lokal getestet, **noch nicht veröffentlicht**, keine
  Live-Hardware-Verifikation): Eine 5-Byte-`55 30`-Antwort mit gültigem Header wird jetzt als
  **nicht entschlüsselte** Statusantwort erkannt. Einrichtung und rein lesende Prüfungen laufen
  durch, ohne an `Unexpected battery response length: 5 bytes` zu scheitern; Random-Faktor, Akku
  und Cloud-Payload bleiben `None`, Unlock bleibt nicht unterstützt/fail-closed.
  `validate_random_factor_data` weist den 5-Byte-Frame bewusst zurück. Der eigenständige
  Protokollhelfer in `tools/welock_protocol.py` spiegelt den Parser.
- Issue-#82-Besitzerbericht (Readback 31.12.2026/02.01.2027): Ein Touch41 (Fingerprint) mit
  Cloud-Modell `TOUHCEBL41` auf Integration 3.1.0 scheitert beim Unlock mit `undecoded status
  response (issue #34)`; Einrichtung, Discovery und Erreichbarkeit funktionieren. Es wurden keine
  Rohframes oder Identifikatoren geteilt. Das Modell ist jetzt fail-closed registriert (kein
  verifiziertes Statuslayout, kein Akku-Index, keine Challenge, Unlock nicht unterstützt, kein
  Cache); Unlock-Unterstützung wird nicht abgeleitet.
- Modellregister-Hinweis: PR #81 ergänzte bereits fail-closed Einträge für `SBR00PRO09` und
  `TouchEBL41`; erst der obige 5-Byte-Parser-Fix lässt `SBR00PRO09` die Einrichtung ohne geratene
  Felder bestehen.

## 2. Modell- und Protokollevidenz

| Modell / Issue | Beobachtetes Layout | Unterstütztes Integrationsverhalten | Unlock-Zustand | Evidenzstufe | Offene Frage |
|---|---|---|---|---|---|
| `SECBREBL01` | 4-Byte `55 30 rr bb` (Challenge Byte 2, Akku Byte 3) | Setup, Akku, Cloud-Unlock, optional gelernter Offline-Cache | aktiviert | hardwareverifiziert am Besitzerschloss (live verifiziert am Referenzgerät) | keine für den dokumentierten Pfad |
| `TOUCAEBL51` (#34) | 19-Byte `55 30 ...`; Akku aus Byte 2; beobachtete 5-Byte-`55 44 00 <wechselnd> <wechselnd>`-Antwortfamilie | rein lesende Einrichtung und Batterieanzeige; unbekannte `55 44`-Form erkannt und fail-closed abgewiesen | **fail-closed deaktiviert**; kein sichtbares experimentelles Opt-in; alte gespeicherte `true`-Daten aktivieren nichts; kein lokaler Cache | Akku Byte 2 passte zu Cloud-Werten 60 %/86 % (Besitzerbeobachtung); Setup/Akku unterstützt (statisch + Tests); Unlock-Semantik **unbelegt** | Challenge-Feld und reale Unlock-Semantik bleiben unbelegt; App-abgeleiteter 30-Byte-`55 44`-Request und 5-Byte-Antworten sind nicht dekodiert |
| `SBR00PRO09` (#58) | 5-Byte `55 30 ...` mit passendem Header gemeldet, keine Rohframes geteilt | fail-closed registriert; die 5-Byte-Antwort wird als undekodiert erkannt, Setup/Read-only läuft ohne Akku-/Challenge-Raten; begrenzter rein lesender GATT-14-Retry vorhanden (max. 3 Versuche, Unlock-Write nie wiederholt) | nicht unterstützt (fail-closed) | Besitzerbericht auf rc.3; GATT 14 trat nicht erneut auf; Bytefelder **unbelegt**; Parser-Fix lokal getestet | rc.4-Read-only-Kit-Rerun ausstehend, um Form-Metadaten und Teilerfassungsverhalten zu erfassen |
| `TOUHCEBL41` (#82) | Touch41 (Fingerprint); Besitzer meldete Unlock-Fehler auf 3.1.0; keine Rohframes oder Layout geteilt | fail-closed registriert ohne Statuslayout, Akku-Index oder Challenge; Setup/Read-only erfordert eine erkannte Statusantwort | nicht unterstützt (fail-closed) | nur Besitzerbericht; Layout und Unlock-Semantik **unbelegt** | redigierte rein lesende Kit-Aufnahme vor jeder Layout- oder Unlock-Unterstützung nötig |
| `TOUCHEBL63` | 4-Byte `55 30` mit Little-Endian-u16-Challenge in Byte 2–3 | Modelllayout aus `redhunt07/welock-ble`-Notizen dokumentiert; Parser-Zuordnung in der Integration vorhanden | deaktiviert | App-/Doku-abgeleitet; in diesem Repository **nicht hardwareverifiziert** | Hardwarebestätigung von Challenge-/Akku-Layout |
| `TouchEBL41` (#67) | kein BLE-Layout in dieser Integration; Feature-Request Zeitsync | keiner; kein Zeitsync-Write implementiert | nicht anwendbar | Cloud `DeviceSyncTime` HTTP 404 / API error 10202 gemeldet; BLE-Zeitsync-Write/Ack **unbelegt** | sanitisierte Hersteller-/Support-Antwort oder Capture-Details vor jeder Write-Implementierung nötig |

Hinweise:

- Die vollständige `randomFactorData`-Cloud-Korrelation für das 19-Byte-`TOUCAEBL51`-Layout gehört
  zu `tools/welock_challenge_probe.py --frame-data`, nicht zu einem Live-Unlock der Integration.
- Eine Statusaufnahme oder Formklassifizierung ist niemals ein Beleg für Unlock-Befehl,
  Challenge-Offset, Echo-/Suffix-Semantik oder eine lokale Befehlstabelle.
- WiFiBox2 offline bei `TouchEBL41`: ohne Hardware- und Herstellerevidenz wird kein lokaler
  Zeitsync-Write erfunden.

## 3. Offene Issue-Prioritäten und nächste rein lesende Aktionen

| Priorität | Issue | Status | Nächste Aktion (ein rein lesender Schritt) | Rückgabeform | Privacy-Grenze |
|---|---|---|---|---|---|
| 1 | #34 `TOUCAEBL51` | wartet auf Besitzer-Rerun | Besitzer führt `python welock_re_kit.py --account <redacted-email> --count 8` von Commit `057e82764a677d5b929a8bc23733da69e90a38e2` / `v3.3.0-rc.4` aus | komplette erzeugte `welock-re-result-*.json` als einzelner ```json```-Block oder Issue-Formular | keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter, HCI-/Roh-Dumps, `U1...`-Payloads |
| 2 | #58 `SBR00PRO09` | wartet auf Besitzer-Rerun | Besitzer führt denselben rein lesenden Kit-Befehl von `057e827` / `v3.3.0-rc.4` aus | gleiches redigiertes Ergebnis-JSON | gleiche Privacy-Grenze |
| 3 | #67 `TouchEBL41` | wartet auf externe Evidenz | Sanitisierte Hersteller-/Support-Antwort zur unterstützten TouchEBL41-Zeitsync-Methode ohne WiFiBox teilen (oder mitteilen, dass es keine gibt) | kurze Plain-Text-Zusammenfassung/-Auszug | keine Tokens, Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Roh-Payloads/HCI-Dumps |
| 4 | #82 `TOUHCEBL41` | wartet auf Besitzer-Rerun | Besitzer führt `python welock_re_kit.py --account <redacted-email> --count 8` von Commit `057e82764a677d5b929a8bc23733da69e90a38e2` / `v3.3.0-rc.4` aus | komplette erzeugte `welock-re-result-*.json` als einzelner ```json```-Block oder Issue-Formular | keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter, HCI-/Roh-Dumps, `U1...`-Payloads |

Kommunikationsregeln für Folgeaktionen:

- Keine doppelten Besitzer-Kommentare ohne neue Evidenz.
- Vor jeder öffentlichen Aktion Live-Issue-/PR-Stand lesen; nach jedem Kommentar Live-Readback.
- Höchstens eine nächste rein lesende Aktion pro Besitzer-Kommentar: ein gepinnter Commit/Release,
  ein Befehl, eine Rückgabeform, eine Privacy-Grenze.
- Eine Statusaufnahme kann kein Unlock-Verhalten zertifizieren; von Besitzern wird kein
  Live-Unlock-Write verlangt.

## 4. Verifikationsmatrix

| Aussage | Evidenzstatus | Quelle |
|---|---|---|
| `TOUCAEBL51`-Unlock deaktiviert / fail-closed | statisch belegt + lokal getestet + live verifiziert (CI) | `models.py` (`unlock_experimental=False`, `unlock_supported=False`), Gate in `coordinator.py`, Tests auf `main`, CI auf `bf26faf` |
| `TOUCAEBL51`-Setup und Akku aus Byte 2 | statisch belegt + lokal getestet; Besitzerbeobachtung der Werte | Modell-/Protokollcode, Tests, Issue-#34-Bericht |
| Erkennung 5-Byte-`55 44 00 ...` und fail-closed Stopp | statisch belegt + lokal getestet + live verifiziert (CI) | `protocol.py`, `ble.py`, Tests, Issue-#34-Berichte |
| Erkennung 5-Byte-`55 30 ...` (undekodiert, fail-closed) und Fortsetzung der Einrichtung | statisch belegt + lokal getestet | `protocol.py`, `ble.py`, `tools/welock_protocol.py`, Tests; Issue-#58-Bericht; noch nicht veröffentlicht oder live hardwareverifiziert |
| `TOUHCEBL41` fail-closed registriert | statisch belegt + lokal getestet | `models.py`, Tests; nur Issue-#82-Besitzerbericht |
| Fail-closed Zeitsync-Verträge und Runbooks (kein Live-Write/Service) | statisch belegt + lokal getestet + live verifiziert (CI) | PR #81, `time_sync.py`, `api.py`-Verträge, Tests, gemergter Stand `ffd5c0f` |
| Schema-3-Form-Metadaten und Teilerfassungs-Verhalten | statisch belegt + lokal getestet + live verifiziert (CI) | `tools/welock_re_contract.py`, `tools/welock_re_kit.py`, Tests, `v3.3.0-rc.4`-CI |
| Release-Asset-Hash und Manifest-Version | live verifiziert + lokal verifiziert | GitHub-Release-Metadaten, geladene ZIP-Prüfung |
| Repository-Doku-Abgleich | statisch belegt + lokal getestet + live verifiziert (CI/Readback) | PR #73, `main` `bf26faf` |
| `TOUCAEBL51`-Unlock oder Challenge-Semantik | **unbelegt** | Hardwarekorrelation fehlt; fail-closed |
| Byte-Bedeutung von `SBR00PRO09` 5-Byte-`55 30` | **unbelegt** | nur Längen-/Header-Besitzerbericht; rc.4-Aufnahme ausstehend |
| `TOUHCEBL41` Statuslayout und Unlock-Semantik | **unbelegt** | nur Besitzerbericht; keine Frames oder Layout geteilt |
| `TouchEBL41` Cloud-/BLE-Zeitsync-Write-Pfad | **unbelegt** | kein verifizierter Write-/Ack-Pfad; Herstellerevidenz ausstehend |

## 5. Maschinenlesbarer Schnappschuss

```json
{
  "snapshot_date": "2027-01-02",
  "main_commit": "ffd5c0f61618abbd1825e19e9cc9c4965a13fe0f",
  "main_commit_note": "Aufnahmebasis am 02.01.2027 nach Merge von PR #79 und PR #81",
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
