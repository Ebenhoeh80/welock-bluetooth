# Changelog

Englische Fassung: [CHANGELOG.md](CHANGELOG.md).

Alle nennenswerten Änderungen an diesem Projekt werden in dieser Datei dokumentiert.

Das Format basiert auf [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
und dieses Projekt folgt [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Hinzugefügt
- Ausdrücklicher, nur für Administratoren bestimmter Zeitsync-Dienst `welock_ble.sync_time`
  (`device_id`, ausdrückliche IANA-`time_zone`), statisch aus App 4.5.8 abgeleitet: frische
  `55 30`-Challenge auf derselben BLE-Verbindung, Cloud-Befehl von `/Command/DeviceSyncTime` (V1)
  oder `/Command/DeviceSyncTimeV2` (V2, Produkttyp größer 19 wie `SECBREBL01` Produkttyp 24),
  einmaliger Write in 20-Byte-Chunks, Offset-Prüfung vor dem Write und ehrliche Ergebnisse
  `confirmed`/`unconfirmed`/`unknown`/`failed`. Nur `SECBREBL01` aktiviert ihn (`cloud_time_sync`,
  `time_sync_product_types=(24,)`); kein Auto-Sync, kein Retry, kein Fallback auf die Host-Zeitzone
  und keine behauptete Hardwarebestätigung.
- `time_sync.py` als pure Helfer für ausdrückliche IANA-Zonenprüfung, UTC-Versatz/DST aus einem
  Zeitpunkt und die App-Zeitformel, Herstellerdaten-`PcbInfo`-Parsing und V1/V2-Variantenwahl
  (ausgeschlossene `NO_CK`- und unbekannte Produkttypen werden abgelehnt).
- Zeitsync-Notifications auf sichere Metadaten reduziert (`55 39` gemappt Erfolg/Fehler, `55 30`
  unconfirmed, sonst/Timeout unknown); Trace-Events, Diagnose und Übersetzungen (`strings.json`,
  `en`/`de`/`es`/`fr` Dienste und Exception-Schlüssel) umfassen Dienst, Ablehnungsschlüssel,
  Capability-Flags und letztes Ergebnis ohne Zeit-/Offsetwerte, Befehle oder Frames.
- Explizite Capability-Matrix pro Modell in `models.py` (`ble_transport`, `cloud_ble_unlock`,
  `time_sync_required`, `verified`) mit fail-closed Prüfungen bei der Konstruktion. Nur das
  hardwareverifizierte `SECBREBL01` aktiviert Cloud-gestütztes BLE-Entsperren; `TOUCAEBL51`
  bleibt fail-closed mit intaktem Setup und Akku aus Byte 2, und sein vollständiger
  `randomFactorData`-Forschungspfad bleibt getrennt; `SBR00PRO09`, `TOUCHEBL63` und
  `TouchEBL41` bleiben deaktiviert/unverifiziert.
- Cloud-Client mit Token-Cache `WeLockCloudAssistClient` für den Coordinator: In-Memory-Cache
  begrenzt durch TTL und JWT-`exp`, deterministische einmalige Login-Erneuerung bei HTTP 401/403,
  konfigurierter Gesamt-Timeout, keine Redirects und keine Secrets/Tokens/Konten in Logs.
  Config Flow und Berechtigungsdienst behalten den Einmal-Token-Client.
- Strukturierte redigierte Trace-Events für Auth, GATT-Schritte, Retries, ACK-Metadaten,
  Teardown und Unlock-Ergebnisse; Diagnosedaten enthalten Capability-Flags und den begrenzten
  redigierten Trace-Ring. `tools/welock_trace_bundle.py` erzeugt aus Diagnose-/Trace-JSON,
  JSONL oder Logausschnitten ein reproduzierbares redigiertes Bundle für Issue-Berichte.
- Sichere ACK-Metadaten (`family`, `code`, `length`, `mapped`) für Benachrichtigungen nach dem
  Unlock-Befehl, ohne Roh-Frames offenzulegen; mehrdeutige `55 31`-Semantik bleibt ausdrücklich
  ungemappt.
- Zweisprachige Issue-Austauschvorlagen in `docs/ISSUE_EXCHANGE_TEMPLATES.md` und
  `docs/ISSUE_EXCHANGE_TEMPLATES.de.md` für #34, #58 und #67 (keine automatischen Issue-Kommentare).
- Zweisprachiges Evidenz- und Statusregister (`docs/EVIDENCE.md`, `docs/EVIDENCE.de.md`) mit
  verifiziertem Repository-/Releasestand, Modellevidenzstufen, Offene-Issue-Prioritäten,
  Verifikationsmatrix und maschinenlesbarem Status-Snapshot. Verlinkt aus README,
  Community-RE-Plan und Tools-README; ein Unit-Test prüft Snapshot-JSON und Sprachlink-Paar.

### Geändert
- Der Coordinator nutzt den Cloud-Client mit Token-Cache für das verifizierte Cloud-gestützte
  BLE-Entsperren und bedarfsgesteuerte Cloud-Aufrufe; `experimental_unlock` bleibt ein reiner
  Kompatibilitätsschalter ohne Auto-Aktivierung, und kein Modell aktiviert ihn standardmäßig.
  Unlock-Writes werden nie wiederholt; nur rein lesende Statusanfragen behalten den engen
  GATT-14-Retry. Teardown protokolliert Stop-/Disconnect-Ergebnisse nur als Klassennamen.
- Diagnosedaten zeigen zusätzlich `cloud_time_sync`, `time_sync_allowed` und die letzten sicheren
  Zeitsync-Ergebnis-Metadaten neben den Capability-Flags und dem redigierten Trace-Ende.
- Die Dokumentation entspricht jetzt dem fail-closed Codezustand für TOUCAEBL51: Einrichtung und
  Batterieanzeige aus Byte 2 bleiben unterstützt, Unlock bleibt deaktiviert und kein Modell bietet
  ein sichtbares experimentelles Opt-in an; die vollständige `randomFactorData`-Cloud-Prüfung wird
  als Forschungswerkzeug-Pfad statt als Live-Unlock der Integration beschrieben.

## [3.3.0-rc.4] - 2026-12-27

### Hinzugefügt
- Community-Reverse-Engineering-Kit für Besitzer: `tools/welock_re_kit.py` liest das
  GATT-Inventar, sendet nur die bekannten rein lesenden Statusanfragen (`55 30` und optional
  `55 44`), redigiert unbekannte Frame-Layouts, zeigt eine Vorschau ohne Rohframes und speichert
  genau eine lokale JSON-Datei erst nach der exakten Bestätigungsphrase und einem separaten
  `yes`. `tools/welock_re_contract.py` prüft Schema 3 und berechnet das Verdict fail-closed neu,
  ohne Challenge- oder Unlock-Behauptung. `tools/welock_analysis_inbox.py` akzeptiert Schema 1, 2
  und 3 mit GET-only-Zugriff. Ein zweisprachiges Playbook, ein Plan und das Issue-Formular
  `Community reverse-engineering result` dokumentieren den Ablauf. Teilerfassungen bleiben
  erhalten, wenn ein späterer BLE-Write oder das GATT-Cleanup scheitert.
- Schema-3-Formmetadaten für unbekannte Frame-Layouts erfassen nur, ob der erwartete Header
  passte und welche Bytepositionen relativ zum ersten Frame derselben Anfrage-/Längengruppe
  konstant bleiben oder wechseln, sowie den Erfassungsausgang (`completed`, `stop_reason`,
  `stopped_request`, `stopped_step`, `notify_stop_error`). Keine rohen unbekannten Bytes werden
  gespeichert. Schema-2-Ergebnisdateien älterer Kit-Revisionen bleiben mit `--analyze` und der
  Inbox lesbar.
- `tools/welock_challenge_probe.py` akzeptiert 4-40-Byte-Statusframes mit `55 30` oder `55 44`
  und sendet weiterhin nichts an das Schloss. Der Standard für das Akku-Byte gilt nur für die
  dokumentierten 19-Byte- und 4-Byte-`55 30`-Layouts; andere Layouts verlangen ein
  ausdrückliches `--battery`.

### Geändert
- Eine abgebrochene Erfassung oder ein fehlgeschlagenes Beenden der Benachrichtigung liefert
  jetzt `NEEDS_MORE_DATA` mit dem ausdrücklichen Grund `capture_interrupted` oder
  `notify_stop_failed` statt eines Ready-Verdicts.
- `--analyze` und die Vorschau zeigen den Erfassungszustand (vollständig oder abgebrochen).

## [3.3.0-rc.3] - 2026-12-25

### Hinzugefügt
- Ein Zeitstempel der letzten Batterielesung und die Bluetooth-Herkunft zeigen Alter und Quelle
  des letzten brauchbaren Werts ohne zusätzliche Verbindungen. Wert und Zeitstempel sind nach
  Neuladen oder Neustart zunächst unbekannt; fehlgeschlagene und nicht dekodierbare Lesungen
  erhalten den vorherigen Wert.
- Der Admin-Dienst `welock_ble.fetch_permissions` liefert auf Abruf eine gefilterte Cloud-Berechtigungsübersicht für ein ausgewähltes Gerät. Lokale Profile bleiben unbekannt; die Aktion erzeugt keinen Sensor oder Recorder-Zustand. Die Cloud-Anmeldung kann die WeLock-App abmelden.
- Das Cloud-Zutrittsprotokoll auf Abruf unterstützt Geräteauswahl und Seiten, begrenzt
  gespeicherte Schnappschüsse, Frische-/Fehlerangaben und konservative `welock_ble_access`-
  Ereignisse. Bestehende Aufrufe ohne Gerät fragen weiterhin alle geladenen Schlösser ab.
  Die erste Seite bildet eine ereignisfreie Baseline; fehlende IDs oder Überlappung können
  die Erkennung verhindern. Der Cloud-Login beendet weiterhin App-Sitzungen.
- Die App-Klassifikation `FP1` für Zustand 1 erscheint zusätzlich als `method_detail`;
  das bisherige `method` bleibt `local`. Dies ist keine Hardware-Verifikation.

### Behoben
- Linux- und PowerShell-Diagnose-Wrapper stellen jetzt `--include-raw-frames` / `-IncludeRawFrames` bereit, damit Owner exakte, rein lesende BLE-Rahmen mit demselben Ein-Befehl-Bundle- und Logablauf erfassen können.
- Die beobachtete 5-Byte-TOUCAEBL51-Antwortfamilie `55 44 00 <wechselnd> <wechselnd>` wird nun ausdrücklich erkannt; das finale Byte wird nicht als fest angenommen. Diagnostik unterscheidet „keine erkannte Antwort“ von „unbekannte Antwort empfangen“, bleibt fail-closed und fordert für diese Form weder Cloud noch Unlock-Write an.
- Cloud-Anmeldung und Anfrage werden kontobezogen über alle Integrations-Clients einschließlich
  Einrichtung und Neuanmeldung serialisiert, damit parallele Vorgänge ihre Tokens nicht gegenseitig
  ungültig machen. Bei Fehlern oder Abbruch wird das Token der Anfrage gelöscht; Unlock-Anfragen
  werden nicht automatisch wiederholt. Die Abstimmung gilt nur innerhalb des Prozesses, fasst
  Kontonamen nach Entfernen äußerer Leerzeichen und ohne Beachtung der Groß-/Kleinschreibung
  zusammen und kann Anmeldungen durch die App, andere Prozesse oder unbekannte Konto-Aliase nicht
  verhindern. Nach Timeout oder Abbruch kann die Cloud eine frühere Anfrage noch abschließen; deren
  Ausgang ist unbekannt. Gleichzeitige Zugriffe auf dasselbe Konto aus verschiedenen Eventloops
  werden sicher abgewiesen, statt ein nicht loop-sicheres Lock zu teilen.
- Fehlerhafte Cloud-Zutrittsantworten erscheinen nicht mehr als erfolgreiches leeres
  Protokoll.
- Eine nicht dekodierbare oder ungültige Batterielesung löst jetzt wie ein BLE-Fehler einen kurzen Wiederholungsversuch aus.

## [3.3.0-rc.2] - 2026-12-15

### Hinzugefügt
- Zweisprachige Referenzen für Architektur, API und Betrieb mit Evidenzgrenzen für Befehle, Persistenz, Lebenszyklus, Diagnostics und Sicherheit ergänzt.
- Hardware-Gate und rein lesende 19-Byte-TOUCAEBL51-Capture-Unterstützung ergänzt. Kein Live-Unlock oder bestätigtes 55-31-Ergebnis, bevor Echo- und Suffix-Semantik bewiesen sind.
- Technischen Dokumentationsindex in englische und deutsche README eingebunden.

### Behoben
- Der `--frame-data`-Challenge-Probe meldet jetzt einen sicheren, begrenzten Cloud-/Anfrage-Fehlerhinweis statt einer generischen Fehlermeldung. Dadurch lässt sich eine fehlgeschlagene TOUCAEBL51-Capture-Korrelation diagnostizieren, ohne private Daten offenzulegen.

## [3.3.0-rc.1] - 2026-12-14

### Hinzugefügt
- Für TOUCAEBL51 gibt es jetzt eine explizite experimentelle Unlock-Option. Sie bleibt standardmäßig aus, verwendet keine lokale Befehlstabelle und sendet den 19-Byte-`55 30`-Rahmen als validiertes `randomFactorData` mit dem Akku aus Byte 2.

### Behoben
- Der experimentelle TOUCAEBL51-Pfad erfindet kein Challenge-Feld und wechselt nicht auf `55 44`. Er wartet vor einer Hardwarebestätigung auf eine 5-Byte-Antwort `55 31 01 ...`; unbekannte Layouts bleiben fail-closed.


## [3.2.0-rc.2] - 2026-12-11

Pre-Release. Das Entsperren eines TOUCAEBL51 bleibt experimentell und ist **nicht** an Hardware
bestätigt. Der bestehende, aus der App abgeleitete Pfad akzeptiert nur Statustypen `0x11`–`0x14`
(mindestens 9 Byte). Die drei beobachteten 5-Byte-Antworten des Besitzers auf `55 44` haben Typ
`0x00`; sie werden ignoriert und der Versuch endet vor Cloud-Aufruf oder Schreiben eines
Entsperrbefehls. Ihre Bedeutung ist unbekannt. Andere Modelle bleiben unverändert.

### Geändert
- Die 30 Byte lange App-Statusanfrage `55 44` wird mit bestätigtem GATT-Write gesendet, passend zur
  erfolgreichen rein lesenden Übertragung des Besitzers. Das bestätigt nur den ATT-Transport, nicht
  die Verarbeitung durch das Schloss.
- Die Dokumentation stellt klar, dass nicht belegt ist, ob der separate `55 44`-Statusvorgang der APK
  den TOUCAEBL51-Unlock-Challenge-Pfad bildet.

### Behoben
- Regressionstests decken die drei rein lesenden 5-Byte-Antworten des Besitzers auf `55 44` (Typ
  `0x00`) ab. Sie passen nicht zum aus der App abgeleiteten Parser und werden ignoriert; der Austausch
  bricht fail-closed vor Cloud-Aufruf oder Unlock-Befehl ab. Die Feldbedeutungen bleiben unbekannt.

## [3.2.0-rc.1] - 2026-12-10

Pre-Release. Das Entsperren eines TOUCAEBL51 ist ein **Experiment**: Das Antwortlayout ist am
Gerät nicht bestätigt, ein Entsperren kann daher fehlschlagen, und die Cloud-Anmeldung beendet
wie bisher die WeLock-App-Sitzung. Andere Modelle bleiben unverändert.

### Hinzugefügt
- Experimentelles Entsperren für TOUCAEBL51 mit dem zweistufigen Austausch der App: Zuerst wird die
  `55 30`-Akkantwort gelesen, dann wird das Schloss mit `55 44` nachgefragt, und Challenge, Akkustand
  und Frame-Hex aus dieser Antwort gehen an den Cloud-Befehl (`randomFactorData`). Das Rahmenlayout
  stammt aus der Analyse der App-Version 4.5.8 (Antworttypen `0x11`-`0x14`, Challenge an Byte 6,
  Akku an Byte 8) und ist am Gerät noch nicht bestätigt. Der Akkusensor nutzt weiter den verifizierten
  `55 30`-Rahmen.
- Die lokale Befehlstabelle wird für dieses Modell nicht genutzt: Sie ist in den Optionen ausgeblendet
  und wird beim Import abgelehnt, weil das Modell immer die Cloud fragt.

### Geändert
- `tools/ble_battery.py --status` ist rein lesend: Es sendet `55 30` und `55 44` und gibt jeden
  Antwortrahmen mit den dekodierten Feldern aus. `tools/welock_command_probe.py --app-status` liest
  die Challenge über die Statusanfrage der App; im Probe-Modus wird weiterhin kein Befehl
  geschrieben.

## [3.1.0] - 2026-12-09

### Hinzugefügt
- Batteriestand für TOUCAEBL51-Schlösser, gelesen aus Byte 2 der 19-Byte-Statusantwort (0–100 %). Issue #34 hat ihn gegen den Cloud-Wert gemessen (60 % und 86 %). Die Warnung bei schwachem Akku (unter 20 %) gilt für diese Schlösser ebenfalls. Andere Modelle bleiben unverändert, das Entsperren des TOUCAEBL51 bleibt nicht verfügbar.
- Besitzer-Analyse-Skript `tools/welock_owner_analysis.py` (mit `tools/welock_cloud_login.py` und
  `tools/welock_protocol.py`). Es liest dein Schloss aus und schreibt eine JSON-Datei für eine
  Support-Anfrage. Mit `--explain` zeigt es den Ablauf, verlangt eine Bestätigung, zeigt eine Vorschau
  und speichert erst nach deiner Zustimmung. Anleitung: [docs/OWNER_ANALYSIS.de.md](docs/OWNER_ANALYSIS.de.md).
- Issue-Formular „Owner Analysis“ und das lesende Prüfwerkzeug `tools/welock_analysis_inbox.py` für den
  Maintainer.
- Ein Register bekannter Schlossmodelle (SECBREBL01, TOUCAEBL51, TOUCHEBL63) mit ihren Statuslayouts.
  Es wird im Verbindungsablauf noch nicht genutzt.

### Behoben
- Das Challenge-Werkzeug `tools/welock_challenge_probe.py` prüft Byte 2 zusätzlich als
  Challenge-Kandidaten und geht nicht mehr davon aus, dass Byte 2 der Akku ist.

## [3.0.3] - 2026-12-08

### Hinzugefügt
- Französische (`README.fr.md`) und spanische (`README.es.md`) READMEs. Die Sprachleisten aller README-Fassungen führen English, Deutsch, Français und Español auf; der Satz zur Projektdokumentation in der englischen und deutschen README nennt alle vier.

### Behoben
- Schlösser, die auf die Statusanfrage mit einem 19-Byte-Frame statt dem bekannten 4-Byte-Frame antworten (toucaebl51, [Issue #34](https://github.com/Ebenhoeh80/welock-bluetooth/issues/34)), lassen sich wieder einrichten. Die Statusprüfung akzeptiert diese Antwort, ohne daraus Batteriestand oder Challenge-Wert zu lesen. Entsperren mit diesem Format wird abgelehnt, bis das Format bekannt ist; es wird nie ein Befehl aus geratenen Werten gebaut.

## [3.0.2] - 2026-11-29

Dokumentations- und Wartungsrelease. Entsperrprotokoll, Entitäten und Laufzeitverhalten sind unverändert.

### Hinzugefügt
- Deutsche Protokollnotizen ([`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)) mit Gegenlinks in beiden
  Protokollseiten und beiden READMEs.
- Deutsches Changelog (`CHANGELOG.de.md`) und deutsche Release-Anleitung (`RELEASING.de.md`). Der
  Release-Workflow hängt jetzt den deutschen Changelog-Abschnitt an die Release-Notes an, und die
  Tests prüfen, dass beide Changelogs einen nicht leeren Abschnitt für die aktuelle Version haben.
- Deutsche Techniknotizen ([`docs/ENGINEERING.de.md`](docs/ENGINEERING.de.md), kurz nach 3.0.1
  zusammengeführt) sind Teil dieses Releases.

### Geändert
- CI-Abhängigkeiten: `actions/checkout` v7, CodeQL-Aktionen v4 (in Dependabot gruppiert, damit
  `init` und `analyze` immer zusammen aktualisiert werden) und der hassfest-Checkout.

## [3.0.1] - 2026-11-26

Sicherheitskorrektur für die Prüfung des HACS-Default-Repositories. Das Entsperrprotokoll ist unverändert.

### Sicherheit
- `welock_ble.import_commands` und `welock_ble.clear_commands` sind jetzt mit
  `async_register_admin_service` registriert. Gespeicherte Entsperrbefehle sind Zugangsdaten für ein
  physisches Schloss, daher dürfen nur Home-Assistant-Administratoren die Tabelle importieren oder
  löschen. Der Import liefert weiterhin seine Zusammenfassung (`added`, `unchanged`, `conflicts`,
  `known`) und gibt niemals Befehlsbytes zurück.

### Geändert
- Die minimale Home-Assistant-Version ist jetzt 2025.7.0: das ist die erste Version, in der
  `async_register_admin_service` `supports_response` akzeptiert, was nötig ist, um das
  Importergebnis zu erhalten. Die HACS-Installationsanleitung beginnt jetzt mit der Suche im
  Standardkatalog und behält die Schritte für das benutzerdefinierte Repository als Fallback.

## [3.0.0] - 2026-11-24

Breaking Release für die Prüfung des HACS-Default-Repositories. Das Entsperrprotokoll selbst ist unverändert.

### Geändert
- **Die Integrationsdomäne ist jetzt `welock_ble`** (vorher `welock`). Die Domäne `welock` gehört
  zur Cloud-/WIFIBOX-Integration bereits im HACS-Katalog; beide installierten nach
  `custom_components/welock` und überschrieben sich gegenseitig. Installationsordner,
  Manifest-Domäne, Dienste (`welock_ble.fetch_access_log`, `welock_ble.import_commands`,
  `welock_ble.clear_commands`), Gerätekennung, Diagnose, Entity-IDs und Release-Zip
  (`welock_ble.zip`) folgen der neuen Domäne. Bestehende Installationen müssen die alte
  Integration entfernen und erneut hinzufügen; eine Befehlstabelle ggf. erneut importieren.
- **Entsperrbefehle werden nur gelernt, solange Offline unlock aktiviert ist.** Früher wurde
  jede Cloud-Antwort in die Tabelle geschrieben, auch wenn der Schalter aus war (bis zu 256
  Befehle pro Schloss in `.storage` und in jedem Backup). Bei ausgeschaltetem Schalter wird die
  Cloud weiterhin gefragt, aber nichts gespeichert; ein expliziter Tabellenimport bleibt unberührt.
  README (en/de), SECURITY.md, Protokoll-/Techniknotizen, Tool-Dokumentation, Options-/Diensttexte
  und alle vier Übersetzungen wurden aktualisiert.
- Die HACS-Einreichung und der Release-Workflow nutzen jetzt die neue Domäne und den Zip-Asset-Namen.

### Hinzugefügt
- Regressionstests für „kein Lernen bei ausgeschaltetem Schalter", sowohl in den Unit-Tests als
  auch in den echten Home-Assistant-Core-Tests.

## [2.6.1] - 2026-11-23

Patch-Release. Der Pfad für den Entsperrbefehl, die Entity-IDs, die Identität des Eintrags und die
gelernte Befehlstabelle sind unverändert.

### Behoben
- **Ein hängengebliebener Bluetooth-Disconnect kann das Schloss nicht mehr blockieren.** Das
  Schließen der Verbindung ist zeitbegrenzt (5 s pro Schritt). Früher hinterließ ein Proxy, der nie
  auf einen Disconnect antwortete, den einzelnen Slot pro Schloss reserviert, sodass spätere
  Entsperrungen als `lock_busy` abgelehnt und Batterieauslesungen übersprungen wurden.
- **Ein fehlgeschlagener Übergabeschritt gibt den Slot wieder frei.** Wenn Home Assistant die
  Hintergrundaufgabe zum Schließen der Verbindung nicht planen kann, wird die Verbindung
  synchron geschlossen und das BLE-Schloss freigegeben. Früher blieb der Slot bis zum Neuladen
  des Eintrags belegt.
- **Beschädigter Befehlsspeicher verhindert nicht mehr das Setup.** Ein `commands`-Wert mit
  falscher Struktur (Liste, Zeichenkette, Zahl) wird beim Laden ignoriert, statt eine
  `AttributeError` auszulösen und den gesamten Eintrag scheitern zu lassen.
- **Reparaturhinweise verschwinden beim Entladen.** Sie werden beim Entladen des Eintrags
  ausdrücklich gelöscht, damit sie kein Schloss beschreiben, das nicht mehr geladen ist.
- **Das WeLock-Konto wird beim Cloud-Login nicht mehr in Debug-Logs geschrieben.** Die Diagnose
  schwärzt es bereits.

### Hinzugefügt
- **Konsistenzprüfungen für Releases:** die Tests schlagen jetzt fehl, wenn die Manifest-Version,
  `pyproject.toml` und `EXPECTED_VERSION` auseinanderlaufen oder wenn `CHANGELOG.md` keinen
  nicht leeren Abschnitt für die Version enthält. `RELEASING.md` listet alle CI-Prüfungen.
- **Regressionstests** für die zeitbegrenzte Beendigung, die fehlgeschlagene Übergabe,
  beschädigten Speicher, die Bereinigung von Hinweisen beim Entladen und den Login-Log.

### Geändert
- `scripts/check.sh` und `scripts/check.ps1` nutzen jetzt denselben pytest-Befehl wie CI
  (`-m "not live"`) und bezeichnen sich als lokale Teilmenge der CI-Prüfungen.

## [2.6.0] - 2026-11-21

Wartungs-Release. Entsperrpfad, Befehls-Cache, Identität des Eintrags, Entity-IDs und Gerätenamen
sind unverändert.

### Sicherheit
- **Diagnose schwärzt mehr.** Der Eintragstitel (enthält seit 2.5.1 die Schlossnummer), die
  Unique ID, die Schlossnummer, die Bluetooth-Adresse, das Konto und das Passwort werden
  geschwärzt. Der Laufzeitzustand ist eine Positivliste (Präsenz, Signalstärke, Batterie), und der
  Challenge-Wert jedes Versuchs wird weggelassen. Ein Test durchsucht das gesamte Diagnose-JSON
  nach jeder Kennung.
- **Importfehler spiegeln niemals Tabellenschlüssel wider.** Eine Befehlstabelle, deren Schlüssel
  Befehle waren (eine Verwechslung), nahm die ersten Zeichen jedes Schlüssels in die
  Fehlermeldung auf; die Bezeichnung eines fehlerhaften Eintrags ist jetzt nur eine Zahl oder `?`.
- **`SECURITY.md`:** unterstützte Versionen (2.6.x, 2.5.x) und ein Bedrohungsmodell: die gelernten
  Befehle (bis zu 256) liegen in `.storage` und in Backups, eine Kopie der Tabelle plus
  Bluetooth-Reichweite kann das Schloss öffnen, die Importdatei `welock-oracle-table.json` nach
  dem Import löschen und Backups verschlüsseln. Die README verweist darauf.

### Hinzugefügt
- **Kennzahlen in der Diagnose** aus den bereits vorhandenen Statistiken: Entsperrversuche,
  Erfolge und Fehlschläge, Median und maximale Verbindungszeit, wie viele Verbindungsversuche
  nötig waren, Fehler nach Fehlerklasse. Im Entsperrpfad wird nichts Neues gemessen.
- **Scanner-Bezeichnung pro Versuch (nur Beobachtung).** Jeder aufgezeichnete Versuch vermerkt,
  welcher Adapter oder Proxy das Schloss gehört hat, als neutrale Bezeichnung (ein Hash, nie die
  Adresse), neben Alter und Signalstärke der Advertisement-Nachricht. Es erscheint in den
  Statistiken und in der Diagnose und beeinflusst die Verbindung nicht.
- **`scripts/check.sh` und `scripts/check.ps1`** führen die CI-Schritte lokal aus.
- **Tests:** Setup, Neuladen, Entladen und Stoppen von Home Assistant hinterlassen keine Aufgabe
  oder Listener; ein Eintrag von vor 2.5 (mit dem Modulnamen als Titel) erhält `WeLock (<number>)`,
  während Unique ID und Entity-IDs unverändert bleiben.

### Geändert
- Das Passwort wird in einem Passwortfeld eingegeben (Login und Neuauthentifizierung).
- Offline unlock wird nicht mehr als „experimental" bezeichnet: es wird als an einem einzelnen
  Schloss gelernt und verifiziert beschrieben (45 von 45 Offline-Entsperrungen). Es bleibt
  standardmäßig aus. Strings, Übersetzungen (en, de, es, fr), README und `docs/PROTOCOL.md`
  wurden aktualisiert.
- Die Schlossliste im Setup-Dialog übernimmt ihre Wörter (Schloss, Batterie laut Cloud, in Reichweite,
  außer Reichweite) aus den Übersetzungen statt aus hartcodiertem Englisch.
- CI: `permissions: contents: read`, Actions auf Commit-SHAs gepinnt (hassfest und hacs/action
  bleiben auf ihren dokumentierten Referenzen), der gemeinsame Release-Workflow auf den Commit
  von `v1` gepinnt, das Home-Assistant-Testpaket in `requirements_test.txt` gepinnt.
  `RELEASING.md` fordert `black --check` wie die CI. Job-Namen und die Python-Matrix sind
  unverändert. Die Version in `pyproject.toml` wurde an das Manifest angepasst.

## [2.5.1] - 2026-11-20

### Geändert
- **Der Eintragstitel zeigt die Schlossnummer in Klammern** ("WeLock (22231059)") statt des
  Namens des Bluetooth-Moduls ("WeLockFMHAE"), das für Menschen nichts aussagt. Ein Eintrag mit
  generiertem Titel wird beim nächsten Start umbenannt; ein selbst gewählter Titel bleibt.
  Entitäten, Entity-IDs, Bereiche und die Identität des Eintrags werden nicht verändert.

## [2.5.0] - 2026-11-20

Der Code hinter dem Entsperren wurde in kleinere Funktionen zerlegt. Das Verhalten ist
unverändert; nach dem Release Candidate 2.5.0-rc.1 wurde das Entsperren am echten Schloss
ausprobiert und funktioniert.

### Hinzugefügt
- **Home Assistant Integration Quality Scale: Gold.** `quality_scale.yaml` erfasst jede Regel;
  `icons.json` ersetzt im Code gesetzte Icons, `PARALLEL_UPDATES` auf allen Plattformen,
  Beschreibungen für alle Dialogfelder und neue README-Abschnitte (unterstützte Geräte und
  Funktionen, Datenaktualisierung, bekannte Einschränkungen, Entfernung).
- **Deutlich breitere Tests in einem echten Home-Assistant-Core:** Setup, Bluetooth-Discovery,
  Neuauthentifizierung und Optionsdialoge, der Bluetooth-Austausch mit einem Fake-Schloss, der
  Cloud-Client, Dienste, Fehlerpfade, Migration und Entfernung. Die Coverage stieg von 65 % auf
  98 %, die CI schlägt unter 95 % fehl.
- **Mehr automatische Prüfungen in CI:** MyPy mit den echten Home-Assistant-Typen, eine
  Komplexitätsgrenze (xenon), CodeQL und black/ruff für die Tests.
  [`docs/ENGINEERING.md`](docs/ENGINEERING.md) dokumentiert Architektur, Fehlerbilder,
  Messungen und Entscheidungen.

### Geändert
- Der Bluetooth-Austausch, der Entsperrablauf, die Diensthandler und die Parser wurden in kleine
  Funktionen zerlegt (keine Funktion über Komplexität B), `async_exchange` nimmt seine Optionen
  nur noch als Keyword-Argumente entgegen.
- Config Flows liefern `ConfigFlowResult` zurück; die typisierten Phasenzeiten eines Versuchs
  ersetzen ein untypisiertes Dictionary.

### Behoben
- Der Entsperrablauf kann keinen möglicherweise uninitialisierten Status mehr verwenden (von
  CodeQL gefunden); ein Austausch ohne Status wird als fehlgeschlagener Versuch erfasst.

## [2.4.0] - 2026-11-20

### Hinzugefügt
- **Sensor für die Verbindungsqualität.** `sensor.<name>_connection_quality` bewertet, wie gut
  Home Assistant das Schloss erreicht (gut / mittel / schlecht, oder unknown bis drei
  Entsperrversuche vorliegen), anhand der letzten Entsperrversuche: Verbindungszeiten,
  Fehlschläge und Signalstärke. Die Attribute zeigen die berücksichtigten Versuche, die
  Fehlschläge, die mediane Verbindungszeit und einen Hinweis (Adapter oder Bluetooth-Proxy bei
  schwachem Signal näher an das Schloss rücken).
- **Reparaturhinweise.** Home Assistant zeigt jetzt ein Reparaturproblem an, wenn das Schloss
  länger als 6 Stunden außer Bluetooth-Reichweite ist, wenn der Batteriestand unter 20 % liegt
  (aufgehoben über 25 %) und wenn die Verbindung eindeutig schlecht ist (mindestens fünf
  Versuche, mediane Verbindungszeit von 15 s oder mehr oder zwei Fehlschläge). Sie verschwinden
  von selbst, wenn die Bedingung endet.
- **Dienst `welock.clear_commands`** vergisst alle gespeicherten Entsperrbefehle (die Tabelle
  füllt sich wieder aus den Cloud-Antworten).
- **Tests in einem echten Home-Assistant-Core** (`tests_ha/`, eigener CI-Job mit
  `pytest-homeassistant-custom-component`): Setup und Entitäten, Entsperren über die Cloud und
  mit dem gespeicherten Befehl, der Live-Offline-Schalter, das Mindestintervall, Fehlschläge,
  das Reparaturproblem, beide Dienste, Diagnose ohne Geheimnisse und das Entladen.

## [2.3.0] - 2026-11-20

Offline-Entsperren (ein Befehl aus der lokalen Tabelle statt einer Cloud-Anfrage) bleibt erhalten
und wurde jetzt an einem echten Schloss verifiziert: in einer Reihe von 30 Offline-Entsperrungen
gab der Zylinder jedes Mal frei (Sichtprüfung) und das Schloss bestätigte alle (45 von 45
Offline-Entsperrungen gezählt, keine fehlgeschlagen). Es bleibt standardmäßig **aus**, und jedes
Problem fällt auf die Cloud zurück.

### Hinzugefügt
- **Offline-unlock-Schalter.** `switch.<name>_offline_unlock` schaltet den lokalen
  Befehls-Cache über die UI oder eine Automatisierung ein oder aus. Er wirkt sofort (ohne
  Neuladen) und bleibt über Neustarts erhalten. Es ist dieselbe Einstellung wie die Option im
  Dialog *Configure*; der Standard bleibt aus.
- **Entsperrstatistik.** Zähler pro Pfad, `sensor.<name>_unlocks_via_cloud` und
  `sensor.<name>_unlocks_offline`, unterteilt in bestätigt / unbestätigt / fehlgeschlagen mit
  der durchschnittlichen Dauer. Sie überstehen Neustarts.
- **Entsperrverlauf.** Eine Event-Entität feuert ein Ereignis pro Entsperrversuch (`unlock_cloud`,
  `unlock_offline`, `unlock_failed`), sichtbar im Logbuch, und
  `sensor.<name>_last_unlock_attempt` behält die letzten Versuche. Beides ist auch Teil des
  Diagnose-Downloads. Es werden keine Befehle, Kontodaten oder Adressen gespeichert.
- **Wohin die Entsperrzeit fließt.** Jeder Versuch erfasst die Zeit jeder Phase in
  Millisekunden (`connect_ms`, `status_ms`, `command_ms`, `confirm_ms`, `teardown_ms`) und wie
  die Verbindung zustande kam (Alter der letzten Advertisement-Nachricht des Schlosses,
  Signalstärke, Anzahl der Verbindungsversuche). Damit lässt sich „das Schloss wurde nicht gehört"
  von „der Adapter konnte keine Verbindung herstellen" unterscheiden. Wiederholungen nutzen das
  neueste Bluetooth-Geräteobjekt.
- **Befehlstabelle importieren.** Der Dienst `welock.import_commands` fügt Entsperrbefehle aus
  einer JSON-Tabellendatei im Home-Assistant-Konfigurationsordner (Standard
  `welock-oracle-table.json`) in den lokalen Befehls-Cache des Schlosses ein, zu dem die Datei
  gehört (Zuordnung über die Gerätenummer). Jeder Eintrag wird geprüft, die gesamte Datei wird
  bei einem ungültigen Eintrag verworfen, vorhandene Befehle werden nie überschrieben
  (Abweichungen werden als Konflikte gemeldet), und Offline-Entsperren wird nicht aktiviert.
  Das Ergebnis (added / unchanged / conflicts / known) wird als Dienstantwort zurückgegeben.
- **`tools/welock_bench.py`:** misst Scan, Verbindungsaufbau, Status und Beendigung am Schloss
  von einem PC aus und bewertet das Ergebnis, um herauszufinden, ob langsame Entsperrungen am
  Schloss, am Adapter oder an Home Assistant liegen.
- Tests dazu, woher der Entsperrbefehl stammt (gespeicherte Tabelle oder Cloud), sowie für die
  Statistiken, den Import und die Hintergrund-Beendigung.

### Geändert
- **Erfolg wird gemeldet, sobald das Schloss bestätigt.** Die Verbindung wird danach im
  Hintergrund geschlossen (in Home Assistant etwa 2 s), sodass das Schloss früher *entsperrt*
  anzeigt. Die Bluetooth-Verbindung bleibt bis zum Schließen reserviert, und die
  Beendigungszeit wird anschließend zum Entsperrverlauf hinzugefügt.
- **Kürzere Wartezeit zwischen zwei Entsperrungen: 12 s statt 30 s.** Der Drehknopf bleibt
  10 s eingerastet (gemessen) und das Schloss nimmt in der Zwischenzeit keinen Befehl an, daher
  genügt eine kurze Pause. Der Standard für *Show as unlocked for* ist jetzt 10 s (vorher 7 s).
- **Schnellerer Entsperrzustand.** Nach dem Schreiben des Entsperrbefehls wartete die Integration
  bis zu 15 s auf eine Bestätigung des Schlosses, bevor sie „entsperrt" anzeigte. Das Schloss
  antwortet normalerweise in etwa einer halben Sekunde, daher sind es jetzt 3 s. Das Schloss
  selbst öffnet bereits beim Schreiben des Befehls; nur der angezeigte Zustand ist schneller.
- Ein gespeicherter Befehl, der beim Schreiben ans Schloss fehlschlägt, wird aus dem Cache
  entfernt, sodass die nächste Entsperrung mit diesem Challenge-Wert erneut die Cloud fragt.
- **Release-Zip.** `hacs.json` nutzt jetzt `zip_release`, und ein Workflow hängt `welock.zip`
  an jedes Release.
- **Dokumentation.** Die Reverse-Engineering-Notizen in `docs/` wurden durch eine kurze
  Beschreibung des Bluetooth-Austauschs und der Cloud-Anfrage ersetzt (`docs/PROTOCOL.md`).
  Die README (en/de) nennt, was am Schloss verifiziert wurde, das gemessene 10-s-Fenster des
  Drehknopfs und die 12 s Mindestabstand zwischen Entsperrungen sowie wie man Offline-Entsperren
  am eigenen Schloss prüft.

### Behoben
- **Der Sensor für den letzten Zugriff behält seinen Wert über Neustarts.** Der Sensor wird nur
  vom bedarfsgesteuerten Dienst `welock.fetch_access_log` gefüllt, daher fiel er nach jedem
  Neustart oder Neuladen des Eintrags auf `unknown` zurück. Die zuletzt abgerufenen Einträge
  werden jetzt aus dem vorherigen Zustand wiederhergestellt. Er bleibt weiterhin `unknown`,
  bis der Dienst einmal ausgeführt wurde (er wird nie abgefragt, da ein Cloud-Login andere
  Sitzungen des Kontos beendet).
- Der Entsperrverlauf zählt die Verbindungsversuche korrekt (der erste Versuch fehlte).

## [2.2.0] - 2026-11-16

### Geändert
- **Modernisierung auf `ConfigEntry.runtime_data`.** Der Coordinator wird am Config Entry
  gespeichert statt in `hass.data[DOMAIN]`, und der Zugriffsprotokoll-Dienst ist jetzt in
  `async_setup` registriert (das Home-Assistant-Muster `action-setup`).
- **Übersetzte Ausnahmen.** Entsperr- und Dienstfehler nutzen `translation_key`-Einträge
  (hinzugefügt zu `strings.json` und allen vier Sprachen) statt hartcodierter englischer Texte.
- Die Version in `pyproject.toml` (blieb bei `2.0.0`) wurde an die Integrationsversion angepasst.

### Behoben
- **Die Batterie bleibt nach einem fehlgeschlagenen Auslesen aktuell.** Ein fehlgeschlagenes
  Bluetooth-Batterieauslesen wird jetzt nach 5 Minuten erneut versucht statt ein ganzes
  Batterieintervall abzuwarten (das können Stunden sein).
- **Ein fehlgeschlagenes BLE `disconnect()` maskiert nicht mehr den eigentlichen Fehler** beim
  Beenden des Austauschs.
- **Die Diagnose schwärzt jetzt die Schlossidentität** (BLE-MAC, Seriennummer/Gerätenummer und
  BLE-Name), nicht nur die Kontodaten.
- Der Sicherheitshinweis in der README wurde korrigiert: ein abgefangener Befehl ist **nicht**
  wiedersicher, da der Challenge-Wert nur ein Byte umfasst (256 mögliche Werte).

### Hinzugefügt
- Python 3.13 in der CI-Testmatrix.

## [2.1.4] - 2026-11-15

### Behoben
- **Hassfest-Konformität für die HACS-Marketplace-Einreichung:** `aiohttp>=3.9.0` aus den
  Manifest-Anforderungen entfernt. `aiohttp` ist eine Abhängigkeit von Home Assistant selbst und
  darf von einer benutzerdefinierten Integration nicht aufgeführt werden; zur Laufzeit bleibt es
  verfügbar. Ein hassfest-GitHub-Action-Workflow wurde hinzugefügt.

## [2.1.3] - 2026-11-13

### Hinzugefügt
- Marken-Icon für Home Assistant: die Integration liefert
  `custom_components/welock/brand/icon.png` mit, sodass Home Assistant 2026.3+ das WeLock-Icon
  automatisch anzeigt. Lokale Markenbilder haben Vorrang vor dem Marken-CDN, daher ist kein
  separater PR in `home-assistant/brands` nötig.

### Entfernt
- Veraltetes Verzeichnis `archiv/` (historische/überholte Skripte, die vollständig in `tools/`
  integriert wurden) sowie seine Verweise in den READMEs, `pyproject.toml` und
  `tools/README.md`.

## [2.1.2] - 2026-11-13

### Geändert
- Das Repository wurde von `welock-aistudio` in `welock-bluetooth` umbenannt; alle GitHub-URLs
  (Dokumentation, Issue-Tracker, Badges, Clone-Pfade) zeigen jetzt auf den neuen Namen. GitHub
  leitet die alte URL weiter, bestehende Links funktionieren also weiterhin.
- Die Integration wurde von "WeLock Smart Lock" in **"WeLock Smart Lock BLE"** umbenannt
  (`name` in `manifest.json` und `hacs.json`), damit die lokale Bluetooth-Integration beim
  Hinzufügen in Home Assistant und im HACS-Store namentlich unterscheidbar ist.
- Dokumentation: Englisch ist jetzt die primäre `README.md`; die deutsche Version wurde nach
  `README.de.md` verschoben, mit Sprachumschalter in beiden und einem dynamischen Release-Badge.
- CI: `actions/checkout` (v4) und `actions/setup-python` (v5) auf v7 angehoben, weg von der
  veralteten Node-20-Laufzeit hin zu den aktuellen Hauptversionen.

## [2.1.1] - 2026-11-12

### Behoben
- `iot_class` im Manifest von `cloud_polling` auf `local_polling` korrigiert: die Integration
  fragt nie die Cloud ab; ihre Entitätszustände (Bluetooth-Präsenz, RSSI, Batterie) werden lokal
  über BLE abgefragt.
- Die verbleibenden nutzerorientierten Laufzeit-Texte wurden vereinheitlicht (Fehlermeldungen
  für Entsperren/Zugriffsprotokoll und die Schlossauswahl im config flow) passend zur englischen
  Basissprache. Deutsch, Spanisch und Französisch bleiben über die Übersetzungsdateien verfügbar.

## [2.1.0] - 2026-11-12

### Hinzugefügt
- **Lokales Offline-Entsperren (experimentell, Opt-in).** Der Cloud-Befehl zum Entsperren hängt
  nur vom einstelligen `randomFactor` der BLE-Challenge ab, daher gibt es pro Schloss höchstens
  256 verschiedene Befehle. Jeder von der Cloud zurückgegebene Befehl wird jetzt pro Config
  Entry gelernt und gespeichert (`cache.py`); mit der neuen Option **"Build and use the local
  command cache"** wird eine bekannte Challenge lokal beantwortet, ohne Cloud-Umweg. Ein
  zwischengespeicherter Befehl ist bytegleich mit dem der Cloud und wird vor jeder Verwendung
  erneut geprüft. Die Tabelle füllt sich im Normalbetrieb auch bei ausgeschalteter Option
  (Shadow-Befüllung).
- Diagnose-Sensor **"Learned offline commands"** (Anzahl von 256 und Abdeckung), standardmäßig
  deaktiviert.
- **Zugriffsprotokoll.** Der neue Dienst `welock.fetch_access_log` holt, wer das Schloss wann
  und wie geöffnet hat, in einen Diagnose-Sensor **"Last access"** (`/device/GetUnlockRecord`,
  schreibgeschützt). Nur bedarfsgesteuert abgerufen, da jeder Cloud-Login andere Sitzungen des
  Kontos beendet; die Telefonnummer im Roheintrag wird bewusst verworfen.

### Hinweise
- Lokales Entsperren ist auf Hardware noch nicht mechanisch verifiziert; es ist daher
  Opt-in, und die Cloud bleibt der Standardpfad zum Entsperren.

## [2.0.0] - 2026-11-11

> **Breaking Change:** Config Entries aus 1.x können nicht migriert werden. Entfernen Sie sie und fügen Sie die Integration erneut hinzu. Die minimale Home-Assistant-Version ist jetzt 2024.11.0.

### Hinzugefügt
- Bluetooth-Discovery für `WeLock*`-BLE-Module (`bluetooth`-Matcher in `manifest.json`,
  Abhängigkeit `bluetooth_adapters`).
- Neue Module `ble.py` (BLE-Transport über HA Bluetooth / `bleak-retry-connector`),
  `protocol.py` (Hilfsfunktionen für das Nordic-UART-Protokoll), `coordinator.py`, `entity.py`.
- Binärsensor „Bluetooth erreichbar", RSSI-Sensor aus Home-Assistant-Bluetooth-Advertisements,
  Batterieauslesung direkt am Schloss.
- Optionen für die Anzeigedauer nach dem Entsperren, das BLE-Batterieausleseintervall und das
  Intervall der Erreichbarkeitsprüfung.
- Optionaler schreibgeschützter Live-Smoke-Test gegen die echte WELOCK-Cloud
  (`tests/test_live_smoke.py`, Marker `live`, Opt-in über `WELOCK_LIVE_TEST=1`, nie in CI).
- Dokumentation: Setup-Ablauf, Entitäten, Optionen, Fehlerbehebung, Upgrade-Anleitung,
  Datenschutzhinweise und Live-Test in `README.md`; aktualisiert `info.md`, `CONTRIBUTING.md`,
  `SECURITY.md`.

### Geändert
- **Der config flow folgt dem WeLock-Ablauf**: Cloud-Login (mit Hinweis, dass es App-Sitzungen
  beendet) → Auswahl von Schloss/BLE-Modul aus `/Device/GetDevices` → Prüfung der Bluetooth-
  Erreichbarkeit sowie Status/Challenge (ohne Entsperren). Ein Config Entry pro BLE-Modul
  (Unique ID = BLE-Adresse). Bluetooth-Discovery für `WeLock*`-Geräte. Echter Reauth-Schritt.
- **Entsperren läuft über BLE**: Challenge `55 30` → Cloud `/Command/UnLock` mit `deviceNumber`,
  `deviceName`, `randomFactor`, `battery` → 15-Byte-Befehl `U1…`, geschrieben über den Nordic
  UART Service durch den Home-Assistant-Bluetooth-Stack (Adapter / ESPHome-Proxies).
  Mindestens 30 s zwischen Entsperrungen.
- **Kein Cloud-Polling**: Präsenz und RSSI aus HA Bluetooth, Batterie über BLE ausgelesen
  (konfigurierbares Intervall). Die Cloud wird nur beim Setup/Reauth und zum Entsperren kontaktiert.
- Das Passwort wird nicht mehr doppelt gespeichert (Aliase `client_id`/`client_secret` entfernt)
  und nicht mehr gekürzt.
- Minimale Home-Assistant-Version auf 2024.11.0 erhöht.
- CI führt `pytest -m "not live"` aus.

### Entfernt
- WiFiBox-Gateway-Sensor, Sensor für die letzte Entsperrart und der reine Cloud-Entsperraufruf
  (von der WeLock-Cloud nicht unterstützt).
- Alte Konfigurationsschlüssel `client_id` / `client_secret`.

### Migration
- Config Entries aus 1.3.0 und früher haben keine Schlossauswahl und müssen entfernt und erneut
  hinzugefügt werden.

## [1.3.0] - 2026-11-11

### Geändert
- **Lizenzmigration**: die gesamte Projektlizenz wurde von Apache 2.0 auf die **MIT License**
  umgestellt, für maximale Kompatibilität mit Home Assistant und dem HACS-Open-Source-Ökosystem.
- **Annahmen über Wake-Up / manuelles Berühren entfernt**: alle veralteten Anforderungen und
  Hinweise, die davon ausgingen, dass das Schloss manuell berührt oder geweckt werden muss,
  wurden entfernt. WeLock-Schlösser senden kontinuierlich Standard-BLE-Advertisements. Alle
  Fehlerbehandlungen und Dokumentationen wurden auf echte Verbindungsdiagnosen umgestellt
  (Advertising-Intervalle, Eins-Client-Limits des Nordic UART Service, RF-Dämpfung durch
  Metalltüren und Bluetooth-Berechtigungen des Betriebssystems).
- **PowerShell-Wrapper-Argument-Splatting**: alle `.ps1`-Wrapper unter `tools/` leiten jetzt
  Positionsparameter, Kurzoptionen (`-a`, `-u`, `-t`) und Lang-Flags (`--address`, `--timeout`,
  `--json`) transparent weiter, ohne Fehler des PowerShell-Parameter-Binders.
- **HACS-Action-Validierung**: `.github/workflows/hacs.yml` nutzt jetzt `hacs/action@main` mit
  `category: integration`.

### Hinzugefügt
- **Zusammengefasste Tool-Sammlung**: `/toolsdev` und `/tools` wurden zu einer einheitlichen,
  standardisierten CLI-Suite unter `/tools/` zusammengeführt, mit einheitlicher
  Parameterbehandlung und Abhängigkeitsprüfung. Historische und überholte Skripte wurden sicher
  unter `/archiv/` archiviert.
- **Erweiterte Cloud-Diagnose**: `tools/welock_cloud_login.py` wurde um `--show-data` (`-s`)
  und JSON `login_response_data` ergänzt, um rohe Cloud-Server-Payloads ohne Speicherung von
  Zugangsdaten zu prüfen.
- **CI-Matrix-Robustheit**: `strategy: fail-fast: false` zu `.github/workflows/ci.yml` hinzugefügt,
  sodass alle Python-Versionen (3.10, 3.11, 3.12) unabhängig laufen.
- **Unit-Tests für Diagnose-Tools**: Testsuite in `tests/test_tools.py` für CLI-Argument parsing,
  Bluetooth-Systemprüfungen und Heuristiken zur Geräteidentifikation.

### Behoben
- **Fataler NameError in `lock.py`**: `F821 Undefined name 'model'` in
  `custom_components/welock/lock.py` behoben.
- **CI-Linter- und Formatter-Konformität**: alle Ruff- (E402, F401, I001) und Black-Prüfungen in
  `custom_components/`, `tools/` und `tests/` behoben, streng nach PEP 8 und 100 Zeichen Zeilenlänge.
- **Abhängigkeiten aufgeräumt**: ungenutzte Protokoll-Imports aus `tests/test_tools.py` entfernt.

## [1.2.0] - 2026-11-09

### Hinzugefügt
- Vollständige Home-Assistant-HACS-Integration unter `custom_components/welock`.
- Config Flow mit Setup-UI (`config_flow.py`) und Options-Flow für Scan-Intervall und
  automatische Verzögerung der Wiederverriegelung.
- Entitätsplattformen für `lock`, `sensor` (Batterie, Signalstärke, letzte Entsperrart) und
  `binary_sensor` (Schloss- und Gateway-Verbindung).
- Vollständige Lokalisierung in vier Sprachen: Deutsch (`de`), Englisch (`en`), Spanisch (`es`)
  und Französisch (`fr`).
- Diagnose-Unterstützung (`diagnostics.py`) mit automatischer Schwärzung sensibler Tokens und
  Zugangsdaten.
- Suite lokaler BLE- und Cloud-Diagnose-Tools unter `tools/`:
  - `ble_probe.py`: nicht-invasive Nordic-UART-GATT-Inspektion.
  - `welock_protocol.py`: verifiziertes Challenge-Response-Parsing und
    Batterieanforderungs-Protokoll.
  - `welock_cloud_login.py`: abhängigkeitsfreie Cloud-Authentifizierung und Gerätezuordnung.
  - `welock_command_probe.py`: hybrides BLE-Challenge-Auslesen mit Cloud-Befehlsabruf.
  - `welock_unlock_experiment.py`: sichere physische Entsperrprüfung vor Ort.
- Plattformübergreifende Starter-Skripte:
  - Bash-Skripte (`run_*.sh`, `welock_tools.sh`) für Linux und macOS.
  - PowerShell-Skripte (`run_*.ps1`, `welock_tools.ps1`) für Windows.
- GitHub-Actions-CI-Workflow für Linting (Ruff, Black) und Unit-Tests (Pytest).
- Dependabot-Konfiguration und GitHub-Issue-Vorlagen.

## [1.0.0] - Initial Release
- Grundlegender Prototyp für die WeLock-Kommunikation.
