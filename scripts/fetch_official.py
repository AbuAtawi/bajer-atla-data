"""يسحب قرارات تعطيل الدوام من المصادر العراقية ويقرر شنو ينشر.

المصادر ودرجة الثقة:
- رسمي (official): موقع رئاسة مجلس الوزراء pmo.iq.
- إعلام الدولة (state): وكالة الأنباء العراقية (واع)، جريدة الصباح — عبر RSS.
- إعلام خاص (private): السومرية، شفق نيوز، بغداد اليوم — عبر RSS.

القرار:
- "مؤكد" ينضاف لـ news.json مباشرة، فقط إذا:
  المصدر رسمي أو إعلام دولة + "تعطيل الدوام" + تاريخ صريح قريب + محافظة واضحة
  + (لإعلام الدولة) الخبر ينسب القرار لجهة رسمية (الأمانة العامة / رئيس الوزراء / محافظ ...).
- غير هذا: إذا السبب "خفيف" (مصدر خاص، ما مذكور منو أصدر، مدارس، عدة محافظات)
  ينتظر بـ state/candidates*.json، وأول ما يأكده موقع ثاني مستقل ينتشر وحده.
  عطلة لكل العراق بيوم ثابت بالتقويم (CALENDAR_DAYS) تنتشر من مصدر واحد.
  إذا السبب ثقيل (تخمين، نفي، استثناء، تاريخ مو واضح...) ينترك — ماكو طلب موافقة.
- نفس القرار من أكثر من موقع ينحسب مرة وحدة (التاريخ + المحافظة + النوع).
- أول مرة يشوف مصدر: يسجل أخباره كـ "مشافة" بدون نشر، حتى ما تنعاد أخبار قديمة.

الاستخدام:
  python scripts/fetch_official.py                 # تشغيل عادي
  python scripts/fetch_official.py --only pmo      # مصدر واحد
"""

import argparse
import datetime as dt
import email.utils
import hashlib
import html as htmllib
import json
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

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

USER_AGENT = "Mozilla/5.0 (compatible; BajerAtlaNews/1.0; +https://github.com/AbuAtawi/bajer-atla-data)"

SOURCES = {
    "pmo": {
        "kind": "pmo",
        "url": "https://pmo.iq/",
        "trust": "official",
        "nameAr": "الأمانة العامة لمجلس الوزراء / موقع رئاسة مجلس الوزراء",
        "nameKu": "سکرتاریەتی گشتی ئەنجومەنی وەزیران",
    },
    "ina": {
        "kind": "rss",
        "url": "https://ina.iq/rssdzen.xml",  # rss.xml واكف من أيار 2026
        "trust": "state",
        "nameAr": "وكالة الأنباء العراقية (واع)",
        "nameKu": "ئاژانسی هەواڵی عێراقی (INA)",
    },
    "sabaah": {
        "kind": "rss",
        "url": "https://alsabaah.iq/rss.xml",
        "trust": "state",
        "nameAr": "جريدة الصباح",
        "nameKu": "ڕۆژنامەی الصباح",
    },
    "sumaria": {
        "kind": "rss",
        "url": "https://www.alsumaria.tv/Rss/iraq-latest-news/ar",
        "trust": "private",
        "nameAr": "السومرية نيوز",
        "nameKu": "السومرية نيوز",
    },
    "shafaq": {
        "kind": "rss",
        "url": "https://shafaq.com/rss/ar",
        "trust": "private",
        "nameAr": "شفق نيوز",
        "nameKu": "شەفەق نیوز",
    },
    "baghdadtoday": {
        "kind": "rss",
        "url": "https://baghdadtoday.news/rss.xml",
        "trust": "private",
        "nameAr": "بغداد اليوم",
        "nameKu": "بەغدا ئەمڕۆ",
    },
    "dijlah": {
        "kind": "rss",
        "url": "https://www.dijlah.tv/feed",
        "trust": "private",
        "nameAr": "قناة دجلة",
        "nameKu": "کەناڵی دیجلە",
    },
    "alrasheed": {
        "kind": "rss",
        "url": "https://alrasheedmedia.com/feed/",
        "trust": "private",
        "nameAr": "قناة الرشيد",
        "nameKu": "کەناڵی ڕەشید",
    },
    "almada": {
        "kind": "rss",
        "url": "https://almadapaper.net/rss",
        "trust": "private",
        "nameAr": "جريدة المدى",
        "nameKu": "ڕۆژنامەی المدى",
    },
    "964": {
        "kind": "rss",
        # رابط RSS العام المعلن بصفحتهم الرئيسية
        "url": "https://964media.com/feed/?for=public&access=dcf191addb8e5554d7986d6603ab8a26583615a3",
        "trust": "private",
        "nameAr": "شبكة 964",
        "nameKu": "تۆڕی 964",
    },
}

