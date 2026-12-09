# Besitzer-Analyse: helfen, dein Schloss zu unterstützen

Englische Fassung: [OWNER_ANALYSIS.md](OWNER_ANALYSIS.md).

Wenn du ein WeLock-Schloss besitzt, das diese Integration noch nicht vollständig unterstützt, kann
dieses Skript helfen. Es liest dein Schloss aus und schreibt eine JSON-Datei. Diese Datei kannst du
dem Maintainer schicken, der daraus das Format des Schlosses ableitet.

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

3. Tippe `YES`, wenn du dazu aufgefordert wirst. Gib dann dein WeLock-Passwort ein (verdeckte
   Eingabe).
4. Das Skript findet dein Schloss über Bluetooth, liest den Status einige Male aus und schreibt eine
   Datei namens `welock-analysis-<MODELL>-<Zeit>.json`.
5. Öffne die Datei und lies alles durch. Schick sie dann dem Maintainer.
6. Lösche die Datei nach dem Versand.

## Was das Skript tut und was es nie tut

- Es meldet sich einmal in der WeLock-Cloud an. Die Cloud erlaubt meist nur eine aktive Anmeldung pro
  Konto, deshalb endet vermutlich deine Sitzung in der App. Melde dich danach wieder in der App an.
- Es sendet nur die lesende Statusanfrage an dein Schloss. Es sendet nie einen Entsperrbefehl und
  schreibt sonst nichts an das Schloss.
- Es spricht nur mit dem Schloss, das genau einem Schloss deines Kontos entspricht.
- Dein Passwort wird nicht gespeichert und nicht in die Datei geschrieben.

## Was die Datei enthält

- Den Modellnamen aus der Cloud, zum Beispiel `TOUCAEBL51`.
- Den Akkustand in Prozent, so wie die Cloud ihn meldet.
- Die rohen Statusantworten des Schlosses (Hex, mit Länge).

## Was die Datei nicht enthält

- Dein Konto, Passwort, Gerätenummer, Bluetooth-Adresse oder den Schlossnamen.
- Irgendeinen Entsperrbefehl.

Vor dem Schreiben prüft das Skript den Inhalt auf solche Daten und schreibt nicht, wenn es welche
findet. Diese Prüfung ist aber keine Garantie. Lies die Datei deshalb selbst durch.

## Optional: das passende Feld

Wenn du zusätzlich einen Bluetooth-Snoop-Log einer offiziellen Entsperrung exportiert hast, kannst du
die Prüfung mit `--probe-frame` und `--probe-command` ergänzen. Die beiden Hex-Werte holst du selbst
aus dem Log, wie in [`welock_challenge_probe.py`](../tools/welock_challenge_probe.py) beschrieben.
Der Name des passenden Feldes wird auf deinem Computer berechnet. Nur dieser Name landet in der Datei.
Halte den Log und die beiden Hex-Dateien privat und lösche sie danach.

## Fehlersuche

- *Das Schloss wurde nicht gefunden:* Geh näher heran und versuch es erneut. Andere Bluetooth-Geräte
  (etwa die App) können das Schloss blockieren.
- *Es passt nicht genau ein Schloss:* Das Skript nutzt nur ein Schloss, das dein Konto auflistet und
  das in der Nähe ist. Bei mehreren Schlössern probiere sie einzeln.
- *Nicht geschrieben:* Die Prüfung hat Daten gefunden, die deinen Computer nicht verlassen dürfen.
  Es wurde nichts gespeichert.
