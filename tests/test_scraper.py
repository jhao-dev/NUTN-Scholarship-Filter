"""抓取與判斷規則的測試（不連網）。執行：python -m unittest discover tests"""
import json
import re
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scraper"))
sys.argv = ["test", str(ROOT / "app.py")]  # scrape.py 匯入時會讀這個路徑

import external  # noqa: E402
import grades  # noqa: E402
import majors  # noqa: E402
import health  # noqa: E402
import notify  # noqa: E402
import scrape  # noqa: E402
import stages  # noqa: E402


def obj(title="", detail="", residency="未偵測"):
    return types.SimpleNamespace(title=title, detail=detail, attachment_text="", residency_requirement=residency)


class Residency(unittest.TestCase):
    def test_short_names(self):
        o = obj(detail="設籍高雄及台南之清寒學生")
        scrape.add_short_residency(o)
        self.assertIn("高雄市", o.residency_requirement)

    def test_no_restriction(self):
        o = obj(detail="全國大專院校學生皆可申請")
        scrape.add_short_residency(o)
        self.assertEqual(o.residency_requirement, "未偵測")


class Notices(unittest.TestCase):
    def test_notice_excluded(self):
        for title in ["財政查核結果通知", "獎學金說明會", "115-1 就學貸款公告",
                      "「勞動部失業勞工在學子女生活扶助金」自115學年度起可併同申請，請符合資格學生留意申請權益"]:
            self.assertTrue(scrape.is_notice_only(obj(title=title)), title)

    def test_scholarship_kept(self):
        self.assertFalse(scrape.is_notice_only(obj(title="【自行申請】清寒優秀學生獎學金")))


class Deadlines(unittest.TestCase):
    def check(self, title, expected, detail="", posted=datetime(2026, 9, 1)):
        got = scrape.find_deadline(title, detail, posted)
        self.assertEqual(got and got.strftime("%Y-%m-%d"), expected, title or detail)

    def test_title_wording(self):
        self.check("張榮發基金會清寒學生助學金。(※10/12 中午12點截止)", "2026-10-12")
        self.check("轉知115-1屏東縣清寒優秀學生獎學金(9/29 中午截止)", "2026-09-29")
        self.check("有意者請於115年10月27日(二)前繳交申請資料", "2026-10-27")
        self.check("有意申請者請於9月30日（星期三）前繳交", "2026-09-30")
        self.check("115-1學產基金助學金，申請至10/6(星期二)截止。", "2026-10-06")
        self.check("嘉義西區扶輪社第22屆獎學金。(11/2~12/21)", "2026-12-21")

    def test_detail_period(self):
        self.check("學雜費預先減免開放申請", "2026-12-31", "二、申請期間及路徑： 115年12月1日至12月31日止")

    def test_request_sentence(self):
        got = scrape.find_request_deadline("自行申請：請於115年10月28日(三)前郵寄。學校送件：請於115年10月19日(一)前", datetime(2026, 10, 1))
        self.assertEqual(got, datetime(2026, 10, 28))

    def test_next_year(self):
        self.check("獎學金(1/15截止)", "2027-01-15", posted=datetime(2026, 12, 1))

    def test_no_date(self):
        self.check("轉知115-1清寒獎學金", None, "低收入戶證明有效期限至12月31日")


class Cleanup(unittest.TestCase):
    def test_security_alert_excluded(self):
        self.assertTrue(scrape.is_notice_only(obj(title="【漏洞預警】Cisco 高風險安全漏洞")))

    def test_duplicates(self):
        items = [{"title": "(再次公告)【重要】★學產基金助學金", "deadline_iso": "2026-10-06"},
                 {"title": "【重要】★學產基金助學金", "deadline_iso": "2026-10-06"},
                 {"title": "【重要】★學產基金助學金", "deadline_iso": "2027-03-06"}]
        self.assertEqual(scrape.drop_duplicates(items), [items[0], items[2]])


class Dates(unittest.TestCase):
    def test_roc_date(self):
        self.assertEqual(external.roc_date("115-11-30"), "2026-11-30")
        self.assertIsNone(external.roc_date("隨時"))


