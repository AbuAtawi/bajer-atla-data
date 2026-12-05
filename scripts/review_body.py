"""نص طلب المراجعة (Issue) لخبر مشكوك بيه.

الخبر نفسه ينحفظ داخل النص (بين علامات ITEM) حتى سكربت الموافقة
(approve_issue.py) يطلّعه وينشره لما تكتب /نشر.

الاستعمال: python scripts/review_body.py pending/xxx.json title
           python scripts/review_body.py pending/xxx.json body @owner
"""

import json
import sys

CATEGORY = {"dawam": "الدوام الرسمي (دوائر الدولة)", "school": "المدارس والجامعات",
            "hours": "أوقات الدوام", "salary": "الرواتب"}
ITEM_START = "<!-- ITEM"
ITEM_END = "ITEM -->"


def title(entry: dict) -> str:
    return ("مراجعة: " + entry["item"]["titleAr"])[:200]


def build(entry: dict, mention: str = "") -> str:
    item = entry["item"]
    province = "كل العراق" if item.get("province") == "الكل" else item.get("province", "")
    lines = [
        "## خبر يحتاج موافقتك قبل النشر" + (f" {mention}" if mention else ""),
        "",
        f"**ليش ما انتشر تلقائياً:** {entry.get('reason', '')}",
        "",
        f"- **العنوان:** {item['titleAr']}",
        f"- **التاريخ المقترح:** {item['date']}",
        f"- **المحافظة:** {province}",
        f"- **النوع:** {CATEGORY.get(item.get('category', 'dawam'), '')}",
        f"- **المصدر:** {item.get('sourceAr', '')} {item.get('sourceUrl', '')}".rstrip(),
        "",
        "> " + item.get("textAr", "").replace("\n", "\n> "),
        "",
        "---",
        "✅ **للنشر:** اكتب تعليق `/نشر`",
        "✏️ **للنشر ويا تعديل:** نفس السطر، مثلاً `/نشر 2026-12-04 بغداد مدارس`"
        " (تاريخ، محافظة أو `الكل`، `مدارس` أو `دوام`)",
        "❌ **للرفض:** اكتب تعليق `/رفض`",
        "",
        "بس تعليقك إنت ينحسب. التطبيقات تتحدث خلال ساعة من النشر.",
        "",
        ITEM_START,
        # "-->" داخل النص يسد التعليق قبل وقته؛ نكتب ">" بصيغة JSON المهرّبة (backslash u003e)
        json.dumps(item, ensure_ascii=False, indent=1).replace("-->", "--" + chr(92) + "u003e"),
        ITEM_END,
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    entry = json.load(open(sys.argv[1], encoding="utf-8"))
    mode = sys.argv[2] if len(sys.argv) > 2 else "body"
    sys.stdout.reconfigure(encoding="utf-8")
    if mode == "title":
        print(title(entry))
    else:
        print(build(entry, sys.argv[3] if len(sys.argv) > 3 else ""))
