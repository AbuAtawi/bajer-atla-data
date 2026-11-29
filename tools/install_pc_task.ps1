# يضيف مهمة بـ "جدولة المهام" بويندوز: تشغّل run_fetch_pc.ps1 كل نص ساعة
# (بس لما تكون مسجل دخول بالحاسبة)، بنافذة مخفية.
# التشغيل:  powershell -ExecutionPolicy Bypass -File F:\my_app\bajer_atla_data\tools\install_pc_task.ps1
# الإلغاء:  powershell -Command "Unregister-ScheduledTask -TaskName 'BajerAtla News' -Confirm:$false"
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "run_fetch_pc.ps1"
if (-not (Test-Path $script)) { throw "ما لگيت $script" }

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`"" `
    -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "BajerAtla News" -Action $action -Trigger $trigger `
    -Settings $settings -Description "سحب قرارات تعطيل الدوام لتطبيق باجر عطلة" -Force | Out-Null

Write-Host "✓ انضافت المهمة 'BajerAtla News' — تشتغل كل نص ساعة."
Write-Host "  السجل: $(Join-Path (Split-Path -Parent $PSScriptRoot) 'logs\fetch.log')"