class YouthNews(unittest.TestCase):
    def test_deadline(self):
        body = "一、目的\n二、計畫期間：自公告日起至116年12月31日止。\n三、申請：於116年3月12日（星期五）中午12時前報名。"
        self.assertEqual(external.news_deadline(body), "2027-03-12")
        self.assertIsNone(external.news_deadline("計畫期間：116年12月31日止"))

    def test_summary(self):
        self.assertTrue(external.news_summary("一、目的\n教育部青年發展署為鼓勵青年").startswith("教育部青年發展署"))

    def test_age(self):
        self.assertEqual(external.news_age("18至35歲具中華民國國籍之青年"), "18–35 歲")
        self.assertEqual(external.news_age("不限年齡"), "")

    def test_student_filter(self):
        self.assertFalse(external.news_for_students("計畫開放申請", "鼓勵高中職應屆畢（肄）業青年"))
        self.assertFalse(external.news_for_students("計畫開跑", "招募具行動場域的組織或團隊"))
        self.assertFalse(external.news_for_students("Podcast 聽營隊收穫", "大專女學生"))
        self.assertTrue(external.news_for_students("提案申請", "18至35歲青年組隊；大專校院推薦學生"))


class Health(unittest.TestCase):
    def run_check(self, nutn, ext, ext_errors):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "scholarships.json").write_text(json.dumps({"errors": []}), encoding="utf-8")
            Path(d, "external.json").write_text(json.dumps({"errors": ext_errors}), encoding="utf-8")
            return health.problems(nutn, ext, d)

    def test_ok(self):
        self.assertEqual(self.run_check("success", "success", []), [])

    def test_failures(self):
        self.assertEqual(len(self.run_check("success", "failure", [])), 1)
        self.assertEqual(len(self.run_check("success", "success", ["青年署活動: timeout"])), 1)
        self.assertEqual(len(self.run_check("skipped", "skipped", [])), 2)


class Majors(unittest.TestCase):
    def test_detects_fields_not_names(self):
        d = majors.detect_fields
        self.assertEqual(d("就讀國內大專院校工程及工程業學門、農業學門相關系所之學生"), "工程、生命科學")
        self.assertEqual(d("現就讀於國立大學工、商、資訊相關學系日間部之本國學生"), "資訊、工程、商管")
        self.assertEqual(d("就讀下列相關科系：\n電機領域：電機工程、自動控制相關科系"), "電機電子、工程")

    def test_ignores_non_limits(self):
        d = majors.detect_fields
        self.assertEqual(d("科系不限，有志從事金融行業者"), "未偵測")
        self.assertEqual(d("身障學生得不採計健康與體育領域成績"), "未偵測")
        self.assertEqual(d("其中就讀化學、化工材料相關科系者，獎學金加碼為每人15,000元"), "未偵測")
        self.assertEqual(d("就讀學校 科系 年級 □大學 填寫電機系"), "未偵測")
        self.assertEqual(d("教育部補助，就讀大學相關科系"), "未偵測")

    def test_fits(self):
        self.assertTrue(majors.dept_fits("資訊工程學系", "電機電子、工程"))  # 同屬工程領域
        self.assertFalse(majors.dept_fits("音樂學系", "電機電子、工程"))
        self.assertIsNone(majors.dept_fits("", "工程"))
        self.assertTrue(majors.dept_fits("", "未偵測"))
        self.assertTrue(majors.dept_fits("電機工程學系", "電子工程"))  # 舊版資料的寫法

    def test_site_and_python_agree(self):
        html = (ROOT / "web/public/index.html").read_text(encoding="utf-8")
        site_tags = json.loads(re.search(r"const DEPT_TAGS=(\{.*?\});", html)[1])
        site_legacy = json.loads(re.search(r"const LEGACY_FIELD=(\{.*?\});", html)[1])
        self.assertEqual(site_tags, majors.DEPT_TAGS)
        self.assertEqual(site_legacy, majors.LEGACY)
        listed = re.findall(r'"([^"]+(?:學系|研究所))"', re.search(r"const DEPTS=\[(.*?)\];\s*const ALL_DEPTS", html, re.S)[1])
        self.assertEqual(sorted(listed), sorted(majors.DEPT_TAGS))  # 選單的系所都有領域資料


