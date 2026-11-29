# يضيف مهمة بـ "جدولة المهام" بويندوز: تشغّل run_fetch_pc.ps1 6 مرات باليوم
# (3 الصبح و3 بالليل — غيّر الأوقات من القائمة $times تحت)
# (بس لما تكون مسجل دخول بالحاسبة)، بنافذة مخفية.
# التشغيل:  powershell -ExecutionPolicy Bypass -File F:\my_app\bajer_atla_data\tools\install_pc_task.ps1
# الإلغاء:  powershell -Command "Unregister-ScheduledTask -TaskName 'BajerAtla News' -Confirm:$false"
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "run_fetch_pc.ps1"
if (-not (Test-Path $script)) { throw "ما لگيت $script" }

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`"" `
    -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
$times = @("6:00", "7:00", "9:00", "20:00", "22:00", "23:30")
$trigger = $times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "BajerAtla News" -Action $action -Trigger $trigger `
    -Settings $settings -Description "سحب قرارات تعطيل الدوام لتطبيق باجر عطلة" -Force | Out-Null

Write-Host "✓ انضافت المهمة 'BajerAtla News' — تشتغل يومياً: $($times -join '، ')"
Write-Host "  السجل: $(Join-Path (Split-Path -Parent $PSScriptRoot) 'logs\fetch.log')"
