# Owner analysis: help add support for your lock

German version: [OWNER_ANALYSIS.de.md](OWNER_ANALYSIS.de.md).

If you own a WeLock lock that this integration does not fully support yet, this script can help.
It reads your lock and writes one JSON file. You can send that file to the maintainer, who uses it
to work out the lock's layout.

## What you need

- A computer with Bluetooth, Python 3.10 or newer, and `pip install bleak`.
- The lock in Bluetooth range, and your WeLock account (the same e-mail and password as the app).

## Steps

1. Download `tools/welock_owner_analysis.py` and `tools/welock_cloud_login.py` from the repository
   into one folder.
2. Stand next to the lock and run:

   ```
   python welock_owner_analysis.py --account you@example.com
   ```

3. Type `YES` when asked. Enter your WeLock password when asked (hidden input).
4. The script finds your lock by Bluetooth, reads the status a few times and writes a file named
   `welock-analysis-<MODEL>-<time>.json`.
5. Open the file and read all of it. Then send it to the maintainer.
6. Delete the file after sharing.

## What the script does, and what it never does

- It logs in to the WeLock cloud once. The cloud usually allows one active login per account, so
  your WeLock app session may end. Sign in to the app again afterwards.
- It sends only the read-only status request to your lock. It never sends an unlock command, and
  it never writes anything else to the lock.
- It only talks to the lock that matches one lock of your account.
- Your password is not stored. It is not written to the file.

## What the file contains

- The cloud model name, for example `TOUCAEBL51`.
- The battery level in percent, as the cloud reports it.
- The raw status answers of the lock (hex, with their length).

## What the file does not contain

- Your account, password, device number, Bluetooth address or lock name.
- Any unlock command.

Before writing, the script checks the content for such data and refuses to write if it finds any.
That check is not a guarantee, so read the file yourself.

## Optional: the matching field

If you also exported a Bluetooth snoop log of one official unlock, you can add the probe with
`--probe-frame` and `--probe-command`. Extract the two hex values from the log yourself, as described
in [`welock_challenge_probe.py`](../tools/welock_challenge_probe.py). The matching field name is
computed on your computer. Only its name ends up in the file. Keep the log and the two hex files
private, and delete them afterwards.

## Troubleshooting

- *The lock was not found:* move closer and try again. Other Bluetooth clients (such as the app)
  can block the lock.
- *Could not match exactly one lock:* the script only uses a lock that your account lists and that
  is nearby. If you have several, try them one at a time.
- *Not written:* the check found data that must not leave your computer. Nothing was saved.
