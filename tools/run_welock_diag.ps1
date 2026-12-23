<#
.SYNOPSIS
Runs read-only WeLock diagnostics and writes files for GitHub issue upload.

.DESCRIPTION
Safe wrapper for affected users. It does NOT unlock the lock.
- collects a BLE diagnostic JSON bundle (GATT/connect/status evidence)
- optionally runs the TOUCAEBL51 cloud challenge probe and captures redacted output
- optionally collects redacted HA logs

Outputs are written to ./diagnostics and should be reviewed before upload.
#>

param(
    [Parameter(Mandatory = $true)][string]$Address,
    [string]$OutDir = "./diagnostics",
    [switch]$IncludeAppStatus,
    [switch]$IncludeRawFrames,
    [switch]$CollectHaLog,
    [string]$HaLogPath = "/config/home-assistant.log",
    [switch]$RunToucaeProbe,
    [string[]]$Capture = @(),
    [string]$Number = "",
    [string]$Name = "",
    [string]$Account = "",
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

$diagOut = Join-Path $OutDir "welock-diag-$stamp.json"
$argsList = @("tools/welock_diag_bundle.py", $Address, "--out", $diagOut)
if ($IncludeAppStatus) { $argsList += "--include-app-status" }
if ($IncludeRawFrames) { $argsList += "--include-raw-frames" }
Write-Host "Running read-only BLE diagnostic bundle (no unlock)..."
python @argsList

if ($CollectHaLog) {
    Write-Host "Collecting redacted HA logs..."
    powershell -ExecutionPolicy Bypass -File "tools/collect_ha_welock_logs.ps1" -LogPath $HaLogPath -OutDir $OutDir
}

if ($RunToucaeProbe) {
    if ($Capture.Count -eq 0 -or -not $Number -or -not $Name) {
        Write-Warning "Probe skipped: requires -Capture FRAME|U1, -Number and -Name. No unlock is performed by the probe."
    } else {
        $probeOut = Join-Path $OutDir "welock-probe-$stamp.txt"
        Write-Host "Running read-only TOUCAEBL51 cloud probe (no unlock)..."
        $probeArgs = @("tools/welock_challenge_probe.py", "--frame-data", "--number", $Number, "--name", $Name)
        foreach ($pair in $Capture) { $probeArgs += @("--capture", $pair) }
        if ($Account) { $probeArgs += @("--account", $Account) }
        if ($Yes) { $probeArgs += "--yes" }
        python @probeArgs *>&1 | Tee-Object -FilePath $probeOut
        Write-Host "Wrote probe output: $probeOut"
    }
}

Write-Host ""
Write-Host "Done. Review files in $OutDir before uploading."
Write-Host "Do NOT upload files containing MAC addresses, tokens, passwords, or unlock payloads."