# كلمات تدل على قرار تعطيل (ضيقة عمداً).
HOLIDAY_WORDS = ["تعطيل الدوام", "تعطيل دوام", "تعليق الدوام", "عطلة رسمية"]
# نفس الشي بصيغة الفعل: "صلاح الدين تعطل الدوام"، "المحافظ يعطّل دوام المدارس"
HOLIDAY_RE = re.compile(
    r"(?<!\w)(?:تعطيل|تعليق|[تي]?عطّ?ل(?:ت|ان|ون|وا)?|[تي]?علّ?ق(?:ت|ان|ون|وا)?)"
    r"\s+(?:ال)?دوام|عطلة رسمية"
)
# الخبر يخص الدوائر الحكومية مو بس المدارس.
GOV_WORDS = ["الدوام الرسمي", "الدوائر", "الوزارات", "مؤسسات الدولة", "دوائر الدولة"]
# "الدوام الرسمي في المدارس" يخص المدارس بس — هذني الكلمات بس تثبت إنه للدوائر.
STRONG_GOV_WORDS = ["الدوائر", "الوزارات", "مؤسسات الدولة", "دوائر الدولة"]
SCHOOL_WORDS = ["مدارس", "الدوام المدرسي", "الطلبة", "الجامعات", "وزير التربية",
                "وزارة التربية", "مديرية التربية", "مديرية تربية", "المديرية العامة للتربية"]
# جهات تعطّل المدارس بس (تنحسب جهة رسمية لخبر المدارس).
SCHOOL_AUTHORITY_WORDS = ["وزير التربية", "وزارة التربية", "مديرية التربية", "مديرية تربية",
                          "المديرية العامة للتربية", "وزير التعليم العالي", "وزارة التعليم العالي"]
# "المدارس فقط ... ولا يشمل بقية الدوائر" — ذكر الدوائر هنا نفي، مو شمول.
SCHOOL_ONLY_MARKERS = ["المدارس فقط", "مدارس فقط", "يقتصر على المدارس", "يقتصر على المؤسسات التربوية",
                       "ولا يشمل بقية الدوائر", "ولا يشمل الدوائر", "لا يشمل الدوائر"]
EXCEPT_WORDS = ["عدا", "باستثناء", "ما عدا", "استثناء"]
ALL_WORDS = ["جميع المحافظات", "كافة المحافظات", "عموم العراق", "جميع أنحاء العراق"]
# جهات تصدر قرار التعطيل — إعلام الدولة لازم ينسب الخبر لوحدة منها.
AUTHORITY_WORDS = [
    "الأمانة العامة لمجلس الوزراء", "الامانة العامة لمجلس الوزراء",
    "رئيس مجلس الوزراء", "رئيس الوزراء", "مكتب رئيس الوزراء", "مجلس الوزراء",
    "محافظ ", "مجلس محافظة", "ديوان المحافظة", "حكومة إقليم",
]
# تخمين أو مطالبة أو نفي — مو قرار.
SPECULATION_WORDS = [
    "؟", "مرتقبة", "مرتقب", "متوقعة", "توقعات", "مطالبات", "مطالبة", "يطالب",
    "مقترح", "شائعات", "حقيقة", "تنفي", "نفي", "ينفي", "لا صحة", "هل ",
    "لا قرار", "لا توجد عطلة", "لا عطلة",
]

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
            "Accept": "text/html,application/xhtml+xml,application/xml,*/*;q=0.8",
            "Accept-Language": "ar-IQ,ar;q=0.9,en;q=0.5",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", errors="replace")


