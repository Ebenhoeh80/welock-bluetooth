# WeLock Smart Lock BLE — Home Assistant HACS Integration & BLE Diagnostic Tools

[![Sponsor on GitHub](https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Donate via PayPal](https://img.shields.io/badge/%E2%9D%A4%20Donate-PayPal-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/welock-bluetooth?style=for-the-badge&color=blue)](https://github.com/Ebenhoeh80/welock-bluetooth/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.7+-41BDF5.svg?style=for-the-badge&logo=home-assistant)](https://www.home-assistant.io)
[![Languages](https://img.shields.io/badge/languages-DE%20%7C%20EN%20%7C%20ES%20%7C%20FR-success.svg?style=for-the-badge)](#-languages)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg?style=for-the-badge)](LICENSE)

**🌍 Language:** **🇬🇧 English** · [🇩🇪 Deutsch](README.de.md) · [🇫🇷 Français](README.fr.md) · [🇪🇸 Español](README.es.md)

A suite for **WeLock smart door locks** (e.g. Touch41, SECBN51, PCB41, SECBREBL01):

1. 🏠 **Home Assistant HACS integration** (`custom_components/welock_ble`): unlock over Bluetooth through the Home Assistant Bluetooth stack (a local adapter or an ESPHome Bluetooth proxy). The WeLock cloud only supplies the single-use unlock command. Includes a guided setup, Bluetooth discovery, and battery, signal and reachability sensors.
2. 🔬 **BLE & cloud diagnostic tools** ([`tools/`](tools/README.md)): Python utilities for BLE scanning, battery/challenge reads, GATT inspection, cloud login and unlock tests.

> **Status:** Community-maintained public integration for Home Assistant 2025.7+. Cloud unlock is the default. Offline unlock is optional and was live-verified only on a single maintainer lock model and firmware family; see [Known limitations](#-known-limitations).

> **Scope:** This project unlocks connectable WeLock smart locks through a Bluetooth adapter or ESPHome proxy. It does not support locking from Home Assistant, user/key management, other lock brands or unverified lock firmware layouts.

---

## 📑 Contents

- [How it works](#-how-it-works)
- [Requirements](#-requirements)
- [Installation](#-installation)
- [Setup in Home Assistant](#-setup-in-home-assistant)
- [Entities](#-entities)
- [Options](#-options)
- [Local offline unlock](#-local-offline-unlock)
- [Access log (service)](#-access-log-service)
- [Cloud permissions (admin service)](#-cloud-permissions-admin-service)
- [Operation & behaviour](#-operation--behaviour)
- [Troubleshooting](#-troubleshooting)
- [Privacy & security](#-privacy--security)
- [Diagnostic tools](#-diagnostic-tools-tools)
- [Development & tests](#-development--tests)
- [Lovelace & automation examples](#-lovelace--automation-examples)
- [Repository architecture](#-repository-architecture)

---

## 🔐 How it works

WeLock cylinders are driven locally over **Bluetooth Low Energy** (Nordic UART Service). The unlock command is computed by the **WeLock cloud** for a fresh challenge from the lock:

```text
Home Assistant                          Lock (BLE)                 WeLock cloud
     │  1. status request 55 30 00…  ───────▶│                            │
     │◀─────── 55 30 <random> <batt>  ───────│                            │
     │  2. login + /Command/UnLock (deviceNumber, deviceName, random, batt) ─▶│
     │◀──────────────────────────── 15-byte command "U1…" ─────────────────────│
     │  3. write command  ──────────────────▶│  knob engages for ~10 s    │
```

* The cloud is contacted during setup, re-authentication, unlocking and optional on-demand access-log or permissions requests. There is **no cloud polling**.
* Reachability and signal strength come from the Home Assistant Bluetooth stack; the battery level is read directly from the lock.
* On verified one-byte-challenge models, each unlock command is tied to the lock's `randomFactor`, which has only **256** possible values, so a captured command can work again whenever the same challenge value recurs — the BLE traffic is **not** replay-proof. Learned commands are also cached locally in Home Assistant's storage; TOUCAEBL51 and other unverified layouts do not use this cache.

---

## 📋 Requirements

### For the Home Assistant integration
* **Home Assistant 2025.7.0** or newer, with **HACS** or file access to `/config/custom_components/`.
* **Bluetooth within range of the door:** a Bluetooth adapter on the HA host, or an **ESPHome Bluetooth proxy** with active connections (`bluetooth_proxy: active: true`). The integration needs a *connectable* path to the lock; passive listening is not enough.
* **WeLock account:** the email and password of the WeLock app (iOS/Android). A separate client ID or a WiFiBox is **not** required.
* The lock must be set up in the WeLock app. The integration reads the lock number (`deviceNumber`) and BLE module (`ble[].deviceName`, `ble[].deviceMac`) from the account.

### For the diagnostic tools
* Python **3.10+**, a Bluetooth 4.0 LE adapter, and the `bleak` package (`pip install -r tools/requirements-ble.txt`).
* Operating-system permissions: Linux with BlueZ (`rfkill list`, group `bluetooth`), macOS 12+ with Bluetooth access granted to the terminal, Windows 10 (1809+) or 11 with Bluetooth enabled.

### Radio & hardware
* Aim for **under 3–5 m** between the lock and the adapter/proxy. Metal doors, fittings and thick walls attenuate 2.4 GHz heavily.
* The lock accepts **only one BLE connection at a time**. If the WeLock app is connected in the foreground, it rejects further connections.
* On weak batteries (< 20 %) the firmware often refuses radio commands. Use fresh AAA batteries.

---

## 📦 Installation

### Via HACS (recommended)
1. Open **HACS** → **Integrations** → **Explore & download repositories** (or the **+** button).
2. Search for **WeLock Smart Lock BLE** → **Download** → **restart** Home Assistant.

**Success check:** under *Settings → Devices & Services*, add **WeLock Smart Lock BLE** and continue until the lock device and entities appear.

If the integration is not offered yet, add it once as a custom repository: **HACS** → three-dots
menu → **Custom repositories**, URL `https://github.com/Ebenhoeh80/welock-bluetooth`, category
**Integration**, then follow step 2 again.

### Manually
1. Download the latest [release](https://github.com/Ebenhoeh80/welock-bluetooth/releases).
2. Copy the folder `custom_components/welock_ble` to `/config/custom_components/welock_ble/`.
3. Restart Home Assistant.

> ⚠️ **Upgrading from 2.x:** the integration domain changed from `welock` to `welock_ble` so it no
> longer overwrites the cloud/WIFIBOX WeLock integration in HACS. Remove the old integration entry
> (and the old `custom_components/welock` folder), then add **WeLock Smart Lock BLE** again. Entity
> IDs and services now start with `welock_ble`; a previously learned command table must be imported
> again with `welock_ble.import_commands` if you want to keep using offline unlock.

---

## 🚀 Setup in Home Assistant

Setup follows the WeLock workflow and **validates each step before moving on**. One entry corresponds to one BLE module of a lock. For several locks, create several entries.

| Step | What happens | Condition to continue |
| :--- | :--- | :--- |
| **0. Start** | HA discovers `WeLock*` modules over Bluetooth and lists them under *Discovered*. Alternatively: **Settings → Devices & Services → Add Integration → WeLock Smart Lock BLE**. | – |
| **1. Cloud login** | Email and password of the WeLock app. ⚠️ Logging in **ends other sessions** of the account, e.g. the app. Do not use the app during setup. | Login succeeds and the account contains at least one lock with a BLE module. For discovery: the found module belongs to the account. |
| **2. Select lock** | List from the cloud: BLE name, MAC address, lock number, battery per cloud, and whether HA currently has the module **in range**. A module in range is preselected. | The module is not already set up. |
| **3. Bluetooth check** | HA connects to the lock and reads battery and challenge (`55 30`). **No unlock is sent.** | An adapter or proxy reaches the lock **and** the lock answers. Otherwise an error is shown and you can retry. |

After step 3, HA creates the device with all entities.

**Re-authentication:** if the cloud later rejects the password (e.g. after a password change), HA starts re-authentication automatically. You only enter the password there. HA also checks that the lock still belongs to the account.

---

## 🧩 Entities

| Entity | Type | Description |
| :--- | :--- | :--- |
| `lock.<name>` | Lock | Unlock via BLE + cloud command. The state is *assumed* (see below). Unavailable when no adapter/proxy reaches the lock. |
| `sensor.<name>_battery` | Sensor (diagnostic) | Battery level in %, read directly from the lock. For TOUCAEBL51 locks it is byte 2 of the status answer (matched against the cloud value in issue #34). |
| `sensor.<name>_signal_strength` | Sensor (diagnostic, disabled by default) | RSSI of the latest Bluetooth advertisements in dBm. |
| `binary_sensor.<name>_bluetooth_reachable` | Binary sensor (diagnostic) | On while a connectable adapter or proxy sees the lock. |
| `sensor.<name>_learned_offline_commands` | Sensor (diagnostic, disabled by default) | Number of locally learned unlock commands (out of 256) plus coverage. Commands are learned only while offline unlocking is on or a table is imported. See [Local offline unlock](#-local-offline-unlock). |
| `switch.<name>_offline_unlock` | Switch (configuration) | Turns [offline unlocking](#-local-offline-unlock) on or off with immediate effect; the setting is remembered across restarts. Off by default. |
| `sensor.<name>_unlocks_via_cloud` | Sensor | Number of unlocks whose command came from the WeLock cloud. Attributes: `confirmed`, `unconfirmed`, `failed`, `average_duration_ms`. |
| `sensor.<name>_unlocks_offline` | Sensor | Number of unlocks whose command came from the local cache (no cloud contact). Same attributes. |
| `event.<name>_unlock_history` | Event | One event per unlock attempt (`unlock_cloud`, `unlock_offline`, `unlock_failed`) with path, result, duration and challenge value. Shows up in the logbook and history. |
| `sensor.<name>_last_unlock_attempt` | Sensor (diagnostic) | Time of the last unlock attempt; attributes carry its result and the ten most recent attempts. |
| `sensor.<name>_connection_quality` | Sensor (diagnostic) | How well Home Assistant reaches the lock: `good`, `fair`, `poor`, or `unknown` until three unlock attempts exist. Judged from the latest ten attempts (connect time, failures) and the signal strength; the attributes show the details and a suggestion (move the adapter or a Bluetooth proxy closer when the signal is weak). See [Slow or failing unlocks](#-troubleshooting). |
| `sensor.<name>_last_access` | Sensor (diagnostic, disabled by default) | Last entry of the access log (who, when, how). Stays `unknown` until the `welock_ble.fetch_access_log` service has been run once; the last fetched entries are kept across restarts. |

The exact entity IDs depend on the BLE name and the HA language.

The diagnostic **Battery last read** timestamp shows the age of the last usable battery
reading accepted by the integration. The battery sensor's `source` attribute is `bluetooth`
once a value has been read. The value is retained after failed or undecodable reads; it is
not a live measurement and may be old. Both value and timestamp start unknown after an
integration reload or HA restart. Reads use the existing schedule or an unlock attempt;
this diagnostic adds no BLE connections or cloud logins. On the internal app-derived path
(no current model uses it), a battery answer is recorded only once a matching challenge
answer is also available.

### Repairs hints and services

- **Repairs issues** (Settings → System → Repairs) appear when the lock has been out of Bluetooth range
  for more than 6 hours, when its battery is below 20 % (they clear above 25 %), and when the connection
  is clearly poor (at least five attempts with a median connect time of 15 s or more, or two failures).
  They clear themselves when the condition ends.
- **`welock_ble.clear_commands`** forgets all stored unlock commands. The table fills again from the cloud's
  answers while offline unlocking is on (or after an explicit import); until then offline unlocking has
  nothing to use.

---

## ⚙️ Options

**Settings → Devices & Services → WeLock → Configure**

| Option | Default | Range | Meaning |
| :--- | :---: | :---: | :--- |
| Show as unlocked for | 10 s | 3–60 s | How long the lock shows “unlocked” after unlocking. Then it returns to “locked”. |
| Read battery over Bluetooth every | 24 h | 0–168 h | Periodic BLE status read. `0` = only on unlock (saves the lock battery). |
| Check Bluetooth reachability every | 60 s | 10–600 s | How often reachability and RSSI are refreshed from the HA Bluetooth cache. Creates **no** radio traffic. |
| Build and use the local command cache | off | on/off | **Learned and checked on a single lock (45 of 45), off by default.** Unlocks locally without the cloud when the challenge value is already known. Also available as a switch entity. See below. |

---

## 🔓 Local offline unlock

The cloud unlock command depends **only on the `randomFactor` byte** of the BLE
challenge (not on the battery level or the BLE key). There are therefore at most
**256 distinct commands** for a **verified one-byte-challenge model**. While the offline-unlock option is on, the
integration **learns** every command the cloud returns and stores it per config
entry. With the option off, no commands are learned or stored.

* The table fills itself **only while the option is on** (or when you import a
  table explicitly). Offline unlocks then need no cloud request; unknown values
  still go to the cloud and are learned from its answer. The *Learned offline
  commands* sensor shows the progress (x/256).
* With the option enabled, a **known** challenge value is answered **locally
  without a cloud login** — faster and without logging the WeLock app out.
* A stored command is **byte-identical** to what the cloud would return (no
  self-generated payload) and is re-validated before every use.

* **Switch:** `switch.<name>_offline_unlock` turns the feature on or off at any
  time, from the UI or an automation. It applies immediately (no reload), is
  remembered across restarts and is the same setting as the option in the
  integration's *Configure* dialog.
* **Statistics and history:** every unlock made through Home Assistant is
  recorded with the path that delivered the command (`cloud` or `offline`), the
  result and the duration. The counters and the last 100 attempts survive
  restarts and appear as the *Unlocks via cloud* / *Unlocks offline* sensors, the
  *Unlock history* event entity (logbook) and in the diagnostics download.
  *Confirmed* means the lock answered the command with a notification;
  *unconfirmed* means the command was written but no answer was seen (the lock
  does not always send one); *failed* means an error before or while writing.
* **Safety net:** if writing a **stored** command fails, that command is dropped
  from the cache, so the next unlock for that challenge value asks the cloud
  again.

### Importing a command table

If you already have the commands of your lock (a JSON file with `device_number`
and a `table` of randomFactor `"0"`..`"255"` to command, as written by
`tools/welock_offline_oracle.py --harvest`), you do not have to wait until the
integration has learned them one by one:

1. Copy the file into the Home Assistant configuration folder, for example as
   `welock-oracle-table.json` (the File editor add-on or Samba will do).
2. **Developer tools → Actions → WeLock: Import command table**, set the file
   name (the default is `welock-oracle-table.json`) and run it. The response
   shows `added`, `unchanged`, `conflicts` and `known`.
3. Turn the *Offline unlock* switch on when you want to use the commands.

The file is checked completely before anything is stored: a wrong format, an
invalid command or a table of a different lock (the `device_number` must match
the lock) rejects it. A command that is already stored is never overwritten; if
the file differs from a command learned from the cloud, the randomFactor is
listed under `conflicts` and the learned command stays. The service neither
switches offline unlocking on nor writes anything to the lock.

> ⚠️ A command table is **security-sensitive**: together with Bluetooth range it
> may be enough to unlock your door if the lock accepts the commands again. Keep
> the file private, never commit or share it, and delete it from the
> configuration folder after the import if you do not need it.

### Testing offline unlock on your own lock

To check that offline unlocking really works (and to document it), run a series
of unlocks and read the counters:

1. Turn the switch **on** and check `learned_commands` on the switch. Every cloud
   answer for an unknown challenge value is now learned, so the table fills up
   over time. You can also import a table (see above).
2. Unlock the door several times, at least 12 s apart, and note by eye each time
   whether the cylinder really released.
3. Compare *Unlocks offline* with your notes: `confirmed` + `unconfirmed` is what
   the lock was sent, your observation is the ground truth. Challenge values that
   are not yet stored are answered by the cloud and show up under *Unlocks via
   cloud* instead.
4. For proof that **no cloud is needed**, block internet access for Home
   Assistant (or the WeLock cloud host) while repeating step 2. Offline unlocks
   still count; `unlock_failed` events with `path: cloud` show the cloud being
   unreachable.
5. Optionally run `welock_ble.fetch_access_log` afterwards. The lock's own log
   should list the same unlocks (this logs the WeLock app out once).

> ✅ **Verified on the maintainer's lock (2026-11-20):** in a series of 30 offline
> unlocks, each with a command from the local table and without a cloud request,
> the cylinder released every time (checked by eye), and the lock confirmed all of
> them (45 of 45 offline unlocks counted in total, none failed). This is one lock
> with one firmware. A test with the cloud blocked is still to be documented. The
> option stays **off** by default and the cloud remains the default path; enable it
> once you have tested it on your own lock (see above).

> 📚 **How it works:** a short description of the Bluetooth exchange and the cloud
> request is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md)
> (Deutsch: [`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)).

## 📜 Access log (service)

The **`welock_ble.fetch_access_log`** service fetches the access log (who, when, by
which method) from the cloud and writes it into the *Last access* sensor
(attributes include the most recent entries).

The sensor therefore shows `unknown` until you have run the service once. It is
never refreshed by itself, but the last fetched entries are **restored after a
restart or reload**. Run the service again whenever you want fresh data, for
example from a script or an automation that you trigger yourself.

> ⚠️ Each fetch **logs other sessions of the account out** (e.g. the WeLock app),
> because a cloud login is required. It is therefore loaded **on demand only**,
> not automatically. The phone number in the raw record is intentionally **not**
> kept.

Choose a WeLock device with `device_id`, or omit it to retain the original
behaviour of fetching **all** loaded locks (one login per lock). `page_no`
(default 1, range 1–1000) and `page_size` (default 20, range 1–100) request one
page per call. Fetching page 1 starts a new snapshot; later pages can be added.
At most 100 records are stored per config entry, deduplicated only by a usable
cloud `id`; entries without an ID are not collapsed. The sensor shows at most
20. The sensor's `last_attempt`, `last_success` (UTC, for any page), `last_error`
(exception class or null) and `source` distinguish old data from a failed fetch.
Old restored sensor states have unknown fetch times.

The `welock_ble_access` HA bus event is separate from HA's unlock-attempt event.
A first successful page-1 fetch establishes a baseline without events. Later,
only previously unseen IDs **before an overlapping baseline ID** on page 1 emit;
missing/duplicate IDs, a missing overlap, older pages and IDs outside the bounded
window can prevent detection. This assumes stable, unique typed cloud IDs and
that the cloud orders page 1 newest first; it is not a complete or exactly-once
audit trail. The baseline is saved before
publishing, so interruption can lose events. Payload: `config_entry_id`,
`source`, `time`, `method`, `method_detail`, `success`, `position`; no name,
phone or record ID. `method` retains the existing `local`/`app`/`unknown` values.
The app classifies state 1 as `FP1`, exposed additionally as `method_detail:
fingerprint`; this is app classification, not independent proof of a physical
fingerprint. Unknown states are not guessed.

Access names and times are sensitive: the bounded local store and, if enabled,
the sensor/HA recorder can retain them. Restrict access and recorder retention;
removing the config entry deletes the integration's store, not recorder history.
No automatic cloud call is introduced.

---

## 🔐 Cloud permissions (admin service)

Call `welock_ble.fetch_permissions` from Developer Tools → Actions as an administrator,
selecting exactly one configured WeLock device. Request the action response: it contains
`cloud_permissions` with the allowlisted `nickname`, `account`, numeric `role_id`,
`begin_time` and `end_time` (missing fields are `null`). Role meanings and validity
semantics are not fully established; values are not interpreted. The cloud response
may be incomplete, and an empty list only describes the returned cloud list. The separate
`local_profiles` value is always `null` (unknown), not evidence of no local users,
fingerprints, PINs or cards. Unsupported or malformed responses fail instead of appearing empty.

This is read-only and never runs automatically. Every invocation logs in and may log out
the WeLock app or other account sessions. No sensor, entity state or Recorder history is
created by this service; the response is personal data and is visible to the caller. HA
automation traces, scripts, notifications or other consumers can still retain or expose it:
avoid copying it into states, logs, notifications or other persistent storage.

---

## 🔄 Operation & behaviour

* **Unlocking via the cloud logs the WeLock app out.** A fresh cloud login is then needed for the command — a property of the WeLock cloud. On a hit in the [local command cache](#-local-offline-unlock), the cloud login (and thus the logout) is skipped.
* **At least 12 s between two unlocks.** The knob stays engaged for 10 s and the lock takes no further command meanwhile; an earlier attempt is rejected with a message.
* **Assumed state:** the lock does not report its state. The cylinder engages the outer knob for 10 s (measured) and then re-locks mechanically on its own. “Lock” in HA only resets the display.
* **Without Bluetooth range** the lock is *unavailable*. The cloud alone cannot unlock.
* All BLE access to one lock is serialised so that battery reads and unlocks do not collide.

### How long is the cylinder free?

On the maintainer's lock the outer knob stays engaged for **10 seconds** after the
unlock command arrives and then re-locks mechanically on its own (the lock reports
no state, so this was measured by trying: the knob still turned at 10 s). That is
why *Show as unlocked for* defaults to 10 s and why the lock takes **no second
command** during that time (see the 12 s minimum between two unlocks above).
*Show as unlocked for* only controls how long Home Assistant *displays*
"unlocked"; it does not change the lock.

Other lock models or firmware may differ. To check yours: unlock through Home
Assistant, start a stopwatch when the door switches to *unlocked*, and try to turn
the cylinder after 5, 10 and 15 s (a fresh unlock for each attempt, at least 12 s
apart). Then set *Show as unlocked for* a little below the point where it stops
working.

The *Unlock history* event and the *Last unlock attempt* sensor record when the
command was written, which helps to compare the timing of several attempts.

---

## 🩺 Troubleshooting

| Message / symptom | Cause & fix |
| :--- | :--- |
| *Slow or failing unlocks* | The lock advertises only about every 3 s, and a weak signal makes Home Assistant wait for more advertisements, so connecting takes 3 to 20 s or more. In tests, an adapter 20 cm from the lock connected in about 7 s on average, at 50 cm with a weak signal it took about 17 s. Move the Bluetooth adapter or an ESPHome Bluetooth proxy as close to the lock as possible (and away from metal and USB 3 ports); see the *Connection quality* sensor. `tools/welock_bench.py` measures this from a PC. |
| *Email address or password is incorrect* | Check the WeLock app credentials. Cross-check with the [tools](#-diagnostic-tools-tools): `tools/run_cloud_login.*`. |
| *No lock with a Bluetooth module was found in this account* | The lock is not set up in the app, or without a BLE module. |
| *The discovered lock does not belong to this WeLock account* | Discovery found a foreign or differently assigned module. Log in with the correct account or start setup manually. |
| *No Bluetooth adapter or proxy reaches the lock* | Move the proxy closer to the door, set `active: true` on the ESPHome proxy, close the app (only one BLE connection at a time). |
| *The lock did not answer the status request* | Wake the lock (touch the knob), check the batteries, retry. |
| Lock permanently *unavailable* | Check the “Bluetooth reachable” binary sensor. HA cannot see the lock; causes as above. |
| *Please wait … s* | The 12-second lock-out between two unlocks is still active. |

**Debug logs** (`configuration.yaml`):
```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```
The **diagnostics** (Device → Download diagnostics) contain neither the account nor the password.

---

## 🔌 Supported devices & functions

| Device | Supported |
| :--- | :--- |
| WeLock smart lock with Bluetooth module (BLE name `WeLock*`) | yes, one entry per lock |
| WeLock locks without a Bluetooth module | no |
| Other lock brands | no |

**Functions:** unlock (BLE, with the command from the WeLock cloud or, optionally, from the local table), display of the
unlocked state for the relock delay, battery level, connection reachability and quality, signal strength, unlock
statistics and history, access log and read-only cloud permissions (services). **Not supported:** locking from Home Assistant (the lock relocks by
itself), changing lock settings, managing users or keys, locks of other makers.

## 🔄 Data updates

Home Assistant does not hold a permanent Bluetooth connection (it would drain the battery). The lock is read on
demand and on a schedule: battery every 24 hours by default and a reachability check every 60 seconds (the latter uses the Bluetooth cache only and creates no radio traffic; see
[Options](#-options)). An unlock connects, reads the lock's challenge, asks the cloud for the command (or uses the
stored one), sends it and disconnects. The WeLock cloud is contacted for unlocking, setup and re-authentication,
and for the optional on-demand access-log and permissions services.

## ⚠️ Known limitations

- The lock state is *assumed*: the lock does not report whether it is open, so the entity shows *unlocked* for the
  configured delay (10 s by default, the time the knob stays engaged) after an unlock and *locked* otherwise.
- Unlocking needs a Bluetooth adapter or ESPHome Bluetooth proxy within a few metres; a weak signal is the usual
  reason for slow unlocks (see [Troubleshooting](#-troubleshooting)).
- Every cloud login ends other sessions of the account (for example the WeLock app).
- Offline unlocking was verified on a single lock (one firmware) and only works for challenge values the integration has learned.
- TOUCAEBL51: setup and battery reading (byte 2 of the 19-byte `55 30` answer) are supported, using no local command cache. Unlock stays disabled fail-closed: no model exposes an experimental unlock opt-in, and the full-frame cloud correlation (`--frame-data`) is a research-tool path, not a live unlock. Unknown status layouts stop before cloud contact or unlock writing. Do not rely on this path for access.

## 🗑️ Removal

**Settings → Devices & Services → WeLock Smart Lock BLE → ⋮ → Delete.** The lock, its entities and the stored
command table of this entry are removed from Home Assistant. Nothing is changed on the lock. Then remove the
integration in HACS if you wish, and change your WeLock password if you shared it while debugging.

---

## 🛡 Privacy & security

* Email and password live only in the Home Assistant config entry. The cloud token is kept in memory only and discarded after every request.
* Logs and error messages contain neither the password nor the token. The diagnostics redact the account and password.
* Cloud communication runs exclusively over HTTPS to `clientapi.welock.com.cn`, without redirects.
* The learned unlock commands (up to 256) are stored in `.storage` and therefore in every Home Assistant backup. Anyone who has them and is within Bluetooth range of the lock can open it: encrypt your backups, and delete the import file `welock-oracle-table.json` after importing it. Details in the [threat model](SECURITY.md#threat-model).
* Please report security issues confidentially, see [SECURITY.md](SECURITY.md).

---

## 🛠 Diagnostic tools (`tools/`)

For analysis and troubleshooting outside Home Assistant:

```bash
pip install -r tools/requirements-ble.txt

./tools/welock_tools.sh                    # Interactive menu (Windows: .\tools\welock_tools.ps1)
./tools/run_ble_scan.sh                    # Scan for BLE devices & locks
./tools/run_ble_battery.sh "AA:BB:CC:..."  # Read battery & challenge
./tools/run_ble_probe.sh --address "AA:BB:..." --connect
./tools/run_cloud_login.sh                 # Check cloud account & devices
./tools/run_command_probe.sh               # Challenge + cloud command, without unlocking
./tools/run_unlock.sh                      # Authorised unlock test
```

Every `.sh` has an identically named `.ps1` for Windows. All parameters, protocol details and workflows are in [**tools/README.md**](tools/README.md).

**Owner analysis for new lock models:** [`tools/welock_owner_analysis.py`](tools/welock_owner_analysis.py) reads your lock and writes one JSON file, which you can send with the issue form. Start with `--explain` to see every step first. Guide: [docs/OWNER_ANALYSIS.md](docs/OWNER_ANALYSIS.md).

**Community reverse-engineering kit:** [`tools/welock_re_kit.py`](tools/welock_re_kit.py) adds a read-only GATT inventory, multiple status layouts, local `--analyze` verdict verification and a redacted result contract — no unlock writes, no cloud unlock requests. See the [playbook](docs/COMMUNITY_RE_PLAYBOOK.md), [strategy and roadmap](docs/COMMUNITY_RE_PLAN.md), [evidence and status ledger](docs/EVIDENCE.md) and [Deutsch](docs/COMMUNITY_RE_PLAYBOOK.de.md).

---

## 🧪 Development & tests

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install pytest aiohttp ruff black
pytest                       # Unit tests; the live test is skipped
ruff check custom_components/ tools/ tests/
black --check custom_components/ tools/ tests/
```

### Optional live smoke test against the real cloud
`tests/test_live_smoke.py` (marker `live`) checks cloud login and the lock list **read-only**, optionally also the HA Bluetooth cache. The unlock and BLE write paths are actively blocked in the test. It **never runs in CI** and only with an explicit opt-in:

```powershell
# Set variables in the current shell only — do not create a .env file!
$env:WELOCK_LIVE_TEST = "1"
$env:WELOCK_USER      = "<account>"
$env:WELOCK_PASSWORD  = Read-Host -MaskAsPlainText "WELOCK password"
# optional: $env:WELOCK_LOCK_ID, $env:WELOCK_HA_BT_CACHE = "<config>\.storage\bluetooth.remote_scanners"
pytest -m live -s
Remove-Item Env:WELOCK_PASSWORD
```

⚠️ The login ends the WeLock app session. Do not use the app during the test. The output contains neither the password nor the token.

Further notes are in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 💡 Lovelace & automation examples

### Tile card
```yaml
type: tile
entity: lock.welock_front_door
name: Front door
features:
  - type: lock-commands
```

### Low-battery warning (< 20 %)
```yaml
alias: "WeLock: battery low"
triggers:
  - trigger: numeric_state
    entity_id: sensor.welock_front_door_battery
    below: 20
actions:
  - action: notify.notify
    data:
      title: "⚠️ WeLock battery almost empty"
      message: "Battery: {{ states('sensor.welock_front_door_battery') }} %. Please replace the AAA batteries."
mode: single
```

### Open the front door with an NFC tag
```yaml
alias: "WeLock: unlock front door via NFC"
triggers:
  - trigger: tag
    tag_id: front-door-nfc
actions:
  - action: lock.unlock
    target:
      entity_id: lock.welock_front_door
mode: single
```

> Every unlock logs the WeLock app out, and there are at least 12 s between two unlocks.

---

## 🌍 Languages

Setup, options and entities are localised: 🇩🇪 Deutsch · 🇬🇧 English · 🇪🇸 Español · 🇫🇷 Français.

The project documentation is available in **[English](README.md)**, **[Deutsch](README.de.md)**, **[Français](README.fr.md)** and **[Español](README.es.md)**.
Technical notes: [architecture (EN)](docs/ARCHITECTURE.md) · [Architektur (DE)](docs/ARCHITECTURE.de.md) ·
[API (EN)](docs/API.md) · [API (DE)](docs/API.de.md) ·
[OpenAPI vs. username/password (EN)](docs/OPENAPI_VS_USERNAME_PASSWORD.md) · [OpenAPI vs. Benutzername/Passwort (DE)](docs/OPENAPI_VS_USERNAME_PASSWORD.de.md) ·
[operations (EN)](docs/OPERATIONS.md) · [Betrieb (DE)](docs/OPERATIONS.de.md) ·
[protocol (EN)](docs/PROTOCOL.md) · [Protokoll (DE)](docs/PROTOCOL.de.md) ·
[evidence ledger (EN)](docs/EVIDENCE.md) · [Evidenzregister (DE)](docs/EVIDENCE.de.md) ·
[engineering (EN)](docs/ENGINEERING.md) · [Technik (DE)](docs/ENGINEERING.de.md) ·
[changelog (EN)](CHANGELOG.md) · [Changelog (DE)](CHANGELOG.de.md).

## Documentation and community

- [Documentation index](docs/README.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [Support](SUPPORT.md)
- [Changelog](CHANGELOG.md)

---

## 🏗 Repository architecture

```text
welock-bluetooth/
├── custom_components/welock_ble/      # Home Assistant HACS integration
│   ├── __init__.py                # Setup/unload
│   ├── manifest.json              # Manifest incl. Bluetooth matcher "WeLock*"
│   ├── config_flow.py             # Setup: discovery → login → select → BLE check; reauth; options
│   ├── api.py                     # WeLock cloud client (login, device list, unlock command)
│   ├── ble.py                     # BLE transport over HA Bluetooth (challenge, write command)
│   ├── protocol.py                # Nordic UART UUIDs, status/command formats (no I/O)
│   ├── coordinator.py             # Reachability, RSSI, battery; serialises BLE access
│   ├── entity.py                  # Shared device info
│   ├── lock.py                    # Lock entity (assumed state, auto-relock display)
│   ├── sensor.py                  # Battery, signal strength
│   ├── binary_sensor.py           # Bluetooth reachable
│   ├── diagnostics.py             # Diagnostics (redacted)
│   ├── cache.py                   # Verified-model command cache
│   ├── stats.py                   # Unlock statistics and history
│   ├── health.py / issues.py      # Connection quality and repair issues
│   ├── strings.json               # Base strings (EN)
│   └── translations/              # de, en, es, fr
├── docs/                          # Architecture, API, operations, protocol and engineering (EN/DE)
├── tools/                         # BLE & cloud diagnostic tools (see tools/README.md)
├── tests/                         # Unit tests + optional live smoke test (marker "live")
├── src/, index.html, package.json # Companion web app (AI Studio)
├── hacs.json · info.md            # HACS metadata & store description
├── CHANGELOG.md · CHANGELOG.de.md · CONTRIBUTING.md · SECURITY.md
└── LICENSE                        # MIT
```

---

## 🗺️ Roadmap & ideas

Planned and under consideration — **give a 👍 to what matters to you**, and bring your own ideas:

- 🔜 Optional automatic access-log refresh after each unlock
- 💡 Connect ahead when you arrive (shorter wait for an unlock)
- 💡 Guide for a Bluetooth proxy next to the door
- ✅ Offline unlock verified on a real lock (2.3.0)

➡️ All ideas & voting: **[Discussions → Ideas](https://github.com/Ebenhoeh80/welock-bluetooth/discussions/categories/ideas)**

---

## 📄 License

MIT © 2026 Daniel Ebenhöh — see [LICENSE](LICENSE).

---

## ❤️ Support this project

<div align="center">

**I build and maintain this integration in my free time, and cover the running costs — my time, electricity, and the development tools and IT equipment I use — out of my own pocket.**

If it saves you time or trouble, a small voluntary tip helps keep the project going. Every contribution, however small, is hugely appreciated. Thank you! 🙏

Sponsoring is voluntary and does not buy support, features or response times.

  <img src="https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="GitHub Sponsors" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Donate%20via%20PayPal-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Donate via PayPal" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>
