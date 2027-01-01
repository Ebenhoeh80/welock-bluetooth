# WeLock BLE & Cloud Diagnose- und Test-Werkzeugkasten

Dieses Verzeichnis enthält die konsolidierte, produktionsreife Werkzeugsammlung für die direkte Kommunikation mit **WeLock Smart Locks** (z. B. Touch41, SECBN51, PCB41) über **Bluetooth Low Energy (BLE)** und die **WeLock Cloud API**.

Alle Werkzeuge sind plattformunabhängig geschrieben und verfügen über passende Shell-Startskripte (`.sh` für Linux/macOS, `.ps1` für Windows) sowie ein interaktives Python-Hauptmenü (`welock_tools.py`), das direkt ohne Shell-Skripte gestartet werden kann.

> 🏠 **Bezug zur Home-Assistant-Integration (ab 2.0.0):** Die Integration nutzt genau den hier beschriebenen Challenge-Response-Ablauf. Die Werkzeuge eignen sich, um vor der Einrichtung zu prüfen, ob Konto, Schlossnummer, BLE-Name und Funkstrecke passen. `ble_battery.py` entspricht Schritt 3 der HA-Einrichtung, `welock_cloud_login.py` den Schritten 1–2. ⚠️ Jeder Cloud-Login, auch aus den Tools, beendet andere Sitzungen des Kontos, also die App und die HA-Integration. Beim nächsten Entriegeln meldet sich die Integration selbstständig neu an.

---

## 📑 Inhaltsverzeichnis