def strip_html(value: str) -> str:
    value = re.sub(r"<br\s*/?>", "\n", value or "", flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = htmllib.unescape(value)
    return re.sub(r"[ \t ]+", " ", value).strip()


def parse_pmo(page: str) -> list:
    """يرجع [{guid, title, body, link, published}] من الصفحة الرئيسية لـ pmo.iq."""
    items, seen = [], set()
    for block in re.findall(
        r'<div class="entityContent">([\s\S]*?)</div>\s*</li>', page, flags=re.I
    ):
        links = re.findall(r'<a href="[^"]*?\??article=(\d+)">([\s\S]*?)</a>', block, re.I)
        if not links:
            continue
        article_id = links[0][0]
        if article_id in seen:
            continue
        seen.add(article_id)
        title = strip_html(links[0][1])
        body = "\n".join(t for t in (strip_html(x[1]) for x in links[1:]) if t)
        items.append({
            "guid": article_id,
            "title": title,
            "body": body or title,
            "link": f"https://pmo.iq/?article={article_id}",
            "published": None,
        })
    return items


def pmo_full(article: dict) -> dict:
    """يقرا خبر رئاسة الوزراء كامل ويرجع بس الفقرات اللي بيها تعطيل.

    قرار العطلة يجي فقرة وسط خبر الجلسة ("وبمناسبة ... قرر المجلس تعطيل الدوام
    الرسمي ليوم الخميس ...")، والصفحة الرئيسية تعرض بس أول الخبر.
    """
    page = fetch(article["link"])
    page = re.sub(r"</p>|<br\s*/?>|</div>|</h\d>", "\n", page, flags=re.I)
    paragraphs = [strip_html(p) for p in page.split("\n")]
    hits = [p for p in paragraphs if 20 < len(p) < 1500 and HOLIDAY_RE.search(p)]
    if not hits:
        return article
    hits = list(dict.fromkeys(hits))[:3]
    return dict(article, title=hits[0][:160], body="\n".join(hits))


def parse_rss(xml_text: str) -> list:
    """يرجع [{guid, title, body, link, published}] من RSS."""
    # بعض المواقع تحط كيانات HTML (مثل &nbsp;) بالـ RSS — نصلحها حتى ما يفشل التحليل.
    xml_text = re.sub(
        r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", xml_text
    )
    root = ET.fromstring(xml_text.encode("utf-8"))
    items = []
    for node in root.iter("item"):
        def text(tag):
            child = node.find(tag)
            return (child.text or "").strip() if child is not None else ""

        link = text("link")
        guid = text("guid") or link
        title = strip_html(text("title"))
        body = strip_html(text("description"))
        published = None
        raw_date = text("pubDate")
        if raw_date:
            try:
                published = email.utils.parsedate_to_datetime(raw_date)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=dt.timezone.utc)
            except (TypeError, ValueError):
                published = None
        if guid and title:
            items.append({
                "guid": guid,
                "title": title,
                "body": body or title,
                "link": link,
                "published": published,
            })
    return items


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


def strip_dateline(body: str) -> str:
    """يشيل مدينة المراسل من بداية الخبر ("شفق نيوز- بغداد ..."، "بغداد/ واع").

    مدينة المراسل مو المحافظة اللي يخصها القرار — قرار مجلس الوزراء
    يكتبونه "شفق نيوز- بغداد" وهو لكل العراق.
    """
    text = body.lstrip()
    aliases = sorted(
        (a for names in PROVINCE_ALIASES.values() for a in names), key=len, reverse=True
    )
    for alias in aliases:
        name = re.escape(alias.strip())
        # "وكالة- بغداد ..." / "وكالة – بغداد ..."
        m = re.match(rf"^([^\n]{{0,30}}?[-–—]\s*){name}(?=[\s،,:/])", text)
        if m:
            return text[: m.start(0) + len(m.group(1))] + text[m.end(0):]
        # "بغداد/ واع" / "بغداد - السومرية نيوز"
        m = re.match(rf"^{name}\s*[/\-–—]", text)
        if m:
            return text[m.end(0):]
    return body


# "من (يوم الأحد) 29 آذار ... ولغاية (الخميس) 2 نيسان" — كلمة المدى بين رقمين قريبين
RANGE_RE = re.compile(
    r"(?<!\w)(?:من|اعتبارا من|اعتباراً من)(?!\w)[^.\n]{0,40}?\d{1,2}[^.\n]{0,40}?"
    r"(?<!\w)(?:ولغاية|لغاية|ولحد|لحد|إلى|الى|حتى|ولغايه|لغايه)(?!\w)[^.\n]{0,40}?\d{1,2}"
)
MAX_RANGE_DAYS = 10


def date_range(text: str, dates: set) -> list:
    """"من 29 آذار ولغاية 2 نيسان" → كل الأيام بيناتهم. غير هذا → []."""
    if len(dates) != 2 or not RANGE_RE.search(text.translate(ARABIC_DIGITS)):
        return []
    first, last = sorted(dates)
    span = (last - first).days
    if not 1 <= span < MAX_RANGE_DAYS:
        return []
    return [first + dt.timedelta(days=i) for i in range(span + 1)]


def find_provinces(text: str) -> set:
    found = set()
    for province, aliases in PROVINCE_ALIASES.items():
        if any(alias in text for alias in aliases):
            found.add(province)
    return found


