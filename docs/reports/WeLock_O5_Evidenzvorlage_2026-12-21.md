# WeLock O5 – Evidenzvorlage (ausfüllen nach Live-Lauf)

Kopie dieser Datei ausfüllen. Keine MACs, Kontodaten, Tokens, Passwörter, vollständigen Frames oder `U1`-Werte eintragen. Evidenzstufen nur: `statisch belegt`, `lokal getestet`, `live verifiziert`, `unbelegt`.

## Kontext

- Datum/Uhrzeit (lokal, UTC):
- Owner/Gerät (nur Modellbezeichnung, keine Seriennummer):
- HA-Version:
- Python/Bleak-Version (aus `welock_diag_bundle.py`):
- Adapter/Host (z. B. USB-BLE, HAOS-Bluetooth, ESPHome-Proxy – ohne MAC):
- Eingesetzter Code: PR #61 @ `64e0642` / ja / nein
- Cloud-Login durchgeführt: ja / nein (Nebenwirkung: andere Sitzungen abgemeldet)
- Unlock/Write/Pairing/Reset ausgeführt: **nein** (wenn nein, hier stehen lassen)

## Spur A – SBR00PRO09

| Prüfpunkt | Befund | Evidenzstufe |
|---|---|---|
| `write_battery_request` Fehler `Unlikely Error` / 14 / `0x0e` | | |
| `service.has_write` und `has_notify` | | |
| Maximale Retry-Anzahl im HA-Log (≤3) | | |
| Erfolg nach Retry ohne Unlock-Write | | |
| Andere Fehler fail-fast (kein Retry) | | |

Diagnosebundle-Datei (Name, ohne Inhalt):  
Redigiertes HA-Log (Name, ohne Inhalt):  
Sichtprüfung MAC/E-Mail/Token/Hex erfolgt: ja / nein

## Spur B – TOUCAEBL51

| Prüfpunkt | Befund | Evidenzstufe |
|---|---|---|
| Antwort `len=19`, `header=5530` | | |
| `parsed.has_random_factor_data=true` | | |
| `55 44`-Antwort vorhanden | | |
| Capture 1: eindeutiger Treffer in `--frame-data` | | |
| Capture 2: gleicher eindeutiger Treffer | | |
| Cloud-Anfrage ohne Lock-Write | | |

Anzahl Captures:  
Probe-Ausgabe (nur Treffer/Verdikt, keine Rohwerte):  
Sichtprüfung Upload-Set erfolgt: ja / nein

## Spur C – `55 31`

Status: `unbelegt` / gesperrt in O5. Kein Unlock ausgeführt. Falls der Owner separat freigibt: nur mit explizitem Gerätekontext und eigenem kontrollierten Unlock nachtragen.

## Entscheidungsblock

- [ ] SBR00PRO09: `live verifiziert` → Hardware-Gate/Modellprofil neu bewerten
- [ ] TOUCAEBL51: `live verifiziert` → `randomFactorData`-Pfad bestätigt
- [ ] `55 31`: `live verifiziert` → nur nach separater Freigabe
- [ ] Kein Beleg → PR #61 bleibt bewusst „nicht merge-reif“

Kein Merge, Tag oder Release ohne erneutes vier-Perspektiven-Gremium.