- [Architektur & Protokoll](#architektur--protokoll)
- [Werkzeug-Übersicht](#werkzeug-übersicht)
- [Voraussetzungen & Abhängigkeiten](#voraussetzungen--abhängigkeiten)
- [Schnellstart](#schnellstart)
- [Detaillierte Werkzeug-Dokumentation](#detaillierte-werkzeug-dokumentation)
  - [1. ble_scan.py — BLE-Gerätesuche & WeLock-Erkennung](#1-ble_scanpy--ble-gerätesuche--welock-erkennung)
  - [2. ble_battery.py — Akkustand & Challenge per BLE auslesen](#2-ble_batterypy--akkustand--challenge-per-ble-auslesen)
  - [3. ble_probe.py — GATT-Dienste & Characteristics inspizieren](#3-ble_probepy--gatt-dienste--characteristics-inspizieren)
  - [4. welock_cloud_login.py — Cloud-Konto & Geräteübersicht](#4-welock_cloud_loginpy--cloud-konto--geräteübersicht)
  - [5. welock_command_probe.py — Hybrid Command-Probe (ohne Unlock)](#5-welock_command_probepy--hybrid-command-probe-ohne-unlock)
  - [6. welock_unlock.py — Autorisierter Entriegelungstest](#6-welock_unlockpy--autorisierter-entriegelungstest)
  - [7. welock_tools.py — Interaktives Hauptmenü](#7-welock_toolspy--interaktives-hauptmenü)
  - [8. dependency_check.py — System- & Abhängigkeitsprüfung](#8-dependency_checkpy--system---abhängigkeitsprüfung)
  - [9. welock_protocol.py — Protokolldefinition & Konstanten](#9-welock_protocolpy--protokolldefinition--konstanten)
- [Plattform-Startskripte (Linux / macOS / Windows)](#plattform-startskripte-linux--macos--windows)
- [Typische Arbeitsabläufe (Workflows)](#typische-arbeitsabläufe-workflows)
- [Fehlerbehebung (Troubleshooting)](#fehlerbehebung-troubleshooting)

---

## Experimentelle Multi-Capture-Challenge-Probe

`welock_challenge_probe.py` kann mehrere lokale 4-40-Byte-Status-Captures mit Header `55 30` oder `55 44` und jeweils einem offiziellen 15-Byte-`U1`-Frame kreuzvalidieren. Für jeden Kandidaten ab Byteposition 2 werden die Kandidatenarten `u8`, `u16le` und `u16be` getestet (49 Felder bei 19 Byte, bis zu 112 bei 40 Byte). Ein Feld gilt nur dann als eindeutig, wenn sein Wert aus jedem Capture-Paar exakt das jeweilige Cloud-U1-Frame erzeugt. Für Layouts ohne bekannte Akku-Position (z. B. 5-Byte-`55 44` oder 5-Byte-`55 30`) muss `--battery` ausdrücklich angegeben werden; Standard ist Byte 2 bei 19-Byte-`55 30` und Byte 3 bei 4-Byte-`55 30`.

```bash
python tools/welock_challenge_probe.py \
  --capture frame1.hex|u1_1.hex \
  --capture frame2.hex|u1_2.hex \
  --number <device-number> --name <device-name>
```

Die Positionsargumente für genau ein Capture-Paar bleiben weiterhin verfügbar:

```bash
python tools/welock_challenge_probe.py frame.hex u1.hex --number <device-number> --name <device-name>
```

Für unterstützte Statusframes (z. B. das 19-Byte-TOUCAEBL51-Format oder ein 5-Byte-`55 30`-Frame) kann die vollständige Antwort ohne Feldguessing als `randomFactorData` geprüft werden:

```bash
python tools/welock_challenge_probe.py \
  --frame-data --capture frame1.hex|u1_1.hex \
  --capture frame2.hex|u1_2.hex \
  --number <device-number> --name <device-name>
```

Dieser Modus sendet keinen lokalen `randomFactor` und übermittelt stattdessen den vollständigen Frame als `randomFactorData` zusammen mit dem Akku (Standard Byte 2 bei 19-Byte-`55 30`, sonst `--battery`). Das Ergebnis kann eine Übereinstimmung oder eine Ablehnung liefern, ersetzt aber keine Hardwarebestätigung und keinen realen Write. Je nach Framelänge fragt die Probe die Cloud bis zu 112 Mal pro Capture-Paar.

Redacted-Ausgaben sind beispielsweise:

```text
Cross-Capture: Treffer: u16be[9:11]
eindeutig: u16be[9:11]
mehrdeutig: u8[10], u16be[9:11]
kein Treffer
Fehler: ...
```

Die Probe sendet keine Befehle an das Schloss. Mehr-Capture-Cross-Abgleich ist nur eine lokale Analyse der Cloud-U1-Zuordnung. Er ersetzt keine Hardwarebestätigung und aktiviert keinen Unlock. Private MAC-Adressen, Kontodaten, Tokens und vollständige Frame-/U1-Werte gehören nicht in Commits, Tests, Issues oder Dokumentation.

---

## Community Reverse-Engineering Kit (rein lesend, für Besitzer)

Für neue Schlossmodelle steht jetzt ein geführter, rein lesender Weg zur Verfügung:

- [Community-Anleitung (DE)](../docs/COMMUNITY_RE_PLAYBOOK.de.md) · [Playbook (EN)](../docs/COMMUNITY_RE_PLAYBOOK.md)
- [Evidenz- und Statusregister (DE)](../docs/EVIDENCE.de.md) · [Evidence and status ledger (EN)](../docs/EVIDENCE.md)
- [Plan & Strategie (DE)](../docs/COMMUNITY_RE_PLAN.de.md) · [Plan & strategy (EN)](../docs/COMMUNITY_RE_PLAN.md)
- [Besitzer-Analyse (Minimalpfad)](../docs/OWNER_ANALYSIS.md)

Werkzeuge: `welock_re_kit.py` (GATT-Inventar, `55 30`/optional `55 44`-Statuserfassung,
Erfassungsausgang, Vorschau, `--analyze`), `welock_re_contract.py` (Ergebnis-Schema 3 mit
Altprüfung für Schema 2, neu berechnetes Verdict, Redaktionsprüfung), `welock_evidence_contract.py`
(redigiertes Unlock-Evidenzschema für wiederholtes Challenge-Feld, ACK-Familie und mechanischen
Readback) und `welock_analysis_inbox.py` (GET-only-Prüfung eingehender Issues für den Maintainer,
Schema 1, 2 und 3).
Das Kit sendet ausschließlich die beiden bekannten Statusanfragen, niemals einen Entsperrbefehl,
und speichert für unbekannte Frame-Layouts keine Rohbytes - nur Länge, Header-Treffer und
konstante/wechselnde Positionen. Ein Status-Verdict ist **kein** Beleg für Entsperr- oder
Challenge-Semantik.

```bash
python tools/welock_re_kit.py --explain
python tools/welock_re_kit.py --account you@example.com --count 8
python tools/welock_re_kit.py --analyze welock-re-result-MODEL-....json
python tools/welock_analysis_inbox.py
```

---

## Read-only Diagnose-Bundle (für Issue-Reports)

`welock_diag_bundle.py` sammelt BLE-/GATT-Evidenz für die Issues #34 (19-Byte-Antwort) und #58 (GATT 14). Es sendet **keinen** Unlock-Befehl, maskiert die MAC-Adresse standardmäßig vollständig und lässt Roh-Frames weg, solange sie nicht ausdrücklich angefordert werden.

```bash
python tools/welock_diag_bundle.py "<ble-address>" --out diagnostics/welock-diag.json
```

Die Wrapper fassen Bundle, optional ein redigiertes HA-Log und optional die Cloud-Probe zusammen:

```powershell
.\tools\run_welock_diag.ps1 -Address "<ble-address>" -IncludeAppStatus -IncludeRawFrames -CollectHaLog
```

```bash
./tools/run_welock_diag.sh --address "<ble-address>" --include-app-status --include-raw-frames --collect-ha-log
```

`-IncludeRawFrames` / `--include-raw-frames` stores full frame hex in the local diagnostic bundle. This remains opt-in and is intended for maintainers requesting an exact 19-byte or 55-44 frame. Review and redact files before upload.

`collect_ha_welock_logs.ps1` / `.sh` extrahieren nur WeLock-/GATT-Zeilen aus einer HA-Logdatei und maskieren MACs, E-Mails, Token-Felder und lange Hex-Blöcke. Alle Ausgaben unter `diagnostics/` sind **lokal** und müssen vor einem Upload manuell geprüft werden. Die Werkzeuge ersetzen keinen Hardware-Nachweis und aktivieren keine neue Modellunterstützung.

---

## Redigiertes Trace-Bundle (lokal/CLI)

`welock_trace_bundle.py` erzeugt aus dem `trace`-Block der HA-Diagnosedaten, einer JSON-/JSONL-Trace-Datei oder einem Logausschnitt ein reproduzierbares JSON-Bundle (`redacted: true`). Es benötigt weder Home Assistant noch Bluetooth und wendet dieselben Redaktionsregeln wie die Integration erneut an: Tokens, Passwörter, Nonces, MACs, Serials, E-Mails, Konto-/Benutzer-/Geräte-IDs, `U1...`-Befehle, lange Hex-Blöcke und `randomFactorData` werden entfernt oder auf Längen reduziert. Vor einem Upload das Bundle trotzdem lokal sichten; es ersetzt keinen Hardware-Nachweis.

```bash
python tools/welock_trace_bundle.py diagnostics/trace.json --out diagnostics/welock-trace.json --model SECBREBL01
python tools/welock_trace_bundle.py - --out diagnostics/welock-trace.json < ha-trace.log
```

Die redigierten Austauschvorlagen für #34/#58/#67 liegen in
[docs/ISSUE_EXCHANGE_TEMPLATES.de.md](../docs/ISSUE_EXCHANGE_TEMPLATES.de.md) und
[docs/ISSUE_EXCHANGE_TEMPLATES.md](../docs/ISSUE_EXCHANGE_TEMPLATES.md); sie werden nicht
automatisch gepostet.

---

## 🏗 Architektur & Protokoll

WeLock Smart Locks nutzen für die lokale Kommunikation Bluetooth Low Energy (BLE) auf Basis des **Nordic UART Service (NUS)**:

| Eigenschaft | UUID | Beschreibung |
| :--- | :--- | :--- |
| **GATT Service** | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` | Nordic UART Service |
| **Write Characteristic (TX)** | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` | Befehlsausgabe an das Schloss (Write without response) |
| **Notify Characteristic (RX)** | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` | Rückmeldungen vom Schloss (Notifications) |

### Challenge-Response Ablauf:
1. **Batterie- & Challenge-Anfrage**:
   Das Skript sendet 15 Bytes über `WRITE_UUID`: `0x55 0x30` gefolgt von 13 Nullbytes (`0x00`).
2. **Schloss-Antwort**:
   Das Schloss antwortet über `NOTIFY_UUID` mit exakt 4 Bytes:
   - Byte 0..1: `0x55 0x30` (Header)
   - Byte 2: `random_factor` (dynamischer Challenge-Faktor, 0–255)
   - Byte 3: `battery` (Batterieladestand in Prozent, 0–100)
3. **Cloud-Command-Generierung**:
   Der `random_factor` und der `battery`-Wert werden zusammen mit der `deviceNumber` und dem `deviceName` über HTTPS an die WeLock Cloud (`https://clientapi.welock.com.cn/api/Command/UnLock`) gesendet.
   Die Cloud berechnet unter Verwendung des Kontoschlüssels einen 15-Byte alphanumerischen Befehl (`U1...`).
4. **Entriegelung (Optional)**:
   Wird der 15-Byte-Befehl per BLE an `WRITE_UUID` gesendet, kuppelt der Zylinder den Außenknauf für ca. 7 Sekunden mechanisch ein, sodass die Tür geöffnet werden kann.

---

## 🧰 Werkzeug-Übersicht

| Python-Skript | Bash-Starter (`.sh`) | PowerShell-Starter (`.ps1`) | Zweck / Funktion |
| :--- | :--- | :--- | :--- |
| `ble_scan.py` | `run_ble_scan.sh` | `run_ble_scan.ps1` | Sucht alle BLE-Geräte, hebt WeLock-Schlösser hervor, zeigt RSSI und Adressen. |
| `ble_battery.py` | `run_ble_battery.sh` | `run_ble_battery.ps1` | Fragt Batteriestand (%) und Challenge-Faktor per BLE ab. |
| `ble_probe.py` | `run_ble_probe.sh` | `run_ble_probe.ps1` | Inspiziert GATT-Services und Characteristics des Schlosses. |
| `welock_cloud_login.py` | `run_cloud_login.sh` | `run_cloud_login.ps1` | Prüft Cloud-Konto, listet Schlosscodes (`deviceNumber`) und BLE-Namen. |
| `welock_command_probe.py` | `run_command_probe.sh` | `run_command_probe.ps1` | Hybrid-Test: BLE-Challenge + Cloud-Befehl anfordern (**ohne Unlock**). |
| `welock_unlock.py` | `run_unlock.sh` | `run_unlock.ps1` | Autorisierter Entriegelungstest (**sendet echten Unlock-Befehl per BLE**). |
| `welock_bench.py` | `run_bench.sh` | `run_bench.ps1` | Misst je Durchgang Scan, Verbinden, Status und Trennen wie die HA-Integration, bewertet das Ergebnis (GUT/WACKELIG/SCHLECHT) und vergleicht optional mit Home Assistant (`--ha-connect SEK`). Standard: 5 Durchgänge **ohne Entsperren**; `--listen SEK` beobachtet die Werbung; `--unlock --table DATEI` sendet echte Befehle; `--out DATEI` speichert JSON; Strg+C wertet das Bisherige aus. |
| `welock_tools.py` | `welock_tools.sh` | `welock_tools.ps1` | Interaktives Konsolen-Hauptmenü mit allen Funktionen. |
| `dependency_check.py` | — | — | Prüft Python-Version, Bleak-Installation und Bluetooth-Stack. |
| `welock_protocol.py` | — | — | Gemeinsames Protokollmodul (Konstanten, UUIDs, Parser). |
| `welock_ui.py` | — | — | Gemeinsame Konsolen-Helfer (Einwilligung, verdeckte Passworteingabe, Auswahl, Maskierung). |
| `welock_cloud_audit.py` | — | — | **Read-only** Zutrittsprotokoll & Berechtigungen (wer/wann/wie). E-Mail/MAC im Klartext, Telefon/Schlüssel maskiert. |
| `welock_offline.py` | — | — | Bibliothek: Differential-Analyse des Cloud-Befehls (`command` als Funktion von `randomFactor`). |
| `welock_offline_keyinfo.py` | — | — | **Read-only** Analyse des BLE-Kommunikationsschlüssels (`devicePassword`). |
| `welock_offline_experiment.py` | — | — | Differential-Experiment: Determinismus & Struktur des Befehls (**kein Unlock**). |
| `welock_offline_oracle.py` | — | — | Erntet die Tabelle `randomFactor→command` (256 Werte) und erzeugt Befehle rein offline. |

---

## 🔬 Offline-Forschung & Audit (Beleg zum lokalen Unlock)

Diese Werkzeuge belegen reproduzierbar, **wie** der lokale Offline-Unlock der
Integration (ab 2.1.0) funktioniert. Kernbefund: Der Cloud-Unlock-Befehl hängt
**allein vom `randomFactor`-Byte** der BLE-Challenge ab (nicht von Akkustand oder
BLE-Schlüssel), es gibt also höchstens **256 verschiedene Befehle** pro Schloss.

* `welock_offline_experiment.py --differential` variiert einzelne Eingabebits und
  zeigt, dass `battery` keinen Einfluss hat und die Positionen deterministisch von
  `randomFactor` abhängen.
* `welock_offline_oracle.py --harvest` erntet die Tabelle `randomFactor→command`
  einmalig aus der Cloud (**kein BLE-Write**); danach erzeugt `--table … --rf N`
  Befehle rein offline. Die Integration lernt dieselbe Tabelle im Betrieb selbst,
  solange Offline-Entsperren aktiv ist; bei ausgeschaltetem Schalter wird nichts gespeichert.
* `welock_cloud_audit.py` liest das Zutrittsprotokoll (entspricht dem Dienst
  `welock_ble.fetch_access_log` der Integration).

> ⚠️ Geerntete Tabellen/Berichte sind **schloss-spezifisch** und landen im
> **git-ignorierten** Ordner `tools/offline-data/`. Niemals committen. Diese
> Cloud-Anfragen werden serverseitig als Unlock-Command-Anfragen verarbeitet;
> es wird **nichts** ans Schloss geschrieben.

---

## 📦 Voraussetzungen & Abhängigkeiten

### Hardware-Voraussetzungen:
- **Bluetooth-Empfänger:** Rechner oder USB-Dongle mit **Bluetooth 4.0 Low Energy (BLE)** oder neuer.
- **Funkreichweite:** Das Schloss muss sich in direkter Nähe befinden (optimal **< 3 bis 5 Meter**). Metalltüren dämpfen das Funksignal stark.
- **📡 Kontinuierliches BLE-Advertising & Verbindungsverhalten:**
  WeLock-Schlösser senden kontinuierlich standardkonforme BLE-Advertising-Pakete aus und sind **jederzeit ohne physische Interaktion, Tastendruck oder Berührung** über Bluetooth erreichbar und ansprechbar.
  Sollte eine Verbindung oder Erkennung dennoch fehlschlagen, liegt dies in der Praxis an:
  - **Advertising-Intervall & Timing:** Das Schloss sendet Pakete in zyklischen Intervallen. Ein zu kurzer Scan (z. B. unter 5–10 s) kann das Zeitfenster verfehlen. Erhöhen Sie den Scan-Timeout mit `--timeout 15` oder `20`.
  - **Single-Client-Limitierung (Nordic UART Service):** Der BLE-Chip des Schlosses akzeptiert nur **eine einzige aktive Client-Verbindung gleichzeitig**. Ist Ihr Smartphone (WeLock-App im Vordergrund) oder eine aktive WeLock WiFiBox verbunden, lehnt das Schloss jede weitere BLE-Verbindung ab.
  - **Signaldämpfung & Hindernisse:** Massive Metalltüren, Sicherheitszylinder oder dicke Wände dämpfen 2.4-GHz-Signale; ein Bluetooth-Empfänger sollte im Abstand von unter 3–5 Metern platziert sein.
  - **Betriebssystem- & Adapterberechtigungen:** Host-Adapter muss aktiv und freigegeben sein (z. B. `rfkill unblock bluetooth` unter Linux, Bluetooth-Erlaubnis für das Terminal unter macOS/Windows).
- **Batterieladestand:** Mindestens 3x frische AAA-Batterien mit stabiler Spannung (bei < 20% verweigert die Firmware oft Funkbefehle).

### Systemvoraussetzungen & Berechtigungen:
- **Python:** Version **3.10** oder neuer (getestet mit Python 3.10, 3.11, 3.12).
- **Betriebssysteme:**
  - **Linux:** BlueZ Bluetooth-Stack (`bluetoothd`). Prüfen Sie mit `rfkill list`, ob Bluetooth aktiv ist. Führen Sie Skripte als Benutzer in der Gruppe `bluetooth` aus.
  - **macOS:** macOS 12+ (CoreBluetooth). Dem ausführenden Terminal muss in *Systemeinstellungen ➔ Datenschutz & Sicherheit ➔ Bluetooth* Zugriff gewährt sein.
  - **Windows:** Windows 10 (Build 1809+) oder Windows 11 mit WinRT-Bluetooth-Stack und aktiver Bluetooth-Schnittstelle.

### Python-Pakete (`requirements-ble.txt`):
- **`bleak`** (`>=0.22.0,<3.0.0`): Asynchrone, plattformübergreifende Bluetooth-Low-Energy-Bibliothek.
- `welock_cloud_login.py` und `dependency_check.py` benötigen **keine** externen Pakete (reine Python-Standardbibliothek).

---

## 🚀 Schnellstart

### 1. Abhängigkeiten installieren
```bash
# In virtueller Umgebung:
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\Activate.ps1
pip install -r tools/requirements-ble.txt
```

### 2. Interaktives Menü starten
```bash
# Linux / macOS:
./tools/welock_tools.sh

# Oder plattformunabhängig mit Python:
python3 tools/welock_tools.py

# Windows (PowerShell):
.\tools\welock_tools.ps1
```

---

## 📖 Detaillierte Werkzeug-Dokumentation

### 1. `ble_scan.py` — BLE-Gerätesuche & WeLock-Erkennung
Sucht nach allen Bluetooth-Low-Energy-Geräten in Reichweite, hebt erkannte WeLock-Zylinder hervor und sortiert nach Signalstärke (RSSI).

* **Parameter:**
  * `[positional_filter]`: Optionaler Filterbegriff (z. B. `Touch` oder `C41`).
  * `--timeout`, `-t` (float, Standard `10.0`): Suchdauer in Sekunden.
  * `--filter`, `-f` (str): Filtert nach Name oder MAC-Adresse.
  * `--welock-only`, `-w`: Zeigt ausschließlich erkannte WeLock-Geräte an.
  * `--json`: Strukturierte JSON-Ausgabe.
* **Aufrufbeispiele (Linux / macOS & Windows):**
  ```bash
  # Linux / macOS:
  ./tools/run_ble_scan.sh --welock-only
  ./tools/run_ble_scan.sh Touch -t 15.0 --json

  # Windows (PowerShell):
  .\tools\run_ble_scan.ps1 --welock-only
  .\tools\run_ble_scan.ps1 Touch -t 15.0 --json
  ```

---

### 2. `ble_battery.py` — Akkustand & Challenge per BLE auslesen
Verbindet sich direkt über Bluetooth mit dem Schloss, sendet die WeLock-Statusanfrage und liest den exakten Batteriestand in % sowie den aktuellen Challenge-Faktor aus.

* **Parameter:**
  * `<MAC-Adresse>`: BLE-MAC-Adresse des Schlosses (z. B. `AA:BB:CC:DD:EE:FF`).
  * `--address`, `-a` (str): Alternative zur Positionsangabe.
  * `--timeout`, `-t` (float, Standard `15.0`): Verbindungs-Timeout.
  * `--json`: JSON-Ausgabe (`{"address": "...", "battery": 85, "random_factor": 114}`).
  * `--status`: Liest zusätzlich die App-Statusanfrage (`55 44`) und gibt jeden Antwortrahmen mit den dekodierten Feldern aus. Rein lesend, ohne Cloud-Aufruf und ohne Unlock-Befehl; für Modelle wie TOUCAEBL51, deren `55 30`-Antwort keine Challenge enthält.
* **Aufrufbeispiele:**
  ```bash
  # Linux / macOS:
  ./tools/run_ble_battery.sh "AA:BB:CC:DD:EE:FF"
  ./tools/run_ble_battery.sh -a "AA:BB:CC:DD:EE:FF" -t 20.0 --json

  # Windows (PowerShell):
  .\tools\run_ble_battery.ps1 "AA:BB:CC:DD:EE:FF"
  .\tools\run_ble_battery.ps1 -a "AA:BB:CC:DD:EE:FF" -t 20.0 --json
  ```

---

### 3. `ble_probe.py` — GATT-Dienste & Characteristics inspizieren
Prüft, ob ein Gerät den WeLock Nordic UART Service (`6e400001-...`) sowie die TX/RX-Characteristics bereitstellt, ohne Applikationsbefehle zu senden.

* **Parameter:**
  * `<MAC-Adresse>`: Adresse des Schlosses.
  * `--address`, `-a` (str): Alternative zur Positionsangabe.
  * `--connect`, `-c`: Verbindet sich und liest die GATT-Dienste aus.
  * `--timeout`, `-t` (Standard `15.0`): Timeout in Sekunden.
  * `--json`: JSON-Ausgabe mit GATT-Struktur.
* **Aufrufbeispiele:**
  ```bash
  # Linux / macOS:
  ./tools/run_ble_probe.sh --address "AA:BB:CC:DD:EE:FF" --connect
  ./tools/run_ble_probe.sh "AA:BB:CC:DD:EE:FF" -c --json

  # Windows (PowerShell):
  .\tools\run_ble_probe.ps1 --address "AA:BB:CC:DD:EE:FF" --connect
  .\tools\run_ble_probe.ps1 "AA:BB:CC:DD:EE:FF" -c --json
  ```

---

### 4. `welock_cloud_login.py` — Cloud-Konto & Geräteübersicht
Authentifiziert sich gegen die offizielle WeLock Cloud API (`clientapi.welock.com.cn`), um die registrierten Schlösser, interne Schlosscodes (`deviceNumber`) und zugehörige BLE-Namen abzufragen. Es werden keine Passwörter oder Tokens im Dateisystem gespeichert.

* **Parameter:**
  * `[account]` / `--account`, `-u`: WeLock-Konto / E-Mail-Adresse.
  * `--list-devices`, `-l`: Schlösser nach dem Login abrufen und auflisten.
  * `--yes`, `-y`: Bestätigungsmeldung automatisch akzeptieren.
  * `--json`: JSON-Ausgabe der Kontodaten und Schlossliste.
* **Aufrufbeispiele:**
  ```bash
  # Interaktiv:
  ./tools/run_cloud_login.sh

  # Mit Parametern (Linux / Windows):
  ./tools/run_cloud_login.sh -u "user@example.com" -l
  .\tools\run_cloud_login.ps1 -u "user@example.com" -l --json
  ```

---

### 5. `welock_command_probe.py` — Hybrid Command-Probe (ohne Unlock)
Führt den kompletten kryptografischen Vor-Ort-Ablauf durch:
1. Liest per BLE den frischen Challenge-Faktor aus dem Schloss.
2. Fragt mit diesem Challenge-Faktor bei der WeLock Cloud API den 15-Byte-Hex-Befehl an.
3. Validiert den empfangenen Befehl.
4. **WICHTIG:** Der Befehl wird **nicht** an das Schloss gesendet. Ideal zur risikofreien Verifikation von Kontodaten und Cloud-Kommunikation.

* **Parameter:**
  * `<MAC-Adresse>` / `--address`, `-a`: BLE-Adresse des Schlosses.
  * `--account`, `-u`: WeLock E-Mail-Adresse.
  * `--number`, `-n`: Schloss-Gerätenummer (`deviceNumber`).
  * `--name`: Cloud-BLE-Gerätename.
  * `--timeout`, `-t` (float, Standard 15.0): Timeout.
  * `--yes`, `-y`: Bestätigungen automatisch mit JA beantworten.
  * `--show-command`: 15-Byte Hex-Command im Terminal anzeigen.
  * `--app-status`: Rein lesende Prüfung der App-Statusantwort (`55 44`, Antworttypen `0x11`–`0x14`) und optionaler Cloud-Correlationstest. Der Befehl wird nie geschrieben. Für Live-Unlock ist `--app-status` mit `welock_unlock.py` blockiert, bis die Hardware-Semantik bestätigt ist.
  * `--json`: Strukturierte JSON-Rückgabe.
* **Aufrufbeispiele:**
  ```bash
  ./tools/run_command_probe.sh
  ./tools/run_command_probe.sh -a "AA:BB:CC:DD:EE:FF" -u "user@example.com" -n "C41..."
  .\tools\run_command_probe.ps1 -a "AA:BB:CC:DD:EE:FF" --show-command
  ```

---

### 6. `welock_unlock.py` — Autorisierter Entriegelungstest
Führt einen hardwaregekoppelten Entriegelungstest nur für bekannte, verifizierte Pfade aus. `--app-status` und TOUCAEBL51-Live-Writes sind derzeit blockiert; der Pfad bleibt ohne Cloud-Write-/Echo-Semantik rein lesend.

* **Sicherheit:** Erfordert ausdrückliche Bestätigung mit `JA` und `ENTRIEGELN` (sofern nicht `--yes` übergeben wurde).
* **Parameter:** Unterstützt die gleichen Parameter wie `welock_command_probe.py`.
* **Aufrufbeispiele:**
  ```bash
  ./tools/run_unlock.sh
  .\tools\run_unlock.ps1 -a "AA:BB:CC:DD:EE:FF" -t 20.0
  ```

---

### 7. `dependency_check.py` — Systemprüfung
Prüft, ob Python >= 3.10 installiert ist, ob das Modul `bleak` importiert werden kann und welche Betriebssystem-Voraussetzungen gelten.

* **Aufruf:**
  ```bash
  python3 tools/dependency_check.py
  # Mit automatischer Installation von bleak:
  python3 tools/dependency_check.py --install
  ```

---

## 🔄 Typische Arbeitsabläufe (Workflows)

```
┌────────────────────────────────────────────────────────┐
│ 1. BLE-Scan & Schlosserkennung                         │
│    ./run_ble_scan.sh --welock-only                     │
│    -> Liefert: BLE-MAC-Adresse & Signalstärke          │
└──────────────────────────┬─────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────┐
│ 2. Batteriestatus & Funkverbindung prüfen              │
│    ./run_ble_battery.sh <MAC-Adresse>                  │
│    -> Liefert: Akkustand in % & Challenge-Faktor       │
└──────────────────────────┬─────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────┐
│ 3. Cloud-Konto prüfen & Gerätenummer abrufen           │
│    ./run_cloud_login.sh                                │
│    -> Liefert: deviceNumber, deviceName, ble.deviceName│
└──────────────────────────┬─────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────┐
│ 4. Hybrid-Probe durchführen (Ohne Entriegeln)          │
│    ./run_command_probe.sh                              │
│    -> Prüft das Zusammenspiel aus BLE + Cloud API      │
└────────────────────────────────────────────────────────┘
```

