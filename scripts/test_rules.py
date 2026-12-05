"""اختبارات قواعد السحب التلقائي: python -m unittest discover -s scripts -p test_*.py"""

import datetime as dt
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch_official import classify, find_dates  # noqa: E402
from news_rules import validate_news  # noqa: E402

TODAY = dt.date(2026, 11, 29)  # الأحد


class ClassifyTest(unittest.TestCase):
    def test_clear_national_decision_is_confirmed(self):
        kind, item, reason = classify(
            "1",
            "الأمانة العامة لمجلس الوزراء تعلن تعطيل الدوام الرسمي يوم الثلاثاء 1/12/2026",
            "تقرر تعطيل الدوام الرسمي في جميع الوزارات ودوائر الدولة في جميع المحافظات",
            TODAY,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["date"], "2026-12-01")
        self.assertEqual(item["province"], "الكل")

    def test_tomorrow_with_matching_weekday_is_confirmed(self):
        kind, item, reason = classify(
            "2",
            "تعطيل الدوام الرسمي غداً الاثنين",
            "قرر رئيس مجلس الوزراء تعطيل الدوام الرسمي في الدوائر الحكومية غداً الاثنين",
            TODAY,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["date"], "2026-11-30")

    def test_tomorrow_with_wrong_weekday_is_pending(self):
        kind, _, reason = classify(
            "3", "تعطيل الدوام الرسمي غداً الخميس", "تعطيل الدوام الرسمي في الدوائر", TODAY
        )
        self.assertEqual(kind, "pending")
        self.assertIn("اسم اليوم", reason)

    def test_no_date_is_pending(self):
        kind, _, reason = classify(
            "4", "تعطيل الدوام الرسمي بمناسبة ذكرى", "تعطيل الدوام الرسمي في الدوائر", TODAY
        )
        self.assertEqual(kind, "pending")
        self.assertIn("تاريخ", reason)

    def test_schools_only_is_pending(self):
        kind, _, reason = classify(
            "5", "تعطيل الدوام في المدارس يوم 1/12/2026", "تعطيل دوام الطلبة في المدارس", TODAY
        )
        self.assertEqual(kind, "pending")
        self.assertIn("المدارس", reason)

    def test_single_province(self):
        kind, item, reason = classify(
            "6",
            "تعطيل الدوام الرسمي في محافظة البصرة يوم 1/12/2026",
            "تعطيل الدوام الرسمي في دوائر محافظة البصرة",
            TODAY,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["province"], "البصرة")

    def test_two_provinces_is_pending(self):
        kind, _, _ = classify(
            "7",
            "تعطيل الدوام الرسمي في النجف وكربلاء يوم 1/12/2026",
            "تعطيل الدوام الرسمي في الدوائر",
            TODAY,
        )
        self.assertEqual(kind, "pending")

    def test_exception_is_pending(self):
        kind, _, _ = classify(
            "8",
            "تعطيل الدوام الرسمي يوم 1/12/2026 عدا إقليم كردستان",
            "تعطيل الدوام الرسمي في الدوائر",
            TODAY,
        )
        self.assertEqual(kind, "pending")

    def test_past_date_is_ignored(self):
        kind, _, _ = classify(
            "9", "تعطيل الدوام الرسمي يوم 3/10/2026", "تعطيل الدوام الرسمي في الدوائر", TODAY
        )
        self.assertEqual(kind, "ignore")

    def test_unrelated_news_is_ignored(self):
        kind, _, _ = classify("10", "رئيس الوزراء يستقبل وفداً", "اجتماع", TODAY)
        self.assertEqual(kind, "ignore")

    def test_month_name_date(self):
        self.assertEqual(
            find_dates("يوم الثلاثاء الموافق ١ كانون الأول ٢٠٢٦", TODAY),
            {dt.date(2026, 12, 1)},
        )


