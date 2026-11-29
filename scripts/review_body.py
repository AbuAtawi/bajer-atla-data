"""نص طلب المراجعة (Pull Request) لخبر مشكوك بيه."""

import json
import sys

entry = json.load(open(sys.argv[1], encoding="utf-8"))
item = entry["item"]
lines = [
    "## خبر يحتاج موافقتك قبل النشر",
    "",
    f"**ليش ما انتشر تلقائياً:** {entry.get('reason', '')}",
    "",
    f"- **العنوان:** {item['titleAr']}",
    f"- **التاريخ المقترح:** {item['date']}",
    f"- **المحافظة:** {item['province']}",
    f"- **المصدر:** {item.get('sourceUrl', '')}",
    "",
    "> " + item.get("textAr", "").replace("\n", "\n> "),
    "",
    "---",
    "✅ **للنشر:** اضغط Merge.",
    "✏️ **للتعديل** (التاريخ أو المحافظة): عدّل news.json بهذا الفرع ثم Merge.",
    "❌ **للرفض:** اضغط Close.",
]
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(lines))
