"""校曆重點資料（內嵌在 web/public/index.html）的基本檢查，不連網。"""
import json
import re
import unittest
from datetime import date
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "web" / "public" / "index.html").read_text(encoding="utf-8")


def load():
    m = re.search(r"/\*ACAD-START\*/const ACAD=(\[.*?\])/\*ACAD-END\*/", HTML, re.S)
    assert m, "找不到校曆資料區塊"
    return json.loads(m.group(1))


class AcademicCalendarTests(unittest.TestCase):
    def test_entries_are_valid_dates_in_order(self):
        for a in load():
            s, e = date.fromisoformat(a["s"]), date.fromisoformat(a["e"])
            self.assertLessEqual(s, e, a)
            self.assertTrue(a["t"].strip())
            self.assertTrue(date(2026, 8, 1) <= s and e <= date(2027, 7, 31), a)

    def test_has_the_key_items_for_both_semesters(self):
        titles = [a["t"] for a in load()]
        for need in ("棄選期間", "期中考試週", "期末考試週", "宿舍開齋", "宿舍關齋", "開學日"):
            self.assertGreaterEqual(titles.count(need), 2, need)
        self.assertGreaterEqual(sum("選課第" in t for t in titles), 8)


if __name__ == "__main__":
    unittest.main()
