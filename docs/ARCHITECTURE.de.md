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

Die Cloud wird nicht gepollt. Config Flow und Berechtigungsdienst nutzen den alten
`WeLockApiClient`, der sich für eine Operation anmeldet und das Token danach verwirft. Der
Coordinator nutzt `WeLockCloudAssistClient` für das verifizierte Cloud-gestützte BLE-Entsperren und
bedarfsgesteuerte Cloud-Aufrufe: Er hält das Token nur im Speicher, begrenzt durch `token_ttl` und
einen parsebaren JWT-`exp`-Claim, und erneuert den Login nach HTTP 401/403 höchstens einmal. Tokens
werden nie persistiert.

## 3. Komponenten

| Komponente | Verantwortung |
|---|---|
| `__init__.py` | Setup, Unload, Migration, Services und Entry-Entfernung |
| `config_flow.py` | Discovery, Login, Schlossauswahl, BLE-Prüfung, Reauth und Optionen |
| `coordinator.py` | Laufzeitdaten, Polling, Unlock-Orchestrierung, BLE-Serialisierung und Statistik |
| `ble.py` | Verbindung, Notifications, Status-/Challenge-Lesezugriffe, Writes und Teardown |
| `protocol.py` | Pure UUID-, Parsing- und Validierungslogik ohne I/O |
| `api.py` | Cloud-Login, Geräteliste, Unlock-Command und Zutrittsprotokoll (Einmal-Token-Client) |
| `cloud_client.py` | Cloud-Assist-Client mit Token-Cache für Coordinator-Unlock-/Cloud-Aufrufe, JWT-/TTL-Grenzen und einmaligem Refresh bei 401/403 |
| `models.py` | Bekannte Modelllayouts und explizite Capability-Matrix (`ble_transport`, `cloud_ble_unlock`, `time_sync_required`, `verified`) mit fail-closed Invarianten |
| `trace.py` | Begrenzter In-Memory-Trace-Ring, Wert-/Key-Redaction, Laufzeit-Literal-Guard und lokales Export-Bundle |
| `cache.py` | Persistente Challenge-Command-Tabelle |
| `stats.py` | Persistente Entsperrstatistik und letzte Versuche |
| `diagnostics.py` | Redigierte Diagnosedaten |
| `issues.py` / `health.py` | Repair-Issues und Verbindungsqualität |
| `lock.py`, `sensor.py`, `binary_sensor.py`, `switch.py`, `event.py` | HA-Entitäten |

Der Coordinator ist je Entry der zentrale Laufzeiteigentümer. Entities rufen ihn auf und machen keine unabhängigen Cloud- oder BLE-Aufrufe. Alle BLE-/Cloud-/Unlock-Schritte schreiben strukturierte, redigierte Trace-Events (`component`, `step`, Zähler, Fehler-Klassennamen, nur ACK-Metadaten) in den begrenzten Ring; Rohbefehle, Tokens, Nonces, MACs, E-Mails, Geräte-/Konto-/Benutzer-IDs und Frames gelangen nie in Trace-Events oder Logs.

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

Der Einmal-Client folgt für jede autorisierte Operation:

```text
Login → ein Request → Token verwerfen
```

Der Cloud-Assist-Client des Coordinators hält ein Token im Speicher (begrenzt durch TTL und
JWT-`exp`), verwendet es für autorisierte Anfragen wieder und erneuert den Login nach HTTP 401/403
höchstens einmal. Es gibt keinen Netzwerk-Retry, Backoff oder 429-Policy und keine Persistenz von
Tokens.

Cloudzugriff erfolgt nur für:

- Geräteliste bei Setup/Reauth;
- Challenge-/Unlock-Command;
- ausdrücklich angefordertes Zutrittsprotokoll.

Es gibt kein Cloud-Polling. Ein Login kann andere Sitzungen desselben Kontos beenden.

## 10. Modellregister und Evidenz