def classify(
    article_id: str,
    title: str,
    body: str,
    today: dt.date,
    *,
    source: str = "pmo",
    link: str = "",
    published: dt.datetime = None,
):
    """يرجع (kind, item, reason). kind = confirmed / pending / ignore."""
    config = SOURCES[source]
    trust = config["trust"]
    text = f"{title}\n{body}"
    if not HOLIDAY_RE.search(text):
        return "ignore", None, "مو خبر تعطيل"
    speculative = any(word in text for word in SPECULATION_WORDS)
    if speculative and trust == "private":
        return "ignore", None, "تخمين أو مطالبة أو نفي"

    reasons = []
    if trust == "private":
        reasons.append(f"مصدر خاص ({config['nameAr']}) — لازم تتأكد من الجهة الرسمية")
    if speculative:
        reasons.append("بيه كلمات تخمين أو نفي")
    has_school = any(word in text for word in SCHOOL_WORDS)
    has_gov = any(word in text for word in GOV_WORDS)
    school_only = has_school and (
        not any(word in text for word in STRONG_GOV_WORDS)
        or any(word in text for word in SCHOOL_ONLY_MARKERS)
        # العنوان يقول "مدارس" وما يذكر الدوائر = يخص المدارس
        or (any(word in title for word in SCHOOL_WORDS)
            and not any(word in title for word in STRONG_GOV_WORDS))
    )
    authorities = AUTHORITY_WORDS + (SCHOOL_AUTHORITY_WORDS if school_only else [])
    if trust == "state" and not any(word in text for word in authorities):
        reasons.append("ما مذكور منو أصدر القرار (الأمانة العامة / رئيس الوزراء / المحافظ)")

    # "غداً" تنحسب من يوم نشر الخبر، مو من وقت الفحص.
    base = published.astimezone(IRAQ_TZ).date() if published else today
    dates = find_dates(text, base)
    tomorrow = base + dt.timedelta(days=1)
    # كلمات كاملة بس: "غدا" داخل "بغداد" و"الأحد" داخل "الأحداث" ما تنحسب.
    mentions_tomorrow = bool(re.search(r"(?<!\w)(?:غداً|غدا|غد)(?!\w)", text))
    weekday_names = {i for name, i in WEEKDAYS.items() if re.search(rf"(?<!\w){name}(?!\w)", text)}
    # "تعطيل الدوام ... اليوم" (قرار الصبح لنفس اليوم)
    mentions_today = bool(re.search(
        r"(?:تعطيل|تعطل|يعطل|تعليق|تعلق|يعلق)\s+(?:ال)?دوام[^.؟!\n]{0,40}?(?<!\w)اليوم(?!\w)", text))

    holiday_date = None
    holiday_days = date_range(text, dates)
    if len(dates) == 1:
        holiday_date = next(iter(dates))
    elif holiday_days:
        # "من الأحد 29 آذار ولغاية الخميس 2 نيسان" (عطلة العيد) → خبر لكل يوم
        if holiday_days[-1] < today:
            return "ignore", None, "تاريخ فات"
        holiday_date = next(d for d in holiday_days if d >= today)
    elif len(dates) > 1:
        reasons.append("بيه أكثر من تاريخ (ممكن عطلة لأكثر من يوم)")
        holiday_date = min(dates)
    elif mentions_tomorrow:
        holiday_date = tomorrow
        if weekday_names and tomorrow.weekday() not in weekday_names:
            reasons.append("اسم اليوم بالخبر ما يطابق باجر")
    elif mentions_today:
        holiday_date = base
        reasons.append("التاريخ من كلمة اليوم (ماكو تاريخ مكتوب)")
        if weekday_names and base.weekday() not in weekday_names:
            reasons.append("اسم اليوم بالخبر ما يطابق اليوم")
    elif len(weekday_names) == 1:
        # "يوم الخميس" / "الخميس المقبل" = أقرب خميس بعد يوم نشر الخبر
        ahead = (next(iter(weekday_names)) - base.weekday()) % 7
        if ahead == 0:
            reasons.append("ما بيه تاريخ صريح")
        else:
            holiday_date = base + dt.timedelta(days=ahead)
            reasons.append("التاريخ من اسم اليوم (ماكو تاريخ مكتوب)")
    else:
        reasons.append("ما بيه تاريخ صريح")

    if holiday_date is not None:
        if holiday_date < today:
            return "ignore", None, "تاريخ فات"
        if holiday_date > today + dt.timedelta(days=MAX_DAYS_AHEAD):
            reasons.append("التاريخ بعيد (أكثر من 10 أيام)")
        if mentions_tomorrow and dates and tomorrow not in dates:
            reasons.append("يكول غداً بس التاريخ المكتوب غير")

    # خبر المدارس ينتشر بنوع "مدارس" (يبين بالأخبار، وما يغيّر حالة اليوم للدوائر).
    # يحتاج تأكيد من مصدر ثاني حتى ما ينتشر قرار عام بالغلط كأنه للمدارس بس.
    if school_only:
        reasons.append("يبين يخص المدارس بس (ينتشر بنوع مدارس)")
    if not HOLIDAY_RE.search(text) and not has_gov:
        reasons.append("ما مذكور تعطيل الدوام الرسمي بوضوح")

    scan = f"{title}\n{strip_dateline(body)}"
    # المحافظات بجمل التعطيل نفسها ("تقرر تعطيل الدوام ... في السليمانية وصلاح الدين")
    # مو بأي مكان بالخبر ("وفي بغداد 11 درجة" بخبر طقس).
    holiday_sentences = "\n".join(
        part for part in re.split(r"[.!؟\n]", scan) if HOLIDAY_RE.search(part)
    )
    provinces = find_provinces(holiday_sentences) or find_provinces(scan)
    # "وجّه محافظ صلاح الدين ..." — محافظة صاحب القرار أهم من أي مدينة ثانية بالخبر
    # ("سامراء تبعد 125 كم عن بغداد" ما تخلي القرار لبغداد).
    governed = {
        province for province, aliases in PROVINCE_ALIASES.items()
        if any(re.search(rf"(?:محافظ|محافظة|محافظ\s+محافظة)\s+{re.escape(a)}", scan) for a in aliases)
    }
    if governed and len(provinces) > 1:
        provinces = governed
    if any(word in text for word in EXCEPT_WORDS):
        reasons.append("بيه استثناء (عدا/باستثناء)")
    if any(word in text for word in ALL_WORDS) or not provinces:
        province = ALL_PROVINCES
    elif len(provinces) == 1:
        province = next(iter(provinces))
    else:
        # عدة محافظات (مثل زيارة الأربعين): ينقسم لخبر لكل محافظة بالـ main
        province = ALL_PROVINCES
        reasons.append("عدة محافظات: " + "، ".join(sorted(provinces)))

    short = hashlib.sha1(article_id.encode("utf-8")).hexdigest()[:10]
    item = {
        "id": f"{source}-{article_id if article_id.isdigit() else short}",
        "date": (holiday_date or tomorrow).isoformat(),
        "status": "holiday",
        "province": province,
        "titleAr": title[:160] or "قرار رسمي بتعطيل الدوام",
        "textAr": body[:2000],
        "sourceAr": config["nameAr"],
        "sourceKu": config["nameKu"],
        "sourceUrl": link if link.startswith("https://") else "",
        "publishedAt": dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds"),
        "auto": True,
    }
    if school_only:
        item["category"] = "school"
    if province == ALL_PROVINCES and len(provinces) > 1 and not any(w in text for w in ALL_WORDS):
        item["_provinces"] = sorted(provinces)
    if holiday_days:
        item["_dates"] = [d.isoformat() for d in holiday_days if d >= today]
    problems = validate_item({k: v for k, v in item.items() if not k.startswith("_")})
    if problems:
        reasons.extend(problems)
    # الإعلام الخاص: نزعجك بس إذا الخبر واضح (تاريخ + دوائر الدولة)، غير هذا نتجاهله.
    if trust == "private":
        weak = ("ما بيه تاريخ", "ما مذكور تعطيل", "ما يطابق", "التاريخ المكتوب غير")
        if any(any(w in r for w in weak) for r in reasons):
            return "ignore", None, "مصدر خاص وخبر مو واضح"
    return ("pending" if reasons else "confirmed"), item, "؛ ".join(reasons)


