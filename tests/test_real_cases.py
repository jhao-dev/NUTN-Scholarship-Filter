"""用真實公告的原文片段檢查偵測結果（不連網）。

這些句子都節錄自南大公告。以後改偵測規則時，這裡的結果不能變；
要是變了，代表規則改壞了（或是這則公告該重新檢查）。執行：python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import grades  # noqa: E402
import majors  # noqa: E402
import stages  # noqa: E402

# (說明, 原文片段, 預期結果)
MAJOR_CASES = [
    ("台糖：學門寫法", "【自行申請】台灣糖業股份有限公司116學年度大學及研究所獎學金。\n(二)就讀工程及工程業學門、農業學門、獸醫學門、生命科學學門等相關系所，修業年限最後一年之前一學年在學學生", "工程、生命科學"),
    ("崇友：列表寫法", "【自行申請】崇友實業獎學金申請事宜。\n(一)就讀國內大專院校日間部或進修部下列相關科系之大學二年級至四年級之本國籍學生： 電機領域：電機工程、自動控制相關科系 機械領域：機械工程相關科系", "電機電子、工程"),
    ("松樑：電子電機＋機械", "【自行申請】台灣松樑教育公益促進協會助學金。\n(一)就讀於各大專院校或獨立學院電子、電機相關學系及機械、工業工程、紡織材料相關學系之本國籍學生", "電機電子、工程"),
    ("連德：工、商、資訊", "【自行申請】轉知連德工商獎學金。\n(一)現就讀於國立大學(學院)工、商、資訊相關學系日間部(非二年制)之本國學生", "資訊、工程、商管"),
    ("耀登：資(通)訊有括號", "【自行申請】轉知耀登炳南創新研究獎。\n2. 就讀國內已立案大專院校資(通)訊、生醫工程及環境永續相關系所之修業年限學士班、碩士班及博士班在學學生", "資訊、工程、生命科學、環境"),
    ("李連來：排除工商", "【自行申請】李連來公益基金會助學金。\n(一)現就讀於國立大學(學院)「非工、商相關科系」之日間部(非二年制)之本國學生", "非工程、商管"),
    ("教育部彙整公告：不算整則的限制", "【學校收件】教育部接受捐助獎學基金會115學年度獎學金項目及申請條件公告。\n二、名額：國內大專校院(含以上)護理相關系所在校學生計 60 名\n就讀農業學門相關系所者", "未偵測"),
    ("沒限制領域", "【自行申請】某某基金會獎學金\n(二)就讀國內大專院校日間部學生，學業成績80分以上", "未偵測"),
]

STAGE_CASES = [
    ("台東縣：不含研究所", "(一)設籍台東縣一年以上大專院校在學學生，不含研究所、進修部。", ["大學部"]),
    ("不含研究生", "家境清寒者，前學期學業平均成績80分以上。（不含研究生、進修部學生、在職專班學生）", ["大學部"]),
    ("只排除一年級新生不算限制大學部", "不含學士班一年級新生、休學生、延畢生，碩士班及博士班在學學生", None),
]

GRADE_CASES = [
    ("學士班二年級以上", "並就讀日間制、進修學制之學士班二年級以上，具有正式學籍者。※不包括大一新生、延長修業年限之研修生", [2, 3, 4]),
    ("不含一年級新生", "(一)設籍桃園市6個月以上之高中職及大專院校學生。\n(五)前項學校學生不含研究所、進修學士班、學士後學士班(學程)、公費生、延畢生、進修部及一年級新生。", [2, 3, 4]),
    ("二年級至研究所", "國內公私立大學院校二年級至研究所在學學生，設籍臺北市或新北市滿一年以上", [2, 3, 4]),
    ("二專五專的四、五年級不算大學部年級", "大專組(含二專及五專四、五年級生)85名：每名每學期新臺幣1萬2,000元。", None),
]


class RealCases(unittest.TestCase):
    def test_majors(self):
        for name, text, want in MAJOR_CASES:
            with self.subTest(name):
                self.assertEqual(majors.detect_fields(text), want)

    def test_stages(self):
        for name, text, want in STAGE_CASES:
            with self.subTest(name):
                self.assertEqual(stages.detect_stages(text), want)

    def test_grades(self):
        for name, text, want in GRADE_CASES:
            with self.subTest(name):
                self.assertEqual(grades.detect_grades(text), want)

    def test_exclusion_fits(self):
        self.assertFalse(majors.dept_fits("資訊工程學系", "非工程、商管"))
        self.assertTrue(majors.dept_fits("音樂學系", "非工程、商管"))
        self.assertIsNone(majors.dept_fits("", "非工程、商管"))


if __name__ == "__main__":
    unittest.main()
