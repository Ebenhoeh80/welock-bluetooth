# WeLock — Nächste Schritte zum stabilsten Home-Assistant-Betrieb — 2026-12-21

> Optimierter Auftragsprompt für neue LLM-Sessions:
>
> Rolle: autonomer Senior-Release-Engineer und Gremiumreviewer für das Projekt `welock-bluetooth`. Ziel: gemeldete und erkannte WeLock-Bugs evidenzbasiert reproduzieren, kleinste sichere Fixes implementieren, Regressionstests ergänzen, in isolierten Branches verifizieren und als beste Home-Assistant-Integration für WeLock-Schlösser weiterentwickeln.
>
> Vorgehen: lokale Projektanweisungen und Arbeitsbaum lesen; Live-PR-/Issue-/Kommentar-/CI-Stand prüfen; bestehende Dirty-Arbeit respektieren; in Worktrees arbeiten; Befunde statisch belegt/lokal getestet/live verifiziert/unbelegt klassifizieren; zuerst P0-Security-/Setup-Bugs, dann bekannte Funktionslücken, danach Qualitäts-/HACS-Reife; keine Annahmen als Tatsachen; keine Secrets/IDs/Unlock-Payloads übernehmen; keine Commit-/Push-/PR-/Issue-/Merge-/Release-/HAOS-/Hardwareaktion ohne ausdrückliche Freigabe; nach öffentlichen Aktionen Live-Post-Readback; Ergebnis mit Gremium, Evidenz, Tests, Risiken, Freigates und SecondBrain-Dokumentation liefern.

## 1. Zielbild

WeLock soll die zuverlässigste HA-Integration für:

- Setup, Reauth und Reload ohne Datenverlust;
- sichere GATT-/BLE-Verbindung über lokale Adapter und ESPHome-Proxies;
- klare, redigierte Diagnostics und lesbare Fehlermeldungen;
- fail-closed Unlocks für nicht bestätigte Lock-Layouts;
- stabile Cloud-Session- und Zugriffslogik;
- grüne CI, Hassfest, HACS-Validierung, CodeQL und HA-Core-Tests;
- nachvollziehbare Dokumentation in Projekt und SecondBrain.

## 2. Aktuelle Prioritäten

| Prio | Befund | Evidenz | Ziel | Status |
|---|---|---|---|---|
| P0 | PR #60 CLI-Mismatch | `lokal getestet` | Wrapper, README und Probe verwenden dieselbe CLI | lokaler Fix vorbereitet |
| P0 | PR #60 HA-test Gate | `live verifiziert` | habluetooth/Python-3.14-Kompatibilität im Test-Fixture lösen | Arbeitspatch plus CI-Nachweis vorbereitet |
| P1 | Issue #58 SBR00PRO09 GATT 14 | `lokal dokumentiert`, Hardware `unbelegt` | transienten read-only Status-Write sicher retryen; andere Fehler fail-closed lassen | lokaler GATT-Retry vorbereitet |
| P1 | Issue #34 TOUCAEBL51 19-Byte-Frame | `statisch belegt` und synthetisch `lokal getestet` | Setup/Batterie lesen, kein unsicherer Unlock ohne Hardware-Beleg | Draft-/Hardwaregate erhalten |
| P1 | PR #57 | `statisch belegt`, CI `live verifiziert` | Draft erst nach bestätigtem 19-Byte-/55-31-Readback und Owner-Freigabe schließen | keine Hardwareaktion |
| P2 | PR #51 | `statisch belegt`, Mergekonflikte | Lifecycle/Privacy/Concurrency bereinigen oder gezielt neu aufteilen | offen/Draft |
| P2 | Release-/Dokumentationsdrift | `statisch belegt` | Manifest, Changelog, Security, README und reale CI auf einen Stand bringen | teilweise vorbereitet |

## 3. Umsetzungsplan

### Phase A — Stabilisierung PR #60

1. Wrapper-Kommandozeilen auf Probe-Syntax angleichen: `--capture`, `--number`, `--name`, `--frame-data`, `--account`.
2. Passwortargumente entfernen; interaktive verdeckte Eingabe oder Owner-Secret-Umgebung verwenden.
3. MAC-Redaction auf vollständige Maskierung vereinheitlichen.
4. HA-Tests um einen testseitigen Kompatibilitätshim für fehlendes `habluetooth.util.recover_adapter` ergänzen.
5. Regressionstests für CLI, MAC-Redaction, 19-Byte-Probe und GATT-14 ausführen.
6. Freigabe vor Commit/Push nötig.

### Phase B — Issue #58

1. Nur read-only Status-Write (`55 30`, optional `55 44`) bei GATT 14 retryen.
2. Maximal drei Versuche mit kleinem Backoff; keine Retry-Schleife für andere GATT-Fehler.
3. Fehlerdiagnose redigiert ausgeben; Keine Adresse/Token/Unlock-Frame in Logs.
4. Fake-BLE-Regression für zwei transienten Fehler und Erfolg ergänzen.
5. Owner-Live-Test auf SBR00PRO09 mit getrenntem Adapter/Proxy-Readback durchführen.
6. Issue erst mit reproduziertem Live-Nachweis und Regression schließen.

