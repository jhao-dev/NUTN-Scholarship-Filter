"""科系限制：從公告文字找出「限哪些領域的系所」，並判斷南大的系所屬不屬於這些領域。

公告通常寫領域（例如「工程及工程業學門」「電子、電機相關學系」），很少寫系所名稱，
所以這裡用「領域標籤」比對：公告 → 領域標籤；南大系所 → 領域標籤；有交集就算相符。
網站（web/public/index.html）裡的 DEPT_TAGS 要和這裡的 DEPT_TAGS 一致（測試會檢查）。
"""
import re

# 南大系所 → 所屬領域（一個系所可以屬於多個領域）
DEPT_TAGS = {
    "教育學系": ["教育"], "特殊教育學系": ["教育"], "幼兒教育學系": ["教育"],
    "體育學系": ["體育", "教育"], "諮商與輔導學系": ["教育"],
    "文化與自然資源學系": ["人文"], "國語文學系": ["人文"], "英語學系": ["人文"],
    "機電系統工程研究所": ["工程", "理工"], "應用數學系": ["數理", "理工"],
    "數位學習科技學系": ["資訊", "教育", "理工"], "材料科學系": ["工程", "數理", "理工"],
    "資訊工程學系": ["資訊", "工程", "理工"], "電機工程學系": ["電機電子", "工程", "理工"],
    "綠色能源科技學系": ["工程", "環境", "理工"], "生物科技學系": ["生命科學", "理工"],
    "生態暨環境資源學系": ["環境", "生命科學", "理工"],
    "動畫媒體設計研究所": ["藝術"], "音樂學系": ["藝術"], "視覺藝術與設計學系": ["藝術"],
    "戲劇創作與應用學系": ["藝術"],
    "行政管理學系": ["商管"], "經營與管理學系": ["商管"],
}

# 舊版資料（app.py 的偵測結果）用的詞，對應到新的領域標籤
LEGACY = {"資訊工程": "資訊", "資訊相關": "資訊", "電機工程": "電機電子", "電子工程": "電機電子", "電機電子相關": "電機電子"}

FIELDS = [
    ("資訊", r"資訊|資(?:[（(]通[）)])?訊|資工|資通|電腦|軟體|人工智慧"),
    ("電機電子", r"電機|電子|電力|電資|半導體|光電"),
    ("工程", r"工程|機械|土木|化工|自動化|建築|營建|工(?=、商)"),
    ("數理", r"數學|物理|化學|統計"),
    ("生命科學", r"生命科學|生物|生醫|醫學|護理|農業|獸醫|藥學"),
    ("環境", r"環境|生態|永續|能源"),
    ("教育", r"教育(?!部|基金|公益|事務|局|處|會|資源)|師資|師培|特教|幼教"),
    ("人文", r"人文|文學|語文|外語|英語|歷史"),
    ("商管", r"商業|商學|管理|財金|金融|會計|企管|(?<=工、)商"),
    ("藝術", r"藝術|設計|音樂|戲劇|美術|影視|動畫"),
    ("體育", r"體育"),
    ("理工", r"理工|工學院|理學院|自然科學"),
]
UNK = "未偵測"
_SCOPE = r"(?:相關)?(?:科系|學系|系所|系科|學門|領域|學類)"
_RUN = re.compile(r"([\u4e00-\u9fff、，,及與或/()（）]{2,45}?)(?:等)?" + _SCOPE)
_CUE = re.compile(r"限|僅|就讀|修讀|下列|相關(?:科)?系")
_FORM = re.compile(r"[□＿_]|姓名|推薦函|蓋章|填寫|切結")  # 申請表格的欄位，不是資格條件
# 標題像「彙整多項獎學金」的公告：裡面混了很多不同獎學金的條件，不能當成整則公告的限制
_ROUNDUP = re.compile(r"彙整|接受捐助|各項獎(?:助)?學金|獎學金項目")
_NOT_A_LIMIT = re.compile(r"加碼|加給|最多|最長|不限科系|科系不限|不限系所|系所不限|不拘|獎助領域|研究領域")


def _clauses(text):
    lines = [x.strip() for x in re.split(r"[。\n]", text) if x.strip()]
    for i, line in enumerate(lines):
        if re.search(r"[：:]$|下列|如下|以下", line):  # 條件寫成列表：把後面幾行併進來
            line += " " + " ".join(x for x in lines[i + 1:i + 7] if len(x) <= 60)
        yield line


def detect_fields(text):
    """回傳「資訊、工程」這種領域標籤字串；看不出限制就回傳「未偵測」。
    標籤太多（5 個以上）代表公告其實沒限制領域，也當作未偵測。
    寫成「非工、商相關科系」這種排除的，回傳「非工程、商管」（開頭有「非」，代表這些領域不行）。"""
    text = text or ""
    if _ROUNDUP.search(text.split("\n", 1)[0]):
        return UNK
    found, excluded = [], []
    for clause in _clauses(text):
        if _FORM.search(clause) or _NOT_A_LIMIT.search(clause) or not _CUE.search(clause):
            continue
        for m in _RUN.finditer(clause):
            run = m.group(1)
            negated = run.startswith("非")
            if (not negated and re.search(r"非|不", run)) or (negated and re.search(r"不", run)):
                continue
            target = excluded if negated else found
            for label, pattern in FIELDS:
                if label not in target and re.search(pattern, run):
                    target.append(label)
    if found:  # 有明確指定的領域就以它為準
        return "、".join(found) if len(found) < 5 else UNK
    return "非" + "、".join(excluded) if 0 < len(excluded) < 5 else UNK


def dept_tags(dept):
    return set(DEPT_TAGS.get(dept, []))


def dept_fits(dept, requirement):
    """None＝沒辦法判斷（沒選系所）；True／False＝系所屬不屬於公告限制的領域。"""
    if not requirement or requirement == UNK:
        return True
    if not dept:
        return None
    banned = requirement.startswith("非")
    wanted = {LEGACY.get(t, t) for t in requirement.removeprefix("非").split("、")}
    hit = bool(wanted & dept_tags(dept))
    return not hit if banned else hit