# ---------------- الرواتب ونتائج الامتحانات ----------------
# فعل الصرف/التمويل وبعده "رواتب" (ممكن بينهم كلمات، مثل "أطلقت وزارة المالية رواتب")
SALARY_RE = re.compile(
    r"(?:تمويل|تمول|موّلت|مولت|إطلاق|اطلاق|تطلق|أطلقت|اطلقت|صرف|توزيع|توزع)\s+(?:\S+\s+){0,3}?(?:ال)?رواتب"
)
SALARY_SCOPE = ["الموظفين", "موظفي", "رواتب شهر", "رواتب الشهر", "المتقاعدين"]
# رواتب فئات خاصة — مو "راتب الموظف" اللي الناس تنتظره
SALARY_EXCLUDE = ["الحشد", "الرعاية الاجتماعية", "عقود", "المحاضرين", "الأجور اليومية",
                  "التموينية", "المنحة", "منحة", "إعانة", "الطلبة"]
SALARY_AUTHORITY = ["وزارة المالية", "وزيرة المالية", "وزير المالية", "مصرف الرافدين",
                    "مصرف الرشيد", "حكومة إقليم", "مجلس الوزراء", "رئيس الوزراء"]
RESULTS_WORDS = ["إعلان نتائج", "اعلان نتائج", "إعلان النتائج", "اعلان النتائج",
                 "تعلن نتائج", "أعلنت نتائج", "اعلنت نتائج", "تطلق نتائج", "أطلقت نتائج", "اطلقت نتائج"]
RESULT_STAGES = ["السادس الإعدادي", "السادس الاعدادي", "الثالث المتوسط", "السادس الابتدائي",
                 "الدور الثاني", "الدور الثالث"]
