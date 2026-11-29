"""يفحص news.json — إذا بيه غلط يفشل، فما يوصل ملف خربان للتطبيق."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from news_rules import validate_news  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    # شاشة ويندوز العربية (cp1256) ما تعرف الرموز — نطبع بـ UTF-8
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path = ROOT / "news.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:  # noqa: BLE001
        print(f"❌ news.json مو JSON صحيح: {error}")
        return 1
    errors = validate_news(data)
    if errors:
        print("❌ أخطاء بـ news.json:")
        for error in errors:
            print("  -", error)
        return 1
    print(f"✅ news.json سليم ({len(data['items'])} خبر)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
