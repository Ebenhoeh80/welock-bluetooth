# Community-Reverse-Engineering-Anleitung (für Schlossbesitzer)

English version: [COMMUNITY_RE_PLAYBOOK.md](COMMUNITY_RE_PLAYBOOK.md).
Strategie und Fahrplan: [COMMUNITY_RE_PLAN.de.md](COMMUNITY_RE_PLAN.de.md).
Der ältere minimale 5-Frame-Pfad bleibt in [OWNER_ANALYSIS.de.md](OWNER_ANALYSIS.de.md) verfügbar.

> **Öffentlichkeitswarnung:** Ein GitHub-Issue ist öffentlich und kann auch nach einem Löschen
> sichtbar bleiben. Nutze ausschließlich dein eigenes Schloss und dein eigenes Konto. Lies die
> gesamte Ergebnisdatei, bevor du sie einfügst. Poste niemals Passwörter, Zugriffstokens,
> Konto- oder Gerätenummern, Bluetooth-Adressen, rohe HCI-Logs, Entsperrbefehle oder
> Challenge-/Response-Daten.

## Was dieses Kit tut – und was nicht

Es führt eine **rein lesende** Analyse auf deinem eigenen Schloss aus:

1. Einmalige rein lesende Cloud-Anmeldung für Modellname und Cloud-Akkustand (das Passwort wird
   verdeckt eingegeben und nie gespeichert; die Anmeldung kann deine WeLock-App-Sitzung beenden).
2. Passiver Bluetooth-Scan, um **genau eines** der Schlösser deines Kontos in der Nähe zuzuordnen.
3. GATT-Dienst-/Characteristic-Entdeckung (nur UUIDs und Properties, keine Descriptor-Werte).
4. Bis zu 20 rein lesende `55 30`-Statusanfragen und optional bis zu 10 `55 44`-Statusanfragen.
   Dies sind dieselben Statusabfragen, die die Integration bereits für Akku/Challenge nutzt; sie
   **entsperren das Schloss nicht**.
5. Redaktion, Formen-Clustering (Schema 3 erhält für unbekannte Layouts datenschutzsichere
   konstante/wechselnde Bytepositionen, Header-Treffer und den Erfassungsausgang), lokale
   Neuberechnung des Verdict und eine lokale JSON-Datei, deren Speicherung du selbst entscheidest.

Es sendet **niemals** einen Entsperrbefehl, ruft keinen Cloud-Unlock-Endpunkt auf, ändert keine
Schlosseinstellung und veröffentlicht nichts von selbst. Das Verdict zertifiziert nur ein
*Status-/Akkulayout*, niemals Entsperr- oder Challenge-Semantik.

## Schritt 1 — Vorbereitung (einmalig)

- Computer mit Bluetooth und **Python 3.10+** sowie dem Paket `bleak`.
- Eigene WeLock-Zugangsdaten und physischer Zugriff auf dein eigenes Schloss.
- WeLock-App auf dem Handy schließen, falls sie die BLE-Verbindung hält; ca. 1 m an das Schloss heran.
- Verwende **eine konsistente Revision** dieser Dateien aus dem Repository (keine Revisionen mischen):
  - `tools/welock_re_kit.py`
  - `tools/welock_re_contract.py`
  - `tools/welock_owner_analysis.py`
  - `tools/welock_protocol.py`
  - `tools/welock_cloud_login.py`
  - `tools/welock_analysis_inbox.py` (nur für `--analyze` / die Maintainer-Prüfung)

Das eine zusätzliche Paket im Terminal installieren:

- Windows: `py -m pip install --user bleak`
- macOS / Linux: `python3 -m pip install --user bleak`

Verweigert das System die Installation, lege eine virtuelle Umgebung an
(`python3 -m venv ~/welock-venv`, dann `~/welock-venv/bin/python -m pip install bleak`) und
verwende diesen Interpreter für alle Befehle.

## Schritt 2 — Plan ohne Netzwerk und Bluetooth prüfen

```
python welock_re_kit.py --explain
```

