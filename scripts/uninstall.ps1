# -*- coding: utf-8 -*-
<#
.SYNOPSIS
    Removes the WorkBuddy Auto Checkin scheduled task.

.DESCRIPTION
    Only removes the Windows scheduled task; script files and checkin.log
    are kept so you can reinstall or inspect history at any time.
#>
[CmdletBinding()]
param(
    [string]$TaskName = "WorkBuddy_AutoCheckin"
)

$ErrorActionPreference = "Stop"
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[ OK ] Scheduled task '$TaskName' removed." -ForegroundColor Green
} else {
    Write-Host "[INFO] Scheduled task '$TaskName' does not exist." -ForegroundColor Yellow
}
