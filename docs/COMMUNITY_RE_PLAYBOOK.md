# Community reverse-engineering playbook (for lock owners)

German version: [COMMUNITY_RE_PLAYBOOK.de.md](COMMUNITY_RE_PLAYBOOK.de.md).
Strategy and roadmap: [COMMUNITY_RE_PLAN.md](COMMUNITY_RE_PLAN.md).
The older minimal 5-frame path remains available in [OWNER_ANALYSIS.md](OWNER_ANALYSIS.md).

> **Public warning:** a GitHub issue is public and may stay visible even if deleted later. Only
> use your own lock and your own account. Read the entire result file before pasting it.
> Never post passwords, access tokens, account or device numbers, Bluetooth addresses, raw HCI
> logs, unlock commands or challenge payloads.

## What this kit does — and does not do

It performs **read-only** analysis on your own lock:

1. One read-only cloud login to get your model name and cloud battery level (the password is
   entered hidden and never stored; the login may end your WeLock app session).
2. A passive Bluetooth scan to match **one** of your account's locks nearby.
3. GATT service/characteristic discovery (UUIDs and properties only, no descriptor values).
4. Up to 20 read-only `55 30` status requests and optionally up to 10 `55 44` status requests.
   These are the same status queries the integration already uses to read battery/challenge; they
   **do not unlock** the lock.
5. Redaction, shape clustering (schema 3 keeps privacy-safe constant/varying byte positions,
   header matches and the capture outcome for unknown layouts), local verdict recomputation and
   one local JSON file that you decide whether to save.

It **never** sends an unlock command, never calls a cloud unlock endpoint, never writes a lock
setting and never publishes anything by itself. The verdict certifies a *status/battery layout*
only; it never certifies unlock or challenge semantics.

## Step 1 — Prepare (once)

- A computer with Bluetooth and **Python 3.10+**, plus the `bleak` package.
- Your own WeLock account credentials and physical access to your own lock.
- Close the WeLock app on your phone if it holds the BLE connection; stand within ~1 m.
- Use one consistent revision of these six files from the repository (do not mix revisions):
  - `tools/welock_re_kit.py`
  - `tools/welock_re_contract.py`
  - `tools/welock_owner_analysis.py`
  - `tools/welock_protocol.py`
  - `tools/welock_cloud_login.py`
  - `tools/welock_analysis_inbox.py` (only needed for `--analyze` / the maintainer check)

Install the one extra package in a terminal:

- Windows: `py -m pip install --user bleak`
- macOS / Linux: `python3 -m pip install --user bleak`

If the system refuses installation, create a virtual environment (`python3 -m venv ~/welock-venv`,
then `~/welock-venv/bin/python -m pip install bleak`) and use that interpreter for all commands.

## Step 2 — Check the plan without any network or Bluetooth

```
python welock_re_kit.py --explain
```

This prints the eight steps and exits. Nothing else happens.

## Step 3 — Run the read-only capture

Start from a real terminal window (not an IDE run button or pipe):

```
python welock_re_kit.py --account you@example.com --count 8
```

Optional: include the app-derived `55 44` status query (still read-only, no unlock):

```
python welock_re_kit.py --account you@example.com --count 8 --status-44 4
```

The script announces every step, then shows the exact disclaimer. Type exactly
`I UNDERSTAND AND ACCEPT` (case-sensitive). Anything else cancels before any network or
Bluetooth request. At the end it prints a preview **without raw frames** and asks for a separate
`yes` before writing the local file. Say `no` if you do not want to save.

If more than one of your locks is nearby, move so only the target lock is in range and retry.
If no answer arrives, stand closer, close the app and retry with `--count 10`. If a later BLE write or
GATT cleanup fails, the kit preserves already collected notifications, records the capture outcome
(`completed`, `stop_reason`, stopped request/step, notification-stop error), shows the partial
preview and allows the redacted result to be saved and submitted as `NEEDS_MORE_DATA` or another
recomputed verdict. Schema 3 result files record unknown layouts as length, header match and
constant/varying positions only - never raw bytes. Result files from older schema 2 kit revisions
remain readable by `--analyze` and the maintainer inbox.

## Step 4 — Verify the result locally (offline)

