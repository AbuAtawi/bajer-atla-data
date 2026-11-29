"""يسحب قرارات تعطيل الدوام من موقع رئاسة مجلس الوزراء (pmo.iq).

- الخبر المؤكد 100% (رسمي + تعطيل الدوام + تاريخ صريح قريب + محافظة واضحة)
  ينضاف لـ news.json مباشرة.
- أي خبر بيه شك ينكتب بملف بمجلد PENDING_DIR، والـ workflow يفتحله
  Pull Request حتى صاحب التطبيق يوافق أو يرفض.
- أول تشغيل (ماكو state/seen.json): يسجل الأخبار الموجودة كـ "مشافة" بدون نشر،
  حتى ما تنعاد أخبار قديمة.

الاستخدام:
  python scripts/fetch_official.py            # تشغيل عادي
  python scripts/fetch_official.py --html F   # تجربة على صفحة محفوظة
"""

import argparse
import datetime as dt
import html as htmllib
import json
import os
import pathlib
import re
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from news_rules import (  # noqa: E402
    ALL_PROVINCES,
    IRAQ_TZ,
    PROVINCE_ALIASES,
    today_iraq,
    validate_item,
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWS_PATH = ROOT / "news.json"
SEEN_PATH = ROOT / "state" / "seen.json"
LAST_CHECK_PATH = ROOT / "state" / "last_check.txt"

PMO_URL = "https://pmo.iq/"
USER_AGENT = "Mozilla/5.0 (compatible; BajerAtlaNews/1.0)"
SOURCE_AR = "الأمانة العامة لمجلس الوزراء / موقع رئاسة مجلس الوزراء"
SOURCE_KU = "سکرتاریەتی گشتی ئەنجومەنی وەزیران"

# كلمات تدل على قرار تعطيل (ضيقة عمداً).
HOLIDAY_WORDS = ["تعطيل الدوام", "تعطيل دوام", "تعليق الدوام", "عطلة رسمية"]
# الخبر يخص الدوائر الحكومية مو بس المدارس.
GOV_WORDS = ["الدوام الرسمي", "الدوائر", "الوزارات", "مؤسسات الدولة", "دوائر الدولة"]
SCHOOL_WORDS = ["المدارس", "الدوام المدرسي", "الطلبة", "الجامعات"]
EXCEPT_WORDS = ["عدا", "باستثناء", "ما عدا", "استثناء"]
ALL_WORDS = ["جميع المحافظات", "كافة المحافظات", "عموم العراق", "جميع أنحاء العراق"]

MONTHS = {
    "كانون الثاني": 1, "شباط": 2, "آذار": 3, "اذار": 3, "نيسان": 4,
    "أيار": 5, "ايار": 5, "حزيران": 6, "تموز": 7, "آب": 8, "اب": 8,
    "أيلول": 9, "ايلول": 9, "تشرين الأول": 10, "تشرين الاول": 10,
    "تشرين الثاني": 11, "كانون الأول": 12, "كانون الاول": 12,
    "يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4,
    "مايو": 5, "يونيو": 6, "يوليو": 7, "أغسطس": 8, "اغسطس": 8,
    "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}
# Python: Monday=0
WEEKDAYS = {
    "الاثنين": 0, "الإثنين": 0, "الثلاثاء": 1, "الأربعاء": 2, "الاربعاء": 2,
    "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6, "الاحد": 6,
}
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
MAX_DAYS_AHEAD = 10


def fetch(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "ar-IQ,ar;q=0.9,en;q=0.5",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", errors="replace")


def strip_html(value: str) -> str:
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = htmllib.unescape(value)
    return re.sub(r"[ \t ]+", " ", value).strip()


def parse_pmo(page: str) -> list:
    """يرجع [(article_id, title, body)] من الصفحة الرئيسية."""
    items = []
    for block in re.findall(
        r'<div class="entityContent">([\s\S]*?)</div>\s*</li>', page, flags=re.I
    ):
        links = re.findall(r'<a href="\??article=(\d+)">([\s\S]*?)</a>', block, re.I)
        if not links:
            links = re.findall(
                r'<a href="[^"]*\?article=(\d+)">([\s\S]*?)</a>', block, re.I
            )
        if not links:
            continue
        article_id = links[0][0]
        title = strip_html(links[0][1])
        body = "\n".join(t for t in (strip_html(x[1]) for x in links[1:]) if t)
        items.append((article_id, title, body or title))
    seen, unique = set(), []
    for item in items:
        if item[0] not in seen:
            seen.add(item[0])
            unique.append(item)
    return unique


def find_dates(text: str, today: dt.date) -> set:
    """كل التواريخ الصريحة بالنص."""
    text = text.translate(ARABIC_DIGITS)
    found = set()
    for d, m, y in re.findall(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})\b", text):
        _add_date(found, int(y), int(m), int(d))
    for y, m, d in re.findall(r"\b(20\d{2})[/\-.](\d{1,2})[/\-.](\d{1,2})\b", text):
        _add_date(found, int(y), int(m), int(d))
    names = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
    for d, name, y in re.findall(
        rf"\b(\d{{1,2}})\s*(?:من\s*)?(?:شهر\s*)?({names})(?:\s*(?:لسنة|لعام|سنة|عام)?\s*(20\d{{2}}))?",
        text,
    ):
        year = int(y) if y else today.year
        month = MONTHS[name]
        if not y and month < today.month - 1:
            year += 1  # كانون الثاني القادم
        _add_date(found, year, month, int(d))
    return found


def _add_date(found: set, year: int, month: int, day: int) -> None:
    try:
        found.add(dt.date(year, month, day))
    except ValueError:
        pass


def find_provinces(text: str) -> set:
    found = set()
    for province, aliases in PROVINCE_ALIASES.items():
        if any(alias in text for alias in aliases):
            found.add(province)
    return found


def classify(article_id: str, title: str, body: str, today: dt.date):
    """يرجع (kind, item, reason). kind = confirmed / pending / ignore."""
    text = f"{title}\n{body}"
    if not any(word in text for word in HOLIDAY_WORDS):
        return "ignore", None, "مو خبر تعطيل"

    reasons = []
    dates = find_dates(text, today)
    tomorrow = today + dt.timedelta(days=1)
    mentions_tomorrow = bool(re.search(r"(غداً|غدا|يوم غد|ليوم غد)", text))
    weekday_names = {i for name, i in WEEKDAYS.items() if name in text}

    holiday_date = None
    if len(dates) == 1:
        holiday_date = next(iter(dates))
    elif len(dates) > 1:
        reasons.append("بيه أكثر من تاريخ (ممكن عطلة لأكثر من يوم)")
        holiday_date = min(dates)
    elif mentions_tomorrow:
        holiday_date = tomorrow
        if weekday_names and tomorrow.weekday() not in weekday_names:
            reasons.append("اسم اليوم بالخبر ما يطابق باجر")
    else:
        reasons.append("ما بيه تاريخ صريح")

    if holiday_date is not None:
        if holiday_date < today:
            return "ignore", None, "تاريخ فات"
        if holiday_date > today + dt.timedelta(days=MAX_DAYS_AHEAD):
            reasons.append("التاريخ بعيد (أكثر من 10 أيام)")
        if mentions_tomorrow and dates and tomorrow not in dates:
            reasons.append("يكول غداً بس التاريخ المكتوب غير")

    has_school = any(word in text for word in SCHOOL_WORDS)
    has_gov = any(word in text for word in GOV_WORDS)
    if has_school and not has_gov:
        reasons.append("يمكن يخص المدارس بس، مو الدوائر")
    if "تعطيل الدوام" not in text and "تعطيل دوام" not in text and not has_gov:
        reasons.append("ما مذكور تعطيل الدوام الرسمي بوضوح")

    provinces = find_provinces(text)
    if any(word in text for word in EXCEPT_WORDS):
        reasons.append("بيه استثناء (عدا/باستثناء)")
    if any(word in text for word in ALL_WORDS) or not provinces:
        province = ALL_PROVINCES
    elif len(provinces) == 1:
        province = next(iter(provinces))
    else:
        province = ALL_PROVINCES
        reasons.append("مذكورة أكثر من محافظة: " + "، ".join(sorted(provinces)))

    item = {
        "id": f"pmo-{article_id}",
        "date": (holiday_date or tomorrow).isoformat(),
        "status": "holiday",
        "province": province,
        "titleAr": title[:160] or "قرار رسمي بتعطيل الدوام",
        "textAr": body[:2000],
        "sourceAr": SOURCE_AR,
        "sourceKu": SOURCE_KU,
        "sourceUrl": f"https://pmo.iq/?article={article_id}",
        "publishedAt": dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds"),
        "auto": True,
    }
    problems = validate_item(item)
    if problems:
        reasons.extend(problems)
    return ("pending" if reasons else "confirmed"), item, "؛ ".join(reasons)


def load_json(path: pathlib.Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", help="ملف HTML محلي بدل التحميل")
    parser.add_argument("--today", help="تاريخ اليوم للتجربة YYYY-MM-DD")
    args = parser.parse_args()

    today = dt.date.fromisoformat(args.today) if args.today else today_iraq()
    pending_dir = pathlib.Path(os.environ.get("PENDING_DIR", ROOT / "pending_out"))

    page = pathlib.Path(args.html).read_text(encoding="utf-8") if args.html else fetch(PMO_URL)
    articles = parse_pmo(page)
    if not articles:
        print("::error::ما لگيت أخبار بصفحة pmo.iq — يمكن الموقع تغيّر شكله")
        return 2

    first_run = not SEEN_PATH.exists()
    seen = load_json(SEEN_PATH, {"pmo": []})
    seen_ids = set(seen.get("pmo", []))
    news = load_json(NEWS_PATH, {"version": 1, "items": []})
    existing_ids = {item.get("id") for item in news["items"]}

    published, pending = [], []
    for article_id, title, body in articles:
        if article_id in seen_ids:
            continue
        seen_ids.add(article_id)
        if first_run:
            continue
        kind, item, reason = classify(article_id, title, body, today)
        if kind == "ignore" or item is None or item["id"] in existing_ids:
            continue
        if kind == "confirmed":
            news["items"].insert(0, item)
            published.append(item)
        else:
            pending.append({"item": item, "reason": reason})

    if published:
        news["updatedAt"] = dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds")
        save_json(NEWS_PATH, news)
    seen["pmo"] = sorted(seen_ids, key=lambda x: int(x) if x.isdigit() else 0)[-500:]
    save_json(SEEN_PATH, seen)
    LAST_CHECK_PATH.write_text(today.isoformat() + "\n", encoding="utf-8")

    if pending:
        pending_dir.mkdir(parents=True, exist_ok=True)
        for entry in pending:
            save_json(pending_dir / f"{entry['item']['id']}.json", entry)

    print(
        f"أخبار بالصفحة: {len(articles)} | أول تشغيل: {first_run} | "
        f"انتشر: {len(published)} | ينتظر موافقة: {len(pending)}"
    )
    for item in published:
        print("  ✅", item["date"], item["province"], item["titleAr"])
    for entry in pending:
        print("  ⏳", entry["item"]["titleAr"], "—", entry["reason"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
