"""يسحب قرارات تعطيل الدوام ويرفعها لـ GitHub — بدون أي نافذة.

يشتغل بـ pythonw.exe (نسخة بايثون بدون شاشة سوداء) من "جدولة المهام".
نفس عمل run_fetch_pc.ps1:
  1) git pull
  2) scripts/fetch_official.py  (المؤكد -> news.json، المشكوك -> pending/)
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
               PENDING_DIR=str(REPO / "pending"), GIT_TERMINAL_PROMPT="0")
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


def main() -> None:
    try:
        if run("git", "pull", "--rebase", "--quiet").returncode != 0:
            raise RuntimeError("git pull فشل (النت؟ أو أكو تعديل بالمجلد ما انرفع)")

        result = run(python_exe(), "scripts/fetch_official.py")
        output = (result.stdout + result.stderr).strip().replace("\n", " | ")
        if result.returncode != 0:
            raise RuntimeError(f"السحب فشل: {output}")
        log(output)

        if run(python_exe(), "scripts/validate.py").returncode != 0:
            run("git", "checkout", "--", "news.json")
            raise RuntimeError("news.json طلع بيه غلط — رجعته")

        # نبض: GitHub ينبهك إذا الحاسبة ما فحصت من 12 ساعة
        heartbeat = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        (REPO / "state" / "pc_heartbeat.txt").write_text(heartbeat + chr(10), encoding="utf-8")
        paths = [p for p in ("news.json", "state", "pending") if (REPO / p).exists()]
        run("git", "add", "-A", "--", *paths)
        if run("git", "diff", "--cached", "--quiet").returncode != 0:
            run("git", "commit", "-q", "-m", "تحديث تلقائي من الحاسبة")
            if run("git", "push", "-q").returncode != 0:
                raise RuntimeError("git push فشل")
            log("انرفع لـ GitHub")
    except Exception as error:  # noqa: BLE001
        log(f"خطأ: {error}")
    finally:
        trim_log()


if __name__ == "__main__":
    main()
