# Evidenz- und Statusregister

Englische Fassung: [EVIDENCE.md](EVIDENCE.md).

Stand: **2026-12-27**. Repository- und Releasestand sind zum Aufnahmezeitpunkt erfasst; dieses
Register selbst wurde in PR #74 auf `main` übernommen. Das Register dokumentiert den verifizierten Repository-, Release- und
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
- Issue #58: kein neues Besitzerergebnis nach der rc.4-Anfrage.
- Evidenzgrenze: Der zuvor dokumentierte Repository-Stand, dass `DeviceSyncTime` HTTP 404 /
  API error 10202 lieferte und kein BLE-Zeitsync-Pfad verifiziert war, bleibt die erfasste
  Repo-Historie. Der Besitzerbericht belegt keinen verifizierten Cloud-Endpunkt oder
  BLE-Write-Pfad für diese Integration.

## 2. Modell- und Protokollevidenz

| Modell / Issue | Beobachtetes Layout | Unterstütztes Integrationsverhalten | Unlock-Zustand | Evidenzstufe | Offene Frage |
|---|---|---|---|---|---|
| `SECBREBL01` | 4-Byte `55 30 rr bb` (Challenge Byte 2, Akku Byte 3) | Setup, Akku, Cloud-Unlock, optional gelernter Offline-Cache | aktiviert | hardwareverifiziert am Besitzerschloss (live verifiziert am Referenzgerät) | keine für den dokumentierten Pfad |
| `TOUCAEBL51` (#34) | 19-Byte `55 30 ...`; Akku aus Byte 2; beobachtete 5-Byte-`55 44 00 <wechselnd> <wechselnd>`-Antwortfamilie | rein lesende Einrichtung und Batterieanzeige; unbekannte `55 44`-Form erkannt und fail-closed abgewiesen | **fail-closed deaktiviert**; kein sichtbares experimentelles Opt-in; alte gespeicherte `true`-Daten aktivieren nichts; kein lokaler Cache | Akku Byte 2 passte zu Cloud-Werten 60 %/86 % (Besitzerbeobachtung); Setup/Akku unterstützt (statisch + Tests); Unlock-Semantik **unbelegt** | Challenge-Feld und reale Unlock-Semantik bleiben unbelegt; App-abgeleiteter 30-Byte-`55 44`-Request und 5-Byte-Antworten sind nicht dekodiert |
| `SBR00PRO09` (#58) | 5-Byte `55 30 ...` mit passendem Header gemeldet, keine Rohframes geteilt | nicht im Modellregister; unerwartete Länge stoppt fail-closed ohne Akku-/Challenge-Raten; begrenzter rein lesender GATT-14-Retry vorhanden (max. 3 Versuche, Unlock-Write nie wiederholt) | nicht unterstützt (fail-closed) | Besitzerbericht auf rc.3; GATT 14 trat in diesem Bericht nicht erneut auf; Bytefelder **unbelegt** | rc.4-Read-only-Kit-Rerun ausstehend, um Form-Metadaten und Teilerfassungsverhalten zu erfassen |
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
| Schema-3-Form-Metadaten und Teilerfassungs-Verhalten | statisch belegt + lokal getestet + live verifiziert (CI) | `tools/welock_re_contract.py`, `tools/welock_re_kit.py`, Tests, `v3.3.0-rc.4`-CI |
| Release-Asset-Hash und Manifest-Version | live verifiziert + lokal verifiziert | GitHub-Release-Metadaten, geladene ZIP-Prüfung |
| Repository-Doku-Abgleich | statisch belegt + lokal getestet + live verifiziert (CI/Readback) | PR #73, `main` `bf26faf` |
| `TOUCAEBL51`-Unlock oder Challenge-Semantik | **unbelegt** | Hardwarekorrelation fehlt; fail-closed |
| Byte-Bedeutung von `SBR00PRO09` 5-Byte-`55 30` | **unbelegt** | nur Längen-/Header-Besitzerbericht; rc.4-Aufnahme ausstehend |
| `TouchEBL41` Cloud-/BLE-Zeitsync-Write-Pfad | **unbelegt** | kein verifizierter Write-/Ack-Pfad; Herstellerevidenz ausstehend |

## 5. Maschinenlesbarer Schnappschuss

```json
{
  "snapshot_date": "2026-12-27",
  "main_commit": "bf26faf4174449a2acee8e7d52092c392f0f945a",
  "main_commit_note": "Aufnahmebasis vor Übernahme dieses Registers in PR #74",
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

## 6. Feature-Branch-Nachtrag (2026-12-28, nicht gemergt)

Der obige Snapshot bleibt die verifizierte `main`/`v3.3.0-rc.4`-Basis. Der Feature-Branch
`feat/cloud-ble-unlock` ergänzt die explizite Capability-Matrix (`ble_transport`, `cloud_ble_unlock`,
`time_sync_required`, `verified`), den Cloud-Assist-Client mit Token-Cache
`WeLockCloudAssistClient`, redigierte Trace-Events inkl. Diagnose-Export,
`tools/welock_trace_bundle.py` sowie die redigierten Issue-Austauschvorlagen
(`docs/ISSUE_EXCHANGE_TEMPLATES.md`/`.de.md`). Nur `SECBREBL01` aktiviert Live-Cloud-BLE-Unlock;
`TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` und `TouchEBL41` bleiben fail-closed. Das neue Verhalten
ist durch lokale Unit-Tests abgedeckt (statisch belegt + lokal getestet); das Linux-CI-Ergebnis
steht bis zum Push des Branches aus. Es wird kein neuer Hardware-Nachweis behauptet.

### 6.1 Ausdrückliche Admin-Zeitsynchronisation (2026-12-29, nicht gemergt)

Statischer Nachweis aus der analysierten App 4.5.8 (Blutter) und lokale Tests; für den
Zeitsync-Write und seine Antwortsemantik gibt es **keine Hardwareverifikation**:

- `syncTime` / `_sendSyncTime` / `_isSupportSyncTime` (statisch belegt): Zuerst läuft ein
  Statusaustausch, der Cloud-Endpunkt ist V1 `/Command/DeviceSyncTime` oder V2
  `/Command/DeviceSyncTimeV2` abhängig vom PCB-Produkttyp aus frischen Herstellerdaten; das
  gelieferte `command`-Hex wird unverändert geschrieben; Fehler werden nicht wiederholt.
- Smi-korrigierte Konstanten (statisch belegt): `NO_CK` enthält die tatsächlichen Produkttypen
  `[12, 20, 22, 30, 31, 35, 37]`; `SECBR` ist Produkttyp 24 und nicht in `NO_CK`; das V2-Gate ist
  Produkttyp `> 19`, daher nutzt `SECBREBL01` (Produkttyp 24) **V2**, wenn frische `PcbInfo`
  vorliegt. Ältere Research-Notizen, die Produkttyp 24 unter V1 führten, werden durch diese
  statische Auswertung korrigiert; kein Hardware-Mitschnitt bestätigt die Variantenwahl bisher.
- `PcbInfo` (statisch belegt): Firmen-Tag aus dem 16-Bit-Herstellerdaten-Schlüssel decodiert
  (`0x4147` -> `"AG"`), `product_type = data[0]`, `hv = data[1]`, `sv = data[2]` (maskiert mit
  `0x3f` für Produkttypen 1, 3, 8, 9).
- Cloud-Anfragefelder (statisch belegt): `deviceNumber`, `deviceName`, `randomFactor`, `battery`,
  `timeOffset` (lokaler UTC-Versatz in Sekunden), `time` (App-`getSecondLocal` als
  `floor((unix_ms - 28_800_000 + offset_ms) / 1000)`), optional `randomFactorData`; die Antwort
  `data.command` wird in der App als striktes Hex geparst.
- Antwortsemantik (statisch belegt, hardwareunbestätigt): Eine `55 39`-Notification mit Statusbyte 1
  gilt in der App als Erfolg (jeder andere Wert als Fehler); der `55 30`-Zweig ist eine
  Status-/Sync-Notification, die keine Uhrzeitänderung belegt.
- Implementierung (lokal getestet, Linux-CI im PR #76): `time_sync.py`, Protokoll-/API-/BLE-/Coordinator-
  Unterstützung, reiner Admin-Dienst `welock_ble.sync_time` mit ausdrücklicher IANA-Zone, frischen
  Herstellerdaten nach Anfragebeginn, Offset-Abbruch vor dem Write, einmaligem Write in
  20-Byte-Chunks, ehrlichen Ergebnissen `confirmed`/`unconfirmed`/`unknown`/`failed` und
  redigierten Trace-/Diagnose-Metadaten.
- Modellumfang: Nur `SECBREBL01` aktiviert `cloud_time_sync` / `live_cloud_time_sync` (Produkttyp
  24); `TOUCAEBL51`, `SBR00PRO09`, `TOUCHEBL63` und `TouchEBL41` bleiben für Zeitsync fail-closed.
  Die Owner-Beobachtung (App meldete Verbindungserfolg, zweiter gleich langer Write mit geändertem
  Ende, zweite Notification identisch zur ersten Statusantwort) bleibt als erfolgreicher
  Uhrzeit-Write **unbelegt**; ein Auslesen der Uhrzeit existiert nicht.
