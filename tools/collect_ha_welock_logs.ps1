<#
.SYNOPSIS
Collects redacted Home Assistant logs for the WeLock integration.

.DESCRIPTION
Read-only helper for issue reports. It extracts WeLock-related lines from a
Home Assistant log file, redacts common secrets/MAC-like values, and writes a
small text bundle that can be uploaded to GitHub.

No unlock commands are sent. No cloud calls are made.
#>

param(
    [string]$LogPath = "/config/home-assistant.log",
    [string]$OutDir = "./diagnostics",
    [int]$MaxLines = 4000
)

$ErrorActionPreference = "Stop"

function Redact-Line([string]$Line) {
    $redacted = $Line
    # MAC addresses
    $redacted = [regex]::Replace($redacted, '(?i)\b([0-9A-F]{2}[:-]){5}([0-9A-F]{2})\b', 'XX:XX:XX:XX:XX:XX')
    # Email addresses
    $redacted = [regex]::Replace($redacted, '(?i)\b([A-Z0-9._%+-])[A-Z0-9._%+-]*@([A-Z0-9.-]+\.[A-Z]{2,})\b', '$1***@$2')
    # Common token/password fields
    $redacted = [regex]::Replace($redacted, '(?i)(password|token|access_token|refresh_token|authorization|api_key|secret)(["''\s:=]+)([^"''\s,}]+)', '$1$2REDACTED')
    # Long hex blobs (possible keys/payloads) - keep short protocol hints
    $redacted = [regex]::Replace($redacted, '(?i)\b[0-9a-f]{32,}\b', 'REDACTED_HEX')
    return $redacted
}

if (-not (Test-Path -LiteralPath $LogPath)) {
    Write-Error "Log file not found: $LogPath"
    exit 2
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$out = Join-Path $OutDir "welock-ha-log-$stamp.txt"

$header = @(
    "# WeLock HA log bundle (redacted)",
    "created_local=$((Get-Date).ToString('o'))",
    "source_log=$LogPath",
    "note=No unlock command sent. Review before upload; remove anything you consider private.",
    ""
)

$matches = Select-String -Path $LogPath -Pattern "welock|WeLock|welock_ble|BleakGATT|Unlikely Error|GATT" -SimpleMatch:$false -ErrorAction SilentlyContinue
$lines = @()
if ($matches) {
    $lines = $matches | ForEach-Object { Redact-Line $_.Line }
}
if (-not $lines -or $lines.Count -eq 0) {
    $lines = @("No matching welock/GATT lines found. Enable debug logging for custom_components.welock_ble and retry.")
}
if ($lines.Count -gt $MaxLines) {
    $lines = $lines | Select-Object -Last $MaxLines
}

$header + $lines | Set-Content -LiteralPath $out -Encoding UTF8
Write-Host "Wrote redacted log bundle: $out"
Write-Host "Please review the file before uploading to GitHub."