RESULTS_EXAM_WORDS = ["امتحان", "الامتحانات", "الوزاري", "الدور الأول", "الدور الاول", "الدور الثاني",
                      "الدور الثالث", "السادس الإعدادي", "السادس الاعدادي", "الثالث المتوسط",
                      "السادس الابتدائي"]
RESULTS_EXCLUDE = ["القبول", "المسح", "الانتخابات", "التعداد", "مباراة", "الدوري", "التحقيق"]
RESULTS_AUTHORITY = ["وزارة التربية", "وزير التربية", "وزارة التعليم العالي", "وزير التعليم العالي",
                     "المديرية العامة للتربية"]
# كلمات تخلي الخبر "موعد" أو تأخير مو إعلان فعلي
NOTICE_SPECULATION = ["موعد", "قريباً", "قريبا", "خلال الأيام", "متى", "تأخر", "تأخير", "أزمة",
                      "تأجيل", "لم يتم", "لم تصرف", "عدم"]
KRG_WORDS = ["إقليم كوردستان", "إقليم كردستان", "اقليم كوردستان", "اقليم كردستان", "حكومة الإقليم",
             "حكومة إقليم", "موظفي الإقليم"]
KRG_PROVINCES = ["أربيل", "السليمانية", "دهوك"]


def classify_notice(
    article_id: str,
    title: str,
    body: str,
    today: dt.date,
    *,
    source: str = "pmo",
    link: str = "",
    published: dt.datetime = None,
):
    """خبر رواتب لو نتائج امتحانات؟ يرجع (kind, item, reason) مثل classify."""
    config = SOURCES[source]
    trust = config["trust"]
    text = f"{title}\n{body}"
    is_salary = bool(SALARY_RE.search(text)) and any(w in text for w in SALARY_SCOPE) \
        and not any(w in title for w in SALARY_EXCLUDE)
    # نتائج امتحانات بس — مو "نتائج المسح" ولا "نتائج القبول"
    is_results = (any(w in text for w in RESULTS_WORDS)
                  and any(w in text for w in RESULTS_EXAM_WORDS)
                  and not any(w in text for w in RESULTS_EXCLUDE))
    if not (is_salary or is_results):
        return "ignore", None, "مو خبر رواتب أو نتائج"
    if any(w in title for w in SPECULATION_WORDS + NOTICE_SPECULATION):
        return "ignore", None, "موعد أو تخمين أو تأخير، مو إعلان فعلي"
    base = published.astimezone(IRAQ_TZ).date() if published else today
    if base < today - dt.timedelta(days=2):
        return "ignore", None, "خبر قديم"

    category = "salary" if is_salary else "results"
    authorities = SALARY_AUTHORITY if is_salary else RESULTS_AUTHORITY
    reasons = []
    if trust == "private":
        reasons.append(f"مصدر خاص ({config['nameAr']}) — لازم تتأكد من الجهة الرسمية")
    if trust != "official" and not any(w in text for w in authorities):
        reasons.append("ما مذكور منو أصدر القرار")

    short = hashlib.sha1(article_id.encode("utf-8")).hexdigest()[:10]
    item = {
        "id": f"{source}-{article_id if article_id.isdigit() else short}",
        "date": base.isoformat(),
        "status": "work",
        "province": ALL_PROVINCES,
        "category": category,
        "titleAr": title[:160],
        "textAr": body[:2000],
        "sourceAr": config["nameAr"],
        "sourceKu": config["nameKu"],
        "sourceUrl": link if link.startswith("https://") else "",
        "publishedAt": dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds"),
        "auto": True,
    }
    if any(w in text for w in KRG_WORDS):
        item["_provinces"] = list(KRG_PROVINCES)
    reasons.extend(validate_item({k: v for k, v in item.items() if k != "_provinces"}))
    return ("pending" if reasons else "confirmed"), item, "؛ ".join(reasons)


def decision_key(item: dict) -> str:
    category = item.get("category", "dawam")
    text = item.get("titleAr", "") + " " + item.get("textAr", "")
    if category == "salary":
        # خبر رواتب واحد بالشهر لكل فئة (موظفين / متقاعدين)
        group = "retirees" if "المتقاعد" in item.get("titleAr", "") else "employees"
        return f"{item['date'][:7]}|{item['province']}|salary|{group}"
    if category == "results":
        stage = next((n for n in RESULT_STAGES if n in text), "")
        return f"{item['date']}|{item['province']}|results|{stage}"
    return f"{item['date']}|{item['province']}|{item['status']}|{category}"


# أسباب "خفيفة": الخبر ينتشر وحده إذا أكّده مصدر ثاني مستقل.
# أي سبب غيرها (تخمين، استثناء، تاريخ مو واضح...) = ما ينتشر أبداً.
SOFT_REASONS = ("مصدر خاص", "منو أصدر", "يخص المدارس", "عدة محافظات", "التاريخ من")
# ملاحظة: خبر رواتب/نتائج للإقليم ينقسم لمحافظاته الثلاث (_provinces) بدون سبب إضافي.
MIN_SOURCES = 2

