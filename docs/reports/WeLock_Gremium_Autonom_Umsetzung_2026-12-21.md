# WeLock — Gremiumbeschluss zur autonomen Umsetzung — 2026-12-21

## Auftrag und Gremium

Frage: Was kann jetzt autonom lokal umgesetzt werden, um Funktionsverbesserung und vollständige Unterstützung von `SBR00PRO09` und `TOUCAEBL51` zu erreichen?

Gremium (drei unabhängige Reviews):

1. Protokoll-/Modellanalyse (19-Byte, 55 30/55 44/55 31, GATT 14, Modellerkennung).
2. Code-/Test-Review (minimale Patches, HA-Best-Practices, Privacy, Regression).
3. Release-/Security-Review (vier Perspektiven, Evidenz, Rollback, Freigates).

## Beschluss

**Teilweise autonom umgesetzt; „vollständige Unterstützung“ beider Schlösser ist nicht autonom abschließbar.**

| Paket | Inhalt | Entscheid | Evidenz |
|---|---|---|---|
| A | GATT-14/Unlikely-Error-Retry, ausschließlich read-only Status-Writes (`55 30`, `55 44`) | umgesetzt | `lokal getestet` |
| B | Read-only Diagnose-/Evidenzwerkzeuge, vollständige MAC-Redaction, CLI-Konsistenz | umgesetzt | `lokal getestet` |
| C | Konsistenzsicherung TOUCAEBL51/unbekannte Modelle | keine Änderung nötig — generische Fail-Closed-Tests und `--frame-data`-Pfad existieren bereits | `statisch belegt` |
| D | SBR00PRO09-Modellprofil / Unlock-Pfad | gesperrt — kein Code-, Test-, Doc- oder Capture-Beleg im Repo | `unbelegt` |
| E | TOUCAEBL51 bestätigter Unlock / `55 31`-Echo / Cache | gesperrt — Hardware-Gate bleibt | `unbelegt` |

Wichtig: Der Fix-Worktree `fix/pr60-diagnostic-cli` basiert auf `d4050f6` mit älterem `status/app`-Pfad. Ein blindes Übernehmen nach `1635ca9` (`extended`-Pfad) hätte die Modelllogik regressiert. Deshalb wurde ein **neuer Worktree von `1635ca9`** erstellt und die Retry-Logik gezielt dorthin portiert.

## Umgesetzte Änderungen

Worktree: `C:\Users\ebenh\AppData\Local\Temp\opencode\welock-newlocks`
Branch: `feat/new-locks-read-support` (basis `1635ca9`), Commit `64e0642`, nach `origin` gepusht.
PR: https://github.com/Ebenhoeh80/welock-bluetooth/pull/61 (gestapelt auf PR #57).

### Paket A — GATT-14-Retry

- `custom_components/welock_ble/ble.py`
  - `_is_retryable_status_error()` mit enger Erkennung: `Unlikely Error`, `gatt protocol error: 14`, expliziter Code `14` oder `0x0e` mit Wortgrenze. Ein bloßes `0xe` im Text wird bewusst **nicht** akzeptiert (sonst Fehlmaskierung).
  - `_async_write_status_request()` mit maximal drei Versuchen und kleinem Backoff (0,05 s / 0,10 s).
  - Nur `_async_read_status()` nutzt den Wrapper. `_async_send_command()` (Unlock-Write) bleibt unverändert und wird nie retried.
- `tests_ha/test_ble.py`: transienten GATT-14-Retry bis Erfolg, Nicht-Retry bei anderen Bleak-Fehlern, kein Retry beim Unlock-Write, enge Fehlerklassifikation.
- `tests_ha/conftest.py`: testseitiger Shim für fehlendes `habluetooth.util.recover_adapter`; keine Runtime-Änderung.

### Paket B — Diagnose-/Evidenzwerkzeuge

Neu im Worktree:

- `tools/welock_diag_bundle.py` — read-only BLE-/GATT-Bundle, vollständige MAC-Maskierung, Roh-Frames nur opt-in.
- `tools/collect_ha_welock_logs.ps1` / `.sh` — redigierte HA-Log-Auszüge (MAC, E-Mail, Token-Felder, lange Hex-Blöcke).
- `tools/run_welock_diag.ps1` / `.sh` — Wrapper für Bundle, optional HA-Log, optional Cloud-Probe; keine Passwort-CLI-Argumente.
- `tests/test_diag_bundle.py` — Redaction-, JSON-, Wrapper-Vertrags- und CLI-Alias-Tests.

Angepasst:

