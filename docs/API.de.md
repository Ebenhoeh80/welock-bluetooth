# API- und Schnittstellenreferenz

Englische Fassung: [API.md](API.md).

Diese Seite dokumentiert die von der Integration implementierten Schnittstellen. Die WeLock-Cloud-API und das BLE-Protokoll sind inoffiziell, aus App-/HCI-Analysen abgeleitet und nicht offiziell durch den Hersteller dokumentiert.

## 1. Externe Grenzen

| Grenze | Transport | Zweck | Sitzungswirkung |
|---|---|---|---|
| WeLock-Cloud | HTTPS, formularcodiertes POST | Login, Geräteliste, Unlock-Command, Zeitsync-Vertrag, Zutrittsprotokoll, Cloud-Berechtigungen | Login kann App-Sitzungen beenden. |
| Home-Assistant-Bluetooth | Nordic UART über HA-Bluetooth | Status, Challenge, Befehle und Benachrichtigungen | Nutzt lokalen Adapter oder Proxy. |
| HA-Config-Entry | HA-Speicher | Zugangsdaten, Identität und Optionen | Sensibel behandeln. |
| HA-`.storage` | HA `Store` | Gelernte Befehle und Entsperrstatistik | Befehle sind sicherheitskritisch. |
| HA-Dienste | HA-Service-Registry | Zutrittsprotokoll, Befehlsimport und -löschung | Nur für Administratoren. |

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

Bei Erfolg liefert die Antwort `access_token`. Das Token bleibt nur bis zum Abschluss eines einzelnen autorisierten Requests im Speicher und wird danach verworfen. Es wird nicht in HA-Storage geschrieben.

Header:

```text
Authorization: <token>
```

Es wird kein `Bearer`-Präfix gesetzt. Jede Anfrage trägt zusätzlich app-artige Client-Header:
`identifierForVendor` (eine zufällige Client-UUID), `requestClientTimestamp`, `nonce`, `sign` (aus
Zeitstempel und Identifier abgeleitet), `appVersion`, `deviceModel`, `operatingSystem`,
`isPhysicalDevice` und einen festen `User-Agent`. Die Integration leitet `Jpushid` aus Konto und
Identifier ab; diese Werte sind Implementierungsdetails und kein offizieller API-Vertrag.

Ein Login kann bestehende App-Sitzungen beenden.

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

### Zeitsynchronisierung (statisch geprüft, Live-Write noch nicht implementiert)

```text
POST /Command/DeviceSyncTime
POST /Command/DeviceSyncTimeV2
```

V1 gilt für PCB-Produkttypen bis einschließlich 19; V2 für geprüfte Typen größer 19, die nicht
in `NO_CK` stehen. Die Integration leitet das Modell nicht allein aus dem Namen ab und sendet
keinen Write, bis frische Herstellerdaten, Challenge, IANA-Zone und UTC-Versatz gültig sind.

| Feld | Typ | Grenze |
|---|---|---|
| `deviceNumber` | string | erforderliche Cloud-Gerätenummer |
| `deviceName` | string | erforderlicher BLE-/Modulname |
| `randomFactor` | integer | 0–255 |
| `battery` | integer | 0–100 |
| `timeOffset` | integer | UTC-Versatz der Zone in Sekunden, ±18 Stunden |
| `time` | integer | App-artiger verschobener lokaler Sekundenwert |
| `randomFactorData` | Hexstring | optional, nur 4- oder 19-Byte-bekannter Statusframe |

Die Cloud-Antwort muss einen nichtleeren Hexstring `command` mit gerader Länge enthalten. Das
dekodierte Kommando darf 1–40 Bytes lang sein. Bis zur Hardwareprüfung wird weder ein `U1`-Präfix
noch eine `55 39`-ACK-Semantik angenommen.

Der Vorgang ist noch nicht live aktiviert: kein Service, kein Auto-Sync, kein Retry, kein
BLE-Write und kein Clock-Readback werden behauptet. Ergebniszustände sind `confirmed`,
`unconfirmed`, `unknown` oder `failed` und unabhängig vom HTTP-Erfolg.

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

### Cloud-Berechtigungen

```text
POST /device/PermissionList
```

Formfeld:

| Feld | Typ | Grenze |
|---|---|---|
| `deviceNumber` | string | erforderliche Cloud-Gerätenummer |

