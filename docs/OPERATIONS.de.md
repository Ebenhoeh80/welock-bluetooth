# Betriebsanleitung

Englische Fassung: [OPERATIONS.md](OPERATIONS.md).

Diese Anleitung behandelt Einrichtung, Updates, Diagnose, Sicherung und Fehlerbehebung. Protokolldetails stehen in [PROTOCOL.de.md](PROTOCOL.de.md), Architektur und APIs in [ARCHITECTURE.de.md](ARCHITECTURE.de.md) und [API.de.md](API.de.md).

## 1. Voraussetzungen

- Home Assistant mit Bluetooth-Unterstützung;
- lokaler Bluetooth-Adapter oder aktiver ESPHome-Bluetooth-Proxy;
- WeLock-Konto mit dem Schloss;
- direkte BLE-Reichweite zum Schloss;
- Home-Assistant-Backup vor Upgrades oder experimentellen Tests.

Das Schloss akzeptiert nur einen aktiven BLE-Client gleichzeitig. Vor Tests ggf. die WeLock-App oder Gateway-Operationen beenden.

## 2. Einrichtung

1. Integration über HACS oder Release-Zip installieren.
2. Bei manueller Installation Home Assistant neu starten.
3. Discovery oder **Integration hinzufügen → WeLock Smart Lock BLE** starten.
4. WeLock-Zugangsdaten eingeben.
5. Schloss/BLE-Modul auswählen.
6. Die rein lesende Bluetooth-Prüfung bestätigen.

Die Einrichtung sendet Statusanfragen und keinen Unlock-Command.

Ein Cloud-Login kann andere Sitzungen beenden, einschließlich der WeLock-App.

## 3. Optionen

| Option | Standard | Wirkung |
|---|---|---|
| Als entriegelt anzeigen für | 10 s | Nur angenommener HA-Zustand. |
| Akku alle ... lesen | 24 h | BLE-Akkuleseintervall. |
| Bluetooth-Erreichbarkeit alle ... prüfen | 60 s | Liest nur den HA-Bluetooth-Cache. |
| Offline-Entsperren | aus | Cache nur für verifizierte Modelle. |
| Experimentelles Entsperren | aus | Interner Kompatibilitätsschalter; nur sichtbar, wenn ein Modell `unlock_experimental` setzt, was aktuell kein Modell tut. Alte gespeicherte `true`-Daten aktivieren keinen Unlock. |

Mit Akkuintervall `0` wird der Akku nur bei relevanten Status-/Unlock-Operationen gelesen.

Statische Optionen benötigen Reload. Offline-Entsperren wirkt live; der interne Experimental-Schalter hat bei aktuellen Modellen keine sichtbare Option.

## 4. Offline-Entsperren

Offline-Entsperren ist nur für Modelle unterstützt, deren Challenge-Layout und 256-Command-Annahme verifiziert sind.

TOUCAEBL51 erhält diesen Pfad nicht automatisch; erst eine Hardwarefreigabe kann ihn ändern.

Die Befehlstabelle:

- ist pro Config Entry gespeichert;
- enthält sicherheitskritische Entsperrbefehle;
- wird nur bei aktiviertem Offline Unlock gelernt;
- kann explizit importiert werden;
- wird in Diagnostics nie ausgegeben.

Backups verschlüsseln und Importdateien nach Gebrauch löschen.

## 5. TOUCAEBL51-Status

Die Integration bietet:

- Einrichtung bei 19-Byte-`55 30`-Antwort;
- Akku aus Byte 2;
- Fail-closed für unbekannte `55 44`-Antworten;
- keinen Unlock-Pfad: Unlock bleibt deaktiviert und kein Modell bietet ein experimentelles Opt-in an;
- keine lokale Befehlstabelle.

Die Integration bestätigt nicht:

- einen erfolgreichen Hardware-Unlock;
- die App-abgeleitete `55 44`-Challenge als reale Unlock-Challenge;
- sichere Replay-Semantik;
- dass ein geschriebener App-/Raw-Command physisch erfolgreich bestätigt wurde.

Für den Zugang nicht auf diesen Pfad verlassen; die vollständige Frame-Cloud-Korrelation gehört zu Forschungswerkzeugen, nicht zu einem Live-Unlock der Integration.