- `tools/welock_challenge_probe.py` — CLI-Aliase `--device-number`, `--device-name`, `--username` für konsistente Wrapper-Aufrufe. Der 19-Byte-`randomFactorData`-Pfad und `safe_error_detail()` existierten auf `1635ca9` bereits.
- `tools/README.md` — Abschnitt „Read-only Diagnose-Bundle (für Issue-Reports)“ mit klarer Grenze: kein Unlock, keine neue Modellunterstützung, manuelle Sichtprüfung vor Upload.

## Verifikation

| Gate | Ergebnis | Evidenzstufe |
|---|---|---|
| Unit-Suite (`tests -m 'not live'`) | **228 bestanden**, 1 Live-Test ausgeschlossen | `lokal getestet` |
| HA-Suite (`tests_ha`, Python 3.14.10, Linux/WSL) | **128 bestanden** | `lokal getestet` |
| Kombinierte Coverage (HA + Units, wie CI-Job `ha-tests`) | **97,19 %**, Grenze 95 % erreicht | `lokal getestet` |
| Ruff Check + Black Check | bestanden | `lokal getestet` |
| `xenon --max-absolute B --max-modules A --max-average A` | bestanden | `lokal getestet` |
| `mypy custom_components/welock_ble` | 20 Dateien, keine Fehler | `lokal getestet` |
| `compileall` (Windows Python 3.15) | bestanden | `lokal getestet` |
| Bash-Syntax (`bash -n`) | bestanden | `lokal getestet` |
| PowerShell-Parser | bestanden | `lokal getestet` |
| `git diff --check` | bestanden | `lokal getestet` |

Kein echtes Gerät, keine Live-Cloud, kein HAOS-Live-Readback. Python-3.11/3.13-Matrix und echte GitHub-CI-Jobs für PR #61 sind nicht gelaufen (siehe unten); die lokalen Äquivalente sind unter Python 3.14.10/3.15.2 geprüft.

## Veröffentlichung und Post-Readback (2026-12-21)

- Vor der Aktion live geprüft: PR #60 `d4050f6` offen/`BLOCKED` (`ha-tests` fail, Run `50747550876`); PR #57 `1635ca9` Draft mit allen grünen Checks; PR #51 `43143b8` Draft; Issues #58 und #34 offen; PR #59 am 21.12. gemerged.
- Commit `64e0642` auf `feat/new-locks-read-support` erstellt und ohne Force nach `origin` gepusht.
- PR #61 gegen `fix/toucaebl51-hardware-gate` erstellt: https://github.com/Ebenhoeh80/welock-bluetooth/pull/61.
- Live-Post-Readback: `OPEN`, Base `fix/toucaebl51-hardware-gate`, Head `feat/new-locks-read-support@64e0642`, Titel und 3358 Zeichen langer Text stimmen mit dem Entwurf überein; englische Hauptfassung und vollständige deutsche Fassung im `<details>` vorhanden; „not ready to merge“ enthalten.
- Live-Check-Status: nur CodeQL, Hassfest (2 Jobs) und `analyze` sind vorhanden und `success`; `ha-tests`, `lint-and-test (3.10–3.13)` und `validate` wurden für Commit `64e0642` nicht angelegt.
- Ursache live belegt: `.github/workflows/ci.yml` triggert `push`/`pull_request` ausschließlich auf `main`. PR #61 ist gestapelt auf `fix/toucaebl51-hardware-gate`, daher startet der CI-Workflow nicht. Ein zeitbegrenzter Waiter lief am 21.12. ohne neue Jobs ab; das ist kein Fehlschlag, aber auch kein grüner CI-Lauf.
- Die lokalen Äquivalente aller CI-Schritte (Unit, HA, Coverage 97,19 %, Ruff, Black, Xenon, mypy) wurden anschließend erfolgreich ausgeführt und in der Tabelle „Verifikation“ dokumentiert.
- Kein Merge, Tag, Release, Review, Label oder Issue-Kommentar; kein Hardware-/Unlock-/Cloud-Schritt.

## O5-Live-Vorprüfung (2026-12-21, read-only)

- `live verifiziert` über den dokumentierten HA-MCP-Leseweg: genau ein geladener `welock_ble`-Config-Entry mit Entitäten `WeLockFMHAE`; keine Config-Entries/Entitäten für `SBR00PRO09` oder `TOUCAEBL51`; Logstufe `WARNING`; 0 passende System-Logeinträge.
- Keine Konfigurationsänderung, kein Service-Call, kein Unlock/Write/Pairing/Reset; keine MAC, Geräte-ID oder Zugangsdaten übernommen.
- Konsequenz: O5 ist jetzt durch die **Geräteverfügbarkeit** blockiert. Die vorbereiteten Spuren A/B bleiben `unbelegt`; `55 31` bleibt ohne autorisierten Write gesperrt. Details: `reports/WeLock_O5_Live_Evidenz_Runbook_2026-12-21.md`.

