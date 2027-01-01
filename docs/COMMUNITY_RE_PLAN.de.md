# Community-Reverse-Engineering: Plan, Strategie und Lösung

English version: [COMMUNITY_RE_PLAN.md](COMMUNITY_RE_PLAN.md).
Die Schritt-für-Schritt-Anleitung für Schlossbesitzer steht in [COMMUNITY_RE_PLAYBOOK.de.md](COMMUNITY_RE_PLAYBOOK.de.md).
Aktuelle Modellevidenz und Offene-Issue-Prioritäten: [EVIDENCE.de.md](EVIDENCE.de.md).
Stand: `VERIFIED` (statisch belegt + lokal getestet), 01.01.2027. **Keine Live-Hardware-Prüfung**
des Collectors oder der erweiterten Challenge-Probe wird behauptet.

## 1. Ziel und Arbeitsteilung

WeLock verkauft viele Schlossmodelle und Firmwarevarianten. Ein einzelner Maintainer kann nicht
jedes Modell physisch besitzen und untersuchen. Deshalb wird die Arbeit bewusst geteilt:

- **Schlossbesitzer** führen eine rein lesende Analyse auf **eigenem** Schloss, **eigenem** Konto
  und **eigenem** Rechner aus. Sie nutzen gepinnte Skripte, einen festen Ergebnisvertrag und einen
  lokalen Prüfer. Kenntnisse der Integrationsinterna sind nicht nötig.
- **Der Maintainer** prüft maschinell validierte, redigierte Ergebnisse, reproduziert die
  Klassifizierung aus den Beobachtungen, übernimmt nur verifizierte Status-/Akkuzuordnungen in
  kleinen additiven Änderungen mit Regressionstests und entscheidet, ob überhaupt eine
  hardwarekorrelierte Entsperrunterstützung möglich ist.

Niemand muss Passwörter, Tokens, Kontodaten, Bluetooth-Adressen, rohe HCI-Logs oder
Entsperrbefehle senden. Niemand wird gebeten, für dieses Kit eine Entsperrung oder eine
Cloud-Anfrage für einen Entsperrbefehl auszulösen.

## 2. Strategie: vier Gates statt Vermutungen

| Gate | Was es feststellt | Wer | Werkzeug / Artefakt |
|---|---|---|---|
| G1 Rein lesende Erfassung | GATT-Layout, Statusantwort-Formen, Cloud-Akku/Modell | Besitzer | `tools/welock_re_kit.py`, `docs/COMMUNITY_RE_PLAYBOOK.md` |
| G2 Lokaler Vertrag + Redaktion | schema-validiertes, secretfreies Ergebnis mit neu berechnetem Verdict | Rechner des Besitzers | `tools/welock_re_contract.py`, `welock_re_kit.py --analyze` |
| G3 Maintainer-Triage | GET-only-Inbox-Prüfung, Statuszeilen nur mit Feldnamen | Maintainer | `tools/welock_analysis_inbox.py`, `.github/ISSUE_TEMPLATE/community-re-result.yml` |
| G4 Integration | Additiver Code, Regressionstest, CI, Releasegate | Maintainer | `tests/`, `tests_ha/`, `docs/ENGINEERING.md` |

Das Verdict aus G2 wird vom Vertragsprüfer **aus den Beobachtungen neu berechnet**. Ein
Einreicher kann kein Entsperrverhalten durch Bearbeiten des JSON zertifizieren: `verdict_for()`
leitet den Status aus Frame-Layout, NUS-UUIDs und Cloud-Akku-Konsistenz ab und setzt
`challenge_field_verified` sowie `unlock_verified` immer auf `false`.

## 3. Evidenzstufen für Schlossunterstützung

