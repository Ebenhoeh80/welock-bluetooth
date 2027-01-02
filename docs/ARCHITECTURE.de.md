# Architektur der WeLock-BLE-Home-Assistant-Integration

Englische Fassung: [ARCHITECTURE.md](ARCHITECTURE.md).

Dieses Dokument beschreibt die Architektur, den Datenfluss und die Lebenszyklen der Integration. Es ist keine vollständige Herstellerprotokoll-Spezifikation.

## 1. Evidenzstufen

- **Hardwarebestätigt:** am realen Schloss verifiziert.
- **Ownerbeobachtet:** von einem Besitzer mit begrenzten Mitschnitten beobachtet.
- **App-abgeleitet:** aus App-Analyse abgeleitet, nicht hardwarebestätigt.
- **Nicht verifiziert:** keine belastbare Zuordnung oder Hardwarefreigabe.

Keine vollständigen Unlock-Commands, Command-Tabellen, HCI-Rohdaten, Zugangsdaten, Tokens oder realen Schlossidentifikatoren werden in dieser Dokumentation veröffentlicht.

## 2. Systemkontext

```mermaid
flowchart LR
    User[Benutzer / Automation]
    HA[Home Assistant]
    Integration[welock_ble]
    BT[HA-Bluetooth-Stack]
    Radio[Lokaler Adapter oder ESPHome-Proxy]
    Lock[WeLock-Schloss]
    Cloud[WeLock-Cloud]

    User -->|Config Flow, Services, lock.unlock| HA
    HA --> Integration
    Integration -->|Geräteauflösung, Presence, RSSI| BT
    BT --> Radio --> Lock
    Integration -->|HTTPS-Login und API-Operationen| Cloud
    Lock -->|Nordic-UART-Benachrichtigung| Radio --> BT --> Integration
```

Die Cloud wird nicht gepollt. Eine Cloudoperation meldet sich an, führt einen einzelnen Request aus und verwirft danach den Zugriffstoken aus dem Speicher.

## 3. Komponenten

| Komponente | Verantwortung |
|---|---|
| `__init__.py` | Setup, Unload, Migration, Services und Entry-Entfernung |
| `config_flow.py` | Discovery, Login, Schlossauswahl, BLE-Prüfung, Reauth und Optionen |
| `coordinator.py` | Laufzeitdaten, Polling, Unlock-Orchestrierung, BLE-Serialisierung und Statistik |
| `ble.py` | Verbindung, Notifications, Status-/Challenge-Lesezugriffe, Writes und Teardown |
| `protocol.py` | Pure UUID-, Parsing- und Validierungslogik ohne I/O |
| `api.py` | Cloud-Login, Geräteliste, Unlock-Command und Zutrittsprotokoll |
| `models.py` | Bekannte Modelllayouts und Evidenz-/Capability-Kennzeichnung |
| `cache.py` | Persistente Challenge-Command-Tabelle |
| `stats.py` | Persistente Entsperrstatistik und letzte Versuche |
| `diagnostics.py` | Redigierte Diagnosedaten |
| `issues.py` / `health.py` | Repair-Issues und Verbindungsqualität |
| `lock.py`, `sensor.py`, `binary_sensor.py`, `switch.py`, `event.py` | HA-Entitäten |

Der Coordinator ist je Entry der zentrale Laufzeiteigentümer. Entities rufen ihn auf und machen keine unabhängigen Cloud- oder BLE-Aufrufe.

## 4. Lifecycle

Ein Entry entspricht einem BLE-Modul. Die Bluetooth-Adresse ist seine Unique-ID.

Setupablauf:

1. Bluetooth-Discovery oder manueller Start.
2. Cloud-Login und Laden der Geräteliste.
3. Auswahl des BLE-Moduls.
4. Rein lesende BLE-Prüfung.
5. Anlegen des Config Entries.

Beim Setup wird kein Unlock-Command gesendet.

Beim Start lädt die Integration Cache und Statistik, erzeugt den Coordinator und registriert Entities. Ein Cloud-Login erfolgt nicht automatisch.

