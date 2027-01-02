# Wie die Integration mit dem Schloss spricht

Englische Fassung: [PROTOCOL.md](PROTOCOL.md).

Eine kurze Beschreibung dessen, was diese Integration tut, für Nutzerinnen und Nutzer, die sie
verstehen möchten. Sie ist keine Spezifikation des Herstellerprotokolls und umfasst nur das, was
diese Integration benötigt.

Diese Integration ist nicht mit dem Hersteller des Schlosses verbunden oder von ihm empfohlen.
Sie funktioniert mit einem Schloss, das Ihnen gehört, und mit Ihrem eigenen WeLock-Konto.

## Bluetooth-Austausch

Das Schloss bietet einen Nordic-UART-Dienst an:

| Rolle | UUID |
| :--- | :--- |
| Dienst | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Schreiben (zum Schloss) | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Benachrichtigung (vom Schloss) | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

Eine Entsperrung läuft über eine Bluetooth-Verbindung in diesen Schritten ab:

1. Home Assistant verbindet sich über einen Adapter oder ESPHome-Bluetooth-Proxy in Reichweite
   mit dem Schloss und abonniert die Benachrichtigungs-Characteristic.
2. Es schreibt eine 15-Byte-**Statusanfrage** (`55 30`, gefolgt von Nullen). Das Schloss antwortet
   mit vier Bytes: `55 30`, einem ein Byte langen **Challenge-Wert** (genannt `randomFactor`) und
   dem **Batteriestand**.
3. Es besorgt den passenden **Entsperrbefehl** (bei den verifizierten Modellen 15 Byte, beginnend
   mit `U1`; siehe unten) und schreibt ihn einmal an das Schloss. Woher der Befehl stammt, steht
   unten.
4. Das Schloss antwortet normalerweise mit einer Benachrichtigung, die als Bestätigung gilt. Eine
   fehlende Antwort ist an sich kein Fehler (der Befehl kann trotzdem gewirkt haben).
5. Die Verbindung wird geschlossen.

Die Statusanfrage allein **entsperrt nicht**; sie dient auch zum Auslesen der Batterie.

