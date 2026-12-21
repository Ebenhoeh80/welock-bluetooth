#!/usr/bin/env bash
set -euo pipefail

# Runs read-only WeLock diagnostics and writes files for GitHub issue upload.
# Safe wrapper for affected users. It does NOT unlock the lock.

usage() {
  cat <<'USAGE'
Usage:
  ./tools/run_welock_diag.sh --address AA:BB:CC:DD:EE:FF [--include-app-status] [--collect-ha-log --ha-log /config/home-assistant.log] [--probe --device-number 4XXXX --frame-data 5530... --username user@example.com]

Notes:
- No unlock command is sent.
- Probe is read-only and asks the WeLock cloud for command candidates; it prints only the matching field name.
- Review generated files before uploading. Do not upload MACs/tokens/passwords/unlock payloads.
USAGE
}

ADDRESS=""
OUT_DIR="./diagnostics"
INCLUDE_APP_STATUS=0
COLLECT_HA_LOG=0
HA_LOG="/config/home-assistant.log"
RUN_PROBE=0
DEVICE_NUMBER=""
FRAME_DATA=""
USERNAME=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --address) ADDRESS="$2"; shift 2;;
    --out-dir) OUT_DIR="$2"; shift 2;;
    --include-app-status) INCLUDE_APP_STATUS=1; shift;;
    --collect-ha-log) COLLECT_HA_LOG=1; shift;;
    --ha-log) HA_LOG="$2"; shift 2;;
    --probe) RUN_PROBE=1; shift;;
    --device-number) DEVICE_NUMBER="$2"; shift 2;;
    --frame-data) FRAME_DATA="$2"; shift 2;;
    --username) USERNAME="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2;;
  esac
done

if [[ -z "$ADDRESS" ]]; then
  echo "--address is required" >&2
  usage
  exit 2
fi

mkdir -p "$OUT_DIR"
stamp="$(date +%Y%m%d-%H%M%S)"
diag_out="$OUT_DIR/welock-diag-$stamp.json"

echo "Running read-only BLE diagnostic bundle (no unlock)..."
cmd=(python3 tools/welock_diag_bundle.py "$ADDRESS" --out "$diag_out")
if [[ $INCLUDE_APP_STATUS -eq 1 ]]; then cmd+=(--include-app-status); fi
"${cmd[@]}"

if [[ $COLLECT_HA_LOG -eq 1 ]]; then
  echo "Collecting redacted HA logs..."
  ./tools/collect_ha_welock_logs.sh "$HA_LOG" "$OUT_DIR"
fi

if [[ $RUN_PROBE -eq 1 ]]; then
  if [[ -z "$DEVICE_NUMBER" || -z "$FRAME_DATA" || -z "$USERNAME" ]]; then
    echo "Probe skipped: requires --device-number --frame-data --username (password prompted by probe)."
  else
    probe_out="$OUT_DIR/welock-probe-$stamp.txt"
    echo "Running read-only TOUCAEBL51 cloud probe (no unlock)..."
    python3 tools/welock_challenge_probe.py --device-number "$DEVICE_NUMBER" --frame-data "$FRAME_DATA" --username "$USERNAME" --verbose | tee "$probe_out"
    echo "Wrote probe output: $probe_out"
  fi
fi

echo
echo "Done. Review files in $OUT_DIR before uploading."
echo "Do NOT upload files containing MAC addresses, tokens, passwords, or unlock payloads."