```
python welock_re_kit.py --analyze welock-re-result-MODEL-....json
```

This checks the schema, recomputes the verdict, prints the redacted summary, the capture state
and the next action. **Do not edit the JSON to change the verdict** — the validator recomputes it
and rejects forged claims.

Possible verdicts:

| Verdict | Meaning | What to do |
|---|---|---|
| `READY_FOR_STATUS_SUPPORT` | Standard NUS UUIDs, consistent 4-byte `55 30` status layout, battery byte matches the cloud value | Open the `Community reverse-engineering result` issue, paste the single JSON block, add model/firmware if known |
| `EXPERIMENTAL_19B_FALLBACK` | 19-byte `55 30` status layout with matching battery byte; unlock remains fail-closed | Same issue; state clearly that you did **not** test unlock |
| `NEEDS_MORE_DATA` | No usable frames, unknown layouts, interrupted capture, mismatched battery or nonstandard GATT | Same issue; include the redacted `--analyze` output (capture state, open points such as `unknown_frame_shapes` or `capture_interrupted`) and any non-sensitive model/firmware hint — do **not** send raw unknown frames |

## Step 5 — Submit safely

Use the `Community reverse-engineering result` issue form (label `owner-analysis`). Paste the
**full** JSON content into the single `json` code block, confirm all four checkboxes and remove
the local file after sharing.

Never add:
- e-mail, account name, device number, device name, Bluetooth/MAC address;
- `U1...` commands, cloud tokens, passwords, raw HCI snoops or challenge/response captures;
- photos or screenshots that show identifiers (blacken them first).

The maintainer checks incoming issues with `python tools/welock_analysis_inbox.py`, which only
uses `gh api -X GET` and prints field names and verdicts — never frame bytes or secrets.

## Step 6 — How to submit unlock-evidence details

For a separate mechanical unlock verification, use the `Verified unlock evidence` issue form.
Submit only field types and safe ACK metadata:

- repeated challenge field: `u8`, `u16le`, `u16be`, `full_frame` or `unknown`;
- write transport: `ble`, `app` or `cloud_ble`;
- safe ACK family: `55 31`, `55 39`, `55 30`, `unmapped` or `none`;
- independent mechanical readback: `confirmed`, `unconfirmed`, `unknown` or `failed`.

Never submit raw unlock/challenge payloads, HCI dumps, tokens, MAC/Bluetooth addresses or
account/device IDs. ACK or status evidence alone does not confirm a mechanical unlock.
The maintainer keeps the model fail-closed until challenge, ACK and independent readback agree.

## Step 7 — What happens next

The maintainer reproduces the verdict from the redacted observations. Only after that, an
additive status/battery mapping and a regression test may enter the integration. A status result
is **never** treated as proof of unlock support; unlocking requires separate paired official-app
and hardware evidence plus a mechanical check, and remains fail-closed until then.

## Troubleshooting

| Symptom | Safe action |
|---|---|
| `Missing software: bleak` | Install `bleak` as in Step 1 and retry |
| `None of your locks was found nearby` / `No lock of your account was found nearby` | Stand next to the lock, enable Bluetooth, close the WeLock app, retry |
| `More than one of your locks is nearby` | Move away from other locks and retry |
| `no answer in time` | Stand closer, retry with `--count 10`; still no answer → submit `NEEDS_MORE_DATA` |
| `no answer in time or write was interrupted` | The kit preserves earlier notifications, records the capture interruption and saves a partial result only after a separate yes. Submit the recomputed verdict; do not infer unlock semantics. |
| `Refused: secret suspicion` or `Not saved: the content contains ...` | Do **not** remove the check; inspect which value triggered it on your own computer, remove it only if it is truly your own identifier, and re-run |
| `Contract failure (...)` | Re-run the capture with an unmodified script; do not hand-edit the JSON |

## Related tools (not required for this kit)

`tools/README.md` documents the full legacy suite (scan, GATT probe, battery read, cloud audit,
bench). Tools such as `welock_unlock.py`, `welock_challenge_probe.py`,
`welock_offline_experiment.py` and `welock_offline_oracle.py` can send unlock writes or many
cloud unlock-command requests — **do not use them for a community result**.
