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


class AutoPublishTest(unittest.TestCase):
    """كلشي تلقائي: الخبر المشكوك بيه شك خفيف ينتشر أول ما يأكده موقع ثاني."""

    TODAY = "2026-12-02"
    PUBLISHED = dt.datetime(2026, 12, 2, 19, 16, tzinfo=dt.timezone.utc)

    def run_fetch(self, articles_by_source, tmp):
        import fetch_official as fo
        saved = (fo.ROOT, fo.NEWS_PATH, fo.SEEN_PATH, fo.LAST_CHECK_PATH, fo.collect, sys.argv)
        saved_fetch = fo.fetch
        try:
            fo.fetch = lambda url: getattr(self, "PAGE", "")  # بدون إنترنت بالاختبار
            fo.ROOT = tmp
            fo.NEWS_PATH = tmp / "news.json"
            fo.SEEN_PATH = tmp / "state" / "seen.json"
            fo.LAST_CHECK_PATH = tmp / "state" / "last_check.txt"
            fo.collect = lambda source: articles_by_source[source]
            sys.argv = ["x", "--only", ",".join(articles_by_source), "--today", self.TODAY]
            fo.main()
            import json
            return json.loads(fo.NEWS_PATH.read_text(encoding="utf-8"))["items"]
        finally:
            fo.ROOT, fo.NEWS_PATH, fo.SEEN_PATH, fo.LAST_CHECK_PATH, fo.collect, sys.argv = saved
            fo.fetch = saved_fetch

    def article(self, guid, title, body):
        return {"guid": guid, "title": title, "body": body, "link": "https://example.iq/" + guid,
                "published": self.PUBLISHED}

    def setUp(self):
        import json
        import tempfile
        self._dir = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._dir.name)
        (self.tmp / "state").mkdir()
        (self.tmp / "news.json").write_text('{"version": 1, "items": []}', encoding="utf-8")
        seen = {s: [] for s in ("sumaria", "shafaq", "964")}
        (self.tmp / "state" / "seen.json").write_text(json.dumps(seen), encoding="utf-8")

    def tearDown(self):
        self._dir.cleanup()

    SCHOOL = ("وزير التربية يقرر تعطيل الدوام الرسمي في المدارس يوم غد الخميس",
              "قرر وزير التربية تعطيل الدوام الرسمي في المدارس يوم غد الخميس في جميع المحافظات")

    def test_one_private_source_waits(self):
        items = self.run_fetch({"sumaria": [self.article("a1", *self.SCHOOL)]}, self.tmp)
        self.assertEqual(items, [])

    def test_second_source_publishes_automatically(self):
        self.run_fetch({"sumaria": [self.article("a1", *self.SCHOOL)]}, self.tmp)
        items = self.run_fetch({"shafaq": [self.article("b1", *self.SCHOOL)]}, self.tmp)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["date"], "2026-12-03")
        self.assertEqual(items[0]["category"], "school")
        self.assertIn("أكدته أيضاً", items[0]["textAr"])
        # مصدر ثالث بنفس القرار ما يكرره
        items = self.run_fetch({"964": [self.article("c1", *self.SCHOOL)]}, self.tmp)
        self.assertEqual(len(items), 1)

    def test_speculation_never_publishes(self):
        text = ("هل سيتم تعطيل الدوام الرسمي غداً؟", "توقعات بعطلة رسمية")
        items = self.run_fetch({"sumaria": [self.article("a1", *text)],
                                "shafaq": [self.article("b1", *text)]}, self.tmp)
        self.assertEqual(items, [])