## Baseline und Owner-Aufrufe (2026-12-21)

- `live verifiziert` (nur Known-Good-Baseline, nicht PR #61): Die erreichbare HA-Instanz meldet für `WeLockFMHAE` Bluetooth `on`, Batterie 96 %, Verbindungsqualität `fair` (0 Fehler / 5 Versuche), RSSI −78 dBm, 5 bestätigte Cloud-Unlocks, letztes Event am 18.12.2026. PR-#61-Code ist dort **nicht** aktiv; daraus folgt keine Regression-Aussage.
- Öffentliche, read-only Owner-Aufrufe mit Zustimmung (Option 2+3) auf Issue #34 (TOUCAEBL51, zwei Captures/Cloud-Korrelation) und Issue #58 (SBR00PRO09, GATT-14-Retry-Log):
  - https://github.com/Ebenhoeh80/welock-bluetooth/issues/34#issuecomment-7919455976
  - https://github.com/Ebenhoeh80/welock-bluetooth/issues/58#issuecomment-7919456465
- Live-Post-Readback: Beide Texte stimmen zeichengenau mit den Entwürfen überein (4088 bzw. 2967 Zeichen), englische Hauptfassung und vollständige deutsche `<details>`-Fassung vorhanden, keine MACs/Kontodaten/Tokens; Issues bleiben `OPEN`.
- Kein Merge, Tag, Release, Review, Label oder Issue-Schließung; kein Unlock/Write/Pairing/Reset; keine Zugangsdaten in Dateien oder Nachrichten übernommen.

## Gremiumsbewertung (vier Perspektiven)

### 1. Integrationstechnik

Kleine, gezielte Änderung am read-only Statuspfad; Unlock-Pfad unverändert. Keine Datenmigration, kein neues Abhängigkeitsformat. Risiko: CLI-Bruch für alte Wrapper-Kommandos; kontrolliert durch Dokumentation und Vertragstests. Der GitHub-CI-Lauf entfällt aufgrund der gestapelten Basis; alle CI-Schritte wurden lokal äquivalent ausgeführt. Bewertung: **bedingt freigebbar**.

### 2. Live-/HAOS-Reife

`unbelegt`. Der Retry ist eine plausible Mitigation für einen transienten Fehler, beweist aber keine stabile Gerätesession, kein Proxy-Verhalten und kein erfolgreiches Setup auf SBR00PRO09. Rollback: Worktree/Branch verwerfen. Bewertung: **nicht freigebbar** ohne Owner-Live-Readback.

### 3. Security-/API-Reife

Vollständige MAC-Maskierung, keine Passwort-/Token-CLI-Argumente, sichere Fehleraggregation, keine Rohframe-/U1-Ausgabe ohne Opt-in. Fail-closed bleibt erhalten. Cloud-Probe ist opt-in und read-only; `--yes` überspringt die Bestätigung und bleibt bewusst dokumentiert. Bewertung: **bedingt freigebbar**; vor Upload eigene Sichtprüfung der Diagnosedateien.

### 4. Gesamtschaubild

Der Worktree ist ein sinnvoller, risikoarmer Kandidat für „Diagnostik reparieren + GATT-14-mitigieren + 19-Byte-Evidenz sichern“. Er ist **kein** Nachweis für vollständige Unterstützung. Bewertung: **lokal weiterhärten ja; Merge/Tag/Release/Public nein**.

## Rollback

Alle Änderungen sind kleine, isolierte Patches ohne persistente Datenänderung. Rollback = Branch/Worktree verwerfen oder einzelne Dateien auf `1635ca9` zurücksetzen. Paket A ist vom Rest trennbar (nur `ble.py` + HA-Tests).

## Freigates (weiterhin gesperrt)

- Commit/Push/PR-Update/Review/Issue-Kommentar/Label/Merge/Tag/Release: ausdrückliche Freigabe nötig.
- Reales SBR00PRO09/TOUCAEBL51, BLE-Adapter/Proxy, HAOS, Unlock-/Write-/Pairing-/Reset-Aktion: Owner-Freigabe nötig.
- Live-Cloud mit echten Zugangsdaten: Owner-Freigabe nötig.
- Behauptung „vollständig unterstützt“: erst nach modell-/szenariospezifischem Live-Nachweis.

## Nächster sinnvoller Schritt nach Freigabe

1. Owner führt read-only Diagnose auf SBR00PRO09 aus (`run_welock_diag`) und liefert redigiertes Bundle/HA-Log.
2. Owner bestätigt für TOUCAEBL51 Cloud-Akzeptanz von `randomFactorData` und die `55 31`-Semantik.
3. Erst mit diesen Belegen: Modellprofile ergänzen, Hardware-Gate gezielt prüfen, Gremium erneut bewerten.
