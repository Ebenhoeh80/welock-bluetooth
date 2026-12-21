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
    [switch]$CollectHaLog,
    [string]$HaLogPath = "/config/home-assistant.log",
    [switch]$RunToucaeProbe,
    [string]$DeviceNumber = "",
    [string]$FrameData = "",
    [string]$Username = "",
    [string]$Password = ""
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

$diagOut = Join-Path $OutDir "welock-diag-$stamp.json"
$argsList = @("tools/welock_diag_bundle.py", $Address, "--out", $diagOut)
if ($IncludeAppStatus) { $argsList += "--include-app-status" }
Write-Host "Running read-only BLE diagnostic bundle (no unlock)..."
python @argsList

if ($CollectHaLog) {
    Write-Host "Collecting redacted HA logs..."
    powershell -ExecutionPolicy Bypass -File "tools/collect_ha_welock_logs.ps1" -LogPath $HaLogPath -OutDir $OutDir
}

if ($RunToucaeProbe) {
    if (-not $DeviceNumber -or -not $FrameData -or -not $Username -or -not $Password) {
        Write-Warning "Probe skipped: requires -DeviceNumber -FrameData -Username -Password. No unlock is performed by the probe."
    } else {
        $probeOut = Join-Path $OutDir "welock-probe-$stamp.txt"
        Write-Host "Running read-only TOUCAEBL51 cloud probe (no unlock)..."
        $prevUser = $env:WELOCK_USERNAME
        $prevPass = $env:WELOCK_PASSWORD
        $env:WELOCK_USERNAME = $Username
        $env:WELOCK_PASSWORD = $Password
        try {
            python tools/welock_challenge_probe.py --device-number $DeviceNumber --frame-data $FrameData --verbose *>&1 | Tee-Object -FilePath $probeOut
        } finally {
            $env:WELOCK_USERNAME = $prevUser
            $env:WELOCK_PASSWORD = $prevPass
        }
        Write-Host "Wrote probe output: $probeOut"
    }
}

Write-Host ""
Write-Host "Done. Review files in $OutDir before uploading."
Write-Host "Do NOT upload files containing MAC addresses, tokens, passwords, or unlock payloads."