class CalendarAndDatelineTest(AutoPublishTest):
    """خميس 10 كانون الأول 2026: قرار مجلس الوزراء وصل من شفق بس، وانحسب لبغداد بالغلط."""

    # اختبارات الأب مكتوبة ليوم ثاني
    test_one_private_source_waits = None
    test_second_source_publishes_automatically = None
    test_speculation_never_publishes = None

    TODAY = "2026-12-08"
    PUBLISHED = dt.datetime(2026, 12, 8, 18, 0, tzinfo=dt.timezone.utc)
    VICTORY = ("الحكومة العراقية تعطل الدوام الرسمي ليوم الخميس",
               "شفق نيوز- بغداد قرر مجلس الوزراء العراقي، يوم الثلاثاء، تعطيل الدوام الرسمي "
               "في المؤسسات الحكومية، يوم الخميس الموافق 10 كانون الأول/ديسمبر 2026. "
               "وذكر المكتب الإعلامي لرئيس مجلس الوزراء أن القرار بمناسبة ذكرى النصر.")

    def test_reporter_city_is_not_the_province(self):
        from fetch_official import classify
        _, item, _ = classify("v1", *self.VICTORY, dt.date(2026, 12, 8), source="shafaq",
                              link="https://shafaq.com/v1", published=self.PUBLISHED)
        self.assertEqual(item["province"], "الكل")
        _, item, _ = classify("s1", "تعطيل الدوام في مدارس سامراء غداً",
                              "شفق نيوز- صلاح الدين وجّه محافظ صلاح الدين بتعطيل الدوام الرسمي "
                              "في مدارس سامراء غداً", dt.date(2026, 12, 8), source="shafaq",
                              link="https://shafaq.com/s1", published=self.PUBLISHED)
        self.assertEqual(item["province"], "صلاح الدين")

    def test_calendar_holiday_publishes_from_one_source(self):
        items = self.run_fetch({"shafaq": [self.article("v1", *self.VICTORY)]}, self.tmp)
        self.assertEqual([(i["date"], i["province"]) for i in items], [("2026-12-10", "الكل")])

    def test_governor_decision_still_needs_second_source(self):
        text = ("محافظ النجف يعطل الدوام الرسمي غداً", "وجّه محافظ النجف بتعطيل الدوام الرسمي غداً الأربعاء.")
        items = self.run_fetch({"shafaq": [self.article("v2", *text)]}, self.tmp)
        self.assertEqual(items, [])

    def test_weekday_that_does_not_match_the_date_never_publishes(self):
        # 9/12/2026 أربعاء مو خميس
        text = (self.VICTORY[0], self.VICTORY[1].replace("10 كانون الأول", "9 كانون الأول"))
        items = self.run_fetch({"shafaq": [self.article("v3", *text)]}, self.tmp)
        self.assertEqual(items, [])


class RealNewsDec2026Test(unittest.TestCase):
    """أخبار حقيقية من كانون الأول 2026 انقرت غلط."""

    PUB = dt.datetime(2026, 12, 12, 18, 30, tzinfo=dt.timezone.utc)

    def run_classify(self, title, body, source):
        from fetch_official import classify
        return classify("g", title, body, dt.date(2026, 12, 12), source=source,
                        link="https://example.iq/g", published=self.PUB)

    def test_verb_form_is_a_holiday(self):
        kind, item, _ = self.run_classify(
            "صلاح الدين تعطل الدوام في مدارس سامراء وبلد والدجيل يوم غد الأحد",
            "صلاح الدين تعطل الدوام في مدارس سامراء وبلد والدجيل يوم غد الأحد", "ina")
        self.assertEqual(kind, "pending")
        self.assertEqual((item["date"], item["province"], item.get("category")),
                         ("2026-12-13", "صلاح الدين", "school"))

    def test_schools_only_with_negated_offices_and_far_city(self):
        _, item, reason = self.run_classify(
            "صلاح الدين تعطل الدوام الرسمي في مدارس سامراء وبلد والدجيل غداً",
            "شفق نيوز- صلاح الدين وجّه محافظ صلاح الدين، يوم السبت، بتعطيل الدوام الرسمي في "
            "المدارس فقط، يوم غد الأحد، في أقضية سامراء وبلد والدجيل. ولا يشمل بقية الدوائر "
            "والمؤسسات الحكومية. وتقع سامراء على بعد 125 كيلومترا شمال بغداد.", "shafaq")
        self.assertEqual((item["province"], item.get("category")), ("صلاح الدين", "school"))
        self.assertNotIn("عدة محافظات", reason)

    def test_contract_salaries_are_not_employee_salaries(self):
        from fetch_official import classify_notice
        kind, _, _ = classify_notice(
            "s", "المالية العراقية توجّه بصرف رواتب عقود الـ10 آلاف في البصرة",
            "وجّه وزير المالية بالمباشرة بإجراءات صرف رواتب موظفي عقود الـ10 آلاف في محافظة البصرة.",
            dt.date(2026, 12, 8), source="shafaq", link="https://example.iq/s", published=self.PUB)
        self.assertEqual(kind, "ignore")

    def test_pmo_session_paragraph(self):
        import fetch_official as fo
        page = ("<html><p>ترأس رئيس مجلس الوزراء الجلسة الاعتيادية الحادية والثلاثين.</p>"
                "<p>وبمناسبة الذكرى التاسعة لإعلان النصر، قرر المجلس تعطيل الدوام الرسمي ليوم "
                "الخميس الموافق 10 كانون الأول 2026.</p><p>ووافق على طريق التنمية.</p></html>")
        saved = fo.fetch
        try:
            fo.fetch = lambda url: page
            art = fo.pmo_full({"guid": "4921", "title": "يترأس الجلسة", "body": "مقدمة",
                               "link": "https://pmo.iq/?article=4921", "published": None})
        finally:
            fo.fetch = saved
        kind, item, _ = fo.classify(art["guid"], art["title"], art["body"], dt.date(2026, 12, 8),
                                    source="pmo", link=art["link"])
        self.assertEqual((kind, item["date"], item["province"]), ("confirmed", "2026-12-10", "الكل"))