Zeigt die acht Schritte und beendet sich. Sonst passiert nichts.

## Schritt 3 — Rein lesende Erfassung ausführen

Aus einem echten Terminalfenster starten (nicht über IDE-Ausführen oder Pipe):

```
python welock_re_kit.py --account du@beispiel.de --count 8
```

Optional die App-abgeleitete `55 44`-Statusabfrage einbeziehen (ebenfalls rein lesend, kein Unlock):

```
python welock_re_kit.py --account du@beispiel.de --count 8 --status-44 4
```

Das Skript kündigt jeden Schritt an und zeigt anschließend den genauen Disclaimer. Tippe exakt
`I UNDERSTAND AND ACCEPT` (Groß-/Kleinschreibung exakt). Jede andere Antwort bricht vor jeder
Netzwerk- oder Bluetooth-Anfrage ab. Am Ende erscheint eine Vorschau **ohne Rohframes** und eine
separate `yes`-Abfrage vor dem Speichern. Bei `no` wird nichts geschrieben.

Sind mehrere deiner Schlösser in Reichweite, entferne dich von den anderen und wiederhole.
Kommt keine Antwort, gehe näher heran, schließe die App und wiederhole mit `--count 10`. Scheitert ein
späterer BLE-Write oder das GATT-Cleanup, bewahrt das Kit bereits gesammelte Benachrichtigungen,
erfasst den Ausgang (`completed`, `stop_reason`, betroffene Anfrage/Step, Fehler beim Beenden der
Benachrichtigung), zeigt eine Teilvorschau und erlaubt, das redigierte Ergebnis als
`NEEDS_MORE_DATA` oder mit einem neu berechneten anderen Verdict zu speichern und einzureichen.
Schema-3-Ergebnisdateien erfassen unbekannte Layouts nur als Länge, Header-Treffer und konstante/
wechselnde Positionen - niemals als Rohbytes. Ergebnisdateien älterer Schema-2-Kit-Revisionen
bleiben mit `--analyze` und der Maintainer-Inbox lesbar.

## Schritt 4 — Ergebnis lokal prüfen (offline)

```
python welock_re_kit.py --analyze welock-re-result-MODEL-....json
```

Prüft das Schema, berechnet das Verdict neu und gibt die redigierte Zusammenfassung, den
Erfassungszustand sowie den nächsten Schritt aus. **Bearbeite das JSON nicht, um das Verdict zu
ändern** – der Prüfer berechnet es neu und weist gefälschte Behauptungen zurück.

Mögliche Verdicts:

| Verdict | Bedeutung | Nächster Schritt |
|---|---|---|
| `READY_FOR_STATUS_SUPPORT` | Standard-NUS-UUIDs, konsistentes 4-Byte-`55 30`-Statuslayout, Akkubyte passt zum Cloud-Wert | Issue `Community reverse-engineering result` öffnen, einzelnen JSON-Block einfügen, Modell/Firmware falls bekannt ergänzen |
| `EXPERIMENTAL_19B_FALLBACK` | 19-Byte-`55 30`-Statuslayout mit passendem Akkubyte; Unlock bleibt fail-closed | Gleiches Issue; ausdrücklich angeben, dass **kein** Entsperrtest erfolgte |
| `NEEDS_MORE_DATA` | Keine verwertbaren Frames, unbekannte Layouts, abgebrochene Erfassung, Akkuabweichung oder nichtstandard-GATT | Gleiches Issue; redigierte `--analyze`-Ausgabe (Erfassungszustand, Offenpunkte wie `unknown_frame_shapes` oder `capture_interrupted`) und unkritische Modell-/Firmwarehinweise ergänzen – **keine** rohen unbekannten Frames senden |

## Schritt 5 — Sicher einreichen

Nutze das Issue-Formular `Community reverse-engineering result` (Label `owner-analysis`). Füge
den **vollständigen** JSON-Inhalt in den einzelnen `json`-Codeblock ein, bestätige alle vier
Checkboxes und lösche die lokale Datei nach dem Teilen.