class Stages(unittest.TestCase):
    def test_exclusions(self):
        d = stages.detect_stages
        self.assertEqual(d("（不含研究生、進修部學生、在職專班學生）"), ["大學部"])
        self.assertEqual(d("凡設籍台東縣大專院校在學學生，不含研究所、進修部"), ["大學部"])
        self.assertEqual(d("本國籍大學部持有低收入戶證明者（*不含延畢、重讀生及碩博士班、學士後專班）"), ["大學部"])
        self.assertEqual(d("申請對象：限研究生"), ["碩士班", "博士班"])

    def test_not_a_limit(self):
        d = stages.detect_stages
        self.assertIsNone(d("學業平均成績60分以上、操行成績80分以上（碩博士班學生免採計操行成績）"))
        self.assertIsNone(d("台灣糖業股份有限公司116學年度大學及研究所獎學金，修業年限以2年為限"))
        self.assertIsNone(d("不含學士班一年級新生、休學生、延畢生，碩士班及博士班在學學生"))  # 只排除一年級
        self.assertIsNone(d("不含在職專班學生，大學部每名15,000元，研究所每名25,000元"))
        self.assertIsNone(d("申請對象：限大學部及研究所全職在學學生"))

    def test_fits(self):
        self.assertTrue(stages.stage_fits("大學部", "大學部"))
        self.assertFalse(stages.stage_fits("碩士班", "大學部"))
        self.assertIsNone(stages.stage_fits("", "大學部"))
        self.assertTrue(stages.stage_fits("", "未偵測"))
        self.assertTrue(stages.stage_fits("博士班", "碩士班、博士班"))


class Grades(unittest.TestCase):
    def test_detects(self):
        d = grades.detect_grades
        self.assertEqual(d("學士班之二年級以上，具有正式學籍者"), [2, 3, 4])
        self.assertEqual(d("就讀大學日間部三年級(含)以上學生"), [3, 4])
        self.assertEqual(d("大學部各系二至四年級"), [2, 3, 4])
        self.assertEqual(d("大二-大四舊生組"), [2, 3, 4])
        self.assertEqual(d("國內公私立大學院校二年級至研究所在學學生"), [2, 3, 4])
        self.assertEqual(d("（不含研究所、進修部及一年級新生）"), [2, 3, 4])
        self.assertEqual(d("（不含應屆畢業生、公費生）"), [1, 2, 3])
        self.assertEqual(d("大專院校 2 至 4 年級"), [2, 3, 4])

    def test_ignores_other_schools(self):
        d = grades.detect_grades
        self.assertIsNone(d("公、私立大學、五專四年級以上（含二專、研究所）"))
        self.assertIsNone(d("研究所碩博士三年級以上學生不在此限"))
        self.assertIsNone(d("國中二年級(含)以上、高中職(含專科三年級)學生"))
        self.assertIsNone(d("五年制專科學校一至三年級"))
        self.assertIsNone(d("二技一至二年級學生屬大專組"))
        self.assertIsNone(d("不包括一年級上學期、空中大學"))  # 只排除上學期
        self.assertIsNone(d("大一新生以高三成績計算，修業年限最後一年之前一學年在學學生"))

    def test_fits(self):
        self.assertTrue(grades.grade_fits("三年級", "二、三、四年級"))
        self.assertTrue(grades.grade_fits("四年級以上", "二、三、四年級"))
        self.assertFalse(grades.grade_fits("一年級", "二、三、四年級"))
        self.assertIsNone(grades.grade_fits("", "二、三、四年級"))
        self.assertTrue(grades.grade_fits("", "未偵測"))