class RealNewsDec2026MoreTest(RealNewsDec2026Test):
    test_verb_form_is_a_holiday = None
    test_schools_only_with_negated_offices_and_far_city = None
    test_contract_salaries_are_not_employee_salaries = None
    test_pmo_session_paragraph = None

    def test_dual_verb(self):
        kind, item, _ = self.run_classify(
            "الصقيع والثلوج يعطلان دوام المدارس في السليمانية وحاج عمران",
            "قررت مديرية تربية السليمانية تعطيل الدوام في المدارس يوم غد الأحد بسبب الثلوج.", "almada")
        self.assertNotEqual(kind, "ignore")
        self.assertEqual(item["province"], "السليمانية")

    def test_weather_numbers_do_not_add_provinces(self):
        _, item, _ = self.run_classify(
            "الأنواء الجوية: موجة قطبية دون الصفر",
            "توقعت الهيئة أن تكون درجات الحرارة في بغداد 11 درجة، والبصرة الأعلى عند 15 درجة. "
            "إذ تقرر تعطيل الدوام الرسمي في المدارس يوم غد الأحد في محافظات السليمانية وصلاح الدين.",
            "shafaq")
        self.assertEqual(item.get("_provinces"), ["السليمانية", "صلاح الدين"])

    def test_survey_and_admission_results_are_not_exams(self):
        from fetch_official import classify_notice
        for title in ("التخطيط تطلق نتائج المسح العنقودي متعدد المؤشرات",
                      "التعليم تعلن نتائج القبول المتبادل بين الجامعات"):
            kind, _, _ = classify_notice("r", title, title + " وزارة التعليم العالي",
                                         dt.date(2026, 12, 12), source="ina",
                                         link="https://example.iq/r", published=self.PUB)
            self.assertEqual(kind, "ignore", title)
        kind, _, _ = classify_notice("r2", "وزارة التربية تعلن نتائج الامتحانات الوزارية للثالث المتوسط",
                                     "أعلنت وزارة التربية نتائج الامتحانات الوزارية للصف الثالث المتوسط.",
                                     dt.date(2026, 12, 12), source="ina",
                                     link="https://example.iq/r2", published=self.PUB)
        self.assertNotEqual(kind, "ignore")


class HolidayRangeTest(unittest.TestCase):
    def test_eid_range_becomes_one_item_per_day(self):
        from fetch_official import classify, split_provinces
        kind, item, reason = classify(
            "e1", "الأمانة العامة لمجلس الوزراء تعلن عطلة عيد الفطر",
            "أعلنت الأمانة العامة لمجلس الوزراء تعطيل الدوام الرسمي في جميع المحافظات من يوم "
            "الأحد الموافق 29 آذار 2026 ولغاية يوم الخميس الموافق 2 نيسان 2026 بمناسبة عيد الفطر.",
            dt.date(2026, 3, 27), source="pmo", link="https://pmo.iq/?article=1")
        self.assertEqual(kind, "confirmed", reason)
        days = [i["date"] for i in split_provinces(item)]
        self.assertEqual(days, ["2026-03-29", "2026-03-30", "2026-03-31", "2026-04-01", "2026-04-02"])

    def test_statement_date_is_not_a_holiday(self):
        from fetch_official import classify
        kind, item, reason = classify(
            "e2", "تعطيل الدوام الرسمي",
            "قرر مجلس الوزراء في جلسته بتاريخ 8/12/2026 تعطيل الدوام الرسمي يوم 10/12/2026 "
            "في جميع المحافظات حتى يتسنى للمواطنين المشاركة.",
            dt.date(2026, 12, 8), source="pmo", link="https://pmo.iq/?article=2")
        self.assertEqual((kind, item["date"], item.get("_dates")), ("confirmed", "2026-12-10", None), reason)

    def test_two_unrelated_dates_stay_doubtful(self):
        from fetch_official import classify, is_soft
        _, _, reason = classify(
            "e3", "تعطيل الدوام الرسمي",
            "قرر مجلس الوزراء تعطيل الدوام الرسمي يوم 10/12/2026 وتأجيل الامتحانات ليوم 14/12/2026.",
            dt.date(2026, 12, 8), source="pmo", link="https://pmo.iq/?article=3")
        self.assertIn("أكثر من تاريخ", reason)
        self.assertFalse(is_soft(reason))