# عطل ثابتة بالتقويم (نفس قائمة التطبيق: قانون العطل الرسمية + المناسبات الوطنية).
# خبر تعطيل لكل العراق بنفس اليوم ينتشر من مصدر واحد — التقويم هو التأكيد الثاني.
CALENDAR_DAYS = {(1, 1), (1, 6), (3, 16), (3, 21), (5, 1), (10, 3), (12, 10)}
CALENDAR_OK_REASONS = ("مصدر خاص", "منو أصدر")


def calendar_backed(item: dict, reason: str) -> bool:
    """خبر عطلة عامة يطابق عطلة معروفة بالتقويم وسببه بس "مصدر خاص"."""
    if item.get("category", "dawam") != "dawam" or item.get("status") != "holiday":
        return False
    if item.get("province") != ALL_PROVINCES or item.get("_provinces"):
        return False
    day = dt.date.fromisoformat(item["date"])
    if (day.month, day.day) not in CALENDAR_DAYS:
        return False
    return all(
        any(marker in part for marker in CALENDAR_OK_REASONS) for part in reason_parts(reason)
    )


def reason_parts(reason: str) -> list:
    return [part for part in reason.split("؛ ") if part]


def is_soft(reason: str) -> bool:
    return all(any(marker in part for marker in SOFT_REASONS) for part in reason_parts(reason))


def only_multi_province(reason: str) -> bool:
    parts = reason_parts(reason)
    return bool(parts) and all("عدة محافظات" in part for part in parts)


def split_provinces(item: dict) -> list:
    """خبر بيه عدة محافظات أو عدة أيام → خبر لكل محافظة ولكل يوم."""
    days = item.pop("_dates", None)
    provinces = item.pop("_provinces", None)
    items = [item]
    if provinces:
        items = [dict(item, province=province, id=f"{item['id']}-{index}")
                 for index, province in enumerate(provinces, 1)]
    if days and len(days) > 1:
        items = [dict(one, date=day, id=f"{one['id']}-d{index}")
                 for one in items for index, day in enumerate(days, 1)]
    elif days:
        items = [dict(one, date=days[0]) for one in items]
    return items


TRUST_RANK = {"official": 0, "state": 1, "private": 2}