Nur auf Abruf über den Admin-Dienst `welock_ble.fetch_permissions`. Nur die Allowlist-Felder
(`nickName`, `account`, `roleID`, `beginTime`, `endTime`) werden geparst; unbekannte oder
fehlerhafte Listen-/Eintragsformen führen zu einem Cloud-Fehler statt zu einer leeren Liste. Rollen-
und Gültigkeitsbedeutungen werden nicht interpretiert, lokale Profile werden nicht abgebildet
(`local_profiles: null` in der Dienstantwort). Die Daten identifizieren Personen und werden nur dem
aufrufenden Administrator zurückgegeben; sie werden nie in Entitätszustand oder Diagnose geschrieben.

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

Es gibt keinen Cloud-Retry, Backoff oder 429-Policy. Jeder Einzel-Request erhält einen neuen Login und verwirft den Token danach.

## 5. BLE-Schnittstelle

Nordic-UART-UUIDs:

| Rolle | UUID |
|---|---|
| Service | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Write | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Notify | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

### Beobachtete Befehlsfamilien

| Familie | Länge/Form | Evidenz |
|---|---|---|
| Vier-Byte-Status `55 30 rr bb` | 4 Byte | für `SECBREBL01` verifiziert |
| Fünf-Byte-Status `55 30 ...` | 5 Byte | für SBR00PRO09 (#58) gemeldet; fail-closed erkannt, Felder undekodiert, kein Cloud- oder Unlock-Payload aus diesem Frame |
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

| Feld | Bereich/Standard |
|---|---|
| `page_size` | 1-100 / 20 |
| `page_no` | 1-1000 / 1 |
| `device_id` | optionaler Home-Assistant-Geräte-Selektor für ein konfiguriertes Schloss |

Ohne `device_id` werden alle geladenen Einträge abgefragt und je Schloss ein separater Login
ausgeführt. Mit `device_id` wird nur das gewählte Schloss abgefragt. Seite 1 beginnt einen neuen
Schnappschuss; weitere Seiten ergänzen ihn. Die neuesten Seite-1-Einträge können nach der ersten
Baseline `welock_ble_access`-Busereignisse auslösen; Event-Payloads enthalten keine Namen,
Telefonnummern oder Datensatz-IDs.

### `welock_ble.fetch_permissions`

Nur für Administratoren, mit Antwort (`SupportsResponse.ONLY`). Schema:

| Feld | Bereich |
|---|---|
| `device_id` | erforderlicher Home-Assistant-Geräte-Selektor für ein geladenes Schloss |

Liefert `{"cloud_permissions": [...], "local_profiles": null}`. Jede Berechtigung enthält
`nickname`, `account`, `role_id`, `begin_time` und `end_time`. Ungültige Anmeldung startet die
Reauthentifizierung; andere Cloud-Fehler werden zu `permissions_failed`.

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

Dienst-Validierungsfehler werden übersetzt und enthalten nie Cloud-Antwortinhalte, Tokens oder
Befehle: zum Beispiel `access_wrong_device`, `permissions_device`, `import_path_not_allowed`,
`import_file_unreadable`, `import_invalid_table`, `import_not_supported` und `import_wrong_lock`.

## 9. Entitäten

Alle Entitäten gehören zu einem Gerät je Config Entry und sind nicht verfügbar, wenn keine
verbindungsfähige Bluetooth-Strecke zum Schloss besteht; rein lesende Diagnoseentitäten behalten
ihre letzten Werte.

| Plattform | Translation Key | Hinweise |
|---|---|---|
| Lock | Gerätename | Angenommener Zustand; Unlock nur für verifizierte/offline-fähige Modelle. Auto-Relock-Anzeige nach `auto_relock_delay`; `lock` setzt nur die Anzeige zurück. |
| Sensor | `battery` | Diagnose, Prozent aus BLE-Status; Quellattribut `bluetooth` nach brauchbarer BLE-Lesung. |
| Sensor | `battery_last_read` | Diagnose-Zeitstempel des letzten brauchbaren BLE-Akkuwerts. |
| Sensor | `signal_strength` | Diagnose-RSSI in dBm, standardmäßig deaktiviert. |
| Sensor | `learned_commands` | Diagnose-Anzahl/Abdeckung des lokalen Befehlscaches, standardmäßig deaktiviert. |
| Sensor | `last_access` | Diagnose-Letzter-Zugriff mit recent-Attributen, standardmäßig deaktiviert, nach Neustart wiederhergestellt. |
| Sensor | `unlocks_cloud` / `unlocks_offline` | Zugestellte Unlock-Zähler mit confirmed/unconfirmed/failed-Aufteilung und durchschnittlicher Dauer. |
| Sensor | `last_unlock` | Diagnose-Zeitstempel des letzten Versuchs plus zehn letzte Versuche. |
| Sensor | `connection_quality` | Diagnose-Enum `good`, `fair`, `poor` oder `unknown`, mit Stichprobe und Vorschlag. |
| Binary Sensor | `connectivity` | Diagnose; an, solange ein verbindungsfähiger Adapter/Proxy das Schloss sieht. |
| Switch | `offline_unlock` | Konfiguration; nur verfügbar für verifizierte offline-fähige Modelle; sofort wirksam. |
| Event | `unlock` | Event-Typen `unlock_cloud`, `unlock_offline`, `unlock_failed` mit Pfad, Ergebnis, Zeiten und Challenge-Wert. |

## 10. Speicherung und Datenklassifikation

| Datum | Kritikalität |
|---|---|
| Passwort | hoch: Zugangsdaten |
| Access-Token | hoch: kurzlebige Zugangsdaten, nur im Speicher |
| Gelernter Unlock-Command | hoch: kann das Schloss in BLE-Reichweite öffnen |
| Gerätenummer/Bluetooth-Adresse | Geräteidentität |
| Konto-E-Mail und Zutrittslog-Namen | personenbezogene Daten |
| Akku/RSSI/Zeiten | Betriebsdiagnostik |

Pro Eintrag speichert HA: gelernte Befehle (`welock_ble.<entry_id>.commands`), Unlock-Statistik/Historie
(100 Versuche, Store je Eintrag) und Zutrittslog-Historie (höchstens 100 Einträge, dedupliziert über
brauchbare Cloud-ID). Der Befehlscache wird nur für verifizierte Modelle genutzt. TOUCAEBL51,
`SBR00PRO09`, `TOUHCEBL41`, `TouchEBL41` und unbekannte Modelle nutzen oder lernen diesen Cache nicht.

## 11. Diagnose

Redigiert werden Konto, Passwort, Bluetooth-Adresse, BLE-Name, Gerätenummer, Titel, Unique-ID,
Token-Felder (`access_token`, `refresh_token`, `token`) und `deviceMac` sowie Challenge-Werte
(`random_factor`) in jedem Unlock-Historieneintrag. Exportiert werden grundsätzlich nur Präsenz,
RSSI und Akku (explizite Allowlist); ein neues Coordinator-Feld wird nicht exportiert, bis es in die
Allowlist aufgenommen ist. Optionen werden gespeichert exportiert. Gelernte Befehle und
Challenge-Werte sind nie Teil der Diagnose.

## 12. Betriebsgrenzen

- mindestens 12 Sekunden zwischen Unlock-Versuchen;
- nur eine BLE-Operation je Schloss;
- maximal drei Verbindungsversuche;
- maximal 5 Sekunden für Notification-Stopp;
- maximal 5 Sekunden für Disconnect;
- 100 Historieneinträge;
- 256 Cacheplätze für Ein-Byte-Challenge-Modelle.

Keine offizielle Cloud-Ratenbegrenzung oder globale Retry-/Queue-Policy wird dokumentiert.

## 13. Nur für Diagnosewerkzeuge

Werkzeuge unter `tools/` sind keine stabilen öffentlichen APIs. Besonders sensibel sind JSON-Ausgaben, vollständige Befehle, HCI-Extraktion, Tabellenexporte und Cross-Capture-Probes.

Öffentliche Issue-Ausgaben enthalten nur redigierte Felder und Ergebnisse – keine vollständigen U1-Befehle, Bluetooth-Adressen, Kontodaten oder Tokens.

## 14. Quellen im Repository

- `custom_components/welock_ble/api.py`: Cloud-Client
- `ble.py`: BLE-Transport
- `protocol.py`: Parsing und Validierung
- `coordinator.py`: Ablaufsteuerung
- `models.py`: Modellcapabilities
- `time_sync.py`: fail-closed Zeitsync-Verträge/Helfer
- `cache.py`: Befehlsstorage
- `stats.py`: Entsperrhistorie
- `access_history.py`: Zutrittslog-Speicher
- `health.py`, `issues.py`: Verbindungsqualität und Reparaturhinweise
- `__init__.py`: Dienste und Lebenszyklus
- `diagnostics.py`: Redaktion
- `tools/`: lokale Analyse und Tests