class Notify(unittest.TestCase):
    PROFILE = {"city": "新竹市", "dept": "資訊工程學系", "gpa": 80, "conduct": 85}

    def item(self, no, residency="未偵測"):
        return {"board_no": no, "title": f"@someone 公告{no}", "url": f"https://example.test/{no}", "deadline_iso": "2999-01-01",
                "with_att": {"residency_requirement": residency}}

    def build(self, old, new):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            if old is not None:
                Path(a, "scholarships.json").write_text(json.dumps({"items": old}), encoding="utf-8")
            Path(b, "scholarships.json").write_text(json.dumps({"items": new}), encoding="utf-8")
            return notify.build(a, b, self.PROFILE, notify.load_rules(), "2026-11-26")

    def test_only_new_and_matching(self):
        body = self.build([self.item("1")], [self.item("1"), self.item("2"), self.item("3", "高雄市")])
        self.assertIn("公告2", body)
        self.assertNotIn("公告1", body)
        self.assertNotIn("公告3", body)
        self.assertNotIn("@", body)
        self.assertNotIn("新竹", body)

    def test_unlimited_city_and_dept(self):
        """戶籍、科系選「不限」：有限制的公告不擋掉，改成請你確認；沒限制的照常算符合。"""
        rules = notify.load_rules()
        free = dict(self.PROFILE, city="", dept="")
        locked = self.item("1", "高雄市")
        locked["with_att"]["major_requirement"] = "電機工程"
        self.assertEqual(notify.match_nutn(locked, free, rules), "可能符合（需確認）")
        self.assertEqual(notify.match_nutn(self.item("2"), free, rules), "符合")
        # 公告限定的領域不是你的系所：不擋掉，請你確認
        self.assertEqual(notify.match_nutn(locked, dict(self.PROFILE, dept="音樂學系", city="高雄市"), rules), "可能符合（需確認）")
        self.assertEqual(notify.match_nutn(locked, dict(self.PROFILE, dept="電機工程學系", city="高雄市"), rules), "符合")
        # 有選城市時，原本的判斷不變
        self.assertEqual(notify.match_nutn(self.item("3", "高雄市"), self.PROFILE, rules), "不符合")
        ext = {"residency": "臺南市", "stage": "", "grade": ""}
        self.assertEqual(notify.match_external(ext, free), "可能符合（需確認）")
        self.assertEqual(notify.match_external(ext, self.PROFILE), "不符合")

    def test_stage_filter(self):
        rules = notify.load_rules()
        it = self.item("1")
        it["with_att"]["stage_requirement"] = "大學部"
        self.assertEqual(notify.match_nutn(it, dict(self.PROFILE, stage="大學部"), rules), "符合")
        self.assertEqual(notify.match_nutn(it, dict(self.PROFILE, stage="碩士班"), rules), "不符合")
        self.assertEqual(notify.match_nutn(it, self.PROFILE, rules), "可能符合（需確認）")  # 沒設定階段：請你確認

    def test_grade_filter(self):
        rules = notify.load_rules()
        it = self.item("1")
        it["with_att"]["grade_requirement"] = "二、三、四年級"
        ok = dict(self.PROFILE, stage="大學部", grade="三年級")
        self.assertEqual(notify.match_nutn(it, ok, rules), "符合")
        self.assertEqual(notify.match_nutn(it, dict(ok, grade="一年級"), rules), "不符合")
        self.assertEqual(notify.match_nutn(it, dict(ok, grade=""), rules), "可能符合（需確認）")
        self.assertEqual(notify.match_nutn(it, dict(ok, stage="碩士班", grade="一年級"), rules), "符合")  # 碩博士不看年級

    def test_soon_reminder(self):
        def at(no, days, residency="未偵測"):
            it = self.item(no, residency)
            it["deadline_iso"] = (datetime(2026, 12, 2) + timedelta(days=days)).strftime("%Y-%m-%d")
            return it
        items = [at("1", 3), at("2", 1), at("3", 2), at("4", 3, "高雄市"), at("5", 0)]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "scholarships.json").write_text(json.dumps({"items": items}), encoding="utf-8")
            body = notify.build_soon(d, self.PROFILE, notify.load_rules(), "2026-12-02")
        self.assertIn("公告1", body)
        self.assertIn("還剩 3 天", body)
        self.assertIn("公告2", body)
        self.assertIn("還剩 1 天", body)
        for no in ("3", "4", "5"):
            self.assertNotIn(f"公告{no}", body)

    def test_profile_status_hides_values(self):
        self.assertIn("尚未設定", notify.profile_status(""))
        self.assertIn("格式不正確", notify.profile_status("{oops"))
        ok = notify.profile_status(json.dumps(self.PROFILE))
        self.assertIn("格式正確", ok)
        self.assertNotIn("新竹", ok)

    def test_no_old_data_no_notice(self):
        self.assertEqual(self.build(None, [self.item("1")]), "")


if __name__ == "__main__":
    unittest.main()