def load_json(path: pathlib.Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def collect(source: str) -> list:
    config = SOURCES[source]
    page = fetch(config["url"])
    return parse_pmo(page) if config["kind"] == "pmo" else parse_rss(page)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="مصادر مفصولة بفارزة (مثل pmo,ina)")
    parser.add_argument("--seen", help="ملف الحالة (الحاسبة state/seen.json، GitHub state/seen_cloud.json)")
    parser.add_argument("--today", help="تاريخ اليوم للتجربة YYYY-MM-DD")
    args = parser.parse_args()

    today = dt.date.fromisoformat(args.today) if args.today else today_iraq()
    names = [n.strip() for n in args.only.split(",")] if args.only else list(SOURCES)
    unknown = [n for n in names if n not in SOURCES]
    if unknown:
        print(f"مصدر مو معروف: {unknown}")
        return 2
    seen_path = ROOT / args.seen if args.seen else SEEN_PATH

    seen = load_json(seen_path, {})
    news = load_json(NEWS_PATH, {"version": 1, "items": []})
    known_keys = {decision_key(i) for i in news["items"] if "date" in i}
    # القرارات اللي انتشرت من الحاسبة أو من GitHub — حتى ما يتكرر نفس الخبر
    for state_file in (ROOT / "state").glob("seen*.json"):
        known_keys.update(load_json(state_file, {}).get("_published", []))
    existing_ids = {item.get("id") for item in news["items"]}
    # أخبار تنتظر مصدر ثاني يأكدها. كل جهة (الحاسبة / GitHub) تكتب ملفها،
    # وتقرا ملف الثانية — حتى ما يصير تعارض بالرفع.
    candidates_path = seen_path.with_name(seen_path.name.replace("seen", "candidates", 1))
    def still_open(entry: dict) -> bool:
        # الرواتب والنتائج تاريخها يوم النشر: ننطيها يومين ينتظر تأكيد
        notice = entry["item"].get("category") in ("salary", "results")
        floor = today - dt.timedelta(days=2) if notice else today
        return entry["item"]["date"] >= floor.isoformat()

    own_waiting = [entry for entry in load_json(candidates_path, []) if still_open(entry)]
    other_waiting = []
    for state_file in (ROOT / "state").glob("candidates*.json"):
        if state_file != candidates_path:
            other_waiting += [entry for entry in load_json(state_file, []) if still_open(entry)]

    candidates, failures, summary = [], [], []
    for source in names:
        try:
            articles = collect(source)
        except Exception as error:  # noqa: BLE001 — مصدر واحد يفشل ما يوقف البقية
            failures.append(f"{source}: {error}")
            continue
        if not articles:
            failures.append(f"{source}: ما لگيت أخبار (يمكن الموقع تغيّر)")
            continue
        first_run = source not in seen
        seen_ids = set(seen.get(source, []))
        new_count = 0
        for article in articles:
            if article["guid"] in seen_ids:
                continue
            seen_ids.add(article["guid"])
            new_count += 1
            if first_run:
                continue
            if SOURCES[source]["kind"] == "pmo":
                try:
                    article = pmo_full(article)
                except Exception as error:  # noqa: BLE001 — نكمل بالمقدمة
                    print(f"تنبيه: {source} {article['guid']}: {error}")
            kind, item, reason = classify(
                article["guid"], article["title"], article["body"], today,
                source=source, link=article["link"], published=article["published"],
            )
            if kind == "ignore":
                kind, item, reason = classify_notice(
                    article["guid"], article["title"], article["body"], today,
                    source=source, link=article["link"], published=article["published"],
                )
            if kind != "ignore" and item and item["id"] not in existing_ids:
                candidates.append((kind, item, reason, source))
        seen[source] = list(seen_ids)[-500:]
        summary.append(f"{source}:{len(articles)}" + ("(أول مرة)" if first_run else f"/جديد {new_count}"))

    # نفس القرار من أكثر من موقع: نخلي الأوثق، ونطلّع المؤكد قبل المشكوك.
    candidates.sort(key=lambda c: (c[0] != "confirmed", TRUST_RANK[SOURCES[c[3]]["trust"]]))
    published, waiting, dropped = [], [], []

    def publish(item: dict) -> None:
        item.pop("_provinces", None)
        item.pop("_dates", None)
        news["items"].insert(0, item)
        published.append(item)
        known_keys.add(decision_key(item))
        existing_ids.add(item["id"])

    for kind, item, reason, source in candidates:
        if kind == "pending" and not is_soft(reason):
            dropped.append((item, reason))
            continue
        alone = kind == "confirmed" or calendar_backed(item, reason) or (
            only_multi_province(reason) and SOURCES[source]["trust"] != "private"
        )
        for one in split_provinces(item):
            key = decision_key(one)
            if key in known_keys:
                continue
            if alone:
                publish(one)
                continue
            entry = {"key": key, "source": source, "item": one, "reason": reason}
            if not any(e["key"] == key and e["source"] == source for e in own_waiting):
                own_waiting.append(entry)
                waiting.append(entry)

    # تأكيد من أكثر من موقع: نفس القرار (تاريخ + محافظة + نوع) من مصدرين مختلفين → ينتشر.
    groups = {}
    for entry in own_waiting + other_waiting:
        if entry["key"] not in known_keys:
            groups.setdefault(entry["key"], []).append(entry)
    for key, entries in groups.items():
        if len({e["source"] for e in entries}) < MIN_SOURCES:
            continue
        best = min(entries, key=lambda e: TRUST_RANK[SOURCES[e["source"]]["trust"]])
        item = dict(best["item"])
        others = sorted({SOURCES[e["source"]]["nameAr"] for e in entries} - {item["sourceAr"]})
        item["textAr"] = (item.get("textAr", "") + "\n\nأكدته أيضاً: " + "، ".join(others)).strip()
        if item["id"] not in existing_ids:
            item["publishedAt"] = dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds")
            publish(item)
    own_waiting = [e for e in own_waiting if e["key"] not in known_keys][-200:]

    if published:
        news["updatedAt"] = dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds")
        save_json(NEWS_PATH, news)
    seen.pop("_decisions", None)
    seen["_published"] = sorted(k for k in known_keys if k >= today.isoformat())[-200:]
    save_json(seen_path, seen)
    save_json(candidates_path, own_waiting)
    LAST_CHECK_PATH.write_text(today.isoformat() + "\n", encoding="utf-8")

    print(
        f"المصادر: {' '.join(summary)} | انتشر: {len(published)} | "
        f"ينتظر مصدر ثاني: {len(waiting)} | انترك: {len(dropped)}"
        + (f" | فشل: {'؛ '.join(failures)}" if failures else "")
    )
    for item in published:
        print("  ✅", item["date"], item["province"], item["sourceAr"], item["titleAr"])
    for entry in waiting:
        print("  ⏳", entry["item"]["sourceAr"], entry["item"]["titleAr"], "—", entry["reason"])
    for item, reason in dropped:
        print("  ✖", item["sourceAr"], item["titleAr"], "—", reason)
    return 2 if len(failures) == len(names) else 0


if __name__ == "__main__":
    sys.exit(main())