class LateDecember2026Test(AutoPublishTest):
    """عطلة الخميس 24/12/2026 (أعياد الميلاد) و3-4/1/2027 ضاعن رغم إن أكثر من موقع نشرهن.

    النصوص من الأخبار الحقيقية. تعليق بالمتجر: "الأربعاء يقول باجر دوام رسمي وطلعت عطلة".
    """

    test_one_private_source_waits = None
    test_second_source_publishes_automatically = None
    test_speculation_never_publishes = None
    TODAY = "2026-12-22"
    PUBLISHED = dt.datetime(2026, 12, 22, 17, 0, tzinfo=dt.timezone.utc)
    KADHIM = [("2027-01-03", "الكل"), ("2027-01-04", "الكل")]

    def days(self, source, title, body, tmp=None):
        items = self.run_fetch({source: [self.article("x-" + source, title, body)]}, self.tmp)
        return sorted((i["date"], i["province"]) for i in items if i.get("category", "dawam") == "dawam")

    def setUp(self):
        super().setUp()
        import json
        seen = {s: [] for s in ("sumaria", "shafaq", "964", "baghdadtoday", "alrasheed", "almada")}
        (self.tmp / "state" / "seen.json").write_text(json.dumps(seen), encoding="utf-8")

    def test_christmas_from_alrasheed(self):
        self.assertEqual(self.days(
            "alrasheed", "مجلس الوزراء يقرر تعطيل الدوام الرسمي يوم الخميس المقبل",
            "مجلس الوزراء يقرر تعطيل الدوام الرسمي ليوم الخميس المقبل الموافق 24 كانون الأول 2026، "
            "لمناسبة أعياد الميلاد المجيد.\nالمكتب الإعلامي لرئيس مجلس الوزراء\n22- كانون الأول-2026"),
            [("2026-12-24", "الكل")])

    def test_outlet_name_is_not_baghdad(self):
        self.assertEqual(self.days(
            "baghdadtoday", "مجلس الوزراء يعلن الخميس المقبل عطلة رسمية بمناسبة أعياد الميلاد-عاجل",
            "بغداد اليوم -"), [("2026-12-24", "الكل")])

    def test_baghdad_today_as_place_is_baghdad(self):
        from fetch_official import classify
        _, item, _ = classify("b", "تعطيل الدوام الرسمي في بغداد اليوم",
                              "وجّه محافظ بغداد بتعطيل الدوام الرسمي في بغداد اليوم.",
                              dt.date(2026, 12, 22), source="sumaria", link="https://example.iq/b",
                              published=self.PUBLISHED)
        self.assertEqual((item["province"], item["date"]), ("بغداد", "2026-12-22"))

    def check_kadhim(self, source, title, body):
        type(self).TODAY, saved = "2026-12-29", type(self).TODAY
        type(self).PUBLISHED, pub = dt.datetime(2026, 12, 29, 13, 2, tzinfo=dt.timezone.utc), type(self).PUBLISHED
        try:
            self.assertEqual(self.days(source, title, body), self.KADHIM)
        finally:
            type(self).TODAY, type(self).PUBLISHED = saved, pub

    def test_two_days_with_statement_date(self):
        self.check_kadhim(
            "baghdadtoday", "تعطيل الدوام الرسمي ليومي الأحد والاثنين المقبلين بذكرى استشهاد الإمام الكاظم (ع)",
            "بغداد اليوم – بغداد قرر مجلس الوزراء، اليوم الثلاثاء (29 كانون الأول 2026)، تعطيل الدوام الرسمي "
            "يومي الأحد والاثنين المقبلين، الموافقين 3 و4 كانون الثاني 2027، بمناسبة إحياء ذكرى استشهاد الإمام "
            "الكاظم (ع). ويتضمن القرار تعطيل الدوام الرسمي في عموم مؤسسات الدولة، وفقا لما ورد في بيان المكتب "
            'الإعلامي لرئيس مجلس الوزراء، الذي تلقته "بغداد اليوم".')

    def test_two_weekdays_of_next_week_without_date(self):
        self.check_kadhim(
            "sumaria", "مجلس الوزراء يقرر تعطيل الدوام الرسمي ليومي الأحد والاثنين من الأسبوع المقبل",
            "قرر مجلس الوزراء، اليوم الثلاثاء، تعطيل الدوام الرسمي ليومي الأحد والاثنين من الأسبوع المقبل.")

    def test_two_days_with_slash_month(self):
        self.check_kadhim(
            "shafaq", "مجلس الوزراء يعلن تعطيل الدوام الرسمي يومين مطلع كانون الثاني",
            "شفق نيوز- بغداد قرر مجلس الوزراء تعطيل الدوام الرسمي يومي الأحد والاثنين المقبلين، الموافقين 3 و4 "
            "كانون الثاني 2027. وبحسب المكتب الإعلامي الحكومي، فإن القرار جاء بمناسبة ذكرى استشهاد الإمام الكاظم.")

    def test_headline_only_feed_reads_the_page(self):
        title = "عطلة رسمية في العراق 3 و4 كانون الثاني.. الأحد والاثنين المقبلين"
        self.PAGE = (
            f"<h1>{title}</h1><p>قرر مجلس الوزراء، اليوم الثلاثاء (29 كانون الأول 2026)، تعطيل الدوام الرسمي في "
            "عموم العراق ليومي الأحد والاثنين المقبلين، الموافقين 3 و4 كانون الثاني 2027.</p>"
            "<li><a href='/old'>مجلس الوزراء يقرر تعطيل الدوام الرسمي ليوم الخميس المقبل</a></li>")
        self.check_kadhim("964", title, title)

    def test_seen_holiday_news_is_read_again(self):
        # خبر تعلّم "مقروء" بقواعد قديمة وما انتشر — ينتشر بالفحص الجاي
        import json
        guid = "x-baghdadtoday"
        seen = {"baghdadtoday": [guid]}
        (self.tmp / "state" / "seen.json").write_text(json.dumps(seen), encoding="utf-8")
        title = "مجلس الوزراء يعلن الخميس المقبل عطلة رسمية بمناسبة أعياد الميلاد-عاجل"
        for _ in range(2):  # والتكرار ما يصير
            self.assertEqual(self.days("baghdadtoday", title, "بغداد اليوم -"), [("2026-12-24", "الكل")])

    def test_old_undated_article_is_not_read_again(self):
        import json
        seen = {"pmo": ["4698"]}
        (self.tmp / "state" / "seen.json").write_text(json.dumps(seen), encoding="utf-8")
        old = dict(self.article("4698", "قرر مجلس الوزراء تعطيل الدوام الرسمي يوم الأربعاء",
                                "قرر مجلس الوزراء تعطيل الدوام الرسمي يوم الأربعاء."), published=None)
        self.assertEqual(self.run_fetch({"pmo": [old]}, self.tmp), [])

    def test_unnamed_province_is_not_all_iraq(self):
        from fetch_official import classify, is_soft
        _, item, reason = classify("u", "محافظة تعطل الدوام الرسمي غدا الاربعاء", "محافظة تعطل الدوام الرسمي غدا الاربعاء",
                                   dt.date(2026, 12, 22), source="sumaria", link="https://example.iq/u",
                                   published=self.PUBLISHED)
        self.assertFalse(is_soft(reason), reason)

    def test_christians_only_holiday_is_not_for_all(self):
        from fetch_official import classify, is_soft
        _, item, reason = classify(
            "n", "نينوى تعطل الدوام للمسيحيين يومي 24 و25 كانون الأول",
            "بغداد/المدىوجه محافظ نينوى، بتعطيل الدوام الرسمي في جميع دوائر ومؤسسات المحافظة أمام الموظفين من "
            "أبناء المكون المسيحي، يومي 24 و25 كانون الأول 2026.", dt.date(2026, 12, 22), source="almada",
            link="https://example.iq/n", published=self.PUBLISHED)
        self.assertFalse(is_soft(reason), reason)

    def test_words_inside_other_words(self):
        from fetch_official import DENIAL_WORDS, SPECULATION_WORDS, has_word
        self.assertFalse(has_word(DENIAL_WORDS, "تنفيذ القرار في عموم العراق"))
        self.assertFalse(has_word(SPECULATION_WORDS, "أهل المحافظة"))
        self.assertTrue(has_word(DENIAL_WORDS, "الأمانة العامة تنفي تعطيل الدوام"))
        self.assertTrue(has_word(SPECULATION_WORDS, "العطلة المرتقبة"))

    def test_security_exception_does_not_drop_the_holiday(self):
        self.assertEqual(self.days(
            "shafaq", "مجلس الوزراء يعطل الدوام الرسمي الخميس",
            "قرر مجلس الوزراء تعطيل الدوام الرسمي يوم الخميس 24 كانون الأول 2026 عدا الدوائر الأمنية والخدمية."),
            [("2026-12-24", "الكل")])

    def test_cancelled_or_denied_holiday_never_publishes(self):
        for title in ("مجلس الوزراء يقرر إلغاء تعطيل الدوام الرسمي يوم الخميس 24 كانون الأول 2026",
                      "مجلس الوزراء ينفي تعطيل الدوام الرسمي يوم الخميس 24 كانون الأول 2026",
                      "هل يقرر مجلس الوزراء تعطيل الدوام الرسمي يوم الخميس 24 كانون الأول 2026؟"):
            self.assertEqual(self.days("shafaq", title, title), [], title)

    def test_districts_do_not_make_the_whole_province_off(self):
        from fetch_official import classify, is_soft
        _, item, reason = classify(
            "d", "صلاح الدين تعطل الدوام بثلاثة اقضية ليومين",
            "وجّه محافظ صلاح الدين بتعطيل الدوام الرسمي في أقضية سامراء وبلد والدجيل يومي 23 و24 كانون الأول 2026.",
            dt.date(2026, 12, 22), source="shafaq", link="https://example.iq/d", published=self.PUBLISHED)
        self.assertEqual((item["province"], item["category"], item["_dates"]),
                         ("صلاح الدين", "hours", ["2026-12-23", "2026-12-24"]))
        self.assertTrue(is_soft(reason), reason)