Statische Optionen benötigen Reload. Offline Unlock wirkt live; der interne experimentelle Kompatibilitätsschalter wirkt ebenfalls live, hat aber bei aktuellen Modellen keine sichtbare Option.

Beim Entladen werden Plattformen entfernt und laufende Teardowns begrenzt abgewartet. Beim Entfernen eines Entries werden Command Cache, Statistik und Repair-Issues gelöscht.

## 5. Reauthentifizierung und Migration

Bei ungültiger Authentifizierung startet Home Assistant einen Reauth-Fluss. Das neue Passwort wird erst gespeichert, nachdem das konfigurierte BLE-Modul wieder über den Account gefunden wurde.

Entries ohne ausgewählte BLE-Adresse müssen neu eingerichtet werden.

## 6. Unlock-Datenfluss

```mermaid
sequenceDiagram
    participant User
    participant Entity as Lock-Entity
    participant Coord as Coordinator
    participant BLE
    participant Lock
    participant Cloud

    User->>Entity: lock.unlock
    Entity->>Coord: async_unlock()
    Coord->>Coord: Modell, Mindestabstand, Busy prüfen
    Coord->>BLE: BLE-Lock erwerben
    BLE->>Lock: Status-/Challenge-Abfrage
    Lock-->>BLE: Status-/Challenge-Notification
    alt Verifizierter Cache-Treffer
        Coord->>Coord: Command aus Cache wählen
    else Cloud erforderlich
        Coord->>Cloud: Login + /Command/UnLock
        Cloud-->>Coord: Unlock-Command
        Coord->>Coord: ggf. Cache aktualisieren
    end
    Coord->>BLE: Command genau einmal schreiben
    BLE->>Lock: Write
    Lock-->>BLE: optionaler Confirmation-Frame
    BLE-->>Coord: Exchange-Bericht
    Coord->>Coord: Statistik/Event aktualisieren
    Coord->>BLE: Verbindung im Hintergrund schließen
```

Alle BLE-Vorgänge eines Schlosses werden serialisiert.

Der Lock-Zustand ist angenommen. Nach einem Versuch zeigt die Entity den Schlosszustand für die konfigurierte Anzeigezeit als entriegelt, auch wenn kein physischer Sensor den Zustand bestätigt.

## 7. Ergebnissemantik

- `confirmed`: Command geschrieben und Notification gesehen.
- `unconfirmed`: Command geschrieben, keine Notification gesehen.
- `failed`: Fehler vor oder während des Schreibens.
- `none`: Fehler vor Auswahl eines Command-Pfads.

Eine `unconfirmed`-Angabe beweist weder einen physischen Erfolg noch einen physischen Fehlschlag.

## 8. BLE-Transport

Der Transport nutzt den stärksten/aktuellen Home-Assistant-Bluetoothpfad, also einen lokalen Adapter oder einen aktiven ESPHome-Proxy.

Er übernimmt:

- Verbindung und Retry;
- Notifications;
- Status-/Challenge-Parsing;
- genau einen Command-Write;
- optionales Confirmation-Warten;
- begrenzten Stop/Disconnect-Teardown.

Unbekannte Antworten werden abgewiesen. Eine erkannte, aber nicht decodierte Antwort kann Erreichbarkeit beweisen, darf aber nicht zur Ableitung fehlender Challenge- oder Batteriewerte verwendet werden.

## 9. Cloud-Grenze

Jede autorisierte Operation folgt:

```text
Login → ein Request → Token verwerfen
```

Cloudzugriff erfolgt nur für:

- Geräteliste bei Setup/Reauth;
- Challenge-/Unlock-Command;
- ausdrücklich angefordertes Zutrittsprotokoll.

Es gibt kein Cloud-Polling. Ein Login kann andere Sitzungen desselben Kontos beenden.

## 10. Modellregister und Evidenz

### Verifizierter Ein-Byte-Challenge-Pfad

Der lokale Cache ist auf Modelle beschränkt, deren Ein-Byte-Challenge-Layout verifiziert ist.

### TOUCAEBL51

