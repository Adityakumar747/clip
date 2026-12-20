# Explicit opt-in. With no arguments this only shows the proposed command.
param([switch]$Install)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'publish_worker.py'
if (!(Test-Path -LiteralPath $python -PathType Leaf) -or !(Test-Path -LiteralPath $script -PathType Leaf)) {
    throw 'Install the backend environment before registering the publisher.'
}
Write-Output "At sign-in, run $python publish_worker.py --run in $PSScriptRoot"
if (!$Install) {
    Write-Output 'Preview only. Use -Install to register this task for the current user.'
    return
}
$name = 'ClipStudio Publisher'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $python -Argument 'publish_worker.py --run' -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$options = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $options -Description 'Process approved ClipStudio posts while signed in.'
