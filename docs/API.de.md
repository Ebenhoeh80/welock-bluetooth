# API- und Schnittstellenreferenz

Englische Fassung: [API.md](API.md).

Diese Seite dokumentiert die von der Integration implementierten Schnittstellen. Die WeLock-Cloud-API und das BLE-Protokoll sind inoffiziell, aus App-/HCI-Analysen abgeleitet und nicht offiziell durch den Hersteller dokumentiert.

## 1. Externe Grenzen

| Grenze | Transport | Zweck | Sitzungswirkung |
|---|---|---|---|
| WeLock-Cloud | HTTPS, formularcodiertes POST | Login, Geräteliste, Unlock-Command, ausdrücklicher Zeitsync-Befehl, Zutrittsprotokoll | Login kann App-Sitzungen beenden. |
| Home-Assistant-Bluetooth | Nordic UART über HA-Bluetooth | Status, Challenge, Befehle und Benachrichtigungen | Nutzt lokalen Adapter oder Proxy. |
| HA-Config-Entry | HA-Speicher | Zugangsdaten, Identität und Optionen | Sensibel behandeln. |
| HA-`.storage` | HA `Store` | Gelernte Befehle und Entsperrstatistik | Befehle sind sicherheitskritisch. |
| HA-Dienste | HA-Service-Registry | Zutrittsprotokoll, Befehlsimport, -löschung und ausdrücklicher Zeitsync | Nur für Administratoren. |

## 2. Cloud-API

Basis-URL:

```text
https://clientapi.welock.com.cn/api
```

Die Integration verwendet formularcodierte POST-Anfragen, verbietet Redirects und setzt 20 Sekunden Gesamt-Timeout.

### Anmeldung

```text
POST /Account/token/welock
```

Felder:

| Feld | Bedeutung |
|---|---|
| `account` | WeLock-Konto-E-Mail |
| `password` | Kontopasswort |
| `timeOffset` | UTC-Abweichung in Sekunden |
| `platform`, `model`, `language`, `Jpushid`, `isIot` | App-/Geräteparameter |

Bei Erfolg liefert die Antwort `access_token`; es wird nicht in HA-Storage geschrieben. Zwei Clients nutzen dieselben Endpunkte:

- `WeLockApiClient` wird von Config Flow und Berechtigungsdienst verwendet; er meldet sich für jede autorisierte Operation neu an und verwirft das Token danach.
- `WeLockCloudAssistClient` wird vom Coordinator für verifiziertes Cloud-gestütztes BLE-Entsperren und bedarfsgesteuerte Cloud-Aufrufe verwendet. Er hält das Token nur im Speicher, begrenzt durch `token_ttl` (Standard 300 s) und einen parsebaren JWT-`exp`-Claim, mit Erneuerungsmarge (Standard 30 s, höchstens die halbe Lebensdauer). Bei HTTP 401/403 erneuert er den Login einmal; eine zweite Ablehnung führt zu `InvalidAuth`. Der Gesamt-Timeout von 20 s, deaktivierte Redirects und das Verbot von Zugangsdaten, Tokens, Konto-IDs und MACs in Logs bleiben erhalten.

Header:

```text
Authorization: <token>
```

Es wird kein `Bearer`-Präfix gesetzt. Ein Login kann bestehende App-Sitzungen beenden.

### Geräteliste

```text
POST /Device/GetDevices
```

Parameter:

```text
pageSize=40
pageNo=1
```

Die Antwort enthält Gerätenummer, BLE-Modulname, Adresse/Identität, Modell und Akkustatus.

### Unlock-Command

```text
POST /Command/UnLock
```

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `deviceNumber` | ja | Cloud-Gerätenummer |
| `deviceName` | ja | Cloud/BLE-Modulname |
| `randomFactor` | ja | Challenge-/Random-Faktor |
| `battery` | ja | an die Cloud übergebener Akku |
| `randomFactorData` | Interner App-Pfad | Hex eines bekannten App-Statusrahmens; kein aktuelles Modell aktiviert darüber einen Unlock. |

Verifizierte Vier-Byte-Modelle erwarten einen 15-Byte-Befehl mit Präfix `U1` und alphanumerischen Bytes.

Der interne App- und Extended-Pfad validiert Rohbefehle nur auf 1–40 Byte. Es wird kein lokaler Algorithmus oder `U1`-Layout geraten; kein aktuelles Modell aktiviert darüber einen Unlock-Write.

### Zutrittsprotokoll

