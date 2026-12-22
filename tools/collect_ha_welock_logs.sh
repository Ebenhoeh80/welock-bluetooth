#!/usr/bin/env bash
set -euo pipefail

# Collects redacted Home Assistant logs for the WeLock integration.
# Read-only helper for issue reports. No unlock commands are sent.

LOG_PATH="${1:-/config/home-assistant.log}"
OUT_DIR="${2:-./diagnostics}"
MAX_LINES="${MAX_LINES:-4000}"

if [[ ! -f "$LOG_PATH" ]]; then
  echo "Log file not found: $LOG_PATH" >&2
  exit 2
fi

mkdir -p "$OUT_DIR"
stamp="$(date +%Y%m%d-%H%M%S)"
out="$OUT_DIR/welock-ha-log-$stamp.txt"

{
  echo "# WeLock HA log bundle (redacted)"
  echo "created_local=$(date -Iseconds)"
  echo "source_log=$LOG_PATH"
  echo "note=No unlock command sent. Review before upload; remove anything you consider private."
  echo
  grep -Ei 'welock|welock_ble|BleakGATT|Unlikely Error|\bGATT\b' "$LOG_PATH" | tail -n "$MAX_LINES" \
    | sed -E 's/([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})/XX:XX:XX:XX:XX:XX/g' \
    | sed -E 's/([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})/\1***@\2/g' \
    | sed -E 's/(password|token|access_token|refresh_token|authorization|api_key|secret)([\"'\''[:space:]:=]+)([^\"'\''[:space:],}]+)/\1\2REDACTED/Ig' \
    | sed -E 's/\b[0-9A-Fa-f]{32,}\b/REDACTED_HEX/g' \
    || echo "No matching welock/GATT lines found. Enable debug logging for custom_components.welock_ble and retry."
} > "$out"

echo "Wrote redacted log bundle: $out"
echo "Please review the file before uploading to GitHub."