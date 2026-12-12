"""يسحب قرارات تعطيل الدوام ويرفعها لـ GitHub — بدون أي نافذة.

يشتغل بـ pythonw.exe (نسخة بايثون بدون شاشة سوداء) من "جدولة المهام".
نفس عمل run_fetch_pc.ps1:
  1) git pull
  2) scripts/fetch_official.py  (المؤكد -> news.json، المشكوك ينتظر مصدر ثاني بـ state/)
  3) scripts/validate.py        (إذا الملف بيه غلط يرجّعه)
  4) git commit + push إذا أكو تغيير
السجل: logs/fetch.log داخل هذا المجلد.
"""

import datetime as dt
import os
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
LOG = REPO / "logs" / "fetch.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def log(text: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{stamp}  {text}\n")


def run(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        list(args), cwd=REPO, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=300,
    )


def python_exe() -> str:
    # pythonw.exe -> python.exe بنفس المجلد (للسكربتات الداخلية، بدون نافذة بسبب NO_WINDOW)
    exe = pathlib.Path(sys.executable)
    console = exe.with_name("python.exe")
    return str(console if console.exists() else exe)


def trim_log() -> None:
    if LOG.exists():
        lines = LOG.read_text(encoding="utf-8").splitlines()
        if len(lines) > 500:
            LOG.write_text("\n".join(lines[-500:]) + "\n", encoding="utf-8")


def pull() -> bool:
    if run("git", "pull", "--rebase", "--quiet").returncode == 0:
        return True
    # ما نخلي المجلد بنص rebase (يعلگ كل الفحوصات الجاية)
    run("git", "rebase", "--abort")
    return False


def push() -> bool:
    for _ in range(3):
        if run("git", "push", "-q").returncode == 0:
            return True
        # GitHub رفع قبلنا: ناخذ تغييره ونعيد
        if not pull():
            return False
    return False


def main() -> None:
    try:
        if not pull():
            raise RuntimeError("git pull فشل (النت؟ أو تعارض ويا رفعة GitHub)")

        result = run(python_exe(), "scripts/fetch_official.py")
        output = (result.stdout + result.stderr).strip().replace("\n", " | ")
        if result.returncode != 0:
            raise RuntimeError(f"السحب فشل: {output}")
        log(output)

        if run(python_exe(), "scripts/validate.py").returncode != 0:
            run("git", "checkout", "--", "news.json")
            raise RuntimeError("news.json طلع بيه غلط — رجعته")

        # آخر مرة فحصت الحاسبة (للمعلومة بس — ماكو تنبيهات)
        heartbeat = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        (REPO / "state" / "pc_heartbeat.txt").write_text(heartbeat + chr(10), encoding="utf-8")
        paths = [p for p in ("news.json", "state") if (REPO / p).exists()]
        run("git", "add", "-A", "--", *paths)
        if run("git", "diff", "--cached", "--quiet").returncode != 0:
            run("git", "commit", "-q", "-m", "تحديث تلقائي من الحاسبة")
            if not push():
                raise RuntimeError("git push فشل (ينرفع بالمرة الجاية)")
            log("انرفع لـ GitHub")
    except Exception as error:  # noqa: BLE001
        log(f"خطأ: {error}")
    finally:
        trim_log()


if __name__ == "__main__":
    main()
