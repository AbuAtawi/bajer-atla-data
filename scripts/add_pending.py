"""يضيف خبر من ملف انتظار (pending) إلى news.json — يستعمله الـ workflow بفرع المراجعة."""

import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
IRAQ_TZ = dt.timezone(dt.timedelta(hours=3))


def main() -> int:
    entry = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    item = entry["item"]
    path = ROOT / "news.json"
    news = json.loads(path.read_text(encoding="utf-8"))
    if any(existing.get("id") == item["id"] for existing in news["items"]):
        print("موجود أصلاً")
        return 0
    news["items"].insert(0, item)
    news["updatedAt"] = dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds")
    path.write_text(json.dumps(news, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
