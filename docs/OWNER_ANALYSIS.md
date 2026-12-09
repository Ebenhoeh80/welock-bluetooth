# Owner analysis: help add support for your lock

German version: [OWNER_ANALYSIS.de.md](OWNER_ANALYSIS.de.md).

If you own a WeLock lock that this integration does not fully support yet, this script can help.
It reads your lock and writes one JSON file. You send that file to the maintainer with the issue
form below, and the maintainer uses it to work out the lock's layout.

> **Warning: the issue you open is public.** Everything in it, including the JSON file, is visible
> to everyone. Only send the file from your own lock, and only after you have read all of it.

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

3. Read the disclaimer. Type exactly `I UNDERSTAND AND ACCEPT` to continue; any other answer
   cancels. Then enter your WeLock password when asked (hidden input). The script needs an
   interactive terminal; it does not run from a pipe or in the background.
4. The script finds your lock by Bluetooth, reads the status a few times and writes a file named
   `welock-analysis-<MODEL>-<time>.json`.
5. Open the file in a text editor and read all of it.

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
The line `Written: C:\Users\...` in the terminal shows your Windows user name, so leave it out.

## What the file contains

- The cloud model name, for example `TOUCAEBL51`.
- The battery level in percent, as the cloud reports it.
- The raw status answers of the lock (hex, with their length).

## What the file does not contain

- Your account, password, device number, Bluetooth address or lock name.
- Any unlock command.

Before writing, the script checks the content for such data and refuses to write if it finds any.
That check is not a guarantee, so read the file yourself.

## Troubleshooting

- *The lock was not found:* move closer and try again. Other Bluetooth clients (such as the app)
  can block the lock.
- *Could not match exactly one lock:* the script only uses a lock that your account lists and that
  is nearby. If you have several, try them one at a time.
- *Not written:* the check found data that must not leave your computer. Nothing was saved.