```text
POST /device/GetUnlockRecord
```

| Feld | Bereich |
|---|---|
| `deviceNumber` | Pflicht |
| `pageNo` | Seitennummer |
| `pageSize` | 1–100, Standard 20 |

Nur auf ausdrücklichen Dienstaufruf. Die Antwort kann Namen und Kontodaten enthalten und ist deshalb personenbezogen.

### Zeitsynchronisationsbefehl (ausdrücklich, admin-ausgelöst)

Nur der ausdrückliche Administrator-Dienst `welock_ble.sync_time` ruft diese Endpunkte auf. Der
Ablauf ist statisch aus der analysierten App 4.5.8 abgeleitet; es gibt kein Auslesen der Uhrzeit
und keine Hardwarebestätigung.

| Variante | Endpunkt | Auswahl (statische App-Auswertung) |
|---|---|---|
| V1 | `POST /Command/DeviceSyncTime` | PCB-Produkttyp höchstens 19 (oder keine PCB-Info in der App) |
| V2 | `POST /Command/DeviceSyncTimeV2` | PCB-Produkttyp größer 19 und nicht durch `NO_CK` ausgeschlossen |

Formularfelder (Werte werden in dieser Reihenfolge als Strings gesendet):

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `deviceNumber` | ja | Cloud-Gerätenummer. |
| `deviceName` | ja | Cloud-/BLE-Modulname. |
| `randomFactor` | ja | Challenge-Wert aus der frischen 4-Byte-`55 30`-Antwort derselben BLE-Verbindung. |
| `battery` | ja | Akkuwert aus derselben Antwort. |
| `timeOffset` | ja | UTC-Versatz in Sekunden der ausdrücklich angegebenen IANA-Zeitzone zu einem gesampelten UTC-Zeitpunkt, inklusive gültigem DST-Versatz. |
| `time` | ja | Aus der App abgeleitete verschobene lokale Sekunden: `floor((unix_ms - 28_800_000 + offset_ms) / 1000)` mit demselben Zeitpunkt und Versatz. |
| `randomFactorData` | optional | Nur bei Vorliegen enthalten: vollständiges Hex des frischen bekannten Statusframes (4-Byte-`55 30 rr bb` auf dem geprüften Pfad; bekannte 19-Byte-Frames werden von der Validierung akzeptiert, haben aber keine decodierte Challenge und werden vor dem Cloud-Aufruf abgelehnt). |

Die Antwort muss `data.command` als strikten Hex-String liefern, dessen decodierte Bytes 1-40 Byte
lang sind (Write-Grenze der App pro Befehl). Es wird kein Präfix und keine interne Befehlsbedeutung
angenommen: Die analysierte App schreibt die gelieferten Bytes unverändert in 20-Byte-Chunks mit
kurzer Pause, einmalig und ohne Wiederholung. Werte werden nie geloggt; Trace-Events behalten nur
Längen, Vorhandenseins-Flags, die Cloud-Variante und sichere Ergebnis-Metadaten.

In `models.py` ergänzte Modell-Flags: `cloud_time_sync` (nur für `SECBREBL01` aktiviert),
`time_sync_product_types` (`(24,)` für `SECBREBL01`, Produkttyp `SECBR`) und das abgeleitete
`live_cloud_time_sync`. Die Konstruktion verlangt `verified`, `ble_transport`, eine bekannte
Challenge und erwartete Produkttypen und schließt `random_factor_data_research` aus.

## 3. Antwortumschlag

```json
{"code": 0, "data": {}}
```

Nur Integer-Code `0` gilt als Erfolg. HTTP-Fehler, ungültiges JSON und unerwartete Daten werden in Integrationsexceptions umgesetzt.

## 4. API-Exceptions

| Exception | Bedeutung |
|---|---|
| `WeLockApiError` | Unerwarteter Envelope-/Antwortfehler |
| `InvalidAuth` | Zugriffsdaten oder Token abgelehnt |
| `CannotConnect` | Netzwerk, Timeout oder ungültiges JSON |
| `LockUnavailable` | Modell-/Identity-/Commanddaten ungültig |

HA-Abbildung:

- `LockNotInRange` → `lock_not_in_range`
- `InvalidAuth` → Reauth und `reauth_required`
- `CannotConnect` / `LockUnavailable` → `cloud_error`
- `WeLockBleError` → `bluetooth_error`
- Nicht unterstütztes Modell → `unlock_not_supported`
- Schloss belegt / zu früh → `lock_busy` / `unlock_too_soon`

