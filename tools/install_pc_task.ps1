# يضيف مهمة بـ "جدولة المهام" بويندوز: تشغّل run_fetch_pc.pyw كل ساعتين
# (غيّر $everyHours تحت إذا تريد غير فترة). إذا الحاسبة كانت طافية، تفحص أول ما تشتغل.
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

$everyHours = 2
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`"" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Hours $everyHours)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "BajerAtla News" -Action $action -Trigger $trigger `
    -Settings $settings -Description "سحب قرارات تعطيل الدوام لتطبيق باجر عطلة" -Force | Out-Null

Write-Host "✓ انضافت المهمة 'BajerAtla News' — تشتغل كل $everyHours ساعات (بدون نافذة)"
Write-Host "  السجل: $(Join-Path $repo 'logs\fetch.log')"
