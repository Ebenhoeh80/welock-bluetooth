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
3. Es besorgt den passenden 15-Byte-**Entsperrbefehl** (er beginnt mit `U1`) und schreibt ihn
   einmal an das Schloss. Woher der Befehl stammt, steht unten.
4. Das Schloss antwortet normalerweise mit einer Benachrichtigung, die als Bestätigung gilt. Eine
   fehlende Antwort ist an sich kein Fehler (der Befehl kann trotzdem gewirkt haben).
5. Die Verbindung wird geschlossen.

Die Statusanfrage allein **entsperrt nicht**; sie dient auch zum Auslesen der Batterie.

Manche Schlösser antworten auf die Statusanfrage mit 19 Bytes, die ebenfalls mit `55 30`
beginnen (beobachtet bei toucaebl51, siehe [Issue #34](https://github.com/Ebenhoeh80/welock-bluetooth/issues/34)).
Das Format dieser Antwort ist noch nicht entschlüsselt. Die Integration akzeptiert sie als Beleg,
dass das Schloss antwortet, damit die Einrichtung abgeschlossen werden kann. Sie liest daraus aber
weder einen Batteriestand noch einen Challenge-Wert. Ohne Challenge-Wert lässt sich kein
Entsperrbefehl anfordern; bei solchen Schlössern entsperrt die Integration daher nicht, bis das
Format bekannt ist.

## Woher der Entsperrbefehl stammt

- **Cloud (Standard):** die Integration meldet sich bei Ihrem WeLock-Konto an und fragt den
  Entsperr-Endpunkt der Cloud (`/Command/UnLock`) nach einem Befehl, wobei sie Gerätenummer,
  Gerätename, Challenge-Wert und Batteriestand übermittelt. Eine Cloud-Anmeldung beendet andere
  Sitzungen desselben Kontos, daher wird die WeLock-App abgemeldet.
- **Lokale Befehlstabelle (optional, gelernt, an einem einzelnen Schloss verifiziert):** der
  Befehl hängt nur vom ein Byte langen Challenge-Wert ab, es gibt also höchstens 256 verschiedene
  Befehle. Mit aktiviertem Schalter *Offline unlock* werden von der Cloud zurückgegebene Befehle
  gespeichert, und ein gespeicherter Befehl für den aktuellen Challenge-Wert wird ohne
  Cloud-Anfrage verwendet; eine Tabelle kann auch ausdrücklich importiert werden. Bei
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
