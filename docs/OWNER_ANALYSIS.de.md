# Besitzer-Analyse: helfen, dein Schloss zu unterstützen

Englische Fassung: [OWNER_ANALYSIS.md](OWNER_ANALYSIS.md).

Wenn du ein WeLock-Schloss besitzt, das diese Integration noch nicht vollständig unterstützt, kann
dieses Skript helfen. Es liest dein Schloss aus und schreibt eine JSON-Datei. Du schickst diese Datei
dem Maintainer über das Issue-Formular unten, und der Maintainer leitet daraus das Format des
Schlosses ab.

> **Warnung: Das Issue, das du öffnest, ist öffentlich.** Alles darin, einschließlich der JSON-Datei,
> ist für alle sichtbar. Sende nur die Datei deines eigenen Schlosses, und erst nachdem du sie
> vollständig gelesen hast.

## Was du brauchst

- Einen Computer mit Bluetooth, Python 3.10 oder neuer und `pip install bleak`.
- Das Schloss in Bluetooth-Reichweite und dein WeLock-Konto (dieselbe E-Mail und dasselbe Passwort
  wie in der App).

## Schritte

1. Lade `tools/welock_owner_analysis.py` und `tools/welock_cloud_login.py` aus dem Repository in
   einen gemeinsamen Ordner.
2. Stell dich neben das Schloss und führe aus:

   ```
   python welock_owner_analysis.py --account du@example.com
   ```

3. Lies den Disclaimer. Tippe genau `I UNDERSTAND AND ACCEPT`, um fortzufahren; jede andere Antwort
   bricht ab. Gib danach dein WeLock-Passwort ein (verdeckte Eingabe). Das Skript braucht ein
   interaktives Terminal; es läuft nicht aus einer Pipe oder im Hintergrund.
4. Das Skript findet dein Schloss über Bluetooth, liest den Status einige Male aus und schreibt eine
   Datei namens `welock-analysis-<MODELL>-<Zeit>.json`.
5. Öffne die Datei in einem Texteditor und lies alles durch.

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
`Written: C:\Users\...` im Terminal zeigt deinen Windows-Benutzernamen, also lass sie weg.

## Was die Datei enthält

- Den Modellnamen aus der Cloud, zum Beispiel `TOUCAEBL51`.
- Den Akkustand in Prozent, so wie die Cloud ihn meldet.
- Die rohen Statusantworten des Schlosses (Hex, mit Länge).

## Was die Datei nicht enthält

- Dein Konto, Passwort, Gerätenummer, Bluetooth-Adresse oder den Schlossnamen.
- Irgendeinen Entsperrbefehl.

Vor dem Schreiben prüft das Skript den Inhalt auf solche Daten und schreibt nicht, wenn es welche
findet. Diese Prüfung ist aber keine Garantie. Lies die Datei deshalb selbst durch.

## Fehlersuche

- *Das Schloss wurde nicht gefunden:* Geh näher heran und versuch es erneut. Andere Bluetooth-Geräte
  (etwa die App) können das Schloss blockieren.
- *Es passt nicht genau ein Schloss:* Das Skript nutzt nur ein Schloss, das dein Konto auflistet und
  das in der Nähe ist. Bei mehreren Schlössern probiere sie einzeln.
- *Nicht geschrieben:* Die Prüfung hat Daten gefunden, die deinen Computer nicht verlassen dürfen.
  Es wurde nichts gespeichert.