| Stufe | Bedeutung | Nötige Evidenz | Integrationspolitik |
|---|---|---|---|
| **S0 — Status/Akku bereit** | Standard-NUS-UUIDs, >=2 identische `55 30`-4-Byte-Antworten, Akkubyte passt zum Cloud-Wert | G1 + G2 + G3, `READY_FOR_STATUS_SUPPORT` | Kleine additive Modell-/Parser-Zuordnung + Regressionstest. Keine Entsperränderung. |
| **S1 - experimenteller Extended-Status** | `55 30`-19-Byte-Antwortfamilie, Byte 2 passt zum Cloud-Akku; Schema 3 akzeptiert zusätzlich höchstens 1 Prozentpunkt Abweichung, wenn mindestens zwei konsistente 19-Byte-Antworten denselben Byte-2-Wert haben und keine unbekannte `55 30`-Form vorliegt | G1 + G2 + G3, `EXPERIMENTAL_19B_FALLBACK` | Rein lesende Einrichtung/Batterie mit dokumentierter Evidenznotiz; Unlock bleibt fail-closed. Aktuelles TOUCAEBL51 bietet kein experimentelles Unlock-Opt-in an (Issue #34). |
| **S2 — unbekannt / Statusvariante** | 5-Byte-`55 44 00 ...`-Familie, Timeouts, nichtstandard-GATT oder gemischte Layouts | G1 + G2 + G3, `NEEDS_MORE_DATA` | Explizit erkennen und vor Cloud-/Unlock-Schritt stoppen; keine Payload erfinden. |
| **U — Entsperrung** | Mechanische Entsperrung korreliert mit modellspezifischer Befehlsquelle | Separate gekoppelte App-/Hardware-Aufnahme, mechanische Prüfung, Maintainer-Review | Nie aus einer Statusaufnahme ableiten; keine öffentlichen Unlock-Payloads oder Challenge-Vermutungen. |

Diese Trennung ist bewusst: Eine Status-Frame-Klassifizierung ist **kein** Beweis für einen
Entsperrbefehl, ein Challenge-Offset oder eine lokale Befehlstabelle.

## 4. Werkzeugkarte und Sicherheitsgrenzen

Das Repository enthält bereits eine große Werkzeugsammlung; das Kit nutzt bewährte Teile wieder
auf, statt sie zu duplizieren:

- **Unverändert wiederverwendet (rein lesend):** `tools/welock_owner_analysis.py` (Disclaimer,
  `ReadOnlyLock`, `SECRET_PATTERNS`, atomares nicht überschreibendes `write_document`),
  `tools/welock_protocol.py` (`BATTERY_REQUEST`, `STATUS_REQUEST`, NUS-UUIDs), lesende
  Cloud-Endpunkte in `tools/welock_cloud_login.py` (`DEVICES_PATH`).
- **Neu in diesem Kit:** `tools/welock_re_kit.py` (GATT-Inventar, `55 30`-/optional `55 44`-
  Erfassung, Erfassungsausgang, Formen-Clustering, Vorschau, `--analyze`),
  `tools/welock_re_contract.py` (Schema 3, Altprüfung für Schema 2, neu berechnetes Verdict,
  Redaktionsprüfung).
- **Additiv erweitert:** `tools/welock_analysis_inbox.py` akzeptiert Schema 1
  (`welock_owner_analysis`), Schema 2 und Schema 3 (`welock_re_kit`) mit GET-only `gh api`.
  `tools/welock_challenge_probe.py` akzeptiert 4-40-Byte-Statusframes mit `55 30` oder `55 44`;
  er sendet weiterhin nichts an das Schloss und fragt für Kandidatenfelder den
  Cloud-Unlock-Command-Endpunkt (bis zu 112 Anfragen bei einem 40-Byte-Frame).
- **Neues Formular:** `.github/ISSUE_TEMPLATE/community-re-result.yml`.

Harte Sicherheitsregeln im Code, nicht nur im Text:

1. `ReadOnlyReLock.write()` akzeptiert **ausschließlich** `BATTERY_REQUEST` (`55 30` + 13
   Nullbytes) und `STATUS_REQUEST` (`55 44` + 28 Nullbytes) auf `WRITE_UUID`. Jeder andere
   Payload, einschließlich `U1...`-Befehle, löst `PermissionError` aus.
2. Das Kit importiert oder ruft `request_unlock_command()` und keinen Cloud-Unlock-Endpunkt auf.
3. Es gibt keinen `--yes`-Schalter und kein nichtinteraktives Speichern. Die exakte Phrase
   `I UNDERSTAND AND ACCEPT` und ein separates `yes` vor dem Speichern sind erforderlich.
4. Frames unbekannter Länge werden niemals als Roh-Hex gespeichert. Schema 3 erfasst nur
   datenschutzsichere Form-Metadaten: `header_match` (Beginnt der Frame mit dem Anfrage-Header?)
   und `position_matches` (Positionen gleich dem ersten Frame derselben Anfrage-/Längengruppe).
   Die Formen melden `constant_positions`, `varying_positions` und `header_match_count`; daraus
   sind keine Byte-Werte und keine Gleichheit zwischen Positionen ableitbar. Frames länger als
   64 Byte behalten nur Länge und Anzahl. Bekannte Längen (0, 4, 19 Bytes) folgen der bisherigen
   Owner-Analysis-Richtlinie. `capture` speichert `completed`, `stop_reason`, `stopped_request`,
   `stopped_step` und `notify_stop_error`, damit abgebrochene Teilerfassungen explizit und
   schema-konform bleiben.
   In Schema 3 mit Kit-`tool_version "3"` erlaubt die 19-Byte-Akkustand-Prüfung höchstens
   1 Prozentpunkt Abweichung, wenn mindestens zwei konsistente 19-Byte-Antworten denselben
   Byte-2-Wert haben und keine unbekannte `55 30`-Form vorliegt; der 4-Byte-Pfad, Schema 2 und
   bestehende Schema-3-Dateien mit `tool_version "2"` bleiben exakt.
5. `save_checked()` weist das Dokument zurück, wenn `find_secrets()` eine Bluetooth-Adresse,
   E-Mail, `U1...`-Befehl oder bekannte Besitzerkennung findet oder der Vertragsprüfer einen
   Fehler meldet.

## 5. Fahrplan

### Phase 1 — Kit veröffentlichen (diese Änderung)
- [x] Vertrag Schema 2 mit neu berechnetem Verdict und strikter Redaktion.
- [x] Rein lesender Collector + Offline-Prüfer `--analyze`.
- [x] Additive Inbox-Unterstützung für Schema 2.
- [x] Zweisprachiger Plan, Playbook, Issue-Formular und Index-Links.
- [x] Regressionstests für Vertrag, Schreibgate, Redaktion und Inbox.
- [x] PR-Review, grüne CI, Merge nach `main` (#70, #71).

### Phase 2 — Erste echte Besitzerergebnisse (Schema 3)
- Besitzer der offenen Hardware-Issues (#34 TOUCAEBL51, #58 SBR00PRO09, #67 TouchEBL41) führen
  das Kit auf eigenen Geräten aus und reichen das redigierte JSON über das neue Formular ein.
- Issue #58 meldete eine 5-Byte-`55 30`-Antwort, deren Bytepositionen zuvor verloren gingen;
  Issue #34 meldete einen Write-Abbruch nach teilweisen `55 30`-Frames. Schema 3 erhält genau
  dafür Header-Treffer, konstante/wechselnde Positionen und den Erfassungsausgang; die
  Challenge-Probe kann nun 4-40-Byte-`55 30`/`55 44`-Frames prüfen.
- Maintainer führt `welock_analysis_inbox.py` aus und dokumentiert
  `READY_FOR_STATUS_SUPPORT` / `EXPERIMENTAL_19B_FALLBACK` / `NEEDS_MORE_DATA` je Issue mit
  Evidenzstufe.
- Keine neuen Entsperrbehauptungen ohne gekoppelte Hardware- und App-Evidenz.

### Phase 3 — Additive Integration pro verifiziertem Modell
- Bei `READY_FOR_STATUS_SUPPORT`: Modell additiv in Status-/Akkounterstützung aufnehmen, mit
  Unit-Test auf redigierte Frame-Form und Evidenznotiz (Datum, Modell, Verdict).
- Bei `EXPERIMENTAL_19B_FALLBACK`: Fail-Closed-Grenze beibehalten (kein sichtbares Unlock-Opt-in);
  die lokale Befehlstabelle erst erweitern, wenn Challenge-Semantik unabhängig bewiesen ist.
- Bei `NEEDS_MORE_DATA`: präzise nächste rein lesende Erfassungsschritte veröffentlichen; nie
  eine Payload raten.

### Phase 4 — Laufendes Qualitätsgate
- Jede neue Modellzuordnung muss bestehende Entity-/Device-/Unique-ID-Pfade erhalten, einen
  Regressionstest ergänzen und Ruff, Black, pytest, HA-Tests, Hassfest, HACS sowie
  Secret-/Redaktionsprüfungen bestehen.
- Kein stabiles Release-Tag ohne Vier-Perspektiven-Gremium (Integration, Live-/HA-Reife,
  Security-/API-Reife, Gesamtschaubild) und explizite Live-Evidenz.

## 6. Bekannte Grenzen und Nichtziele

- **Nicht live verifiziert:** der Collector hat Unit-Tests mit Fake-BLE-/Cloud-Clients; echte
  Hardwareaufnahmen werden in Phase 2 von Besitzern erwartet.
- **Keine Aussage zu App-seitigen Protokollen:** das Kit rekonstruiert keine HCI-Snoops,
  Cloud-Schlüssel, Reset-/Aktivierungs-Opcodes oder Entsperr-Payloads.
- **Bestehende Tool-Risiken bleiben außerhalb:** `welock_unlock.py`,
  `welock_offline_oracle.py`, `welock_challenge_probe.py` und andere Legacy-Forschungstools
  können Writes oder viele Cloud-Befehlsanfragen senden (die erweiterte Challenge-Probe stellt
  bis zu 112 Cloud-Anfragen pro 40-Byte-Frame und Capture, kann die App-Sitzung beenden und
  sendet nie an das Schloss). Wer diesem Playbook folgt, braucht sie nicht. Das Verschärfen
  dieser Legacy-Gates ist eine eigene Aufgabe.
- **Kein Zugriff auf fremde Geräte oder Konten:** das Kit gegen ein fremdes Schloss auszuführen,
  ist ausgeschlossen und durch Disclaimer sowie Issue-Bestätigungen untersagt.

## 7. Verwandte Dokumente

- [Community-Playbook](COMMUNITY_RE_PLAYBOOK.de.md) · [English](COMMUNITY_RE_PLAYBOOK.md)
- [Owner-Analysis](OWNER_ANALYSIS.de.md) (bisheriger Minimalpfad mit 5 Frames, bleibt supported)
- [Protokoll](PROTOCOL.de.md) · [Engineering](ENGINEERING.de.md) · [Betrieb](OPERATIONS.de.md)
- [Diagnose-Werkzeuge](../tools/README.md) · [Sicherheitsrichtlinie](../SECURITY.md)