Es gibt keinen Netzwerk-Retry, Backoff oder 429-Policy. Der Einmal-Client meldet sich je Operation neu an und verwirft das Token; der Client mit Token-Cache verwendet ein gültiges Token wieder und führt höchstens eine deterministische Login-Erneuerung nach HTTP 401/403 aus. Transport- und Serverfehler werden nicht wiederholt. Der Einmal-Pfad bleibt für Config Flow und Berechtigungen erhalten.

## 5. BLE-Schnittstelle

Nordic-UART-UUIDs:

| Rolle | UUID |
|---|---|
| Service | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Write | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Notify | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

### Modell-Capability-Matrix

| Modell | `ble_transport` | `cloud_ble_unlock` | `time_sync_required` | `verified` | Live-Unlock | Admin-Zeitsync |
|---|---|---|---|---|---|---|
| `SECBREBL01` | true | true | false | true | aktiviert (Cloud-gestützt über BLE) | aktiviert (`cloud_time_sync`, Produkttyp 24, statisch abgeleitet und hardwareunbestätigt) |
| `TOUCAEBL51` | true | false | false | false | fail-closed deaktiviert; nur Setup/Akku Byte 2; `randomFactorData`-Forschungspfad getrennt | fail-closed deaktiviert |
| `SBR00PRO09` | true | false | false | false | fail-closed deaktiviert (5-Byte-`55 30`-Shape nicht decodiert) | fail-closed deaktiviert |
| `TOUCHEBL63` | true | false | false | false | deaktiviert; Layout dokumentiert, hier nicht verifiziert | deaktiviert |
| `TouchEBL41` | false | false | true | false | deaktiviert; kein verifiziertes BLE-Layout und kein Zeitsync-Schreibpfad | deaktiviert; kein verifizierter BLE-Zeitsync-Schreibpfad |

In `models.py` erzwungene Invarianten: `cloud_ble_unlock` verlangt `verified`, `unlock_supported` und
`ble_transport`; `unlock_supported` verlangt `verified`; `random_factor_data_research` kann nie ein
Live-Cloud-Unlock sein. `experimental_unlock` ist ein reiner Kompatibilitätsschalter, wird nie
automatisch aktiviert und ist ausgeblendet, solange kein Modell `unlock_experimental` setzt (aktuell
keines).

### ACK- und Trace-Metadaten

Nach dem Unlock-Write wird eine Folge-Benachrichtigung auf sichere Metadaten reduziert
(`ack_family`, `ack_code`, `ack_length`, `ack_mapped`), bevor sie in `ExchangeReport` oder
Trace-Events gelangt. Roh-Frames bleiben in der BLE-Schicht; die beobachtete `55 31`-Familie bleibt
`mapped=false`, bis Hardwarnachweise eine Erfolgs-/Fehlerbedeutung belegen.

Für den ausdrücklichen Zeitsync wird die Folge-Benachrichtigung genauso klassifiziert: Ein
`55 39`-Frame mit mindestens 3 Byte ist gemappt (Statusbyte 1 -> `confirmed`, jeder andere Wert ->
`failed`), ein `55 30`-Frame bleibt `mapped=false` und ergibt `unconfirmed`, alles andere oder ein
Timeout ergibt `unknown`. Keine Roh-Frame-Bytes gelangen in Bericht, Trace oder Diagnose.

Nur rein lesende Statusanfragen wiederholen den engen GATT-14-Fall (`Unlikely Error`), höchstens
dreimal. Der Unlock-Befehl wird genau einmal geschrieben und nie wiederholt. Teardown begrenzt
`stop_notify()` und `disconnect()` auf je 5 s und protokolliert Fehler nur als Exception-Klassennamen.

Strukturierte Trace-Events (Komponente, Schritt, Zähler, Statusklassen, ACK-Metadaten,
Exception-Klassennamen) werden vor Speicherung und Logging redigiert. Zugangsdaten, Tokens, Nonces,
MACs, Serials, E-Mails, Konto-/Benutzer-/Geräte-IDs, Rohbefehle/-frames und `randomFactorData`
werden ersetzt oder auf Längen reduziert; konfigurierte Laufzeitwerte werden beim Entry-Setup als
Literale registriert und beim Entladen freigegeben. Der In-Memory-Ring hält die letzten 300 Events.

### Beobachtete Befehlsfamilien

