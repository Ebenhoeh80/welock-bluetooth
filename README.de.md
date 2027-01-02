# WeLock Smart Lock BLE — Home Assistant HACS Integration & BLE Diagnose-Tools

[![Sponsor auf GitHub](https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20auf%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Über PayPal spenden](https://img.shields.io/badge/%E2%9D%A4%20Über%20PayPal%20spenden-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/welock-bluetooth?style=for-the-badge&color=blue)](https://github.com/Ebenhoeh80/welock-bluetooth/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.7+-41BDF5.svg?style=for-the-badge&logo=home-assistant)](https://www.home-assistant.io)
[![Languages](https://img.shields.io/badge/languages-DE%20%7C%20EN%20%7C%20ES%20%7C%20FR-success.svg?style=for-the-badge)](#-sprachen--languages)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg?style=for-the-badge)](LICENSE)

**🌍 Sprache:** [🇬🇧 English](README.md) · **🇩🇪 Deutsch** · [🇫🇷 Français](README.fr.md) · [🇪🇸 Español](README.es.md)

Suite für **WeLock Smart Door Locks** (z. B. Touch41, SECBN51, PCB41, SECBREBL01):

1. 🏠 **Home Assistant HACS Integration** (`custom_components/welock_ble`): Entriegeln per Bluetooth über den Home-Assistant-Bluetooth-Stack (lokaler Adapter oder ESPHome-Bluetooth-Proxy). Die WeLock-Cloud liefert dabei nur den einmaligen Entriegelungsbefehl. Mit geführter Einrichtung, Bluetooth-Discovery, Akku-, Signal- und Erreichbarkeitssensoren.
2. 🔬 **BLE & Cloud Diagnose-Tools** ([`tools/`](tools/README.md)): Python-Werkzeuge für BLE-Suche, Akkustand/Challenge, GATT-Inspektion, Cloud-Login und Entriegelungstests.

> **Status:** Community-gepflegte öffentliche Integration für Home Assistant 2025.7+. Cloud-Entsperren ist der Standard. Offline-Entsperren ist optional und wurde nur an einem einzelnen Schlossmodell und einer Firmware-Familie des Maintainers live verifiziert; siehe [Bekannte Einschränkungen](#-bekannte-einschränkungen).

> **Umfang:** Dieses Projekt entriegelt verbindungsfähige WeLock-Smart-Locks über einen Bluetooth-Adapter oder ESPHome-Proxy. Es unterstützt kein Verriegeln aus Home Assistant, keine Benutzer-/Schlüsselverwaltung, keine anderen Schlossmarken und keine unverifizierten Firmware-Layouts.

---

## 📑 Inhalt

- [So funktioniert es](#-so-funktioniert-es)
- [Voraussetzungen](#-voraussetzungen)
- [Installation](#-installation)
- [Einrichtung in Home Assistant](#-einrichtung-in-home-assistant)
- [Entitäten](#-entitäten)
- [Optionen](#-optionen)
- [Cloud-Berechtigungen (Admin-Dienst)](#-cloud-berechtigungen-admin-dienst)
- [Betrieb & Verhalten](#-betrieb--verhalten)
- [Fehlerbehebung](#-fehlerbehebung)
- [Datenschutz & Sicherheit](#-datenschutz--sicherheit)
- [Diagnose-Tools](#-diagnose-tools-tools)
- [Entwicklung & Tests](#-entwicklung--tests)
- [Lovelace- & Automations-Beispiele](#-lovelace---automations-beispiele)
- [Repository-Architektur](#-repository-architektur)

---

## 🔐 So funktioniert es

WeLock-Zylinder werden lokal per **Bluetooth Low Energy** (Nordic UART Service) geschaltet. Den Entriegelungsbefehl berechnet die **WeLock-Cloud** für eine frische Challenge des Schlosses:

```text
Home Assistant                          Schloss (BLE)              WeLock-Cloud
     │  1. Statusanfrage 55 30 00…  ───────▶│                            │
     │◀─────── 55 30 <random> <akku>  ──────│                            │
     │  2. Login + /Command/UnLock (deviceNumber, deviceName, random, akku) ─▶│
     │◀──────────────────────────── 15-Byte-Befehl "U1…" ──────────────────────│
     │  3. Befehl schreiben  ───────────────▶│  Knauf kuppelt ~10 s ein  │
```

* Die Cloud wird bei Einrichtung, erneuter Anmeldung, beim Entriegeln und für optionale Zugriffsprotokoll- oder Berechtigungsabfragen auf Abruf kontaktiert. Es gibt **kein Cloud-Polling**.
* Erreichbarkeit und Signalstärke kommen aus dem Home-Assistant-Bluetooth-Stack, der Akkustand direkt vom Schloss.
* Bei verifizierten Ein-Byte-Challenge-Modellen hängt jeder Entriegelungsbefehl am `randomFactor`-Wert des Schlosses, der nur **256** mögliche Werte hat. Ein abgefangener Befehl kann daher erneut funktionieren, wenn derselbe Wert wieder auftritt — der BLE-Verkehr ist **nicht** replay-sicher. Gelernte Befehle werden zudem lokal im Home-Assistant-Speicher zwischengespeichert; TOUCAEBL51 und andere nicht verifizierte Layouts verwenden diesen Cache nicht.

---

## 📋 Voraussetzungen

### Für die Home-Assistant-Integration
* **Home Assistant 2025.7.0** oder neuer, mit **HACS** oder Dateizugriff auf `/config/custom_components/`.
* **Bluetooth in Reichweite der Tür:** ein Bluetooth-Adapter am HA-Host oder ein **ESPHome-Bluetooth-Proxy** mit aktiven Verbindungen (`bluetooth_proxy: active: true`). Die Integration braucht eine *verbindungsfähige* Strecke zum Schloss, passives Mithören reicht nicht.
* **WeLock-Konto:** E-Mail und Passwort der WeLock-App (iOS/Android). Eine separate Client-ID oder eine WiFiBox wird **nicht** benötigt.
* Das Schloss muss in der WeLock-App eingerichtet sein. Die Integration liest Schlossnummer (`deviceNumber`) und BLE-Modul (`ble[].deviceName`, `ble[].deviceMac`) aus dem Konto.

### Für die Diagnose-Tools
* Python **3.10+**, Bluetooth-4.0-LE-Adapter, Python-Paket `bleak` (`pip install -r tools/requirements-ble.txt`).
* Betriebssystem-Berechtigungen: Linux mit BlueZ (`rfkill list`, Gruppe `bluetooth`), macOS 12+ mit Bluetooth-Freigabe für das Terminal, Windows 10 (1809+) oder 11 mit aktivem Bluetooth.

### Funk & Hardware
* Optimal sind **unter 3–5 m** zwischen Schloss und Adapter/Proxy. Metalltüren, Beschläge und dicke Wände dämpfen 2,4 GHz stark.
* Das Schloss akzeptiert **nur eine BLE-Verbindung gleichzeitig**. Ist die WeLock-App im Vordergrund verbunden, lehnt es weitere Verbindungen ab.
* Bei schwachen Batterien (< 20 %) verweigert die Firmware oft Funkbefehle. Verwende frische AAA-Batterien.

---

## 📦 Installation

### Über HACS (empfohlen)
1. **HACS** öffnen → **Integrationen** → **Repositories entdecken und herunterladen** (oder **+**).
2. **WeLock Smart Lock BLE** suchen → **Herunterladen** → Home Assistant **neu starten**.

**Erfolgsprüfung:** unter *Einstellungen → Geräte & Dienste* **WeLock Smart Lock BLE** hinzufügen und so lange fortsetzen, bis das Schlossgerät und seine Entitäten erscheinen.

Falls die Integration noch nicht angeboten wird, einmal als benutzerdefiniertes Repository
hinzufügen: **HACS** → Drei-Punkte-Menü → **Benutzerdefinierte Repositories**, URL
`https://github.com/Ebenhoeh80/welock-bluetooth`, Kategorie **Integration**, dann Schritt 2 wiederholen.

### Manuell
1. Neuestes [Release](https://github.com/Ebenhoeh80/welock-bluetooth/releases) herunterladen.
2. Ordner `custom_components/welock_ble` nach `/config/custom_components/welock_ble/` kopieren.
3. Home Assistant neu starten.

> ⚠️ **Upgrade von 2.x:** Die Integration heißt jetzt `welock_ble` statt `welock`, damit sie die
> Cloud-/WIFIBOX-WeLock-Integration in HACS nicht mehr überschreibt. Entferne den alten
> Integrationseintrag (und den alten Ordner `custom_components/welock`) und richte **WeLock Smart
> Lock BLE** neu ein. Entitäts-IDs und Dienste beginnen jetzt mit `welock_ble`; eine bisher gelernte
> Befehlstabelle muss bei Bedarf mit `welock_ble.import_commands` erneut importiert werden.

---

## 🚀 Einrichtung in Home Assistant

Die Einrichtung folgt dem WeLock-Workflow und **prüft jeden Schritt, bevor es weitergeht**. Ein Eintrag entspricht einem BLE-Modul eines Schlosses. Für mehrere Schlösser legst du mehrere Einträge an.

| Schritt | Was passiert | Bedingung zum Weitergehen |
| :--- | :--- | :--- |
| **0. Start** | HA erkennt `WeLock*`-Module per Bluetooth und zeigt sie unter *Entdeckt* an. Alternativ: **Einstellungen → Geräte & Dienste → Integration hinzufügen → WeLock Smart Lock**. | – |
| **1. Cloud-Anmeldung** | E-Mail und Passwort der WeLock-App. ⚠️ Die Anmeldung **beendet andere Sitzungen** des Kontos, z. B. die App. Die App sollte dabei nicht benutzt werden. | Login erfolgreich, Konto enthält mindestens ein Schloss mit BLE-Modul. Bei Discovery: Das gefundene Modul gehört zum Konto. |
| **2. Schloss auswählen** | Liste aus der Cloud: BLE-Name, MAC-Adresse, Schlossnummer, Akkustand laut Cloud und ob HA das Modul **gerade in Reichweite** hat. Ein Modul in Reichweite ist vorausgewählt. | Modul ist noch nicht eingerichtet. |
| **3. Bluetooth-Prüfung** | HA verbindet sich mit dem Schloss und fragt Akkustand und Challenge ab (`55 30`). **Es wird nicht entriegelt.** | Ein Adapter oder Proxy erreicht das Schloss **und** das Schloss antwortet. Sonst erscheint ein Fehler und du kannst es erneut versuchen. |

Nach Schritt 3 legt HA das Gerät mit allen Entitäten an.

**Erneute Anmeldung:** Lehnt die Cloud später das Passwort ab (z. B. nach einer Passwortänderung), startet HA automatisch die erneute Anmeldung. Dort gibst du nur das Passwort ein. HA prüft dabei, ob das Schloss noch zum Konto gehört.

---

## 🧩 Entitäten

| Entität | Typ | Beschreibung |
| :--- | :--- | :--- |
| `lock.<name>` | Lock | Entriegeln per BLE + Cloud-Befehl. Der Zustand ist *angenommen* (siehe unten). Nicht verfügbar, wenn kein Adapter/Proxy das Schloss erreicht. |
| `sensor.<name>_batterie` | Sensor (Diagnose) | Akkustand in %, direkt vom Schloss gelesen. Bei TOUCAEBL51 aus Byte 2 der Statusantwort (in Issue #34 gegen den Cloud-Wert geprüft). |
| `sensor.<name>_signalstarke` | Sensor (Diagnose, standardmäßig deaktiviert) | RSSI der letzten Bluetooth-Advertisements in dBm. |
| `binary_sensor.<name>_bluetooth_erreichbar` | Binärsensor (Diagnose) | An, solange ein verbindungsfähiger Adapter oder Proxy das Schloss sieht. |
| `sensor.<name>_gelernte_offline_befehle` | Sensor (Diagnose, standardmäßig deaktiviert) | Anzahl der lokal gelernten Entriegelungsbefehle (von 256) samt Abdeckung. Es wird nur gelernt, solange Offline-Entsperren aktiv ist oder eine Tabelle importiert wird. Siehe [Lokaler Offline-Unlock](#-lokaler-offline-unlock). |
| `switch.<name>_offline_entsperren` | Schalter (Konfiguration) | Schaltet das [Offline-Entsperren](#-lokaler-offline-unlock) mit sofortiger Wirkung ein oder aus; die Einstellung bleibt über Neustarts erhalten. Standardmäßig aus. |
| `sensor.<name>_entsperrungen_uber_die_cloud` | Sensor | Anzahl der Entsperrungen, deren Befehl von der WeLock-Cloud kam. Attribute: `confirmed`, `unconfirmed`, `failed`, `average_duration_ms`. |
| `sensor.<name>_entsperrungen_offline` | Sensor | Anzahl der Entsperrungen, deren Befehl aus dem lokalen Cache kam (ohne Cloud-Kontakt). Gleiche Attribute. |
| `event.<name>_entsperr_verlauf` | Event | Ein Ereignis je Entsperrversuch (`unlock_cloud`, `unlock_offline`, `unlock_failed`) mit Pfad, Ergebnis, Dauer und Challenge-Wert. Erscheint im Logbuch und im Verlauf. |
| `sensor.<name>_letzter_entsperrversuch` | Sensor (Diagnose) | Zeitpunkt des letzten Entsperrversuchs; die Attribute enthalten Ergebnis und die zehn letzten Versuche. |
| `sensor.<name>_verbindungsqualitat` | Sensor (Diagnose) | Wie gut Home Assistant das Schloss erreicht: `good`, `fair`, `poor` oder `unknown`, bis drei Entsperrversuche vorliegen. Beurteilt aus den letzten zehn Versuchen (Verbindungszeit, Fehlschläge) und der Signalstärke; die Attribute zeigen Details und einen Vorschlag (Adapter oder Bluetooth-Proxy näher ans Schloss, wenn das Signal schwach ist). Siehe [Langsame oder fehlschlagende Entsperrungen](#-fehlerbehebung). |
| `sensor.<name>_letzter_zugriff` | Sensor (Diagnose, standardmäßig deaktiviert) | Letzter Eintrag des Zutrittsprotokolls (wer, wann, wie). Bleibt `unbekannt`, bis der Dienst `welock_ble.fetch_access_log` einmal ausgeführt wurde; die zuletzt abgerufenen Einträge bleiben über Neustarts erhalten. |

Die genauen Entity-IDs hängen vom BLE-Namen und von der HA-Sprache ab.

Der Diagnose-Zeitstempel **Batterie zuletzt gelesen** zeigt das Alter des letzten von der
Integration übernommenen brauchbaren Batteriewerts. Das Attribut `source` des Batteriesensors
ist nach einer Lesung `bluetooth`. Bei fehlgeschlagenen oder nicht dekodierbaren Lesungen
bleibt der Wert erhalten; er ist kein Live-Messwert und kann veraltet sein. Wert und
Zeitstempel sind nach einem Neuladen der Integration oder HA-Neustart zunächst unbekannt.
Gelesen wird nach dem bestehenden Zeitplan oder bei einem Entsperrversuch; die Diagnose
verursacht keine zusätzlichen BLE-Verbindungen oder Cloud-Logins. Beim internen App-Pfad
(den aktuell kein Modell nutzt) wird die Batterieantwort erst übernommen, wenn auch die
Challenge-Antwort vorliegt.

### Reparatur-Hinweise und Dienste

- **Reparatur-Hinweise** (Einstellungen → System → Reparaturen) erscheinen, wenn das Schloss mehr als 6 Stunden
  außer Bluetooth-Reichweite war, wenn die Batterie unter 20 % liegt (sie verschwinden über 25 %) und wenn die
  Verbindung deutlich schlecht ist (mindestens fünf Versuche mit einer mittleren Verbindungszeit ab 15 s oder
  zwei Fehlschläge). Sie verschwinden von selbst, wenn die Ursache entfällt.
- **`welock_ble.clear_commands`** vergisst alle gespeicherten Entsperrbefehle. Die Tabelle füllt sich aus den
  Antworten der Cloud wieder auf, solange Offline-Entsperren aktiv ist (oder nach einem erneuten Import); bis
  dahin hat das Offline-Entsperren nichts zu verwenden.

---

## ⚙️ Optionen

**Einstellungen → Geräte & Dienste → WeLock → Konfigurieren**

| Option | Standard | Bereich | Bedeutung |
| :--- | :---: | :---: | :--- |
| Als entriegelt anzeigen für | 10 s | 3–60 s | So lange zeigt das Lock nach dem Entriegeln „entriegelt“. Danach wieder „verriegelt“. |
| Akkustand per Bluetooth lesen alle | 24 h | 0–168 h | Regelmäßige BLE-Statusabfrage. `0` = nur beim Entriegeln (schont die Schlossbatterie). |
| Bluetooth-Erreichbarkeit prüfen alle | 60 s | 10–600 s | Wie oft Erreichbarkeit und RSSI aus dem HA-Bluetooth-Cache aktualisiert werden. Erzeugt **keinen** Funkverkehr. |
| Lokalen Befehls-Cache aufbauen und nutzen | aus | an/aus | **Gelernt und an einem einzelnen Schloss geprüft (45 von 45), standardmäßig aus.** Entriegelt bei bekanntem Challenge-Wert lokal ohne Cloud. Auch als Schalter-Entität verfügbar. Siehe unten. |

---

## 🔓 Lokaler Offline-Unlock

Der Cloud-Entriegelungsbefehl hängt **allein vom `randomFactor`-Byte** der
BLE-Challenge ab (nicht von Akkustand oder BLE-Schlüssel). Es gibt daher höchstens
**256 verschiedene Befehle** für ein **verifiziertes Ein-Byte-Challenge-Modell**. Solange die Option Offline-Entsperren
aktiv ist, **lernt** die Integration jeden von der Cloud gelieferten Befehl und
speichert ihn pro Konfigurationseintrag. Bei ausgeschalteter Option wird nichts
gelernt oder gespeichert.

* Die Tabelle füllt sich **nur bei aktiver Option** (oder durch einen expliziten
  Import). Offline-Entsperrungen brauchen dann keine Cloud-Anfrage; unbekannte
  Werte gehen weiter an die Cloud und werden aus der Antwort gelernt. Der Sensor
  *Gelernte Offline-Befehle* zeigt den Fortschritt (x/256).
* Mit aktivierter Option wird ein **bekannter** Challenge-Wert **lokal ohne
  Cloud-Login** beantwortet – schneller und ohne Abmeldung der WeLock-App.
* Ein gespeicherter Befehl ist **byte-identisch** zu dem, den die Cloud liefern
  würde (kein selbst erzeugter Payload), und wird vor jeder Nutzung erneut geprüft.

* **Schalter:** `switch.<name>_offline_entsperren` schaltet die Funktion jederzeit
  ein oder aus, per Oberfläche oder Automation. Die Änderung gilt sofort (ohne
  Neuladen), bleibt über Neustarts erhalten und ist dieselbe Einstellung wie die
  Option im Dialog *Konfigurieren* der Integration.
* **Statistik und Verlauf:** Jede Entsperrung über Home Assistant wird mit dem
  Pfad, der den Befehl geliefert hat (`cloud` oder `offline`), dem Ergebnis und
  der Dauer festgehalten. Die Zähler und die letzten 100 Versuche überstehen
  Neustarts und erscheinen als Sensoren *Entsperrungen über die Cloud* /
  *Entsperrungen offline*, als Event-Entität *Entsperr-Verlauf* (Logbuch) und im
  Diagnose-Download. *Confirmed* heißt: Das Schloss hat den Befehl mit einer
  Benachrichtigung beantwortet; *unconfirmed*: Der Befehl wurde geschrieben, aber
  keine Antwort gesehen (das Schloss sendet nicht immer eine); *failed*: Fehler
  vor oder beim Schreiben.
* **Sicherheitsnetz:** Schlägt das Schreiben eines **gespeicherten** Befehls fehl,
  wird dieser Befehl aus dem Cache entfernt; die nächste Entsperrung für diesen
  Challenge-Wert fragt wieder die Cloud.

### Befehlstabelle importieren

Wenn du die Befehle deines Schlosses schon hast (eine JSON-Datei mit
`device_number` und einer `table` mit randomFactor `"0"`..`"255"` auf Befehl, wie
sie `tools/welock_offline_oracle.py --harvest` schreibt), musst du nicht warten,
bis die Integration sie einzeln gelernt hat:

1. Kopiere die Datei in den Home-Assistant-Konfigurationsordner, zum Beispiel als
   `welock-oracle-table.json` (das File-Editor-Add-on oder Samba genügen).
2. **Entwicklerwerkzeuge → Aktionen → WeLock: Befehlstabelle importieren**,
   Dateinamen setzen (Standard ist `welock-oracle-table.json`) und ausführen. Die
   Antwort zeigt `added`, `unchanged`, `conflicts` und `known`.
3. Schalte den Schalter *Offline-Entsperren* ein, wenn du die Befehle nutzen
   willst.

Die Datei wird vollständig geprüft, bevor etwas gespeichert wird: Ein falsches
Format, ein ungültiger Befehl oder die Tabelle eines anderen Schlosses (die
`device_number` muss zum Schloss passen) lehnt sie ab. Ein bereits gespeicherter
Befehl wird nie überschrieben; weicht die Datei von einem aus der Cloud gelernten
Befehl ab, steht der randomFactor unter `conflicts` und der gelernte Befehl
bleibt. Der Dienst schaltet das Offline-Entsperren nicht ein und schreibt nichts
an das Schloss.

> ⚠️ Eine Befehlstabelle ist **sicherheitsrelevant**: Zusammen mit
> Bluetooth-Reichweite kann sie genügen, deine Tür zu entriegeln, falls das
> Schloss die Befehle erneut akzeptiert. Halte die Datei privat, lade sie nie in
> ein Repository und gib sie nicht weiter. Lösche sie nach dem Import aus dem
> Konfigurationsordner, wenn du sie nicht mehr brauchst.

### Offline-Entsperren am eigenen Schloss prüfen

Um zu prüfen (und zu dokumentieren), dass das Offline-Entsperren wirklich
funktioniert, führe eine Serie von Entsperrungen durch und lies die Zähler:

1. Schalte den Schalter **ein** und prüfe `learned_commands` am Schalter. Jede
   Cloud-Antwort auf einen unbekannten Challenge-Wert wird jetzt gelernt, sodass
   sich die Tabelle mit der Zeit füllt. Du kannst auch eine Tabelle importieren
   (siehe oben).
2. Entsperre die Tür mehrmals im Abstand von mindestens 12 s und notiere jedes Mal
   per Augenschein, ob der Zylinder wirklich freigegeben hat.
3. Vergleiche *Entsperrungen offline* mit deinen Notizen: `confirmed` +
   `unconfirmed` ist das, was dem Schloss gesendet wurde, dein Augenschein ist die
   Wahrheit. Noch nicht gespeicherte Challenge-Werte beantwortet die Cloud; sie
   erscheinen stattdessen unter *Entsperrungen über die Cloud*.
4. Als Beleg, dass **keine Cloud nötig** ist, sperre den Internetzugang für Home
   Assistant (oder den WeLock-Cloud-Host) und wiederhole Schritt 2.
   Offline-Entsperrungen werden weiter gezählt; `unlock_failed`-Ereignisse mit
   `path: cloud` zeigen, dass die Cloud nicht erreichbar war.
5. Optional danach `welock_ble.fetch_access_log` ausführen. Das eigene Protokoll des
   Schlosses sollte dieselben Entsperrungen auflisten (das meldet die WeLock-App
   einmal ab).

> ✅ **Am Schloss des Maintainers verifiziert (20.11.2026):** In einer Serie von 30
> Offline-Entsperrungen, jeweils mit einem Befehl aus der lokalen Tabelle und ohne
> Cloud-Anfrage, gab der Zylinder jedes Mal frei (per Augenschein geprüft), und das
> Schloss bestätigte alle (insgesamt 45 von 45 gezählten Offline-Entsperrungen,
> keine fehlgeschlagen). Das gilt für ein Schloss mit einer Firmware. Ein Test mit
> gesperrter Cloud ist noch zu dokumentieren. Die Option bleibt standardmäßig **aus**,
> die Cloud bleibt der Standardpfad; schalte sie ein, nachdem du es an deinem
> eigenen Schloss getestet hast (siehe oben).

> 📚 **Wie es funktioniert:** Eine kurze Beschreibung des Bluetooth-Austauschs und
> der Cloud-Anfrage steht in [`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)
> ([English](docs/PROTOCOL.md)).

## 📜 Zutrittsprotokoll (Dienst)

Der Dienst **`welock_ble.fetch_access_log`** holt das Zutrittsprotokoll (wer, wann,
mit welcher Methode) aus der Cloud und schreibt es in den Sensor *Letzter
Zugriff* (Attribute inkl. der letzten Einträge).

Der Sensor zeigt deshalb `unbekannt`, bis du den Dienst einmal ausgeführt hast. Er
wird nie von selbst aktualisiert, die zuletzt abgerufenen Einträge werden aber
nach einem **Neustart oder Neuladen wiederhergestellt**. Führe den Dienst erneut
aus, wenn du frische Daten möchtest, z. B. per Skript oder per Automation, die
du selbst auslöst.

> ⚠️ Jeder Abruf **meldet andere Sitzungen des Kontos ab** (z. B. die WeLock-App),
> da ein Cloud-Login nötig ist. Deshalb wird **nur auf Abruf** geladen, nicht
> automatisch. Die Telefonnummer aus dem Rohdatensatz wird bewusst **nicht**
> übernommen.

Mit `device_id` ein WeLock-Gerät auswählen; ohne Auswahl werden wie bisher
**alle** geladenen Schlösser abgefragt (je ein Login). `page_no` (Standard 1,
1–1000) und `page_size` (Standard 20, 1–100) rufen je Aufruf eine Seite ab.
Seite 1 beginnt einen neuen Schnappschuss; weitere Seiten können ergänzt werden.
Pro Konfiguration werden höchstens 100 Einträge gespeichert, nur anhand einer
verwendbaren Cloud-`id` dedupliziert; Einträge ohne ID bleiben getrennt. Der
Sensor zeigt höchstens 20. `last_attempt`, `last_success` (UTC, für jede Seite),
`last_error` (Ausnahmeklasse oder null) und `source` unterscheiden alte Daten von
Fehlern. Bei alten wiederhergestellten Sensorzuständen ist die Abrufzeit unbekannt.

Das HA-Busereignis `welock_ble_access` ist vom HA-Entriegelungsversuch getrennt.
Der erste erfolgreiche Abruf von Seite 1 bildet eine Baseline ohne Ereignisse.
Danach erzeugen nur bisher ungesehene IDs **vor einer überlappenden Baseline-ID**
auf Seite 1 Ereignisse. Fehlende/doppelte IDs, fehlende Überlappung, ältere Seiten
und IDs außerhalb des begrenzten Fensters können die Erkennung verhindern. Das
setzt stabile, eindeutige typisierte Cloud-IDs und neueste Einträge zuerst voraus
und ist kein vollständiges oder garantiert exakt einmaliges Auditprotokoll. Die Baseline wird vor der Ausgabe gespeichert;
bei einer Unterbrechung können Ereignisse verloren gehen. Felder: `config_entry_id`,
`source`, `time`, `method`, `method_detail`, `success`, `position`; ohne Namen,
Telefonnummer oder Datensatz-ID. `method` behält `local`/`app`/`unknown`. Die
App ordnet Zustand 1 `FP1` zu; dies erscheint zusätzlich als `method_detail:
fingerprint`. Das ist die App-Klassifikation, kein unabhängiger Nachweis eines
physischen Fingerabdrucks. Unbekannte Zustände werden nicht geraten.

Namen und Zeiten sind sensibel: Der begrenzte lokale Speicher und bei aktiviertem
Sensor der HA-Recorder können sie aufbewahren. Zugriff und Aufbewahrung begrenzen;
das Entfernen des Eintrags löscht den Integrationsspeicher, nicht die Recorder-Historie.
Es kommen keine automatischen Cloud-Aufrufe hinzu.

---

## 🔐 Cloud-Berechtigungen (Admin-Dienst)

`welock_ble.fetch_permissions` in Entwicklerwerkzeuge → Aktionen als Administrator
aufrufen und genau ein konfiguriertes WeLock-Gerät auswählen. Die Aktionsantwort enthält
`cloud_permissions` mit den ausgewählten Feldern `nickname`, `account`, numerischem
`role_id`, `begin_time` und `end_time` (fehlende Felder sind `null`). Rollen- und
Gültigkeitsbedeutungen sind nicht vollständig geklärt und werden nicht interpretiert.
Die Cloud-Antwort kann unvollständig sein; eine leere Liste beschreibt nur die gelieferte
Cloud-Liste. `local_profiles` ist stets `null` (unbekannt), kein Nachweis für fehlende
lokale Nutzer, Fingerabdrücke, PINs oder Karten. Nicht unterstützte oder fehlerhafte
Antwortformate führen zu einem Fehler statt zu einer leeren Liste.

Der Abruf ist lesend und erfolgt nie automatisch. Jeder Aufruf meldet sich an und kann
die WeLock-App oder andere Sitzungen abmelden. Der Dienst erzeugt keinen Sensor, keinen
Entitätszustand und keinen Recorder-Verlauf; die personenbezogene Antwort ist für den
Aufrufenden sichtbar. HA-Automations-Traces, Skripte, Benachrichtigungen oder andere
Verbraucher können sie dennoch speichern oder offenlegen: nicht in Zustände, Logs,
Benachrichtigungen oder anderen dauerhaften Speicher kopieren.

---

## 🔄 Betrieb & Verhalten

* **Entriegeln über die Cloud meldet die WeLock-App ab.** Für den Befehl ist dann ein frischer Cloud-Login nötig – eine Eigenschaft der WeLock-Cloud. Bei einem Treffer im [lokalen Befehls-Cache](#-lokaler-offline-unlock) entfällt der Cloud-Login (und damit die Abmeldung).
* **Mindestens 12 s zwischen zwei Entriegelungen.** Der Knauf bleibt 10 s eingekuppelt und das Schloss nimmt dabei keinen weiteren Befehl an; ein früherer Versuch wird mit einer Meldung abgelehnt.
* **Angenommener Zustand:** Das Schloss meldet seinen Zustand nicht. Der Zylinder kuppelt den Außenknauf 10 s (gemessen) ein und verriegelt danach mechanisch von selbst. „Verriegeln“ in HA setzt nur die Anzeige zurück.
* **Ohne Bluetooth-Reichweite** ist das Lock *nicht verfügbar*. Die Cloud allein kann nicht entriegeln.
* Alle BLE-Zugriffe auf ein Schloss laufen nacheinander, damit Akkuabfrage und Entriegeln nicht kollidieren.

### Wie lange ist der Zylinder frei?

Beim Schloss des Maintainers bleibt der Außenknauf nach dem Eintreffen des
Entsperrbefehls **10 Sekunden** eingekuppelt und verriegelt danach mechanisch von
selbst (das Schloss meldet keinen Zustand, der Wert wurde durch Ausprobieren
ermittelt: bei 10 s ließ sich der Knauf noch drehen). Deshalb ist *Als entriegelt
anzeigen für* standardmäßig 10 s, und deshalb nimmt das Schloss in dieser Zeit
**keinen zweiten Befehl** an (siehe die 12 s Mindestabstand zwischen zwei
Entriegelungen oben). *Als entriegelt anzeigen für* steuert nur, wie lange Home
Assistant „entriegelt“ *anzeigt*; am Schloss ändert es nichts.

Andere Schlossmodelle oder Firmware können abweichen. So prüfst du deines: Über
Home Assistant entriegeln, die Stoppuhr starten, sobald die Tür auf *entriegelt*
springt, und nach 5, 10 und 15 s versuchen, den Zylinder zu drehen (für jeden
Versuch neu entriegeln, mindestens 12 s Abstand). Dann *Als entriegelt anzeigen
für* etwas unter den Punkt setzen, an dem es nicht mehr geht.

Das Event *Entsperr-Verlauf* und der Sensor *Letzter Entsperrversuch* halten fest,
wann der Befehl geschrieben wurde; das hilft beim Vergleich mehrerer Versuche.

---

## 🩺 Fehlerbehebung

| Meldung / Symptom | Ursache & Lösung |
| :--- | :--- |
| *Langsame oder fehlschlagende Entsperrungen* | Das Schloss sendet nur etwa alle 3 s, und ein schwaches Signal lässt Home Assistant auf weitere Pakete warten; das Verbinden dauert daher 3 bis 20 s oder länger. In Tests verband ein Adapter in 20 cm Abstand im Mittel in etwa 7 s, bei 50 cm mit schwachem Signal dauerte es etwa 17 s. Stelle den Bluetooth-Adapter oder einen ESPHome-Bluetooth-Proxy so nah wie möglich ans Schloss (und weg von Metall und USB-3-Anschlüssen); siehe den Sensor *Verbindungsqualität*. `tools/welock_bench.py` misst das von einem PC aus. |
| *E-Mail-Adresse oder Passwort ist falsch* | Zugangsdaten der WeLock-App prüfen. Mit den [Tools](#-diagnose-tools-tools) gegenprüfen: `tools/run_cloud_login.*`. |
| *In diesem Konto wurde kein Schloss mit Bluetooth-Modul gefunden* | Das Schloss ist in der App nicht oder ohne BLE-Modul eingerichtet. |
| *Das gefundene Schloss gehört nicht zu diesem WeLock-Konto* | Die Discovery hat ein fremdes oder anders zugeordnetes Modul gefunden. Mit dem richtigen Konto anmelden oder die Einrichtung manuell starten. |
| *Kein Bluetooth-Adapter oder -Proxy erreicht das Schloss* | Proxy näher an die Tür stellen, beim ESPHome-Proxy `active: true` setzen, App schließen (nur eine BLE-Verbindung gleichzeitig). |
| *Das Schloss hat nicht auf die Statusabfrage geantwortet* | Schloss wecken (Knauf berühren), Batterien prüfen, erneut versuchen. |
| Lock dauerhaft *nicht verfügbar* | Binärsensor „Bluetooth erreichbar“ prüfen. HA sieht das Schloss nicht, Ursachen wie oben. |
| *Bitte … s warten* | Die 12-Sekunden-Sperre zwischen zwei Entriegelungen ist noch aktiv. |

**Debug-Logs** (`configuration.yaml`):
```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```
Die **Diagnosedaten** (Gerät → Diagnose herunterladen) enthalten weder Konto noch Passwort.

---

## 🔌 Unterstützte Geräte & Funktionen

| Gerät | Unterstützt |
| :--- | :--- |
| WeLock-Smart-Lock mit Bluetooth-Modul (BLE-Name `WeLock*`) | ja, ein Eintrag pro Schloss |
| WeLock-Schlösser ohne Bluetooth-Modul | nein |
| Schlösser anderer Hersteller | nein |

**Funktionen:** Entsperren (BLE, mit dem Befehl aus der WeLock-Cloud oder optional aus der lokalen Tabelle),
Anzeige „entsperrt“ für die Verriegelungs-Verzögerung, Batteriestand, Erreichbarkeit und Verbindungsqualität,
Signalstärke, Entsperr-Statistik und -Verlauf, Zutrittsprotokoll und lesende Cloud-Berechtigungen (Dienste). **Nicht unterstützt:** Verriegeln aus
Home Assistant (das Schloss verriegelt von selbst), Schlosseinstellungen ändern, Benutzer oder Schlüssel verwalten,
Schlösser anderer Hersteller.

## 🔄 Datenaktualisierung

Home Assistant hält keine dauerhafte Bluetooth-Verbindung (das würde die Batterie leeren). Das Schloss wird bei
Bedarf und nach Zeitplan gelesen: Batterie standardmäßig alle 24 Stunden und eine Erreichbarkeitsprüfung alle 60 Sekunden (diese nutzt nur den
Bluetooth-Cache und erzeugt keinen Funkverkehr; siehe [Optionen](#-optionen)). Beim Entsperren verbindet sich die Integration, liest die Challenge des
Schlosses, holt den Befehl aus der Cloud (oder nimmt den gespeicherten), sendet ihn und trennt wieder. Die
WeLock-Cloud wird zum Entsperren, bei Einrichtung und erneuter Anmeldung sowie für die optionalen Dienste für Zutrittsprotokoll und Berechtigungen auf Abruf gefragt.

## ⚠️ Bekannte Einschränkungen

- Der Schlosszustand ist *angenommen*: Das Schloss meldet nicht, ob es offen ist. Die Entität zeigt nach einem
  Entsperren für die eingestellte Zeit (standardmäßig 10 s, solange der Knauf eingekuppelt bleibt) *entsperrt* und sonst *verriegelt*.
- Zum Entsperren braucht es einen Bluetooth-Adapter oder ESPHome-Bluetooth-Proxy in wenigen Metern Abstand; ein
  schwaches Signal ist der übliche Grund für langsames Entsperren (siehe [Fehlerbehebung](#-fehlerbehebung)).
- Jede Cloud-Anmeldung beendet andere Sitzungen des Kontos (zum Beispiel die WeLock-App).
- Offline-Entsperren wurde an einem einzelnen Schloss (eine Firmware) geprüft und funktioniert nur für Challenge-Werte, die die Integration gelernt hat.
- TOUCAEBL51: Einrichtung und Batterieanzeige (Byte 2 der 19-Byte-`55 30`-Antwort) werden unterstützt; eine lokale Befehlstabelle gibt es nicht. Unlock bleibt fail-closed deaktiviert: kein Modell bietet ein experimentelles Unlock-Opt-in an, und die vollständige Frame-Cloud-Korrelation (`--frame-data`) ist ein Forschungswerkzeug-Pfad, kein Live-Unlock. Unbekannte Statuslayouts brechen vor Cloud-Aufruf oder Unlock-Write ab. Verlasse dich beim Zugang nicht auf diesen Pfad.

## 🗑️ Entfernen

**Einstellungen → Geräte & Dienste → WeLock Smart Lock BLE → ⋮ → Löschen.** Das Schloss, seine Entitäten und die
gespeicherte Befehlstabelle dieses Eintrags verschwinden aus Home Assistant. Am Schloss ändert sich nichts. Danach
bei Bedarf die Integration in HACS entfernen und das WeLock-Passwort ändern, falls du es beim Fehlersuchen
weitergegeben hast.

---

## 🛡 Datenschutz & Sicherheit

* E-Mail und Passwort liegen ausschließlich im Config-Entry von Home Assistant. Der Cloud-Token wird nur im Speicher gehalten und nach jeder Anfrage verworfen.
* Logs und Fehlermeldungen enthalten weder Passwort noch Token. Die Diagnosedaten schwärzen Konto und Passwort.
* Die Cloud-Kommunikation läuft ausschließlich per HTTPS zu `clientapi.welock.com.cn`, ohne Redirects.
* Die gelernten Entsperrbefehle (bis zu 256) liegen in `.storage` und damit in jedem Home-Assistant-Backup. Wer sie besitzt und in Bluetooth-Reichweite des Schlosses ist, kann es öffnen: Backups verschlüsseln und die Importdatei `welock-oracle-table.json` nach dem Import löschen. Einzelheiten im [Bedrohungsmodell](SECURITY.md#threat-model) (englisch).
* Sicherheitslücken bitte vertraulich melden, siehe [SECURITY.md](SECURITY.md).

---

## 🛠 Diagnose-Tools (`tools/`)

Für Analyse und Fehlersuche außerhalb von Home Assistant:

```bash
pip install -r tools/requirements-ble.txt

./tools/welock_tools.sh                    # Interaktives Menü (Windows: .\tools\welock_tools.ps1)
./tools/run_ble_scan.sh                    # BLE-Geräte & Schlösser suchen
./tools/run_ble_battery.sh "AA:BB:CC:..."  # Akkustand & Challenge abfragen
./tools/run_ble_probe.sh --address "AA:BB:..." --connect
./tools/run_cloud_login.sh                 # Cloud-Konto & Geräte prüfen
./tools/run_command_probe.sh               # Challenge + Cloud-Befehl, ohne Entriegeln
./tools/run_unlock.sh                      # Autorisierter Entriegelungstest
```

Zu jedem `.sh` gibt es ein gleichnamiges `.ps1` für Windows. Alle Parameter, Protokolldetails und Workflows stehen in der [**tools/README.md**](tools/README.md).

**Besitzer-Analyse für neue Schlossmodelle:** [`tools/welock_owner_analysis.py`](tools/welock_owner_analysis.py) liest dein Schloss aus und schreibt eine JSON-Datei, die du über das Issue-Formular schicken kannst. Starte mit `--explain`, um vorher alle Schritte zu sehen. Anleitung: [docs/OWNER_ANALYSIS.de.md](docs/OWNER_ANALYSIS.de.md).

**Community-Reverse-Engineering-Kit:** [`tools/welock_re_kit.py`](tools/welock_re_kit.py) ergänzt rein lesendes GATT-Inventar, mehrere Statuslayouts, lokale `--analyze`-Verdictprüfung und einen redigierten Ergebnisvertrag – ohne Unlock-Writes und ohne Cloud-Befehlsanfragen. Siehe [Anleitung](docs/COMMUNITY_RE_PLAYBOOK.de.md), [Plan & Strategie](docs/COMMUNITY_RE_PLAN.de.md), [Evidenz- und Statusregister](docs/EVIDENCE.de.md) und [English](docs/COMMUNITY_RE_PLAYBOOK.md).

---

## 🧪 Entwicklung & Tests

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install pytest aiohttp ruff black
pytest                       # Unit-Tests; Live-Test wird übersprungen
ruff check custom_components/ tools/ tests/
black --check custom_components/ tools/ tests/
```

### Optionaler Live-Smoke-Test gegen die echte Cloud
`tests/test_live_smoke.py` (Marker `live`) prüft **nur lesend** Cloud-Login und Schlossliste, optional zusätzlich den HA-Bluetooth-Cache. Unlock- und BLE-Schreibpfade sind im Test aktiv gesperrt. Er läuft **nie in CI** und nur mit ausdrücklichem Opt-in:

```powershell
# Variablen nur in der aktuellen Shell setzen – keine .env-Datei anlegen!
$env:WELOCK_LIVE_TEST = "1"
$env:WELOCK_USER      = "<konto>"
$env:WELOCK_PASSWORD  = Read-Host -MaskAsPlainText "WELOCK-Passwort"
# optional: $env:WELOCK_LOCK_ID, $env:WELOCK_HA_BT_CACHE = "<config>\.storage\bluetooth.remote_scanners"
pytest -m live -s
Remove-Item Env:WELOCK_PASSWORD
```

⚠️ Der Login beendet die Sitzung der WeLock-App. Die App sollte dabei nicht benutzt werden. Die Ausgabe enthält weder Passwort noch Token.

Weitere Hinweise stehen in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 💡 Lovelace- & Automations-Beispiele

### Kachel-Karte
```yaml
type: tile
entity: lock.welock_haustur
name: Haustür
features:
  - type: lock-commands
```

### Warnung bei schwacher Batterie (< 20 %)
```yaml
alias: "WeLock: Batterie schwach"
triggers:
  - trigger: numeric_state
    entity_id: sensor.welock_haustur_batterie
    below: 20
actions:
  - action: notify.notify
    data:
      title: "⚠️ WeLock-Batterie fast leer"
      message: "Akkustand: {{ states('sensor.welock_haustur_batterie') }} %. Bitte AAA-Batterien wechseln."
mode: single
```

### Haustür per NFC-Tag öffnen
```yaml
alias: "WeLock: Haustür per NFC entriegeln"
triggers:
  - trigger: tag
    tag_id: haustuer-nfc
actions:
  - action: lock.unlock
    target:
      entity_id: lock.welock_haustur
mode: single
```

> Jedes Entriegeln meldet die WeLock-App ab, und zwischen zwei Entriegelungen liegen mindestens 12 s.

---

## 🌍 Sprachen / Languages

Einrichtung, Optionen und Entitäten sind lokalisiert: 🇩🇪 Deutsch · 🇬🇧 English · 🇪🇸 Español · 🇫🇷 Français.

Die Projektdokumentation ist auf **[English](README.md)**, **[Deutsch](README.de.md)**, **[Français](README.fr.md)** und **[Español](README.es.md)** verfügbar.

Technische Notizen: [Architektur (DE)](docs/ARCHITECTURE.de.md) · [architecture (EN)](docs/ARCHITECTURE.md) ·
[API (DE)](docs/API.de.md) · [API (EN)](docs/API.md) ·
[OpenAPI vs. Benutzername/Passwort (DE)](docs/OPENAPI_VS_USERNAME_PASSWORD.de.md) · [OpenAPI vs. username/password (EN)](docs/OPENAPI_VS_USERNAME_PASSWORD.md) ·
[Betrieb (DE)](docs/OPERATIONS.de.md) · [operations (EN)](docs/OPERATIONS.md) ·
[Protokoll (DE)](docs/PROTOCOL.de.md) · [protocol (EN)](docs/PROTOCOL.md) ·
[Evidenzregister (DE)](docs/EVIDENCE.de.md) · [evidence ledger (EN)](docs/EVIDENCE.md) ·
[Technik (DE)](docs/ENGINEERING.de.md) · [engineering (EN)](docs/ENGINEERING.md) ·
[Changelog (DE)](CHANGELOG.de.md) · [changelog (EN)](CHANGELOG.md).

## Dokumentation und Community

- [Dokumentationsindex](docs/README.md)
- [Mitwirken](CONTRIBUTING.md)
- [Sicherheitsrichtlinie](SECURITY.md)
- [Hilfe](SUPPORT.de.md)
- [Changelog](CHANGELOG.de.md)

---

## 🏗 Repository-Architektur

```text
welock-bluetooth/
├── custom_components/welock_ble/      # Home Assistant HACS Integration
│   ├── __init__.py                # Setup/Unload
│   ├── manifest.json              # Manifest inkl. Bluetooth-Matcher "WeLock*"
│   ├── config_flow.py             # Einrichtung: Discovery → Login → Auswahl → BLE-Prüfung; Reauth; Optionen
│   ├── api.py                     # WeLock-Cloud-Client (Login, Geräteliste, Unlock-Befehl)
│   ├── ble.py                     # BLE-Transport über HA-Bluetooth (Challenge, Befehl schreiben)
│   ├── protocol.py                # Nordic-UART-UUIDs, Status-/Befehlsformate (ohne I/O)
│   ├── coordinator.py             # Erreichbarkeit, RSSI, Akku; serialisiert BLE-Zugriffe
│   ├── entity.py                  # Gemeinsame Geräteinfo
│   ├── lock.py                    # Lock-Entität (angenommener Zustand, Auto-Relock-Anzeige)
│   ├── sensor.py                  # Batterie, Signalstärke
│   ├── binary_sensor.py           # Bluetooth erreichbar
│   ├── diagnostics.py             # Diagnosedaten (geschwärzt)
│   ├── cache.py                   # Befehls-Cache für verifizierte Modelle
│   ├── stats.py                   # Entsperrstatistik und Verlauf
│   ├── health.py / issues.py      # Verbindungsqualität und Repair-Issues
│   ├── strings.json               # Basistexte (EN)
│   └── translations/              # de, en, es, fr
├── docs/                          # Architektur, API, Betrieb, Protokoll und Technik (DE/EN)
├── tools/                         # BLE- & Cloud-Diagnosetools (siehe tools/README.md)
├── tests/                         # Unit-Tests + optionaler Live-Smoke-Test (Marker "live")
├── src/, index.html, package.json # Begleitende Web-App (AI Studio)
├── hacs.json · info.md            # HACS-Metadaten & Store-Beschreibung
├── CHANGELOG.md · CHANGELOG.de.md · CONTRIBUTING.md · SECURITY.md
└── LICENSE                        # MIT
```

---

## 🗺️ Roadmap & Ideen

Geplant und in Prüfung — **gib dem ein 👍, was dir wichtig ist**, und bring eigene Ideen ein:

- 🔜 Optionaler automatischer Abruf des Zutrittsprotokolls nach jedem Entsperren
- 💡 Beim Ankommen vorab verbinden (kürzere Wartezeit beim Entsperren)
- 💡 Anleitung für einen Bluetooth-Proxy an der Tür
- ✅ Offline-Entsperren am echten Schloss verifiziert (2.3.0)

➡️ Alle Ideen & Abstimmung: **[Discussions → Ideas](https://github.com/Ebenhoeh80/welock-bluetooth/discussions/categories/ideas)**

---

## 📄 Lizenz

MIT © 2026 Daniel Ebenhöh — siehe [LICENSE](LICENSE).

---

## ❤️ Projekt unterstützen

<div align="center">

**Ich entwickle und pflege diese Integration in meiner Freizeit und trage die laufenden Kosten – meine Zeit, Strom sowie die Entwicklungswerkzeuge und IT-Ausstattung, die ich dafür nutze – aus eigener Tasche.**

Wenn sie dir Zeit oder Ärger erspart, hilft eine kleine freiwillige Spende, das Projekt am Laufen zu halten. Jeder Beitrag, egal wie klein, freut mich riesig. Vielen Dank! 🙏

Sponsoring ist freiwillig und begründet keinen Anspruch auf Support, Funktionen oder Antwortzeiten.

  <img src="https://img.shields.io/badge/%E2%9D%A4%20Auf%20GitHub%20sponsern-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="GitHub Sponsors" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Spenden%20via%20PayPal-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Spenden via PayPal" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%98%95%20Spendier%20mir%20einen%20Kaffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>
