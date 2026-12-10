# How the integration talks to the lock

German version: [PROTOCOL.de.md](PROTOCOL.de.md).

A short description of what this integration does, written for users who want to
understand it. It is not a specification of the vendor's protocol and it covers
only what this integration needs.

This integration is not affiliated with or endorsed by the manufacturer of the
lock. It works with a lock you own and your own WeLock account.

## Bluetooth exchange

The lock exposes a Nordic UART service:

| Role | UUID |
| :--- | :--- |
| Service | `6e400001-b5a3-f393-e0a9-e50e24dcca9e` |
| Write (to the lock) | `6e400002-b5a3-f393-e0a9-e50e24dcca9e` |
| Notify (from the lock) | `6e400003-b5a3-f393-e0a9-e50e24dcca9e` |

An unlock takes these steps over one Bluetooth connection:

1. Home Assistant connects to the lock through any adapter or ESPHome Bluetooth
   proxy it has in range and subscribes to the notify characteristic.
2. It writes a 15-byte **status request** (`55 30` followed by zeros). The lock
   answers with four bytes: `55 30`, a one-byte **challenge value** (called
   `randomFactor`), and the **battery level**.
3. It obtains the matching **unlock command** (15 bytes starting with `U1` on the verified
   models, see below) and writes it once to the lock. See below for where the command comes from.
4. The lock usually answers with a notification, which counts as a confirmation.
   A missing answer is not an error in itself (the command may still have worked).
5. The connection is closed.

The status request alone does **not** unlock; it is also used to read the battery.

Some locks answer the status request with 19 bytes that also start with `55 30`
(seen on toucaebl51, see [issue #34](https://github.com/Ebenhoeh80/welock-bluetooth/issues/34)).
Byte 2 of that answer carries the battery level, but it holds no challenge value. For these locks
the integration does what the WeLock app does: after the battery answer it writes a second,
30-byte **status/challenge request** (`55 44` followed by zeros) and reads the challenge value,
the battery level and the whole answer frame from the reply. For reply types `0x11` to `0x14` the
challenge is at byte 6, the battery at byte 8, and the frame is sent to the cloud as
`randomFactorData`. This layout comes from the analysis of app version 4.5.8 and is not confirmed
on hardware yet, so an unlock may still fail; the battery sensor keeps using byte 2 of the
`55 30` answer. The local command table is hidden for these locks because the challenge layout is
not proven to fit the 256-command assumption.

## Where the unlock command comes from

- **Cloud (default):** the integration logs in to your WeLock account and asks the
  cloud's unlock endpoint (`/Command/UnLock`) for a command, passing the device
  number, the device name, the challenge value and the battery level (and, on the
  app path, the whole status frame as `randomFactorData`). A cloud login ends other
  sessions of the same account, so the WeLock app is logged out.
- **Local command table (optional, learned, verified on a single lock):** on the verified models
  the command depends only on the one-byte challenge value, so there are at most 256 different
  commands. With
  the *Offline unlock* switch on, commands returned by the cloud are stored and a
  stored command for the current challenge value is used without a cloud request;
  a table can also be imported explicitly. With the switch off, nothing is learned
  or stored. If writing a stored command fails, it is dropped from the table and
  the next attempt asks the cloud again.

## Timing

- Connecting is the slow part: the lock advertises only about every 3 s, and a weak
  signal makes Home Assistant wait for more advertisements. A Bluetooth adapter or
  proxy within about 20 cm of the lock connected in about 7 s on average in tests;
  at 50 cm with a weak signal it took about 17 s.
- After a successful unlock the outer knob stays engaged for about 10 s and the
  lock takes no further command meanwhile, so the integration waits at least 12 s
  between two unlocks.
- Status and command exchange take well under a second once connected.

## What is stored

Account data, the stored command table and unlock statistics stay in Home Assistant
(config entry and `.storage`). Diagnostics downloads redact the account, the
Bluetooth address and the device number, and contain only the *number* of stored
commands, never the commands themselves.
