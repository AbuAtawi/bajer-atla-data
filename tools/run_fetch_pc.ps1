# يسحب قرارات تعطيل الدوام من pmo.iq ويرفعها لـ GitHub — يشتغل من الحاسبة لأن
# مواقع الحكومة تمنع خوادم GitHub (برة العراق).
#   المؤكد  -> news.json مباشرة (التطبيق يشوفه خلال ساعة)
#   المشكوك -> مجلد pending/ ، وGitHub يفتحله طلب مراجعة (Pull Request)
# السجل: %LOCALAPPDATA%\BajerAtla\fetch.log
# أوامر git تكتب رسائل عادية على stderr — نعتمد على $LASTEXITCODE بدل Stop
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $env:LOCALAPPDATA "BajerAtla"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir "fetch.log"

function Write-Log($text) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $text
    Add-Content -Path $log -Value $line -Encoding UTF8
}

function Find-Python {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    foreach ($p in @("C:\Python314\python.exe", "C:\Python313\python.exe", "C:\Python312\python.exe")) {
        if (Test-Path $p) { return $p }
    }
    throw "ما لگيت Python"
}

try {
    Set-Location $repo
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $OutputEncoding = [Text.Encoding]::UTF8
    $env:PYTHONUTF8 = "1"
    $env:PYTHONIOENCODING = "utf-8"
    $env:PENDING_DIR = Join-Path $repo "pending"
    $python = Find-Python

    git pull --rebase --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "git pull فشل (النت؟)" }

    $out = & $python scripts\fetch_official.py 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "السحب فشل: $out" }
    Write-Log ($out.Trim() -replace "\r?\n", " | ")

    & $python scripts\validate.py 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        git checkout -- news.json 2>&1 | Out-Null
        throw "news.json طلع بيه غلط — رجعته"
    }

    $paths = @("news.json", "state", "pending") | Where-Object { Test-Path $_ }
    git add -A -- $paths 2>&1 | Out-Null
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git commit -q -m "تحديث تلقائي من الحاسبة" 2>&1 | Out-Null
        git push -q 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "git push فشل" }
        Write-Log "انرفع لـ GitHub"
    }
} catch {
    Write-Log ("خطأ: " + $_.Exception.Message)
}

# السجل يبقى قصير (آخر 500 سطر)
if (Test-Path $log) {
    $lines = Get-Content $log -Encoding UTF8
    if ($lines.Count -gt 500) { $lines[-500..-1] | Set-Content $log -Encoding UTF8 }
}
