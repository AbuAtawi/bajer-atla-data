"""يحوّل نموذج "📢 نشر خبر" (GitHub Issue) لخبر بـ news.json.

يقرا نص الـ Issue من متغير البيئة ISSUE_BODY ورقمها من ISSUE_NUMBER.
يطبع سطر نتيجة بالعربي؛ يرجع 1 إذا بيه غلط (والـ workflow يعلّق بالسبب).
"""

import datetime as dt
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from news_rules import IRAQ_TZ, validate_item  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
FIELDS = {
    "التاريخ": "date",
    "النوع": "category",
    "الحالة": "status",
    "المحافظة": "province",
    "العنوان": "title",
    "التفاصيل (اختياري)": "text",
    "الجهة المصدرة (اختياري)": "source",
    "رابط المصدر (اختياري)": "url",
}


def parse_form(body: str) -> dict:
    values = {}
    parts = re.split(r"^###\s+(.+?)\s*$", body.replace("\r\n", "\n"), flags=re.M)
    for i in range(1, len(parts) - 1, 2):
        key = FIELDS.get(parts[i].strip())
        value = parts[i + 1].strip()
        if key and value and value != "_No response_":
            values[key] = value
    return values


def parse_date(value: str) -> str:
    value = value.translate(ARABIC_DIGITS).strip()
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})", value)
    if m:
        d, mo, y = map(int, m.groups())
    else:
        m = re.fullmatch(r"(20\d{2})[/\-.](\d{1,2})[/\-.](\d{1,2})", value)
        if not m:
            raise ValueError("التاريخ لازم يكون مثل 1/12/2026")
        y, mo, d = map(int, m.groups())
    return dt.date(y, mo, d).isoformat()


def main() -> int:
    number = os.environ.get("ISSUE_NUMBER", "0")
    form = parse_form(os.environ.get("ISSUE_BODY", ""))
    try:
        date = parse_date(form.get("date", ""))
    except ValueError as error:
        print(f"❌ {error}")
        return 1
    item = {
        "id": f"manual-{number}",
        "date": date,
        "status": "work" if form.get("status") == "دوام" else "holiday",
        "province": form.get("province", "الكل"),
        "category": {
            "المدارس والجامعات": "school",
            "أوقات الدوام": "hours",
            "الرواتب": "salary",
        }.get(form.get("category", ""), "dawam"),
        "titleAr": form.get("title", "")[:160],
        "textAr": form.get("text", "")[:2000],
        "sourceAr": form.get("source", "") or "صاحب التطبيق",
        "sourceUrl": form.get("url", ""),
        "publishedAt": dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds"),
    }
    item = {k: v for k, v in item.items() if v != ""}
    problems = validate_item(item)
    if problems:
        print("❌ " + "؛ ".join(problems))
        return 1

    path = ROOT / "news.json"
    news = json.loads(path.read_text(encoding="utf-8"))
    if any(existing.get("id") == item["id"] for existing in news["items"]):
        print("ℹ️ هذا الخبر منشور أصلاً")
        return 0
    news["items"].insert(0, item)
    news["updatedAt"] = item["publishedAt"]
    path.write_text(json.dumps(news, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    status = "عطلة" if item["status"] == "holiday" else "دوام"
    print(f"✅ انتشر: {item['titleAr']} — {status} — {item['province']} — {date}. "
          "التطبيقات تشوفه خلال ساعة تقريباً.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