Jedes Modell trägt in `models.py` die expliziten Flags `ble_transport`, `cloud_ble_unlock`,
`time_sync_required` und `verified`. Konstruktionsinvarianten erzwingen fail-closed:
`unlock_supported` verlangt `verified=true`; `cloud_ble_unlock` verlangt `verified`,
`unlock_supported` und `ble_transport`; ein `randomFactorData`-Forschungspfad kann nie ein
Live-Cloud-Unlock sein.

| Modell | BLE-Layout | `ble_transport` | `cloud_ble_unlock` | `time_sync_required` | `verified` | Unlock |
|---|---|---|---|---|---|---|
| `SECBREBL01` | 4-Byte `55 30`, u8-Challenge | true | true | false | true | aktiviert (Cloud-gestützt über BLE) |
| `TOUCAEBL51` | 19-Byte `55 30`, Akku Byte 2 | true | false | false | false | fail-closed deaktiviert |
| `SBR00PRO09` | 5-Byte `55 30`-Shape gemeldet | true | false | false | false | deaktiviert |
| `TOUCHEBL63` | 4-Byte u16le-Challenge | true | false | false | false | deaktiviert |
| `TouchEBL41` | kein BLE-Layout hier | false | false | true | false | deaktiviert |

### Verifizierter Ein-Byte-Challenge-Pfad

Der lokale Cache ist auf Modelle beschränkt, deren Ein-Byte-Challenge-Layout verifiziert ist.

### TOUCAEBL51

Der 19-Byte-Pfad ist **rein lesend für Einrichtung und Batterie** nutzbar (Byte 2) und **nicht hardwarebestätigt für Unlock**.

Ein separater App-Statusrequest, sein Parser und die Beziehung zum Unlock sind nicht am Gerät validiert. Unlock bleibt fail-closed deaktiviert; aktuell bietet kein Modell ein experimentelles Opt-in an, alte gespeicherte `true`-Daten aktivieren keinen Unlock, der Pfad verwendet keinen lokalen Cache und führt keinen Unlock-Write aus. Die vollständige Frame-Cloud-Korrelation gehört zu Forschungswerkzeugen, nicht zu einem Live-Unlock der Integration.

Beobachtete kurze Typ-`0x00`-Antworten haben eine unbekannte Bedeutung und werden vor Cloudkontakt oder Unlock-Write abgewiesen.

`experimental_unlock` bleibt ein reiner Kompatibilitätsschalter ohne Auto-Aktivierung und ist
ausgeblendet, solange kein Modell `unlock_experimental` setzt (aktuell keines).
Unlock-Writes werden genau einmal geschrieben und nie wiederholt; nur rein lesende
Statusanfragen wiederholen den engen GATT-14-Fall (`Unlikely Error`) bis zu dreimal. Nach dem
Unlock-Write wird eine Folge-Notification auf sichere ACK-Metadaten (`family`, `code`, `length`,
`mapped`) reduziert; `55 31` bleibt `mapped=false`.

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

Diagnostics redigieren Account-, Schloss-, BLE- und Tokendaten. Command-Werte und Challenge-Werte aus der exportierten Historie werden ausgelassen. Diagnosedaten enthalten zusätzlich die Capability-Flags des Entry-Modells (und wirksames `unlock_allowed`) sowie die letzten 100 redigierten Trace-Events. Die letzten 300 Events bleiben nur im Speicher; Laufzeitwerte des konfigurierten Entries (E-Mail, Adresse, Gerätenummer, BLE-Name, Titel, Entry-ID) werden beim Setup als Redaction-Literale registriert und beim Unload freigegeben. `tools/welock_trace_bundle.py` erzeugt aus Diagnose-/Trace-JSON, JSONL oder Logausschnitten ein reproduzierbares redigiertes Bundle für Issue-Anhänge.

Die Dokumentation veröffentlicht keine Payloads, Rohdaten, Zugangsdaten, Tokens oder realen Befehle. HA-Backups mit Integration Storage sind wegen der Commands besonders zu schützen.
