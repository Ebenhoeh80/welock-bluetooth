# Besitzer-Analyse: helfen, dein Schloss zu unterstützen

Englische Fassung: [OWNER_ANALYSIS.md](OWNER_ANALYSIS.md).

Wenn du ein WeLock-Schloss besitzt, das diese Integration noch nicht vollständig unterstützt, kann
dieses Skript helfen. Es liest dein Schloss aus und schreibt eine JSON-Datei. Du schickst diese Datei
dem Maintainer über das Issue-Formular unten, und der Maintainer leitet daraus das Format des
Schlosses ab.

> **Vollständiges Community-Reverse-Engineering-Kit:** für GATT-Inventar, mehrere Statuslayouts,
> lokale Verdict-Prüfung und einen strukturierten Ergebnisvertrag siehe
> [COMMUNITY_RE_PLAYBOOK.de.md](COMMUNITY_RE_PLAYBOOK.de.md) und
> [COMMUNITY_RE_PLAN.de.md](COMMUNITY_RE_PLAN.de.md) (English:
> [Playbook](COMMUNITY_RE_PLAYBOOK.md), [Plan](COMMUNITY_RE_PLAN.md)).
> Der minimale 5-Frame-Pfad bleibt unterstützt.

> **Warnung: Das Issue, das du öffnest, ist öffentlich.** Alles darin, einschließlich der JSON-Datei,
> ist für alle sichtbar. Sende nur die Datei deines eigenen Schlosses, und erst nachdem du sie
> vollständig gelesen hast.

## Was du brauchst

- Einen Computer mit Bluetooth und **Python 3.10 oder neuer**.
- Das Schloss in Bluetooth-Reichweite und dein WeLock-Konto (dieselbe E-Mail und dasselbe Passwort
  wie in der App).
- Drei Dateien, gemeinsam in einem Ordner gespeichert. Lade sie aus genau dieser Version des
  Repositorys (Commit `f51f18a`), damit du immer dieselben Dateien bekommst. Speichere jeden Link
  mit deinem Browser (Rechtsklick, „Link speichern unter“):
  - [welock_owner_analysis.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_owner_analysis.py)
  - [welock_cloud_login.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_cloud_login.py)
  - [welock_protocol.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_protocol.py)

## Schritt 0: zuerst den Ablauf ansehen (sicher)

```
python welock_owner_analysis.py --explain
```

Das zeigt nur die sieben Schritte. Es nutzt weder Internet, Bluetooth, dein Passwort noch die
Festplatte.

## Schritt 1: das eine zusätzliche Paket installieren (einmalig)

Das Skript braucht das Paket `bleak` für Bluetooth. Fehlt es, zeigt das Skript den genauen Befehl.
Führe ihn in einem Terminal aus:

- **Windows (PowerShell oder Windows Terminal):** `py -m pip install --user bleak`
- **macOS oder Linux:** `python3 -m pip install --user bleak`

Verweigert dein System das („externally-managed-environment“), lege einmalig eine kleine Umgebung an:
`python3 -m venv ~/welock-venv`, dann `~/welock-venv/bin/python -m pip install bleak`, und starte das
Skript mit `~/welock-venv/bin/python` statt `python3`.

## Schritt 2: starten

Öffne ein Terminal im Ordner mit den drei Dateien und führe aus:

- **Windows:** `py welock_owner_analysis.py --account du@example.com`
- **macOS / Linux:** `python3 welock_owner_analysis.py --account du@example.com`

Starte es aus einem echten Terminal. Aus einer Pipe oder dem Run-Button einer IDE funktioniert es nicht.

## Was du siehst

Das Skript kündigt jeden Schritt mit einer Zeile wie `Step 3/7: ...` an, bevor es etwas Wirksames tut:

1. **Disclaimer.** Lies ihn. Tippe genau `I UNDERSTAND AND ACCEPT`, um fortzufahren. Jede andere
   Antwort beendet das Skript, ohne dass etwas passiert.
2. **Cloud-Anmeldung.** Gib dein WeLock-Passwort ein, wenn du dazu aufgefordert wirst (verdeckte
   Eingabe: beim Tippen erscheint nichts). Das kann deine WeLock-App-Sitzung beenden. Melde dich danach
   wieder in der App an.
3. **Suche.** Das Skript hört etwa 15 Sekunden nach WeLock-Geräten in der Nähe. Zu diesem Zeitpunkt
   verbindet es sich mit keinem.
4. **Statusanfragen.** Es fragt dein Schloss fünfmal nach seinem Status. Das ist eine lesende Frage. Es
   öffnet das Schloss nicht.
5. **Vorschau.** Es zeigt das Modell, den Akkustand in Prozent, wie viele Antworten gekommen sind und
   wohin die Datei gespeichert würde. Die Rohdaten werden nicht ausgegeben.
6. **Deine Entscheidung.** Tippe `yes`, um die Datei zu speichern. Jede andere Antwort speichert nichts.
7. **Optional.** Du kannst die gespeicherte Datei gleich im Texteditor öffnen.

Bricht das Skript an irgendeiner Stelle ab, wird nichts gespeichert, es sei denn, du hast Schritt 6
bereits bestätigt.

## So schickst du die Datei

1. Öffne ein neues Issue mit dem Formular **Owner Analysis**:
   `https://github.com/Ebenhoeh80/welock-bluetooth/issues/new?template=owner-analysis.yml`
2. Kopiere den gesamten Inhalt der Datei `welock-analysis-*.json`.
3. Füge ihn in den Codeblock des Formulars ein und ersetze den Platzhaltertext.
4. Trage optional das Schlossmodell und einen Firmware-Hinweis ein.
5. Lies den Warnhinweis noch einmal und hake alle vier Bestätigungen an. Ohne alle vier lässt sich das
   Formular nicht absenden.
6. Klicke auf **Submit new issue**. Das Issue ist öffentlich.
7. Lösche danach die Datei auf deinem Computer.

Füge nicht die Terminal-Ausgabe, Screenshots von App oder Cloud oder Bluetooth-Adressen ein. Die Zeile
`Saved: C:\Users\...` im Terminal zeigt deinen Windows-Benutzernamen, also lass sie weg.

## Was die Datei enthält

- Den Modellnamen aus der Cloud, zum Beispiel `TOUCAEBL51`.
- Den Akkustand in Prozent, so wie die Cloud ihn meldet.
- Die rohen Statusantworten des Schlosses (Hex, mit Länge).

## Was die Datei nicht enthält

- Dein Konto, Passwort, Gerätenummer, Bluetooth-Adresse oder den Schlossnamen.
- Irgendeinen Entsperrbefehl.

Vor dem Speichern prüft das Skript den Inhalt auf solche Daten und speichert nicht, wenn es welche
findet. Diese Prüfung ist aber keine Garantie. Lies die Datei deshalb selbst durch.

## Wenn etwas schiefgeht

- *Missing software: bleak:* führe den angezeigten Befehl einmal aus und starte das Skript neu.
- *Login failed:* prüfe E-Mail und Passwort in der WeLock-App.
- *None of your locks was found nearby:* Geh neben das Schloss, schalte Bluetooth ein, schließe die
  WeLock-App auf dem Handy (sie könnte die Verbindung halten) und versuch es erneut.
- *More than one of your locks is nearby:* Geh so, dass nur das gewünschte Schloss nah ist.
- *Not saved:* Die Prüfung hat Daten gefunden, die deinen Computer nicht verlassen dürfen, oder du hast
  nicht bestätigt.