class ProvinceSplitTest(unittest.TestCase):
    def test_several_provinces_split(self):
        from fetch_official import split_provinces
        items = split_provinces({"id": "x", "province": "الكل", "_provinces": ["بابل", "كربلاء"]})
        self.assertEqual([(i["id"], i["province"]) for i in items], [("x-1", "بابل"), ("x-2", "كربلاء")])
        self.assertNotIn("_provinces", items[0])

    def test_soft_and_hard_reasons(self):
        from fetch_official import is_soft
        self.assertTrue(is_soft("مصدر خاص (السومرية) — لازم تتأكد من الجهة الرسمية؛ يبين يخص المدارس بس (ينتشر بنوع مدارس)"))
        self.assertFalse(is_soft("مصدر خاص (السومرية)؛ بيه استثناء (عدا/باستثناء)"))

class DayNameTest(unittest.TestCase):
    TUESDAY_NIGHT = dt.datetime(2026, 12, 1, 18, 0, tzinfo=dt.timezone.utc)  # الثلاثاء 9 بالليل بغداد

    def test_next_weekday_becomes_date(self):
        kind, item, reason = classify(
            "d1", "محافظ البصرة يقرر تعطيل الدوام الرسمي يوم الخميس المقبل",
            "تعطيل الدوام الرسمي في دوائر الدولة يوم الخميس", dt.date(2026, 12, 1),
            source="ina", published=self.TUESDAY_NIGHT,
        )
        self.assertEqual(item["date"], "2026-12-03")
        self.assertEqual(kind, "pending")
        from fetch_official import is_soft
        self.assertTrue(is_soft(reason), reason)

    def test_baghdad_is_not_tomorrow(self):
        kind, item, reason = classify(
            "d2", "محافظ بغداد يقرر تعطيل الدوام الرسمي", "تعطيل الدوام في دوائر الدولة",
            dt.date(2026, 12, 1), source="ina", published=self.TUESDAY_NIGHT,
        )
        self.assertIn("ما بيه تاريخ صريح", reason)

    def test_today_decision(self):
        morning = dt.datetime(2026, 12, 6, 4, 0, tzinfo=dt.timezone.utc)  # الأحد 7 الصبح
        kind, item, reason = classify(
            "d3", "تعطيل الدوام الرسمي اليوم الأحد في ذي قار بسبب الأمطار",
            "قرر محافظ ذي قار تعطيل الدوام الرسمي في الدوائر اليوم الأحد",
            dt.date(2026, 12, 6), source="ina", published=morning,
        )
        self.assertEqual(item["date"], "2026-12-06")
        self.assertEqual(item["province"], "ذي قار")
        self.assertIn("كلمة اليوم", reason)

    def test_events_word_is_not_sunday(self):
        kind, item, reason = classify(
            "d4", "تعطيل الدوام الرسمي غداً في دوائر الدولة بسبب الأحداث",
            "قرر مجلس الوزراء تعطيل الدوام الرسمي غداً", dt.date(2026, 12, 1),
            source="ina", published=self.TUESDAY_NIGHT,
        )
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["date"], "2026-12-02")

