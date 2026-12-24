"""跌倒风险自查（v4 阶段 3c）：content/rules/跌倒风险.md。

- load()：读规则表，检查写法；
- check()：原句逐字在椅子辅助版《跌倒风险自查》里；问题、衰弱条目、不在家测的情况、步态测试的集合固定；
  官方线和官方参数的取值对得上，留余量的线比官方线严，设计值 ID 都登记过、数字在设计值的取值里；
- data()：放进 dist/data/rules.json 的 "fallRisk"。

判断逻辑（标准等级、未定、先问医生、多久再查）写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import math
import re

from build import CONTENT, BuildError, load_params, md_tables, require_verified

PATH = CONTENT / "rules" / "跌倒风险.md"
PRODUCT = "65岁以上-椅子辅助版"
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

Q_COLS = ["问题", "部分", "条款", "问谁", "来源", "解读"]
F_COLS = ["条目", "来源", "解读"]
N_COLS = ["情况", "来源", "解读"]
G_COLS = ["测试", "官方参数", "距离（米）", "官方线", "留余量的线（秒）", "来源", "解读"]
P_COLS = ["参数", "值", "来源", "解读"]

QUESTIONS = {"fell": "一般性", "unsteady": "一般性", "fear": "一般性", "twoPlus": "严重程度", "medical": "严重程度",
             "helpUp": "严重程度", "syncope": "严重程度", "frail": "严重程度"}
CLAUSES = {"fell": "5.1.1.1", "unsteady": "5.1.1.2", "fear": "5.1.1.3", "twoPlus": "5.1.2.1", "medical": "5.1.2.2",
           "helpUp": "5.1.2.3", "syncope": "5.1.2.4", "frail": "5.1.2.5"}
SELF_ONLY = ("unsteady", "fear")       # 标准写"提问老年人"
FRAIL = ("fatigue", "stairs", "walk", "illness", "weightLoss")
NO_HOME = ("fell", "high", "needsSupport", "hardToStand", "dizzy")
GAIT = {"walk4m": "FALL_GAIT", "tug": "FALL_TUG"}
PARAMS = ("衰弱条数", "中风险再查天数", "问卷有效天数", "正式评估合并天数", "高风险随访提醒天数", "生效日期")
WHO = ("老人或照护者", "老人本人")


def _quotes(text):
    return [{"section": a, "text": b} for a, b in QUOTE.findall(text)]


def _num(text, where):
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        raise BuildError(f"{where}：要写数字，写的是「{text}」")


def load():
    out = {"questions": [], "frail": [], "noHomeGait": [], "gait": [], "params": []}
    if not PATH.exists():
        raise BuildError("缺少跌倒风险.md")
    for head, rs in md_tables(PATH):
        for i, r in enumerate(rs, 1):
            if set(r) != set(head):
                raise BuildError(f"跌倒风险.md {head[0]}第 {i} 行字段不完整")
            if head == Q_COLS:
                where = f"跌倒风险.md 问卷第 {i} 行"
                if r["部分"] not in ("一般性", "严重程度") or r["问谁"] not in WHO:
                    raise BuildError(f"{where}：部分写 一般性 / 严重程度；问谁写 {' / '.join(WHO)}")
                out["questions"].append({"id": r["问题"], "part": r["部分"], "clause": r["条款"], "who": r["问谁"],
                                         "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == F_COLS:
                out["frail"].append({"id": r["条目"], "quotes": _quotes(r["来源"]), "note": r["解读"], "where": f"跌倒风险.md 衰弱第 {i} 行"})
            elif head == N_COLS:
                out["noHomeGait"].append({"id": r["情况"], "quotes": _quotes(r["来源"]), "note": r["解读"], "where": f"跌倒风险.md 不在家测第 {i} 行"})
            elif head == G_COLS:
                where = f"跌倒风险.md 步态第 {i} 行"
                item = {"id": r["测试"], "official": r["官方参数"], "line": _num(r["官方线"], where), "margin": _num(r["留余量的线（秒）"], where),
                        "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where}
                if r["距离（米）"] not in ("—", ""):
                    item["distance"] = _num(r["距离（米）"], where)
                out["gait"].append(item)
            elif head == P_COLS:
                where = f"跌倒风险.md 参数第 {i} 行"
                item = {"name": r["参数"], "value": r["值"], "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where}
                m = re.match(r"^(\d+)–(\d+)$", r["值"])
                if m:
                    item["min"], item["max"] = int(m[1]), int(m[2])
                elif r["值"].isdigit():
                    item["number"] = int(r["值"])
                elif not DATE.match(r["值"]):
                    raise BuildError(f"{where}：值写数字、「数字–数字」或日期 YYYY-MM-DD")
                out["params"].append(item)
            else:
                raise BuildError(f"跌倒风险.md 里有不认识的表格，表头：{head}")
    return out


def _values(st, design=None, official=None):
    """按项目和单位核对数值。月数、测试距离和不同项目的秒数不能互作证据。"""
    import plans
    if not isinstance(st, dict) or not all(isinstance(st.get(k), list) for k in ("questions", "frail", "noHomeGait", "gait", "params")):
        raise BuildError("跌倒风险.md 缺少必填规则表")
    design = design if design is not None else plans.load_design_ids()
    if official is None:
        official = {k: v for k, v in load_params().items() if v.get("类型") == "官方"}
    for pid in (*GAIT.values(), "FALL_FRAIL", "FALL_FOLLOWUP"):
        require_verified(pid, official.get(pid, {}))

    def one(pattern, text, label):
        matches = re.findall(pattern, text)
        if len(matches) != 1:
            raise BuildError(f"跌倒风险.md：{label} 的依据缺失或不唯一")
        return matches[0]

    def rows(key, field, expected):
        if any(not isinstance(r, dict) or not isinstance(r.get(field), str) for r in st[key]):
            raise BuildError(f"跌倒风险.md：{key} 缺少有效的 {field}")
        table = {r[field]: r for r in st[key]}
        if len(table) != len(st[key]) or set(table) != set(expected):
            raise BuildError(f"跌倒风险.md：{field}表要有 {'、'.join(expected)} 各一行")
        return table

    gait = rows("gait", "id", GAIT)
    params = rows("params", "name", PARAMS)
    distance = int(one(r"^(\d+) m 步速测试", official["FALL_GAIT"].get("含义", ""), "FALL_GAIT 距离"))
    margin_text = design.get("A65_TIMING_MARGIN", "")
    for gid, pid in GAIT.items():
        g = gait[gid]
        walk = gid == "walk4m"
        if (g.get("official") != pid or not g.get("quotes") or "A65_TIMING_MARGIN" not in g.get("note", "")
                or (walk and (type(g.get("distance")) is not int or g["distance"] != distance))
                or (not walk and "distance" in g)):
            raise BuildError(f"{g['where']}：「{gid}」的官方参数、来源或距离不符")
        pattern = r"步速＜([\d.]+) m/s" if walk else r"完成时间＞([\d.]+) s"
        line = _num(one(pattern, official[pid].get("取值", ""), pid), g["where"])
        prefix = f"{distance} m 用时" if walk else "计时起立行走"
        margin = _num(one(prefix + r" ≥ ([\d.]+) 秒", margin_text, "A65_TIMING_MARGIN"), g["where"])
        if type(g.get("line")) not in (float, int) or g["line"] != line or not 0 < line < math.inf:
            raise BuildError(f"{g['where']}：官方线 {g.get('line')} 和官方参数 {pid} 的取值对不上")
        limit = distance / line if walk else line
        if type(g.get("margin")) not in (float, int) or not 0 < g["margin"] < limit:
            raise BuildError(f"{g['where']}：留余量的线 {g.get('margin')} 秒要比官方线（{limit:g} 秒）严")
        if g["margin"] != margin:
            raise BuildError(f"{g['where']}：留余量的线和设计值 A65_TIMING_MARGIN 的 {gid} 取值对不上")

    def match(name, value, source, **numbers):
        row = params[name]
        if source not in DESIGN_ID.findall(row.get("note", "")):
            raise BuildError(f"{row['where']}：{name} 缺少依据 {source}")
        actual = {k: row[k] for k in ("number", "min", "max") if k in row}
        if row.get("value") != value or actual != numbers or any(type(n) is not int or n <= 0 for n in actual.values()):
            raise BuildError(f"{row['where']}：{name} 和依据对不上，应为 {value}")

    frail = one(rf"{len(FRAIL)} 条中 (\d+) 条及以上为衰弱", official["FALL_FRAIL"].get("取值", ""), "FALL_FRAIL")
    match("衰弱条数", frail, "FALL_FRAIL", number=int(frail))
    for name, key in (("中风险再查天数", "A65_MID_REASSESS"), ("问卷有效天数", "A65_ASKED_VALID"),
                      ("正式评估合并天数", "A65_OFFICIAL_RECENT")):
        days = one(r"(\d+) 天", design.get(key, ""), key)
        match(name, days, key, number=int(days))
    lo, hi = one(r"问卷做完 (\d+)–(\d+) 天提醒去随访", design.get("A65_HIGH_FOLLOWUP", ""), "A65_HIGH_FOLLOWUP")
    months = one(r"(\d+)～(\d+) 个月后随访一次", official["FALL_FOLLOWUP"].get("取值", ""), "FALL_FOLLOWUP")
    unit = one(r"按每月 (\d+) 天算", design["A65_HIGH_FOLLOWUP"], "A65_HIGH_FOLLOWUP")
    if int(lo) >= int(hi) or [int(m) * int(unit) for m in months] != [int(lo), int(hi)]:
        raise BuildError("跌倒风险.md：高风险随访提醒天数范围不符")
    match("高风险随访提醒天数", lo + "–" + hi, "A65_HIGH_FOLLOWUP", min=int(lo), max=int(hi))
    # 首次生效日决定旧评估免查范围，不能随其他修订滚动。
    match("生效日期", "2026-11-17", "A65_FALLRISK_START")
    return design, official


def check(read_product, st=None, design=None, official=None):
    """返回 [(文件, 说明)]。st 给了就用它（自检时传改坏的规则）。"""
    import plans
    try:
        st = load() if st is None else st
        design, official = _values(st, design, official)
    except BuildError as e:
        return [("跌倒风险规则", str(e))]
    out = []
    err = lambda m: out.append(("跌倒风险规则", m))
    ids = [q["id"] for q in st["questions"]]
    if sorted(ids) != sorted(QUESTIONS) or len(ids) != len(set(ids)):
        err(f"问卷要正好是 {'、'.join(QUESTIONS)} 各一行，写的是 {'、'.join(ids)}")
    for q in st["questions"]:
        if q["id"] in QUESTIONS and (q["part"] != QUESTIONS[q["id"]] or q["clause"] != CLAUSES[q["id"]]):
            err(f"{q['where']}：「{q['id']}」是{QUESTIONS[q['id']]}、条款 {CLAUSES[q['id']]}")
        want = "老人本人" if q["id"] in SELF_ONLY else "老人或照护者"
        if q["id"] in QUESTIONS and q["who"] != want:
            why = "标准写的是「提问老年人」" if want == "老人本人" else "标准写的是「老年人或其照护者」；衰弱量表没规定，我们定成老人或照护者"
            err(f"{q['where']}：「{q['id']}」问谁要写「{want}」（{why}）")
    if sorted(f["id"] for f in st["frail"]) != sorted(FRAIL):
        err(f"衰弱要正好是 {'、'.join(FRAIL)} 5 条")
    if sorted(n["id"] for n in st["noHomeGait"]) != sorted(NO_HOME):
        err(f"不在家测要正好是 {'、'.join(NO_HOME)}")
    # 其余引用的设计值和官方参数 ID 也须有登记。
    for r in st["questions"] + st["frail"] + st["noHomeGait"] + st["gait"] + st["params"]:
        for i in DESIGN_ID.findall(r["note"]):
            if i not in design and i not in official:
                err(f"{r['where']}：{i} 没有登记在 设计值.md 或 官方参数.md")
    # 原句逐字在成品《跌倒风险自查》里
    text = read_product(PRODUCT)
    for r in st["questions"] + st["frail"] + st["noHomeGait"] + st["gait"] + st["params"]:
        for q in r["quotes"]:
            try:
                _, body = plans.find_section(text, q["section"], f"{r['where']}：")
            except BuildError as e:
                out.append((PRODUCT, str(e)))
                continue
            if plans.norm(q["text"]) not in plans.norm(body):
                out.append((PRODUCT, f"{r['where']} 的原句不在《{q['section']}》里：「{q['text'][:40]}」"))
    return out


def data():
    """放进 rules.json 的 "fallRisk"。"""
    st = load()
    _values(st)
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    par = {p["name"]: p for p in st["params"]}
    return {"fallRisk": {
        "effective": par["生效日期"]["value"],
        "questions": clean(st["questions"]), "frail": clean(st["frail"]), "noHomeGait": clean(st["noHomeGait"]),
        "gait": clean(st["gait"]), "frailMin": par["衰弱条数"]["number"], "midDays": par["中风险再查天数"]["number"],
        "askedValidDays": par["问卷有效天数"]["number"], "officialRecentDays": par["正式评估合并天数"]["number"],
        "highFollowup": {"min": par["高风险随访提醒天数"]["min"], "max": par["高风险随访提醒天数"]["max"]},
    }}
