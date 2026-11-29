"""يعلن الأخبار المنشورة الجديدة: يفتح Issue باسم "📢 انتشر: ..." —
توصلك كإشعار بتطبيق GitHub حتى تتأكد منه.

أول تشغيل (ماكو state/announced.json): يسجل الموجود بدون إعلان.
"""

import datetime as dt
import json
import pathlib
import subprocess
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWS = ROOT / "news.json"
STATE = ROOT / "state" / "announced.json"
SHARE = "https://abuatawi.github.io/bajer-atla-data/n.html?id="
MONTHS = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب",
          "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول"]
CATEGORY = {"dawam": "الدوام الرسمي", "school": "المدارس والجامعات", "hours": "أوقات الدوام", "salary": "الرواتب"}


def human_date(value: str) -> str:
    try:
        d = dt.date.fromisoformat(value)
        return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    except ValueError:
        return value


def message(item: dict) -> str:
    status = "عطلة رسمية" if item.get("status") == "holiday" else "دوام رسمي"
    province = "كل العراق" if item.get("province") == "الكل" else item.get("province", "")
    lines = [
        f"📢 {item['titleAr']}",
        f"📅 {human_date(item.get('date', ''))} — {status}",
        f"📍 {province}",
    ]
    if item.get("category", "dawam") != "dawam":
        lines.append(f"🏷️ {CATEGORY.get(item['category'], '')}")
    if item.get("sourceAr"):
        lines.append(f"المصدر: {item['sourceAr']}")
    lines += ["", f"التفاصيل: {SHARE}{urllib.parse.quote(item['id'])}", "", "باجر عطلة"]
    return "\n".join(lines)


def open_issue(item: dict) -> None:
    body = (
        message(item)
        + "\n\n---\n"
        + ("انتشر تلقائياً من السحب." if item.get("auto") else "انتشر من النموذج أو التعديل اليدوي.")
        + "\nإذا بيه غلط: عدّل `news.json` أو احذف الخبر — التطبيقات تتحدث خلال ساعة."
    )
    subprocess.run(
        ["gh", "issue", "create", "--title", f"📢 انتشر: {item['titleAr']}"[:200], "--body", body],
        check=False,
    )


def main() -> int:
    items = json.loads(NEWS.read_text(encoding="utf-8")).get("items", [])
    ids = [i["id"] for i in items if isinstance(i, dict) and "id" in i]
    if not STATE.exists():
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(ids, ensure_ascii=False) + "\n", encoding="utf-8")
        print("first run: recorded", len(ids))
        return 0
    announced = set(json.loads(STATE.read_text(encoding="utf-8")))
    fresh = [i for i in items if isinstance(i, dict) and i.get("id") not in announced]
    for item in fresh:
        open_issue(item)
        print("announced", item["id"])
    STATE.write_text(json.dumps(sorted(announced | set(ids))[-1000:], ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
