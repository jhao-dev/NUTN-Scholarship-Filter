"""就學階段限制：從公告找出「只給大學部」或「只給研究生」。

公告幾乎都用排除式寫法（「不含研究生」「不包括碩博士生」），少數寫「限大學部」。
只有明確的句子才算；公告順帶提到研究所（例如「碩博士班學生免採計操行成績」）不算限制。
結果只會是：None（沒限制或看不出來）、["大學部"]、["碩士班", "博士班"]。
"""
import re

UG, MS, PHD = "大學部", "碩士班", "博士班"
STAGES = [UG, MS, PHD]

# 後面接「一年級、在職專班、學分班」代表只排除其中一部分（例如「不含學士班一年級」），不算整個階段
_PART = r"(?![^，。、]{0,8}(?:在職|專班|學分))(?![^，。、]{0,3}[一二三四]年級)"
_WORDS = {
    UG: r"(?:大學部|大學生|(?<!進修)學士班)" + _PART,
    MS: r"(?:碩士|研究生|研究所|碩博|碩、博)" + _PART,
    PHD: r"(?:博士|研究生|研究所|碩博|碩、博)" + _PART,
}
_EXCLUDE = r"(?:不含|不包含|不包括|不得|恕不|除外|不予受理|不受理)"
_ONLY = r"(?<![年期時有為])(?:僅限|限)(?![制額領於定公])"


def _mentioned(text):
    return {s for s in STAGES if re.search(_WORDS[s], text)}


def detect_stages(text):
    excluded, only = set(), set()
    for clause in re.split(r"[。\n；;]", text or ""):
        for m in re.finditer(_EXCLUDE + r"([^。；;]{0,40})", clause):
            excluded |= _mentioned(re.split(r"[，,)）]", m.group(1))[0])
        for m in re.finditer(_ONLY + r"([^。，,；;]{0,14})", clause):
            if not re.search(_EXCLUDE, clause[:m.start() + 2]):
                only |= _mentioned(m.group(1))
    allowed = (only or set(STAGES)) - excluded
    result = [s for s in STAGES if s in allowed]
    return result if result in ([UG], [MS, PHD]) else None


def stage_label(stages):
    return "、".join(stages) if stages else "未偵測"


def stage_fits(stage, label):
    """stage：使用者選的就學階段（大學部／碩士班／博士班／空字串＝不限）；label：stage_label 的結果。
    None＝沒選，無法判斷；True／False＝符不符合公告限制。"""
    if not label or label == "未偵測":
        return True
    if not stage:
        return None
    return stage in label.split("、")