## 6. Zutrittsprotokoll

```yaml
action: welock_ble.fetch_access_log
data:
  page_size: 20
```

Der Dienst:

- läuft über alle geladenen Entries;
- führt je Schloss einen separaten Cloud-Login aus;
- kann App-Sitzungen beenden;
- speichert die Einträge in HA;
- kann Namen oder Kontodaten enthalten.

Nur bei Bedarf ausführen.

## 7. Befehlstabelle

Import:

```yaml
action: welock_ble.import_commands
data:
  path: welock-oracle-table.json
```

Die Datei muss:

- im Home-Assistant-Konfigurationsverzeichnis liegen;
- `.json` als Endung haben;
- höchstens 200.000 Byte groß sein.

Import und Löschung sind Administratoraktionen. Für App-Statusmodelle ohne Cache wird der Import abgewiesen.

Löschen:

```yaml
action: welock_ble.clear_commands
```

Dabei wird das Schloss nicht geändert, aber Offline Unlock verliert bis zum erneuten Lernen/Importieren seine Befehle.

## 8. Diagnostics

Debug-Logging:

```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```

Diagnostics redigieren:

- Konto-E-Mail;
- Passwort;
- Bluetooth-Adresse;
- BLE-Namen;
- Gerätenummer;
- Titel und Unique-ID;
- Tokens;
- Challenge-Werte;
- gelernte Befehle.

Keine Roh-HCI-Protokolle oder vollständigen Unlock-Commands öffentlich anhängen.

## 9. Fehlerbehebung

| Symptom | Prüfung |
|---|---|
| Schloss nicht verfügbar | Reichweite, Schloss aufwecken, Proxy-Abstand, nur ein BLE-Client. |
| Langsame Verbindung | Adapter/Proxy näher ans Schloss, Metall/USB-3-Störung prüfen. |
| Zu frühes Unlock | Mindestens 12 Sekunden Abstand einhalten. |
| Schloss beschäftigt | anderer BLE-Vorgang oder Teardown läuft noch. |
| Reauth erforderlich | Zugangsdaten oder Accountzuordnung geändert. |
| Modell unbekannt | Modellname und Statusformat prüfen, keine Payload raten und keine Writes versuchen. |
| Cache funktioniert nicht | Offline Unlock und Modellstatus prüfen. |
| TOUCAEBL51 unbekannter Status | Fail-closed beibehalten und redigierte Cross-Capture-Daten sammeln. |

## 10. Backup und Entfernen

Vor sicherheitskritischen Änderungen:

1. verschlüsseltes HA-Backup erstellen;
2. wissen, dass Config-Entry-Storage auch gelernte Commands enthalten kann;
3. keine Backups oder Importdateien öffentlich speichern;
4. vor Weitergabe von Backup/Storage den Command Cache löschen;
5. Config Entry entfernen, wenn das Schloss nicht mehr integriert ist.

Das Entfernen löscht Cache, Statistik und Repair-Issues dieses Entries.

## 11. Live-Test

Live-Teste nur mit Autorisierung des Schlossbesitzers.

Vor jedem Live-Unlock:

- mindestens 12 Sekunden Abstand;
- konkurrierende App-Verbindung schließen;
- zunächst rein lesende Statusprüfungen;
- mechanisches Ergebnis beobachten;
- nur eine bestätigte Beobachtung als Erfolg melden;
- keinen Unlock für nicht freigegebene Modelle behaupten.

Der optionale Live-Smoke-Test ist rein lesend und läuft nie in CI.

## 12. Upgrade

1. Backup erstellen.
2. Changelog auf Modell-/Evidenzänderungen prüfen.
3. über HACS oder Release-Zip aktualisieren.
4. Home Assistant neu starten.
5. Entities und Optionen prüfen.
6. zuerst nur Status lesen.
7. Hardware-Unlocks erst für verifizierte Modelle oder autorisierte Experimente.
8. Verlauf und Diagnostics auf Secrets prüfen.

## 13. Release-Validierung

Erforderlich:

- Ruff;
- Black;
- Xenon;
- Unit-Tests;
- HA-Tests;
- Coverage-Gate;
- Mypy;
- Hassfest;
- HACS-Validierung;
- CodeQL.

Grüne synthetische Tests beweisen keinen realen Unlock am Schloss.