class SourceTrustTest(unittest.TestCase):
    TITLE = "الأمانة العامة لمجلس الوزراء تعلن تعطيل الدوام الرسمي يوم الثلاثاء 1/12/2026"
    BODY = "تعطيل الدوام الرسمي في دوائر الدولة في جميع المحافظات"

    def test_state_media_with_authority_is_confirmed(self):
        kind, item, reason = classify("g1", self.TITLE, self.BODY, TODAY, source="ina",
                                      link="https://www.ina.iq/1")
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["sourceAr"], "وكالة الأنباء العراقية (واع)")
        self.assertTrue(item["id"].startswith("ina-"))

    def test_state_media_without_authority_is_pending(self):
        kind, _, reason = classify(
            "g2", "تعطيل الدوام الرسمي يوم 1/12/2026", "تعطيل الدوام في الدوائر", TODAY,
            source="sabaah",
        )
        self.assertEqual(kind, "pending")
        self.assertIn("منو أصدر", reason)

    def test_private_media_is_always_pending(self):
        kind, _, reason = classify("g3", self.TITLE, self.BODY, TODAY, source="shafaq")
        self.assertEqual(kind, "pending")
        self.assertIn("مصدر خاص", reason)

    def test_private_speculation_is_ignored(self):
        kind, _, _ = classify(
            "g4", "هل سيتم تعطيل الدوام الرسمي غداً؟", "توقعات بعطلة رسمية", TODAY,
            source="sumaria",
        )
        self.assertEqual(kind, "ignore")

    def test_private_school_news_without_date_is_ignored(self):
        kind, _, _ = classify(
            "g6", "اجتماع طارئ بشأن تعليق الدوام في المدارس", "تعليق الدوام للطلبة",
            TODAY, source="shafaq",
        )
        self.assertEqual(kind, "ignore")

    def test_tomorrow_counts_from_publish_date(self):
        # نُشر ليلة السبت 28/11 ويكول "غداً الأحد" → الأحد 29/11 (اليوم)، مو الاثنين
        published = dt.datetime(2026, 11, 28, 18, 0, tzinfo=dt.timezone.utc)  # 9 بالليل بغداد
        kind, item, reason = classify(
            "g5", "رئيس مجلس الوزراء يقرر تعطيل الدوام الرسمي غداً الأحد",
            "تعطيل الدوام الرسمي في دوائر الدولة", TODAY,
            source="ina", published=published,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["date"], "2026-11-29")


class RssTest(unittest.TestCase):
    def test_parse_rss(self):
        from fetch_official import parse_rss
        items = parse_rss(
            '<?xml version="1.0"?><rss><channel><item><title>تعطيل الدوام</title>'
            "<link>https://www.ina.iq/1</link><guid>https://www.ina.iq/1</guid>"
            "<pubDate>Sat, 28 Nov 2026 21:00:00 +0300</pubDate>"
            "<description>&lt;p&gt;نص&lt;/p&gt;</description></item></channel></rss>"
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["body"], "نص")
        self.assertEqual(items[0]["published"].day, 28)


class IssueFormTest(unittest.TestCase):
    BODY = (
        "### التاريخ\n\n١/١٢/٢٠٢٦\n\n### الحالة\n\nعطلة\n\n### المحافظة\n\nالبصرة\n\n"
        "### العنوان\n\nتعطيل الدوام الرسمي في البصرة\n\n### التفاصيل (اختياري)\n\n_No response_\n\n"
        "### الجهة المصدرة (اختياري)\n\nمحافظ البصرة\n\n### رابط المصدر (اختياري)\n\n_No response_\n"
    )

    def test_parse_form(self):
        from issue_to_news import parse_date, parse_form
        form = parse_form(self.BODY)
        self.assertEqual(form["province"], "البصرة")
        self.assertEqual(form["source"], "محافظ البصرة")
        self.assertNotIn("text", form)
        self.assertEqual(parse_date(form["date"]), "2026-12-01")
        self.assertEqual(parse_date("2026-12-01"), "2026-12-01")
        with self.assertRaises(ValueError):
            parse_date("باچر")


class ValidateTest(unittest.TestCase):
    def test_bad_items_are_reported(self):
        errors = validate_news(
            {"items": [{"id": "a", "date": "2026-13-01", "status": "x",
                        "province": "مدري", "titleAr": "t"}]}
        )
        self.assertTrue(any("التاريخ" in e for e in errors))
        self.assertTrue(any("status" in e for e in errors))
        self.assertTrue(any("المحافظة" in e for e in errors))