class NoticeTest(unittest.TestCase):
    """الرواتب ونتائج الامتحانات."""

    DAY = dt.date(2026, 12, 6)
    PUB = dt.datetime(2026, 12, 6, 9, 0, tzinfo=dt.timezone.utc)

    def notice(self, title, body, source="ina"):
        from fetch_official import classify_notice
        return classify_notice("n" + str(abs(hash(title))), title, body, self.DAY,
                               source=source, published=self.PUB)

    def test_finance_ministry_salary_is_confirmed(self):
        kind, item, reason = self.notice(
            "وزارة المالية تعلن تمويل رواتب الموظفين لشهر كانون الأول",
            "أعلنت وزارة المالية اليوم تمويل رواتب موظفي الدولة لشهر كانون الأول")
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["category"], "salary")
        self.assertEqual(item["date"], "2026-12-06")
        self.assertEqual(item["status"], "work")

    def test_private_salary_waits(self):
        kind, item, reason = self.notice(
            "المالية تطلق رواتب الموظفين لشهر كانون الأول",
            "أطلقت وزارة المالية رواتب الموظفين", source="shafaq")
        self.assertEqual(kind, "pending")
        from fetch_official import is_soft
        self.assertTrue(is_soft(reason), reason)

    def test_salary_date_or_delay_news_is_ignored(self):
        for title in ("موعد صرف رواتب الموظفين لشهر كانون الأول",
                      "تأخر صرف رواتب الموظفين يثير الغضب",
                      "متى يتم تمويل رواتب الموظفين؟"):
            kind, _, _ = self.notice(title, "وزارة المالية رواتب الموظفين")
            self.assertEqual(kind, "ignore", title)

    def test_special_group_salary_is_ignored(self):
        kind, _, _ = self.notice("تمويل رواتب منتسبي الحشد لشهر كانون الأول",
                                 "وزارة المالية تمول رواتب شهر كانون الأول")
        self.assertEqual(kind, "ignore")

    def test_kurdistan_salary_splits_to_region(self):
        kind, item, _ = self.notice(
            "حكومة إقليم كوردستان تبدأ صرف رواتب الموظفين",
            "بدأت وزارة المالية في حكومة إقليم كوردستان صرف رواتب الموظفين")
        self.assertEqual(item["_provinces"], ["أربيل", "السليمانية", "دهوك"])

    def test_results_announcement(self):
        kind, item, reason = self.notice(
            "وزارة التربية تعلن نتائج الثالث المتوسط",
            "أعلنت وزارة التربية نتائج الامتحانات الوزارية للثالث المتوسط")
        self.assertEqual(kind, "confirmed", reason)
        self.assertEqual(item["category"], "results")

    def test_results_date_news_is_ignored(self):
        kind, _, _ = self.notice("التربية تحدد موعد إعلان نتائج السادس الإعدادي",
                                 "وزارة التربية إعلان النتائج")
        self.assertEqual(kind, "ignore")

    def test_salary_key_is_monthly(self):
        from fetch_official import decision_key
        a = {"date": "2026-12-06", "province": "الكل", "status": "work", "category": "salary",
             "titleAr": "تمويل رواتب الموظفين"}
        b = dict(a, date="2026-12-20")
        c = dict(a, titleAr="تمويل رواتب المتقاعدين")
        self.assertEqual(decision_key(a), decision_key(b))
        self.assertNotEqual(decision_key(a), decision_key(c))

if __name__ == "__main__":
    unittest.main()
