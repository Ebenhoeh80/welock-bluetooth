# Owner analysis: help add support for your lock

German version: [OWNER_ANALYSIS.de.md](OWNER_ANALYSIS.de.md).

If you own a WeLock lock that this integration does not fully support yet, this script can help.
It reads your lock and writes one JSON file. You send that file to the maintainer with the issue
form below, and the maintainer uses it to work out the lock's layout.

> **Full community reverse-engineering kit:** for GATT inventory, multiple status layouts,
> local verdict verification and a structured result contract, see
> [COMMUNITY_RE_PLAYBOOK.md](COMMUNITY_RE_PLAYBOOK.md) and
> [COMMUNITY_RE_PLAN.md](COMMUNITY_RE_PLAN.md) (Deutsch:
> [Anleitung](COMMUNITY_RE_PLAYBOOK.de.md), [Plan](COMMUNITY_RE_PLAN.de.md)).
> This minimal 5-frame path remains supported.

> **Warning: the issue you open is public.** Everything in it, including the JSON file, is visible
> to everyone. Only send the file from your own lock, and only after you have read all of it.

## What you need

- A computer with Bluetooth and **Python 3.10 or newer**.
- The lock in Bluetooth range, and your WeLock account (the same e-mail and password as the app).
- Three files, saved together in one folder. Download them from this exact version of the
  repository (commit `f51f18a`), so you always get the same files. Save each link with your browser
  (right-click, "Save link as"):
  - [welock_owner_analysis.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_owner_analysis.py)
  - [welock_cloud_login.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_cloud_login.py)
  - [welock_protocol.py](https://raw.githubusercontent.com/Ebenhoeh80/welock-bluetooth/f51f18a266e85f1b09ed9639bd2e591ebbcc8e0e/tools/welock_protocol.py)

## Step 0: try the plan first (safe)

```
python welock_owner_analysis.py --explain
```

This only shows the seven steps. It does not use the internet, Bluetooth, your password or the
disk.

## Step 1: install the one extra package (once)

The script needs the package `bleak` for Bluetooth. If it is missing, the script tells you the exact
command. Run it in a terminal:

- **Windows (PowerShell or Windows Terminal):** `py -m pip install --user bleak`
- **macOS or Linux:** `python3 -m pip install --user bleak`

If your system refuses ("externally-managed-environment"), create a small environment once:
`python3 -m venv ~/welock-venv`, then `~/welock-venv/bin/python -m pip install bleak`, and start the
script with `~/welock-venv/bin/python` instead of `python3`.

## Step 2: run it

Open a terminal window in the folder with the three files, then run:

- **Windows:** `py welock_owner_analysis.py --account you@example.com`
- **macOS / Linux:** `python3 welock_owner_analysis.py --account you@example.com`

Start it from a real terminal window. It does not work from a pipe or an IDE run button.

## What you will see

The script announces every step with a line like `Step 3/7: ...` before it does anything with an
effect:

1. **Disclaimer.** Read it. Type exactly `I UNDERSTAND AND ACCEPT` to continue. Any other answer
   stops the script, and nothing happens.
2. **Cloud login.** Enter your WeLock password when asked (hidden input: nothing is shown while you
   type). This may end your WeLock app session. Sign in to the app again afterwards.
3. **Search.** The script listens for WeLock devices nearby for about 15 seconds. It connects to none
   at this point.
4. **Status requests.** It asks your lock for its status 5 times. This is a read-only question. It
   does not open the lock.
5. **Preview.** It shows the model, the battery level in percent, how many answers came back and
   where the file would go. The raw data is not printed.
6. **Your decision.** Type `yes` to save the file. Anything else saves nothing.
7. **Optional.** You can open the saved file in a text editor right away.

If the script stops at any point, nothing is saved unless you already confirmed step 6.

## How to send the file

1. Open a new issue with the **Owner Analysis** form:
   `https://github.com/Ebenhoeh80/welock-bluetooth/issues/new?template=owner-analysis.yml`
2. Copy the full content of the `welock-analysis-*.json` file.
3. Paste it into the code block in the form, replacing the placeholder text.
4. Optionally enter the lock model and a firmware hint.
5. Read the warning again and tick all four confirmation boxes. The form needs all of them.
6. Click **Submit new issue**. The issue is public.
7. Delete the file from your computer afterwards.

Do not paste the terminal output, screenshots of the app or the cloud, or any Bluetooth address.
The line `Saved: C:\Users\...` in the terminal shows your Windows user name, so leave it out.

## What the file contains

- The cloud model name, for example `TOUCAEBL51`.
- The battery level in percent, as the cloud reports it.
- The raw status answers of the lock (hex, with their length).

## What the file does not contain

- Your account, password, device number, Bluetooth address or lock name.
- Any unlock command.

Before saving, the script checks the content for such data and refuses to save if it finds any.
That check is not a guarantee, so read the file yourself.

## When something goes wrong

- *Missing software: bleak:* run the command shown in the message once, then start the script again.
- *Login failed:* check the e-mail and password in the WeLock app.
- *None of your locks was found nearby:* stand next to the lock, turn on Bluetooth, close the WeLock
  app on the phone (it may hold the connection), then try again.
- *More than one of your locks is nearby:* move so that only the lock you want is close.
- *Not saved:* the check found data that must not leave your computer, or you did not confirm.