Niemals ergänzen:
- E-Mail, Kontoname, Gerätenummer, Gerätename, Bluetooth-/MAC-Adresse;
- `U1...`-Befehle, Cloud-Tokens, Passwörter, rohe HCI-Snoops oder Challenge-/Response-Aufnahmen;
- Fotos/Screenshots mit sichtbaren Kennungen (vorher schwärzen).

Der Maintainer prüft eingehende Issues mit `python tools/welock_analysis_inbox.py`; dieses nutzt
ausschließlich `gh api -X GET` und gibt nur Feldnamen und Verdicts aus – niemals Frame-Bytes oder
Secrets.

## Schritt 6 — Unlock-Evidenz separat einreichen

Für eine separate mechanische Unlock-Verifikation das Formular `Verified unlock evidence`
verwenden. Nur Feldtypen und sichere ACK-Metadaten einreichen:

- wiederholtes Challenge-Feld: `u8`, `u16le`, `u16be`, `full_frame` oder `unknown`;
- Write-Transport: `ble`, `app` oder `cloud_ble`;
- sichere ACK-Familie: `55 31`, `55 39`, `55 30`, `unmapped` oder `none`;
- unabhängiger mechanischer Readback: `confirmed`, `unconfirmed`, `unknown` oder `failed`.

Niemals rohe Unlock-/Challenge-Payloads, HCI-Dumps, Tokens, MAC-/Bluetooth-Adressen oder
Konto-/Geräte-IDs einreichen. ACK- oder Status-Evidenz allein bestätigt keinen mechanischen
Unlock. Der Maintainer hält das Modell fail-closed, bis Challenge, ACK und unabhängiger
Readback übereinstimmen.

## Schritt 7 — Wie es weitergeht

Der Maintainer reproduziert das Verdict aus den redigierten Beobachtungen. Erst danach kann eine
additive Status-/Akkuzuordnung mit Regressionstest in die Integration aufgenommen werden. Ein
Statusergebnis gilt **nie** als Beleg für Entsperrunterstützung; Entsperren erfordert separate
gekoppelte App-/Hardware-Evidenz und eine mechanische Prüfung und bleibt bis dahin fail-closed.

## Fehlerbehebung

| Symptom | Sichere Maßnahme |
|---|---|
| `Missing software: bleak` | `bleak` wie in Schritt 1 installieren und erneut starten |
| `None of your locks was found nearby` / `No lock of your account was found nearby` | Dicht ans Schloss stellen, Bluetooth aktivieren, WeLock-App schließen, erneut versuchen |
| `More than one of your locks is nearby` | Von anderen Schlössern entfernen und erneut versuchen |
| `no answer in time` | Näher herangehen, mit `--count 10` wiederholen; weiterhin keine Antwort → `NEEDS_MORE_DATA` einreichen |
| `no answer in time or write was interrupted` | Das Kit bewahrt frühere Benachrichtigungen, erfasst den Erfassungsabbruch und speichert erst nach separatem Ja ein Teilergebnis. Das neu berechnete Verdict einreichen; keine Unlock-Semantik ableiten. |
| `Refused: secret suspicion` oder `Not saved: the content contains ...` | Prüfung **nicht** entfernen; auf dem eigenen Rechner prüfen, welcher Wert ausgelöst hat, und nur bei eigener Kennung bereinigen/erneut starten |
| `Contract failure (...)` | Erfassung mit unverändertem Skript wiederholen; JSON nicht von Hand bearbeiten |

## Weitere Werkzeuge (für dieses Kit nicht nötig)

`tools/README.md` dokumentiert die vollständige Legacy-Sammlung (Scan, GATT-Probe,
Akkuauslesen, Cloud-Audit, Bench). Werkzeuge wie `welock_unlock.py`,
`welock_challenge_probe.py`, `welock_offline_experiment.py` und `welock_offline_oracle.py`
können Unlock-Writes oder viele Cloud-Befehlsanfragen senden – **für ein Community-Ergebnis
nicht verwenden**.