Der 19-Byte-Pfad ist **rein lesend für Einrichtung und Batterie** nutzbar (Byte 2) und **nicht hardwarebestätigt für Unlock**.

Ein separater App-Statusrequest, sein Parser und die Beziehung zum Unlock sind nicht am Gerät validiert. Unlock bleibt fail-closed deaktiviert; aktuell bietet kein Modell ein experimentelles Opt-in an, alte gespeicherte `true`-Daten aktivieren keinen Unlock, der Pfad verwendet keinen lokalen Cache und führt keinen Unlock-Write aus. Die vollständige Frame-Cloud-Korrelation gehört zu Forschungswerkzeugen, nicht zu einem Live-Unlock der Integration.

Beobachtete kurze Typ-`0x00`-Antworten haben eine unbekannte Bedeutung und werden vor Cloudkontakt oder Unlock-Write abgewiesen.

Für `SBR00PRO09` (Issue #58) wird die gemeldete 5-Byte-`55 30`-Antwort fail-closed als nicht entschlüsselte Statusantwort erkannt: Einrichtung und rein lesende Prüfung funktionieren ohne geratene Akku- oder Challenge-Position, Unlock und Cloud-Payload aus diesem Frame bleiben ausgeschlossen. `TOUHCEBL41` (Issue #82, Touch41 mit Fingerprint) ist ohne verifiziertes Layout und ohne Unlock-Unterstützung registriert; `TouchEBL41` (Issue #67) bleibt bei der Zeitsync-Untersuchung ohne BLE-Write. Beide bieten kein experimentelles Opt-in an.

## 11. Command Cache

Der Cache speichert pro Entry validierte Challenge-Command-Zuordnungen.

Gelernt wird nur bei aktiviertem Offline Unlock. Explizite Imports können ihn ebenfalls füllen.

Importdaten werden vollständig geprüft. Bestehende Werte werden nicht überschrieben. Ein Import aktiviert Offline Unlock nicht.

Wurde ein Offline-Command geschrieben und der Versuch schlug anschließend fehl, wird nur dieser Eintrag verworfen.

Befehle sind zugriffssensitiv und Teil von HA-Backups.

## 12. Statistik und Health

Gespeichert werden Pfad, Ergebnis, Dauer, Phasenzeiten, Fehlertyp, RSSI, Scannerquelle und Angriffs-/Zugriffsmetadaten.

Persistiert werden Summen und die letzten 100 Versuche. Connection Quality nutzt die jüngsten Versuche.

Repair-Issues decken:

- längere Bluetooth-Abwesenheit;
- schwache Batterie;
- dauerhaft schlechte Verbindung.

Der Batterie-Issue verwendet Hysterese. Der Unreachable-Timer ist Laufzeitstatus und beginnt nach Neustart neu.

## 13. Persistenz

| Speicher | Inhalt |
|---|---|
| Config Entry | Zugangsdaten, Identität, Modell und Optionen |
| Command Store | gelernte/importierte Commands je Entry |
| Statistik-Store | Summen und begrenzte Historie |
| Restore State | zuletzt abgerufene Zutrittsdaten |

Telefonnummern aus Cloud-Zutrittsdaten werden verworfen.

## 14. Entities und Services

Entities stellen Lock, Batterie, Erreichbarkeit, RSSI, Offline-Schalter, Zähler, letzten Versuch, Verbindungsqualität, Zutrittsdaten und Unlock-Events bereit.

Services:

- `fetch_access_log`: expliziter Abruf für geladene Entries.
- `import_commands`: Admin-Import.
- `clear_commands`: Admin-Löschung des Caches integrationsweit.

## 15. Sicherheit und Datenschutz

Diagnostics redigieren Account-, Schloss-, BLE- und Tokendaten. Command-Werte und Challenge-Werte aus der exportierten Historie werden ausgelassen.

Die Dokumentation veröffentlicht keine Payloads, Rohdaten, Zugangsdaten, Tokens oder realen Befehle. HA-Backups mit Integration Storage sind wegen der Commands besonders zu schützen.