| Familie | Länge/Form | Evidenz |
|---|---|---|
| Vier-Byte-Status `55 30 rr bb` | 4 Byte | für `SECBREBL01` verifiziert |
| 19-Byte-Status `55 30 ...` | 19 Byte | Akku/Setup für TOUCAEBL51 bestätigt; Unlock deaktiviert (fail-closed). Vollständige Frame-Cloud-Korrelation gehört zu Forschungswerkzeugen, nicht zu einem Live-Unlock-Pfad. |
| App-Status `55 44 ...` | 30-Byte-Write | aus App abgeleitet; nicht als Unlock-Challenge bestätigt |
| 5-Byte-Antwort `55 44 00 ...` | finales Byte variiert | unbekannt; fail-closed; kein Cloud- oder Unlock-Write |
| Cloud-Command | 15 Byte `U1...` | verifiziertes Vier-Byte-Modell |
| App-/Raw-Command | bis 40 Byte | nur Länge validiert, nicht hardwarebestätigt |

Kein öffentlich hardwarebestätigter eigener Sperr-/Lock-Payload ist in diesem Repository dokumentiert. Eine `55 31`-Beobachtung wird als Antwort-/Statusfamilie behandelt, nicht als rekonstruierter Unlock- oder Lock-Befehl.

## 6. Config-Entry-Daten

| Schlüssel | Zweck |
|---|---|
| `username` | Konto-E-Mail |
| `password` | Kontopasswort |
| `address` | Bluetooth-Moduladresse |
| `device_number` | Cloud-Gerätenummer |
| `ble_name` | Cloud/BLE-Modulname |
| `model` | Cloud-Modellname |

Config-Entry-Daten sind sensibel und dürfen nicht in öffentliche Issues oder Logs kopiert werden.

## 7. Optionen

| Schlüssel | Bereich/Standard | Verhalten |
|---|---|---|
| `scan_interval` | 10–600 s / 60 s | HA-Bluetooth-Cache-Abfrage |
| `auto_relock_delay` | 3–60 s / 10 s | Angenommene Entriegelungsanzeige |
| `battery_interval` | 0–168 h / 24 h | 0 liest Akku nur beim Unlock/Vorgang |
| `local_unlock` | bool / false | Cache nur für verifizierte Modelle |
| `experimental_unlock` | bool / false | Interner Kompatibilitätsschalter; nur sichtbar, wenn ein Modell `unlock_experimental` setzt, was aktuell kein Modell tut. Alte gespeicherte `true`-Daten aktivieren keinen Unlock. |

## 8. Home-Assistant-Dienste

### `welock_ble.fetch_access_log`

`page_size`: 1–100, Standard 20. Führt je geladenem Schloss einen separaten Login aus.

### `welock_ble.import_commands`

Nur Administratoren. Rückgabe:

```text
added
unchanged
conflicts
known
```

Einschränkungen:

- Pfad innerhalb des HA-Konfigurationsverzeichnisses;
- `.json`;
- 1–255 Zeichen;
- maximal 200.000 Byte;
- Gerätetabelle muss zu einem geladenen Schloss passen;
- App-Statusmodelle lehnen den Import ab.

### `welock_ble.clear_commands`

Nur Administratoren. Löscht alle Befehlscaches geladener Schlösser.

### `welock_ble.sync_time`

Nur für Administratoren. Ausdrückliche einmalige Uhren-Synchronisation genau eines geladenen
WeLock-Schlosses. Es gibt keine automatische, geplante oder wiederholte Synchronisation.

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `device_id` | ja | Konfiguriertes, geladenes WeLock-Gerät. |
| `time_zone` | ja | Ausdrücklicher IANA-Zonenname (zum Beispiel `Europe/Berlin`, höchstens 64 Zeichen). Die Zeitzone von Home Assistant wird nie als Ersatz verwendet. |

Optionale Antwortfelder:

```text
status
variant
product_type
command_written
ack_family
ack_code
ack_mapped
duration_ms
```

`status` ist einer von:

- `confirmed`: Nach dem Write wurde eine gemappte `55 39`-Antwort mit Statusbyte 1 gesehen; es gibt
  kein Auslesen der Uhrzeit, dies ist nur eine aus der App abgeleitete Statusbedeutung.
- `failed`: Gemappte `55 39`-Antwort mit anderem Statusbyte gesehen.
- `unconfirmed`: Nur eine Antwort der `55 30`-Statusfamilie gesehen (oder auf dem gemappten Pfad
  keine); kein Auslesen der Uhrzeit.
