"""ينفّذ قرارك على طلب مراجعة (Issue): /نشر أو /رفض.

يقرا من متغيرات البيئة:
  ISSUE_BODY    نص الـ Issue (بيه الخبر بين علامات ITEM)
  COMMENT_BODY  تعليقك
يكتب بـ GITHUB_OUTPUT: action=publish/reject/none
ويطبع رد بالعربي (الـ workflow يحطه تعليق على الـ Issue).
يرجع 1 إذا ما گدر ينشر (والسبب بالرد).

أمثلة تعليق:
  /نشر
  /نشر 2026-12-04
  /نشر 2026-12-04 بغداد مدارس
  /رفض
"""

import datetime as dt
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from news_rules import ALL_PROVINCES, IRAQ_TZ, PROVINCES, today_iraq, validate_item  # noqa: E402
from review_body import ITEM_END, ITEM_START  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWS = ROOT / "news.json"
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
PUBLISH = ("/نشر", "/publish")
REJECT = ("/رفض", "/reject")
CATEGORY_WORDS = {"مدارس": "school", "المدارس": "school", "دوام": "dawam", "الدوائر": "dawam", "دوائر": "dawam"}
ALL_WORDS = {"الكل", "كل", "العراق", "كل_العراق"}


def extract_item(body: str):
    start = body.find(ITEM_START)
    end = body.find(ITEM_END, start + 1)
    if start < 0 or end < 0:
        return None
    try:
        return json.loads(body[start + len(ITEM_START):end])
    except json.JSONDecodeError:
        return None


def parse_command(comment: str):
    """يرجع (action, words) من أول سطر بيه أمر."""
    for line in comment.replace("\r\n", "\n").split("\n"):
        line = line.strip().translate(ARABIC_DIGITS)
        if line.startswith(PUBLISH):
            return "publish", line.split()[1:]
        if line.startswith(REJECT):
            return "reject", []
    return "none", []


def apply_edits(item: dict, words: list) -> list:
    """يطبّق التعديلات اللي بالتعليق. يرجع قائمة كلمات ما انفهمت."""
    unknown = []
    rest = " ".join(words)
    # أسماء محافظات من كلمتين (ذي قار، صلاح الدين)
    for name in sorted(PROVINCES, key=len, reverse=True):
        if name in rest:
            item["province"] = name
            rest = rest.replace(name, " ")
    for word in rest.split():
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", word):
            y, m, d = (int(x) for x in word.split("-"))
            try:
                item["date"] = dt.date(y, m, d).isoformat()
            except ValueError:
                unknown.append(word)
        elif word in CATEGORY_WORDS:
            item["category"] = CATEGORY_WORDS[word]
        elif word in ALL_WORDS:
            item["province"] = ALL_PROVINCES
        else:
            unknown.append(word)
    return unknown


def publish(item: dict, today: dt.date) -> tuple:
    """يرجع (ok, رسالة)."""
    problems = validate_item(item)
    if problems:
        return False, "❌ ما انتشر — بيه غلط:\n" + "\n".join(f"- {p}" for p in problems)
    if item["date"] < today.isoformat():
        return False, (f"❌ ما انتشر — التاريخ {item['date']} فات.\n"
                       "إذا تريده ينتشر بتاريخ ثاني اكتب مثلاً `/نشر 2026-12-10`.")
    news = json.loads(NEWS.read_text(encoding="utf-8"))
    if any(existing.get("id") == item["id"] for existing in news["items"]):
        return True, "ℹ️ هذا الخبر منشور من قبل."
    item["publishedAt"] = dt.datetime.now(IRAQ_TZ).isoformat(timespec="seconds")
    news["items"].insert(0, item)
    news["updatedAt"] = item["publishedAt"]
    NEWS.write_text(json.dumps(news, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    province = "كل العراق" if item["province"] == ALL_PROVINCES else item["province"]
    kind = "مدارس" if item.get("category") == "school" else "دوام رسمي"
    return True, (f"✅ انتشر: {item['date']} — {province} — {kind}.\n"
                  "التطبيقات تتحدث خلال ساعة.")


def set_output(action: str) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"action={action}\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    action, words = parse_command(os.environ.get("COMMENT_BODY", ""))
    if action == "none":
        set_output("none")
        return 0
    if action == "reject":
        set_output("reject")
        print("❌ انرفض — ما راح ينتشر.")
        return 0
    item = extract_item(os.environ.get("ISSUE_BODY", ""))
    if item is None:
        set_output("error")
        print("❌ ما لگيت الخبر داخل الطلب (يمكن انعدّل نصه). انشره من نموذج 📢 نشر خبر.")
        return 1
    unknown = apply_edits(item, words)
    if unknown:
        set_output("error")
        print("❌ ما فهمت: " + " ".join(unknown)
              + "\nاكتب مثلاً `/نشر 2026-12-04 بغداد مدارس` أو بس `/نشر`.")
        return 1
    ok, message = publish(item, today_iraq())
    set_output("publish" if ok else "error")
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
