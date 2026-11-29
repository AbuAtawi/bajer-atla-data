# يضيف مهمة بـ "جدولة المهام" بويندوز: تشغّل run_fetch_pc.pyw 6 مرات باليوم
# (3 الصبح و3 بالليل — غيّر الأوقات من القائمة $times تحت)
# تشتغل بـ pythonw.exe — بدون أي نافذة سوداء.
# التشغيل:  powershell -ExecutionPolicy Bypass -File F:\my_app\bajer_atla_data\tools\install_pc_task.ps1
# الإلغاء:  powershell -Command "Unregister-ScheduledTask -TaskName 'BajerAtla News' -Confirm:$false"
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot "run_fetch_pc.pyw"
if (-not (Test-Path $script)) { throw "ما لگيت $script" }

# نلگي pythonw.exe (بايثون بدون نافذة)
$pythonw = $null
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    $candidate = Join-Path (Split-Path -Parent $py.Source) "pythonw.exe"
    if (Test-Path $candidate) { $pythonw = $candidate }
}
if (-not $pythonw) {
    foreach ($p in @("C:\Python314\pythonw.exe", "C:\Python313\pythonw.exe", "C:\Python312\pythonw.exe")) {
        if (Test-Path $p) { $pythonw = $p; break }
    }
}
if (-not $pythonw) { throw "ما لگيت pythonw.exe — نصّب Python من python.org" }

$times = @("6:00", "7:00", "9:00", "20:00", "22:00", "23:30")
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`"" -WorkingDirectory $repo
$trigger = $times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "BajerAtla News" -Action $action -Trigger $trigger `
    -Settings $settings -Description "سحب قرارات تعطيل الدوام لتطبيق باجر عطلة" -Force | Out-Null

Write-Host "✓ انضافت المهمة 'BajerAtla News' — تشتغل يومياً: $($times -join '، ') (بدون نافذة)"
Write-Host "  السجل: $(Join-Path $repo 'logs\fetch.log')"
