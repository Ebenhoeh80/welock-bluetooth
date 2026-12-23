#!/usr/bin/env bash
set -euo pipefail

# Runs read-only WeLock diagnostics and writes files for GitHub issue upload.
# Safe wrapper for affected users. It does NOT unlock the lock.

usage() {
  cat <<'USAGE'
Usage:
  ./tools/run_welock_diag.sh --address AA:BB:CC:DD:EE:FF [--include-app-status] [--include-raw-frames] [--collect-ha-log --ha-log /config/home-assistant.log] [--probe --capture frame1.hex|u1-1.hex --capture frame2.hex|u1-2.hex --number 4XXXX --name BLE-NAME --account user@example.com]

Notes:
- No unlock command is sent.
- Probe is read-only and asks the WeLock cloud for command candidates; it prints only the matching field name.
- Review generated files before uploading. Do not upload MACs/tokens/passwords/unlock payloads.
USAGE
}

ADDRESS=""
OUT_DIR="./diagnostics"
INCLUDE_APP_STATUS=0
INCLUDE_RAW_FRAMES=0
COLLECT_HA_LOG=0
HA_LOG="/config/home-assistant.log"
RUN_PROBE=0
NUMBER=""
NAME=""
ACCOUNT=""
YES=0
CAPTURES=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --address) ADDRESS="$2"; shift 2;;
    --out-dir) OUT_DIR="$2"; shift 2;;
    --include-app-status) INCLUDE_APP_STATUS=1; shift;;
    --include-raw-frames) INCLUDE_RAW_FRAMES=1; shift;;
    --collect-ha-log) COLLECT_HA_LOG=1; shift;;
    --ha-log) HA_LOG="$2"; shift 2;;
    --probe) RUN_PROBE=1; shift;;
    --capture) CAPTURES+=("$2"); shift 2;;
    --number) NUMBER="$2"; shift 2;;
    --name) NAME="$2"; shift 2;;
    --account|--username) ACCOUNT="$2"; shift 2;;
    --yes) YES=1; shift;;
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
if [[ $INCLUDE_RAW_FRAMES -eq 1 ]]; then cmd+=(--include-raw-frames); fi
"${cmd[@]}"

if [[ $COLLECT_HA_LOG -eq 1 ]]; then
  echo "Collecting redacted HA logs..."
  ./tools/collect_ha_welock_logs.sh "$HA_LOG" "$OUT_DIR"
fi

if [[ $RUN_PROBE -eq 1 ]]; then
  if [[ ${#CAPTURES[@]} -eq 0 || -z "$NUMBER" || -z "$NAME" ]]; then
    echo "Probe skipped: requires --capture FRAME|U1, --number and --name (password prompted interactively)."
  else
    probe_out="$OUT_DIR/welock-probe-$stamp.txt"
    echo "Running read-only TOUCAEBL51 cloud probe (no unlock)..."
    probe_cmd=(python3 tools/welock_challenge_probe.py --frame-data --number "$NUMBER" --name "$NAME")
    for pair in "${CAPTURES[@]}"; do probe_cmd+=(--capture "$pair"); done
    if [[ -n "$ACCOUNT" ]]; then probe_cmd+=(--account "$ACCOUNT"); fi
    if [[ $YES -eq 1 ]]; then probe_cmd+=(--yes); fi
    "${probe_cmd[@]}" | tee "$probe_out"
    echo "Wrote probe output: $probe_out"
  fi
fi

echo
echo "Done. Review files in $OUT_DIR before uploading."
echo "Do NOT upload files containing MAC addresses, tokens, passwords, or unlock payloads."
