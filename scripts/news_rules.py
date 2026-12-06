"""قواعد مشتركة: المحافظات، شكل الخبر، والتحقق من ملف news.json."""

import datetime as dt
import re

IRAQ_TZ = dt.timezone(dt.timedelta(hours=3))

PROVINCES = [
    "بغداد", "البصرة", "نينوى", "أربيل", "السليمانية", "دهوك", "كركوك",
    "الأنبار", "النجف", "كربلاء", "بابل", "ديالى", "واسط", "ميسان",
    "ذي قار", "المثنى", "صلاح الدين", "القادسية",
]
ALL_PROVINCES = "الكل"

# أسماء بديلة تنكتب بالأخبار (مراكز المحافظات / بدون همزة).
PROVINCE_ALIASES = {
    "بغداد": ["بغداد"],
    "البصرة": ["البصرة"],
    "نينوى": ["نينوى", "الموصل"],
    "أربيل": ["أربيل", "اربيل"],
    "السليمانية": ["السليمانية"],
    "دهوك": ["دهوك"],
    "كركوك": ["كركوك"],
    "الأنبار": ["الأنبار", "الانبار", "الرمادي"],
    "النجف": ["النجف"],
    "كربلاء": ["كربلاء"],
    "بابل": ["بابل", "الحلة"],
    "ديالى": ["ديالى", "بعقوبة"],
    "واسط": ["واسط", "الكوت"],
    "ميسان": ["ميسان", "العمارة"],
    "ذي قار": ["ذي قار", "الناصرية"],
    "المثنى": ["المثنى", "السماوة"],
    "صلاح الدين": ["صلاح الدين", "تكريت"],
    "القادسية": ["القادسية", "الديوانية"],
}

STATUSES = {"holiday", "work"}
# بس dawam يغيّر حالة الدوام (وschool للطالب والمعلم)؛ الباقي تنبيهات
# (أوقات دوام، رواتب، نتائج امتحانات). النسخ القديمة من التطبيق تهمل النوع اللي ما تعرفه.
CATEGORIES = {"dawam", "school", "hours", "salary", "results"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ["id", "date", "status", "province", "titleAr"]


def today_iraq() -> dt.date:
    return dt.datetime.now(IRAQ_TZ).date()


def validate_item(item) -> list:
    """يرجع قائمة أخطاء (فاضية = الخبر سليم)."""
    errors = []
    if not isinstance(item, dict):
        return ["الخبر لازم يكون كائن {...}"]
    label = item.get("id", "?")
    for key in REQUIRED:
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"[{label}] الحقل {key} ناقص")
    date = item.get("date", "")
    if isinstance(date, str) and DATE_RE.match(date):
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            errors.append(f"[{label}] التاريخ {date} مو صحيح")
    elif date:
        errors.append(f"[{label}] التاريخ لازم يكون بشكل 2026-11-30")
    if item.get("status") not in STATUSES:
        errors.append(f"[{label}] status لازم holiday أو work")
    province = item.get("province")
    if province not in PROVINCES and province != ALL_PROVINCES:
        errors.append(f"[{label}] المحافظة '{province}' مو من القائمة")
    category = item.get("category", "dawam")
    if category not in CATEGORIES:
        errors.append(f"[{label}] category لازم وحدة من: {', '.join(sorted(CATEGORIES))}")
    url = item.get("sourceUrl", "")
    if url and not str(url).startswith("https://"):
        errors.append(f"[{label}] رابط المصدر لازم يبدي بـ https://")
    for key in ("titleAr", "titleKu", "textAr", "textKu", "sourceAr"):
        value = item.get(key)
        if value is not None and not isinstance(value, str):
            errors.append(f"[{label}] {key} لازم يكون نص")
    return errors


def validate_news(data) -> list:
    errors = []
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return ['الملف لازم يكون {"version": 1, "items": [...]}']
    seen = set()
    for item in data["items"]:
        errors.extend(validate_item(item))
        item_id = item.get("id") if isinstance(item, dict) else None
        if item_id in seen:
            errors.append(f"[{item_id}] المعرّف مكرر")
        seen.add(item_id)
    return errors
