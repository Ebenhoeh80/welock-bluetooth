# Live-Zeitsync-Runbook

## Status

Dieses Runbook bereitet nur vor. Es aktiviert oder führt keinen Live-Zeitsync aus.
Ein Live-Lauf benötigt ausdrückliche Besitzerfreigabe, das eigene Schloss/eigene Konto und einen
geprüften Change mit Write- und ACK-Implementierung.

## Hardware-Gate

Alle Punkte sind Pflicht:

1. Frische Advertisement-Herstellerdaten: genau ein Eintrag, AG-Tag `0x4147`, Produkttyp, HV und SV.
2. Explizite IANA-Zeitzone.
3. UTC-Versatz einmal erfassen und unmittelbar vor dem BLE-Write prüfen.
4. Fresh Challenge und Akku derselben BLE-Verbindung erfassen.
5. Cloud-V1/V2-Antwort enthält ein gültiges Hexkommando mit 1–40 Bytes.
6. Genau ein BLE-Write.
7. Kein Netzwerk-/BLE-Retry.
8. Folge-Notification nur als sichere Metadaten klassifizieren.
9. Unabhängiger Nachweis der Uhrzeitänderung.
10. 55-39-ACK allein ist kein Clock-Readback.

## Stopbedingungen

Sofort stoppen bei fehlenden/mehrdeutigen Herstellerdaten, falschem Tag, unbekanntem/exkludiertem
Produkttyp, fehlender IANA-Zone, Versatzwechsel, Late-Resultat, ungültigem Kommando, fehlender
BLE-Verbindung, Timeout oder widersprüchlichem Readback.

## Ergebniszustände

`confirmed`, `unconfirmed`, `unknown`, `failed`. Keine automatische Umwandlung von
`unconfirmed`/`unknown` in `confirmed`.

## Besitzer-Rückgabe

Nur Modell/Firmware, Variant, sicherer ACK, unabhängige Uhrzeitbestätigung und Zeitstempel.
Keine Secrets, Geräte-/Konto-IDs, MAC-/Bluetooth-Adressen, Rohbefehle, Rohframes oder HCI-Dumps.
