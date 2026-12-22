"""找出「這次才出現、而且你可能符合」的公告，印出通知內容（沒有輸出代表不用通知）。

用法：python scraper/notify.py 舊資料夾 新資料夾
      python scraper/notify.py --soon 資料夾   （列出「還剩 3 天／1 天截止」而你可能符合的公告）
      python scraper/notify.py --check   （只回報 NUTN_PROFILE 有沒有設好，給測試信使用）
條件放在環境變數 NUTN_PROFILE（GitHub 的私密設定），格式：
  {"city":"新竹市","dept":"資訊工程學系","gpa":80,"conduct":85,"low":false,"ind":false,"unsure":true}
city、dept、stage（大學部／碩士班／博士班）、grade（一年級／二年級／三年級／四年級以上）都可以省略或留空，代表不限。
通知內容會出現在公開的 issue，所以只列公告名稱與連結，不寫任何個人條件或不符合原因。
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from grades import grade_fits
from majors import dept_fits
from stages import stage_fits

HERE = Path(__file__).resolve().parent
TW = timezone(timedelta(hours=8))


def load_rules():
    """沿用 scrape.py 載入的 app.py 判斷函式。"""
    argv = sys.argv
    sys.argv = ["notify", str(HERE.parent / "app.py")]
    sys.path.insert(0, str(HERE))
    try:
        import scrape
    finally:
        sys.argv = argv
    # 資料檔裡已是分析好的條件（含戶籍簡稱修正），不要讓 evaluate_match 重新分析蓋掉
    scrape.ns["enrich_requirements"] = lambda obj: obj
    return scrape.ns


def read_items(folder, name):
    try:
        return json.loads((Path(folder) / name).read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        return None


def new_items(old_dir, new_dir, name, key):
    old, new = read_items(old_dir, name), read_items(new_dir, name)
    if old is None or new is None:  # 沒有舊資料可比時不通知，避免一次寄出全部
        return []
    seen = {i[key] for i in old}
    return [i for i in new if i[key] not in seen]


def match_nutn(item, p, ns):
    fields = dict(item["with_att"])
    stage_req = fields.pop("stage_requirement", "未偵測")
    grade_req = fields.pop("grade_requirement", "未偵測")
    obj = ns["Scholarship"](title=item["title"], **fields)
    city, dept = p.get("city") or "", p.get("dept") or ""
    unsure = False  # 戶籍或科系選「不限」、或公告限定的領域不是你的系所：不擋掉，但要請你確認
    if not city and fields.get("residency_requirement", "未偵測") != "未偵測":
        city, unsure = fields["residency_requirement"].split("、")[0], True
    if dept_fits(dept, fields.get("major_requirement", "未偵測")) is not True:
        unsure = True
    fit = stage_fits(p.get("stage") or "", stage_req)
    if fit is False:  # 公告明確寫了不收你的就學階段（例如「不含研究生」）
        return "不符合"
    if fit is None:
        unsure = True
    if (p.get("stage") or "") in ("", "大學部"):  # 年級限制只看大學部
        fit = grade_fits(p.get("grade") or "", grade_req)
        if fit is False:
            return "不符合"
        if fit is None:
            unsure = True
    obj.major_requirement = "未偵測"  # 科系改由上面用領域比對，不交給 app.py 的舊規則
    ns["evaluate_match"](
        obj,
        user_academic=float(p["gpa"]), user_conduct=float(p["conduct"]),
        has_poverty_proof=bool(p.get("low")),
        allow_poverty_qualification_unknown=bool(p.get("unsure", True)),
        user_residency=city, is_indigenous=bool(p.get("ind")), user_major=dept or "",
    )
    return "可能符合（需確認）" if unsure and obj.match == "符合" else obj.match


def match_external(item, p):
    """只用結構化欄位粗篩（戶籍、學制、成績），其餘請看原文。"""
    def open_(v):
        return not v or re.match(r"(不拘|不限|無)", v)

    tw = lambda v: v.replace("台", "臺")  # noqa: E731
    # 戶籍選「不限」就不用戶籍擋掉
    if p.get("city") and not open_(item.get("residency")) and tw(p["city"]) not in tw(item["residency"]):
        return "不符合"
    if not open_(item.get("stage")) and not re.search(p.get("stage", "大專|大學"), item["stage"]):
        return "不符合"
    for label, mine in (("智育", p["gpa"]), ("平均", p["gpa"]), (r"德育\(操行\)", p["conduct"])):
        m = re.search(label + r"\s*[:：]\s*(\d{2,3})", item.get("grade", ""))
        if m and float(mine) < int(m[1]):
            return "不符合"
    return "可能符合（需確認）"


def line(title, url, match, deadline):
    # 公告文字是外部內容：避免 @ 通知到別人、避免破壞連結格式
    title = re.sub(r"[\[\]<>`]", " ", title).replace("@", "＠").replace("#", "＃")
    url = url if re.match(r"https://[^\s()]+$", url) else ""
    name = f"[{title}]({url})" if url else title
    return f"- {name}（{match}，截止 {deadline or '請看原文'}）"


def build(old_dir, new_dir, profile, ns, today):
    lines = []
    for item in new_items(old_dir, new_dir, "scholarships.json", "board_no"):
        if item.get("deadline_iso") and item["deadline_iso"] < today:
            continue
        m = match_nutn(item, profile, ns)
        if m != "不符合":
            lines.append(line(item["title"], item["url"], m, item.get("deadline_iso")))
    for item in new_items(old_dir, new_dir, "external.json", "url"):
        if item["category"] == "scholar":
            m = match_external(item, profile)
            if m != "不符合":
                lines.append(line(item["title"], item["url"], m, item.get("deadline_iso")))
        else:
            lines.append(line(item["title"], item["url"], "新活動", item.get("end_iso")))
    return "\n".join(lines)


def build_soon(new_dir, profile, ns, today, offsets=(3, 1)):
    """還剩 3 天或 1 天截止、而且你可能符合的公告。每則最多提醒兩次，不需要記錄狀態。"""
    due = {(date.fromisoformat(today) + timedelta(days=n)).isoformat(): n for n in offsets}
    lines = []
    for item in read_items(new_dir, "scholarships.json") or []:
        left = due.get(item.get("deadline_iso"))
        if left and match_nutn(item, profile, ns) != "不符合":
            lines.append(f"{line(item['title'], item['url'], match_nutn(item, profile, ns), item['deadline_iso'])}（還剩 {left} 天）")
    for item in read_items(new_dir, "external.json") or []:
        left = due.get(item.get("deadline_iso"))
        if left and item["category"] == "scholar" and match_external(item, profile) != "不符合":
            lines.append(f"{line(item['title'], item['url'], match_external(item, profile), item['deadline_iso'])}（還剩 {left} 天）")
    return "\n".join(lines)


def parse_profile(raw):
    """格式不對回傳 None（不印出內容，避免個人條件出現在公開紀錄）。"""
    try:
        profile = json.loads(raw)
        float(profile["gpa"]), float(profile["conduct"]), profile["city"]
    except (ValueError, KeyError, TypeError):
        return None
    return profile


def profile_status(raw):
    if not raw.strip():
        return "尚未設定 NUTN_PROFILE：新公告通知還不會寄出。"
    if parse_profile(raw) is None:
        return "NUTN_PROFILE 格式不正確（需要 city、gpa、conduct）：新公告通知會失敗。"
    return "NUTN_PROFILE 已設定且格式正確：有新的可能符合公告時會寄通知。"


def main():
    raw = os.environ.get("NUTN_PROFILE", "").strip()
    if sys.argv[1:] == ["--check"]:
        print(profile_status(raw))
        return
    if not raw:
        print("尚未設定 NUTN_PROFILE，略過通知", file=sys.stderr)
        return
    if sys.argv[1:2] == ["--soon"]:
        profile = parse_profile(raw)
        if profile is None:
            sys.exit("NUTN_PROFILE 格式不正確（需要 city、gpa、conduct）")
        body = build_soon(sys.argv[2], profile, load_rules(), datetime.now(TW).strftime("%Y-%m-%d"))
        if body:
            print(body)
        return
    profile = parse_profile(raw)
    if profile is None:
        sys.exit("NUTN_PROFILE 格式不正確（需要 city、gpa、conduct）")
    body = build(sys.argv[1], sys.argv[2], profile, load_rules(), datetime.now(TW).strftime("%Y-%m-%d"))
    if body:
        print(body)


if __name__ == "__main__":
    main()
