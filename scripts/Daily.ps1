param(
    [ValidateSet("Install","Inspect","Remove")]
    [string]$Action = "Inspect",
    [string]$At = "09:00"
)
$ErrorActionPreference = "Stop"
$name = "CareerAgent-PersonalDiscovery"
$root = Split-Path -Parent $PSScriptRoot
$task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
switch ($Action) {
    "Install" {
        $uv = (Get-Command uv.exe).Source
        $run = New-ScheduledTaskAction -Execute $uv -WorkingDirectory $root -Argument 'run --locked --no-sync python -m career_agent.daily refresh --hours 23'
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable
        $trigger = New-ScheduledTaskTrigger -Daily -At $At
        Register-ScheduledTask -TaskName $name -Action $run -Settings $settings -Trigger $trigger -Force
    }
    "Inspect" {
        if ($task) { $task; Get-ScheduledTaskInfo -TaskName $name }
        else { Write-Output "Not installed" }
    }
    "Remove" {
        if ($task) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
    }
}