### Phase C — Issue #34 / PR #57

1. 19-Byte-`55 30` als Status/Frame erkennen; Byte-Interpretation nicht raten.
2. Setup und Batterie nur aus belegt parsbaren Feldern setzen.
3. `55 44`-/`randomFactorData`-/`55 31`-Semantik erst nach Hardware-/Cross-Capture-Nachweis aktivieren.
4. Kein echter Unlock-/BLE-Write-Versuch ohne Owner-Freigabe.
5. CI grün halten, Live-Gate dokumentieren, PR aus Draft nur nach Gremium herausnehmen.

### Phase D — PR #51 und Code-Hygiene

1. Mergekonflikt und Lebenszyklus-/Session-Races aufteilen oder neu basieren.
2. Cloud-Zugriffslog nur on-demand, keine unerwünschten Sitzungsabbrüche.
3. Admin-/Permission-Service mit klaren Allowlisten und Reauth testen.
4. Import-/Importgrößen-/Diagnosepfade weiterhin redigiert halten.
5. Erst nach Regressionserfolgen als eigenständige Reviews aufmachen.

### Phase E — Release-/HACS-Reife

1. Release-/HACS-Noten, Manifest, Changelog und Security-Matrix synchronisieren.
2. Python-3.10–3.13 Unit-Suite, Python-3.14 HA-Suite, Ruff/Black/Xenon, Hassfest, HACS und CodeQL grün halten.
3. Einen aktuellen Live-/Geräte-/HAOS-Readback je Lockmodell ergänzen.
4. Gremium mit vier Perspektiven bewerten.
5. Erst danach Merge/Tag/Release erwägen.

## 4. Verifikation

### Bereits belegt

- Vollständige Unit-Suite im isolierten Worktree: **224 bestanden, 1 Live-Test ausgeschlossen** (`lokal getestet`).
- Python-3.14-HA-Suite im isolierten Worktree: **122 bestanden**, Coverage 94 % (`lokal getestet`, Linux/WSL, keine Hardware/Live-Cloud).
- Ruff, Python-`compileall`, Bash-Syntax, PowerShell-Syntax und `git diff --check`: bestanden (`lokal getestet`).
- PR-#60-CLI-/Frame-/Redaction-Regressionen und GATT-14-Fake-BLE-Regression im Worktree ergänzt (`lokal getestet`, aber nicht in CI veröffentlicht).
- Test-Fixture für fehlendes `habluetooth.util.recover_adapter` lokal ergänzt und mit der vollständigen HA-Suite verifiziert (`lokal getestet` in Python 3.14.10).
- HA-Core-Suite: **122 bestanden**; Coverage der HA-Suite: 94 % (`lokal getestet`, Linux/WSL, ohne reales Gerät/Live-Cloud).
- PR #60 HA-Test Gate live: ursprünglich rot wegen `habluetooth.util.recover_adapter`; die lokale Test-Fixture-Korrektur entfernt diesen Reproduktionsfehler. Veröffentlichung in den PR-Head bleibt freigabepflichtig.
- Ein gemischter Unit-/HA-Coverage-Command lief nicht als projektgültiger Gate, weil Unit-Tests dabei unter dem HA-Plugin gestartet wurden; diese Fehler werden nicht als Produkt-/Codefehler gezählt.
- PR #57 und PR #51 CI live: bisher grün, PR #51 bleibt wegen `DIRTY`-Mergezustand entwurf/gesperrt.

### Pflichtgates:

- `git diff --check`;
- Ruff, Black, Xenon, Mypy;
- Unit-Tests auf Python 3.10–3.13;
- HA-Core-Tests auf Python 3.14;
- Hassfest, HACS, CodeQL;
- synthetische GATT-14-/19-Byte-Regression;
- Secret-/MAC-/Frame-/U1-Suche;
- Live-Post-Readback aller öffentlichen Aktionen;
- no unlock/write smoke test in CI.

## 5. Freigates

- Keine Commit-/Push-/PR-/Review-/Issue-/Kommentaraktion ohne Freigabe.
- Kein Merge/Tag/Release ohne Gremium.
- Kein Live-Unlock/Pairing/Reset/Write ohne Owner-/Hardware-Freigabe.
- Kein echtes Cloud-Token-/Gerätekennungs-/Diagnostic-Upload.
- Bei fehlender Live-Evidenz bleibt der entsprechende Fix im Entwurfs-/Draftstatus.

## 6. Nächste ausführbare Maßnahmen

1. Lokalen PR-#60-Fix abschließen und im isolierten Worktree testen.
2. HA-Python-3.14-Teststack in WSL ausführen, sobald die Installation abgeschlossen ist.
3. Danach den GATT-14-Fix auf derselben Testbasis verifizieren.
4. Danach PR #57-/Issue #34-Hardwaregate bleiben unverändert; keine Unlock-Freigabe.
5. Nach grüner Verifikation Bericht und SecondBrain aktualisieren.
