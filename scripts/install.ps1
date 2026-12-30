# -*- coding: utf-8 -*-
<#
.SYNOPSIS
    One-click installer for WorkBuddy Auto Checkin (Windows Task Scheduler).

.DESCRIPTION
    Detects Python, verifies the WorkBuddy client, and registers a scheduled
    task that runs src/wb_ipc_checkin.py daily and 1 minute after each logon
    (catch-up for missed days). No administrator rights are required.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -Time "08:00"
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [string]$Time = "09:30",
    [string]$TaskName = "WorkBuddy_AutoCheckin",
    [string]$PythonPath = "",
    [switch]$NoLogonTrigger,
    [switch]$SkipTest,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ScriptPath = Join-Path $RepoRoot "src\wb_ipc_checkin.py"
$Uninstaller = Join-Path $PSScriptRoot "uninstall.ps1"

if ($Uninstall) {
    & $Uninstaller -TaskName $TaskName
    exit $LASTEXITCODE
}

function Write-Step($msg) { Write-Host "[INFO] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "[ OK ] $msg" -ForegroundColor Green }
function Write-Warn2($msg){ Write-Host "[WARN] $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "[FAIL] $msg" -ForegroundColor Red }

if ($env:OS -ne "Windows_NT") {
    Write-Err "This installer only supports Windows (named-pipe IPC)."
    exit 1
}

if (-not (Test-Path -LiteralPath $ScriptPath)) {
    Write-Err "Core script not found: $ScriptPath"
    exit 1
}

function Find-Pythonw([string]$Explicit) {
    if ($Explicit) {
        $p = $Explicit
        if (Test-Path -LiteralPath $p -PathType Container) {
            $p = Join-Path $p "pythonw.exe"
        } elseif ($p -notmatch '\.exe$') {
            $p = Join-Path $p "pythonw.exe"
        }
        if (Test-Path -LiteralPath $p) { return (Resolve-Path -LiteralPath $p).Path }
        throw "Specified Python not found: $Explicit"
    }

    $cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    # Try the py launcher's registered interpreters
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $lines = & py.exe -0p 2>$null
        foreach ($line in $lines) {
            if ($line -match '^\s*-\s*\d+\.\d+.*?(\S+\\python\.exe)\s*$') {
                $candidate = Join-Path (Split-Path -Parent $Matches[1]) "pythonw.exe"
                if (Test-Path -LiteralPath $candidate) { return $candidate }
            }
        }
    }

    # Scan common installation roots, newest first
    $roots = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python"),
        "C:\Program Files\Python*",
        "C:\Python*"
    )
    $found = @()
    foreach ($root in $roots) {
        Get-Item -Path $root -ErrorAction SilentlyContinue | ForEach-Object { $found += $_ }
    }
    $candidates = $found | ForEach-Object {
        Get-ChildItem -Path $_.FullName -Filter "pythonw.exe" -ErrorAction SilentlyContinue |
            Where-Object { $_.DirectoryName -match 'Python\d' }
    } | Sort-Object {
        if ($_.DirectoryName -match 'Python(\d+)') { [int]$Matches[1] } else { 0 }
    } -Descending
    if ($candidates) { return $candidates[0].FullName }
    return $null
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "   WorkBuddy Auto Checkin - Installer" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

try {
    $Pythonw = Find-Pythonw $PythonPath
} catch {
    Write-Err $_
    exit 1
}
if (-not $Pythonw) {
    Write-Err "Python 3 was not found."
    Write-Host "Install Python 3 (e.g. 'winget install Python.Python.3.11'), then re-run this script,"
    Write-Host "or pass -PythonPath 'C:\path\to\pythonw.exe'."
    exit 1
}
$PythonExe = Join-Path (Split-Path -Parent $Pythonw) "python.exe"
Write-Ok "Python found: $Pythonw"

$WbExe = Join-Path $env:LOCALAPPDATA "Programs\WorkBuddy\WorkBuddy.exe"
$Endpoint = Join-Path $env:USERPROFILE ".workbuddy\wbipc\endpoint.json"
if (-not (Test-Path -LiteralPath $WbExe)) {
    Write-Warn2 "WorkBuddy.exe not found at default location: $WbExe"
    Write-Warn2 "Install and log in to WorkBuddy first, or set WORKBUDDY_EXE."
} elseif (-not (Test-Path -LiteralPath $Endpoint)) {
    Write-Warn2 "IPC endpoint not generated yet: $Endpoint"
    Write-Warn2 "Launch WorkBuddy and sign in once; the script can also auto-launch it."
} else {
    Write-Ok "WorkBuddy IPC endpoint detected."
}

# Validate time format
if ($Time -notmatch '^\d{1,2}:\d{2}$') {
    Write-Err "Invalid -Time format, expected HH:mm (e.g. 09:30)."
    exit 1
}

$Action = New-ScheduledTaskAction `
    -Execute $Pythonw `
    -Argument "`"$ScriptPath`" --silent" `
    -WorkingDirectory $RepoRoot

$TriggerDaily = New-ScheduledTaskTrigger -Daily -At $Time
$Triggers = @($TriggerDaily)
if (-not $NoLogonTrigger) {
    $TriggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $TriggerLogon.Delay = "PT1M"
    $Triggers += $TriggerLogon
}

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Triggers `
        -Settings $Settings `
        -Description "Daily WorkBuddy credit check-in via native IPC" `
        -Force | Out-Null
    Write-Ok "Scheduled task '$TaskName' registered."
} catch {
    Write-Err "Failed to register scheduled task: $_"
    exit 1
}

Write-Host ""
Write-Host "Schedule:" -ForegroundColor White
Write-Host "  - Every day at $Time"
if (-not $NoLogonTrigger) {
    Write-Host "  - 1 minute after each logon (catch-up for missed days)"
}
Write-Host "  - Catch up automatically if the machine was off at the scheduled time"
Write-Host "Log file: $(Join-Path $RepoRoot 'checkin.log')"
Write-Host ""

if (-not $SkipTest) {
    Write-Step "Running a one-time verification..."
    if (Test-Path -LiteralPath $PythonExe) {
        & $PythonExe $ScriptPath
        if ($LASTEXITCODE -eq 0) {
            Write-Ok "Verification passed."
        } else {
            Write-Warn2 "Verification returned exit code $LASTEXITCODE. Check the log for details."
        }
    } else {
        Write-Warn2 "python.exe not found next to pythonw.exe; skipped verification."
    }
}

Write-Host ""
Write-Ok "Installation complete."
