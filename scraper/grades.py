"""年級限制：從公告找出大學部限定的年級，例如「二年級以上」「大二至大四」「不含大一新生」。

只看大學部：五專、二專、碩博士班的「四年級以上」「三年級以上」不算。
結果是年級的清單（例如 [2, 3, 4]）；沒限制或看不出來回傳 None。
"""
import re

_NUM = {"一": 1, "二": 2, "三": 3, "四": 4}
_D = "[一二三四]"
_NOT_UG = r"(?<!專)(?<!士)(?<!所)(?<!科)(?<!技)(?<!中)(?<!學校)"  # 前面是這些字代表五專、二技、碩博士、高中職、國中，不是大學部
_CONTAINS = r"(?:[（(]含[）)])?"

_AT_LEAST = [
    re.compile(_NOT_UG + rf"({_D})年級{_CONTAINS}以上"),
    re.compile(_NOT_UG + rf"大({_D})(?:年級)?{_CONTAINS}以上"),
    re.compile(_NOT_UG + rf"({_D})年級至研究所"),
]
_RANGE = [
    re.compile(_NOT_UG + rf"({_D})(?:年級)?(?:至|到|-|~|～)大?({_D})年級"),
    re.compile(rf"大({_D})(?:至|到|-|~|～)大({_D})"),
]
_EXCLUDE_CUE = re.compile(r"(?:不含|不包含|不包括|不得|恕不|除外)([^。；;]{0,40})")
_NOT_FIRST = re.compile(r"一年級新生|大一新生|新生|一年級(?![上下])")
_NOT_LAST = re.compile(r"應屆畢業|畢業班|大四|四年級(?!以上)")


def detect_grades(text):
    text = re.sub(r"\s+", "", text or "").translate(str.maketrans("1234", "一二三四"))
    positive, excluded = set(), set()
    for pattern in _AT_LEAST:
        for m in pattern.finditer(text):
            positive |= set(range(_NUM[m[1]], 5))
    for pattern in _RANGE:
        for m in pattern.finditer(text):
            low, high = _NUM[m[1]], _NUM[m[2]]
            if low <= high:
                positive |= set(range(low, high + 1))
    for m in _EXCLUDE_CUE.finditer(text):
        tail = re.sub(r"[（(][^）)]*[）)]", "", m[1])  # 括號裡的補充說明（例如「(學程)」）不算斷句
        tail = re.split(r"[，,)）]", tail)[0]
        if _NOT_FIRST.search(tail):
            excluded.add(1)
        if _NOT_LAST.search(tail):
            excluded.add(4)
    allowed = (positive or {1, 2, 3, 4}) - excluded
    return sorted(allowed) if allowed and allowed != {1, 2, 3, 4} else None


def grade_label(grades):
    return "、".join(str(g) for g in grades).translate(str.maketrans("1234", "一二三四")) + "年級" if grades else "未偵測"


def grade_fits(grade, label):
    """grade：使用者選的年級（一年級／二年級／三年級／四年級以上，空字串＝不限）。
    None＝沒選無法判斷；True／False＝符不符合公告限制。"""
    if not label or label == "未偵測":
        return True
    if not grade:
        return None
    return grade[0] in label.replace("年級", "").split("、")