- `unknown`: Keine verwertbare Antwort, eine unbezogene Notification oder ein Fehler nach
  Write-Beginn.

Fail-closed-Ablehnungen vor Cloud-Aufruf oder Write: Modell ohne `live_cloud_time_sync`,
ungültige oder fehlende IANA-Zone, belegter BLE-Slot, keine frischen eindeutigen Herstellerdaten
nach Anfragebeginn, Hersteller-Tag oder Produkttyp passt nicht zum Modell, ausgeschlossener
`NO_CK`-Produkttyp, nicht decodierte Statusantwort, UTC-Versatz vor dem Write geändert oder
Cloud-/Validierungsfehler. Der Befehl wird einmalig in 20-Byte-Chunks geschrieben; späte
Notifications werden verworfen und die Verbindung wird mit begrenztem Teardown freigegeben.


## 9. Datenklassifikation

| Datum | Kritikalität |
|---|---|
| Passwort | hoch: Zugangsdaten |
| Access-Token | hoch: kurzlebige Zugangsdaten |
| Gelernter Unlock-Command | hoch: kann das Schloss in BLE-Reichweite öffnen |
| Gerätenummer/Bluetooth-Adresse | Geräteidentität |
| Konto-E-Mail und Zutrittslog-Namen | personenbezogene Daten |
| Akku/RSSI/Zeiten | Betriebsdiagnostik |

TOUCAEBL51 nutzt keinen lokalen Befehlscache.

## 10. Diagnose

Redigiert werden Konto, Passwort, Adresse, BLE-Name, Gerätenummer, Titel, Unique-ID, Tokens und Challenge-Werte. Exportiert werden grundsätzlich nur Präsenz, RSSI und Akku. Die Unlock-Historie enthält keine Challenge-Werte. Diagnosedaten enthalten zusätzlich die Modell-Capability-Flags (inklusive `cloud_time_sync`, `time_sync_allowed` und `unlock_allowed`), die letzten sicheren Zeitsync-Ergebnis-Metadaten (Status, Variante, Produkttyp, `command_written`, ACK-Metadaten und Dauer; nie Zeit-/Offsetwerte oder Befehle) sowie die letzten 100 redigierten Trace-Events. Das eigenständige `tools/welock_trace_bundle.py` erzeugt aus Diagnose-/Trace-JSON, JSONL oder Logausschnitten ein reproduzierbares redigiertes Bundle (`redacted: true`) für Issue-Anhänge, ohne Home Assistant oder Bluetooth zu benötigen.

## 11. Betriebsgrenzen

- mindestens 12 Sekunden zwischen Unlock-Versuchen;
- nur eine BLE-Operation je Schloss;
- maximal drei Verbindungsversuche;
- maximal 5 Sekunden für Notification-Stopp;
- maximal 5 Sekunden für Disconnect;
- 100 Historieneinträge;
- 256 Cacheplätze für Ein-Byte-Challenge-Modelle.

Keine offizielle Cloud-Ratenbegrenzung oder globale Retry-/Queue-Policy wird dokumentiert.

## 12. Nur für Diagnosewerkzeuge

Werkzeuge unter `tools/` sind keine stabilen öffentlichen APIs. Besonders sensibel sind JSON-Ausgaben, vollständige Befehle, HCI-Extraktion, Tabellenexporte und Cross-Capture-Probes.

Öffentliche Issue-Ausgaben enthalten nur redigierte Felder und Ergebnisse – keine vollständigen U1-Befehle, Bluetooth-Adressen, Kontodaten oder Tokens.

## 13. Quellen im Repository

- `custom_components/welock_ble/api.py`: Cloud-Client
- `cloud_client.py`: Cloud-Client mit begrenztem Token-Cache
- `ble.py`: BLE-Transport
- `protocol.py`: Parsing und Validierung
- `coordinator.py`: Ablaufsteuerung
- `models.py`: Modellcapabilities
- `time_sync.py`: pure Helfer für Zeitzone, Versatz, Herstellerdaten und Variantenwahl des ausdrücklichen Admin-Zeitsyncs
- `trace.py`: strukturierte, redigierte Trace-Events
- `cache.py`: Befehlsstorage
- `stats.py`: Entsperrhistorie
- `__init__.py`: Dienste und Lebenszyklus
- `diagnostics.py`: Redaktion
- `tools/`: lokale Analyse und Tests (inkl. `welock_trace_bundle.py`)
