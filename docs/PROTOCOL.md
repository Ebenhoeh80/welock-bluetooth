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
Byte 2 of that answer carries the battery level, but it holds no independently decoded challenge
value. App 4.5.8 stores the whole 19-byte frame as `randomFactorData` and sends the battery from
byte 2 to the unlock cloud request. The integration uses this layout only for read-only setup
and battery reading (byte 2). Unlock remains disabled fail-closed; no current model exposes an
experimental opt-in, and no local challenge field is inferred.

**Hardware observation (owner, 10 Dec 2026):** three read-only runs returned 5-byte notifications
with the 5-byte shape `55 44 00 <varying byte> <varying byte>`. Earlier observations ended in `5E`,
while a later independent run reported a different final byte. These are not among the app-derived
types and are shorter than the parser's 9-byte minimum. The integration now recognizes this shape
explicitly, reports it as an unknown status reply, and stops before a cloud request or unlock write.
It is no longer reported as a timeout with no notification. The meaning of the five bytes is
unknown. A GATT write with response only acknowledges the write at the transport layer; it does
not establish that the lock processed the request as a challenge query. The 19-byte path remains
fail-closed for unlock until hardware correlation establishes the missing semantics; full-frame
cloud probing is a separate research-tool path, not a live integration unlock.

**Owner report (issue #58):** a SBR00PRO09 answers the read-only `55 30` request with a 5-byte
frame instead of the 4-byte layout. Its byte fields are unknown. The integration recognises the
`55 30` header and the 5-byte length as an undecoded status answer: setup and read-only checks
complete without guessing a battery or challenge position, and unlock or any cloud payload from
this frame stays fail-closed. Unlock remains unavailable because no challenge value is decoded.

The battery sensor continues to use byte 2 of the `55 30` answer, and the local command table stays
hidden because the challenge layout is not proven to fit the 256-command assumption.

## Observed command families and known unknowns

Static app and runtime evidence separates the operations below, but it does not establish every
payload or model-specific opcode:

| Operation family | Observation | Evidence level |
|---|---|---|
| Status/battery (`55 30`) | 15-byte request and 4-byte, 5-byte (SBR00PRO09, #58), 19-byte or other notification lengths | hardware-observed for several app/lock families; model layout still required |
| 19-byte extended status (`55 30`) | battery from byte 2; full-frame cloud correlation only in research tools | read-only setup/battery confirmed for TOUCAEBL51; unlock fail-closed and not hardware-confirmed |
| Status app variant (`55 44`) | 30-byte app-derived status request; short unknown notifications have been observed | app-derived; not used as the primary TOUCAEBL51 unlock mapping |
| Unlock command | cloud response beginning with `U1` on verified 4-byte models | hardware-verified on the direct-BLE reference model |
| App/raw unlock write | app response or capture may yield more than 15 bytes | not reconstructed as a public, safe format |
| `55 31` reply family | 5-byte notifications such as `55 31 01 ...` have been observed after official-app sequences | owner-observed confirmation/status family; no public lock/unlock mapping |
| Reset, activation and lock-delay operations | names exist in app/cloud code | not implemented or confirmed by this integration |

The integration does not expose a separate lock command. The `lock` entity only represents the
assumed unlocked display state and does not send a manufacturer-documented lock payload.

Do not treat a matching-looking opcode, a repeated frame or a 5-byte notification as an unlock or
lock command without a paired, model-specific hardware capture and a successful mechanical check.

## Where the unlock command comes from

- **Cloud (default):** the integration logs in to your WeLock account and asks the
  cloud's unlock endpoint (`/Command/UnLock`) for a command, passing the device
  number, the device name, the challenge value and the battery level (the internal
  app-derived path can also pass a whole status frame as `randomFactorData`, but no
  current model enables an unlock through it). A cloud login ends other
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