class SchoolNewsTest(unittest.TestCase):
    # الخبر الحقيقي اللي فات (السومرية، ليلة الأربعاء 2/12/2026)
    TITLE = "وزير التربية يقرر تعطيل الدوام الرسمي في المدارس يوم غد الخميس"
    BODY = ("قرر وزير التربية عبد الكريم عبطان، تعطيل الدوام الرسمي في المدارس "
            "يوم غد الخميس في جميع المحافظات")
    PUBLISHED = dt.datetime(2026, 12, 2, 19, 16, tzinfo=dt.timezone.utc)  # 10:16 بالليل بغداد

    def test_minister_of_education_holiday_is_school_and_pending(self):
        kind, item, reason = classify(
            "s1", self.TITLE, self.BODY, dt.date(2026, 12, 2), source="sumaria",
            link="https://www.alsumaria.tv/news/1", published=self.PUBLISHED,
        )
        self.assertEqual(kind, "pending")
        self.assertEqual(item["category"], "school")
        self.assertEqual(item["date"], "2026-12-03")
        self.assertEqual(item["province"], "الكل")
        self.assertIn("المدارس", reason)

    def test_state_media_accepts_education_ministry_as_authority(self):
        kind, item, reason = classify(
            "s2", self.TITLE, self.BODY, dt.date(2026, 12, 2), source="ina",
            published=self.PUBLISHED,
        )
        self.assertNotIn("منو أصدر", reason)
        self.assertEqual(item["category"], "school")

    def test_general_decision_mentioning_schools_stays_dawam(self):
        kind, item, reason = classify(
            "s3",
            "الأمانة العامة لمجلس الوزراء تعلن تعطيل الدوام الرسمي يوم الثلاثاء 1/12/2026",
            "تعطيل الدوام الرسمي في دوائر الدولة والمدارس والجامعات في جميع المحافظات",
            TODAY,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertNotIn("category", item)


class ApproveIssueTest(unittest.TestCase):
    ITEM = {
        "id": "sumaria-abc", "date": "2026-12-03", "status": "holiday", "province": "الكل",
        "titleAr": "تعطيل الدوام في المدارس", "textAr": "نص بيه --> علامة", "category": "school",
        "sourceAr": "السومرية", "sourceUrl": "https://www.alsumaria.tv/news/1", "auto": True,
    }

    def test_item_round_trips_through_issue_body(self):
        from approve_issue import extract_item
        from review_body import build
        body = build({"item": self.ITEM, "reason": "مصدر خاص"}, "@owner")
        self.assertEqual(body[body.find("<!-- ITEM"):].count("-->"), 1)  # بس نهاية التعليق
        self.assertEqual(extract_item(body), self.ITEM)

    def test_parse_command(self):
        from approve_issue import parse_command
        self.assertEqual(parse_command("/نشر"), ("publish", []))
        self.assertEqual(parse_command("تمام" + chr(13) + chr(10) + "/نشر ٢٠٢٦-١٢-٠٤ بغداد"),
                         ("publish", ["2026-12-04", "بغداد"]))
        self.assertEqual(parse_command("/رفض"), ("reject", []))
        self.assertEqual(parse_command("شكراً"), ("none", []))

    def test_apply_edits(self):
        from approve_issue import apply_edits
        item = dict(self.ITEM)
        self.assertEqual(apply_edits(item, ["2026-12-4", "ذي", "قار", "دوام"]), [])
        self.assertEqual((item["date"], item["province"], item["category"]),
                         ("2026-12-04", "ذي قار", "dawam"))
        self.assertEqual(apply_edits(item, ["الكل"]), [])
        self.assertEqual(item["province"], "الكل")
        self.assertEqual(apply_edits(item, ["باچر"]), ["باچر"])

    def test_past_date_is_refused(self):
        import approve_issue
        ok, message = approve_issue.publish(dict(self.ITEM), dt.date(2026, 12, 5))
        self.assertFalse(ok)
        self.assertIn("فات", message)


if __name__ == "__main__":
    unittest.main()