Manche Schlösser antworten auf die Statusanfrage mit 19 Bytes, die ebenfalls mit `55 30`
beginnen (beobachtet bei toucaebl51, siehe [Issue #34](https://github.com/Ebenhoeh80/welock-bluetooth/issues/34)).
Byte 2 dieser Antwort enthält den Batteriestand, aber keinen unabhängig entschlüsselten Challenge-Wert.
Die App 4.5.8 speichert den gesamten 19-Byte-Rahmen als `randomFactorData` und sendet den Akkustand aus
Byte 2 an die Unlock-Cloudanfrage. Die Integration nutzt dieses Layout nur für rein lesende
Einrichtung und Batterieanzeige (Byte 2). Unlock bleibt fail-closed deaktiviert; aktuell bietet
kein Modell ein experimentelles Opt-in an, und es wird kein lokales Challenge-Feld abgeleitet.

**Hardwarebeobachtung (Besitzer, 10.12.2026):** Drei rein lesende Durchläufe lieferten
5-Byte-Benachrichtigungen der Form `55 44 00 <wechselndes Byte> <wechselndes Byte>`. Frühere
Beobachtungen endeten auf `5E`, eine spätere unabhängige Rückmeldung meldete ein anderes finales
Byte. Sie gehören nicht zu den aus der App abgeleiteten Antworttypen und unterschreiten die
Mindestlänge von 9 Byte. Die Integration erkennt diese Form jetzt ausdrücklich, meldet sie als
unbekannte Statusantwort und stoppt vor einem Cloud-Aufruf oder Unlock-Write. Sie wird nicht mehr
fälschlich als Timeout ohne empfangene Notification ausgegeben. Die Bedeutung der fünf Bytes ist
unbekannt. Ein GATT-Write mit Antwort bestätigt nur den Write auf Transportebene; er belegt nicht,
dass das Schloss die Anfrage als Challenge-Abfrage verarbeitet hat. Der 19-Byte-Pfad bleibt für
Unlock fail-closed, bis Hardwarekorrelation die fehlende Semantik belegt; vollständige
Frame-Cloud-Probes sind ein separater Forschungswerkzeug-Pfad, kein Live-Unlock der Integration.

**Besitzerbericht (Issue #58):** ein SBR00PRO09 antwortet auf die rein lesende `55 30`-Anfrage
mit einem 5-Byte-Frame statt mit dem 4-Byte-Layout. Die Bytefelder sind unbekannt. Die Integration
erkennt den `55 30`-Header und die 5-Byte-Länge als nicht entschlüsselte Statusantwort: Einrichtung
und rein lesende Prüfung laufen durch, ohne eine Akku- oder Challenge-Position zu raten; Unlock
oder ein Cloud-Payload aus diesem Frame bleiben fail-closed. Unlock bleibt nicht verfügbar, weil
kein Challenge-Wert dekodiert wird.

Der Akkusensor nutzt weiterhin Byte 2 der
`55 30`-Antwort. Die lokale Befehlstabelle bleibt ausgeblendet, weil nicht belegt ist, dass das
Challenge-Format zur Annahme von 256 Befehlen passt.

## Beobachtete Befehlsfamilien und offene Zuordnungen

Statische App- und Laufzeitanzeigen trennen die folgenden Operationen, legen aber nicht für jedes Modell
Payload oder Opcode fest:

| Operationsfamilie | Beobachtung | Evidenzstufe |
|---|---|---|
| Status/Akku (`55 30`) | 15-Byte-Request und 4-, 5- (SBR00PRO09, #58), 19- oder andere Notification-Längen | hardwarebeobachtet; modellspezifisches Layout bleibt nötig |
| Erweiterter 19-Byte-Status (`55 30`) | Akku aus Byte 2; vollständige Frame-Cloud-Korrelation nur in Forschungswerkzeugen | rein lesende Einrichtung/Batterie für TOUCAEBL51 bestätigt; Unlock fail-closed und nicht hardwarebestätigt |
| App-Statusvariante (`55 44`) | 30-Byte-App-Statusrequest; unbekannte kurze Notifications beobachtet | App-abgeleitet; nicht als primäres TOUCAEBL51-Unlock-Mapping verwendet |
| Unlock-Command | Cloudantwort beginnt bei verifizierten Vier-Byte-Modellen mit `U1` | am Referenzmodell hardwareverifiziert |
| App-/Raw-Unlock-Write | App-/Capture-Wert kann länger als 15 Byte sein | kein öffentliches, sicheres Format rekonstruiert |
| `55 31`-Antwortfamilie | 5-Byte-Notifications wie `55 31 01 ...` nach offiziellen App-Sequenzen beobachtet | ownerbeobachtet; keine öffentliche Lock-/Unlock-Zuordnung |
| Reset-, Aktivierungs- und Verriegelungszeit-Operationen | Namen existieren in App-/Cloud-Code | nicht implementiert oder hardwarebestätigt |

Die Integration stellt keine separate Lock-/Sperr-Entity bereit. Die Lock-Entity bildet nur den
angenommenen Entriegelungszustand ab und sendet keinen vom Hersteller dokumentierten Sperr-Payload.

Ein ähnlicher Opcode, eine wiederholte Frame oder eine 5-Byte-Notification darf ohne gekoppelte,
modellspezifische Hardwareaufnahme und mechanische Prüfung nicht als Unlock- oder Sperrbefehl ausgeführt
werden.

## Woher der Entsperrbefehl stammt

- **Cloud (Standard):** die Integration meldet sich bei Ihrem WeLock-Konto an und fragt den
  Entsperr-Endpunkt der Cloud (`/Command/UnLock`) nach einem Befehl, wobei sie Gerätenummer,
  Gerätename, Challenge-Wert und Batteriestand (der interne App-Pfad kann zusätzlich den
  gesamten Statusrahmen als `randomFactorData` übermitteln, aber kein aktuelles Modell
  aktiviert darüber einen Unlock). Eine Cloud-Anmeldung beendet andere
  Sitzungen desselben Kontos, daher wird die WeLock-App abgemeldet.
- **Lokale Befehlstabelle (optional, gelernt, an einem einzelnen Schloss verifiziert):** bei den
  verifizierten Modellen hängt der Befehl nur vom ein Byte langen Challenge-Wert ab, es gibt also
  höchstens 256 verschiedene Befehle. Mit aktiviertem Schalter *Offline unlock* werden von der Cloud
  zurückgegebene Befehle gespeichert, und ein gespeicherter Befehl für den aktuellen Challenge-Wert
  wird ohne Cloud-Anfrage verwendet; eine Tabelle kann auch ausdrücklich importiert werden. Bei
  ausgeschaltetem Schalter wird nichts gelernt oder gespeichert. Schlägt das Schreiben eines
  gespeicherten Befehls fehl, wird er aus der Tabelle entfernt und der nächste Versuch fragt
  erneut die Cloud.

## Zeitverhalten

- Das Verbinden ist der langsame Teil: das Schloss sendet nur etwa alle 3 s ein Advertisement,
  und ein schwaches Signal lässt Home Assistant auf weitere Advertisements warten. Ein
  Bluetooth-Adapter oder Proxy innerhalb von etwa 20 cm am Schloss verband in Tests im
  Durchschnitt in etwa 7 s; bei 50 cm mit schwachem Signal dauerte es etwa 17 s.
- Nach einer erfolgreichen Entsperrung bleibt der äußere Drehknopf etwa 10 s eingerastet und das
  Schloss nimmt in der Zwischenzeit keine weiteren Befehle an, daher wartet die Integration
  mindestens 12 s zwischen zwei Entsperrungen.
- Sobald die Verbindung steht, dauern Status- und Befehlsaustausch deutlich unter einer Sekunde.

## Was gespeichert wird

Kontodaten, die gespeicherte Befehlstabelle und Entsperrstatistiken bleiben in Home Assistant
(Config Entry und `.storage`). Diagnose-Downloads schwärzen das Konto, die Bluetooth-Adresse
und die Gerätenummer und enthalten nur die *Anzahl* gespeicherter Befehle, niemals die Befehle
selbst.
