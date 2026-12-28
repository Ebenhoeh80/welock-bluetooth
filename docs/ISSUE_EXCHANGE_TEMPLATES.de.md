# Issue-Austauschvorlagen (redigierte Entwürfe)

Englische Fassung: [ISSUE_EXCHANGE_TEMPLATES.md](ISSUE_EXCHANGE_TEMPLATES.md).

Dies sind **reine Entwurfstexte**. Nichts wird automatisch gepostet. Vor jedem Kommentar in #34,
#58 oder #67 den Live-Stand von Issue/PR sowie Branch/Release verifizieren und nach dem
Veröffentlichen ein Live-Post-Readback durchführen. Jeder Entwurf enthält höchstens eine nächste
rein lesende Aktion für den Besitzer: einen gepinnten Commit/ein Release, genau einen Befehl
(sofern zutreffend), eine Rückgabeform und eine Datenschutzgrenze. Kein Entwurf verlangt einen
Unlock-Write, einen Zeitsync-Write oder Roh-Frame-Bytes.

Verwendete Evidenzstufen: **VERIFIED** (Repository-/Release-/CI-Stand direkt geprüft), **UNKNOWN**
(Hardware- oder Protokollsemantik nicht belegt; fail-closed).

## Issue #34 - TOUCAEBL51 (v3.3.0-rc.4 / 057e827, `--count 8`)

Fehlende Protokoll-Infos zur Klärung: Challenge-Feld/-Offset des 19-Byte-`55 30`-Frames, Bedeutung
der 5-Byte-`55 44`-Antwortfamilie sowie echte Unlock-/ACK-Echo- oder Suffix-Semantik. Das Modell
bleibt fail-closed; Setup und Akkustand aus Byte 2 bleiben unterstützt; die vollständige
`randomFactorData`-Korrelation bleibt ein getrennter Forschungswerkzeug-Pfad.

Kommentar-Entwurf (Deutsch):

```markdown
**VERIFIED:** `v3.3.0-rc.4` (`057e827`) ist mit dem rein lesenden Kit-Schema 3 veröffentlicht
(datenschutzsichere Shape-Metadaten, Erhalt von Teilcaptures, keine unbekannten Rohbytes).
**UNKNOWN:** Unlock-, Challenge- und `55 44`-Antwortsemantik von TOUCAEBL51; das Modell bleibt
fail-closed mit Setup und Akku aus Byte 2.

Eine nächste rein lesende Aktion ist offen:

1. Commit `057e82764a677d5b929a8bc23733da69e90a38e2` (`v3.3.0-rc.4`) verwenden.
2. Genau ausführen: `python welock_re_kit.py --account <deine-konto-e-mail> --count 8`
3. Die erzeugte vollständige `welock-re-result-*.json` als einen JSON-Codeblock zurückgeben.

Datenschutzgrenze: keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter,
HCI-/Roh-Dumps, `U1...`-Payloads oder unbekannten Roh-Frame-Bytes. Das Kit sendet ausschließlich
die bekannten rein lesenden `55 30`- (optional `55 44`-)Statusanfragen und entsperrt nie. Eine
Status-Shape ist kein Beleg für Unlock- oder Challenge-Semantik.
```

## Issue #58 - SBR00PRO09 (5-Byte-`55 30`, Schema 3, `--count 8`)

Fehlende Protokoll-Infos zur Klärung: Byte-Bedeutungen des gemeldeten 5-Byte-`55 30`-Frames
(stabile Länge/Header-Treffer, konstante vs. wechselnde Positionen bei wiederholten Reads); das
Byte-Layout ist nicht decodiert und es wurden keine Rohframes geteilt.

Kommentar-Entwurf (Deutsch):

```markdown
**VERIFIED:** `v3.3.0-rc.4` (`057e827`) enthält Kit-Schema 3, das unbekannte Layouts über Länge,
Header-Treffer und konstante/wechselnde Byte-Positionen klassifiziert und Teilcaptures erhält.
**UNKNOWN:** die Byte-Bedeutungen der 5-Byte-`55 30`-Antwort für SBR00PRO09; das Modell bleibt
fail-closed.

Eine nächste rein lesende Aktion ist offen:

1. Commit `057e82764a677d5b929a8bc23733da69e90a38e2` (`v3.3.0-rc.4`) verwenden.
2. Genau ausführen: `python welock_re_kit.py --account <deine-konto-e-mail> --count 8`
3. Die erzeugte vollständige `welock-re-result-*.json` als einen JSON-Codeblock zurückgeben.

Datenschutzgrenze: keine E-Mail-/Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Tokens, Passwörter,
HCI-/Roh-Dumps, `U1...`-Payloads oder unbekannten Roh-Frame-Bytes. Das Kit sendet nur rein
lesende Statusanfragen und entsperrt nie. Das Ergebnis zeigt, ob die 5-Byte-`55 30`-Shape stabil
ist und ob ein Capture unvollständig war; es belegt keine Batterie-/Challenge-Offsets oder Unlock.
```

## Issue #67 - TouchEBL41 (Zeitsync ohne WiFiBox)

Fehlende Protokoll-Infos zur Klärung: ob TouchEBL41 ohne WiFiBox überhaupt Zeitsync unterstützt
und, falls ja, welcher dokumentierte Transport/Weg (BLE-Write samt ACK-Shape oder Cloud-Endpunkt)
einschließlich nötiger Authentifizierung. Der Cloud-Endpunkt `DeviceSyncTime` antwortete mit HTTP
404 / API error 10202; in dieser Integration ist kein BLE-Zeitsync-Write-/ACK-Pfad verifiziert und
kein Write implementiert.

Kommentar-Entwurf (Deutsch):

```markdown
**UNKNOWN:** TouchEBL41-Zeitsync ohne WiFiBox. Hier ist kein verifizierter BLE-Zeitsync-Write-/ACK-
Pfad und keine Cloud-Methode bekannt; `DeviceSyncTime` antwortete mit HTTP 404 / API error 10202,
und die Integration implementiert keinen Zeitsync-Write.

Eine nächste rein lesende Aktion ist offen: eine kurze Plain-Text-Zusammenfassung bzw. ein Auszug
der sanitisierten Hersteller-/Support-Antwort teilen, ob TouchEBL41 Zeitsync ohne WiFiBox
unterstützt und, falls ja, welcher Weg/Transport (BLE-Befehl/ACK-Shape oder Cloud-Endpunkt)
dokumentiert ist.

Datenschutzgrenze: keine Tokens, Konto-/Geräte-IDs, MAC-/Bluetooth-Adressen, Roh-Payloads oder
HCI-Dumps. Es wird kein Unlock- oder Zeitsync-Write von dir verlangt.
```
