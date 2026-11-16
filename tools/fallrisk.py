"""跌倒风险自查（v4 阶段 3c）：content/rules/跌倒风险.md。

- load()：读规则表，检查写法；
- check()：原句逐字在椅子辅助版《跌倒风险自查》里；问题、衰弱条目、不在家测的情况、步态测试的集合固定；
  官方线和官方参数的取值对得上，留余量的线比官方线严，设计值 ID 都登记过、数字在设计值的取值里；
- data()：放进 dist/data/rules.json 的 "fallRisk"。

判断逻辑（标准等级、未定、先问医生、多久再查）写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import re

from build import CONTENT, BuildError, md_tables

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
        return None
    for head, rs in md_tables(PATH):
        for i, r in enumerate(rs, 1):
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


def check(read_product, st=None, design=None, official=None):
    """返回 [(文件, 说明)]。st 给了就用它（自检时传改坏的规则）。"""
    import plans
    try:
        st = st or load()
    except BuildError as e:
        return [("跌倒风险规则", str(e))]
    if st is None:
        return []
    design = design if design is not None else plans.load_design_ids()
    if official is None:
        official = {}
        for head, rs in md_tables(CONTENT / "params" / "官方参数.md"):
            if "ID" in head:
                official.update({r["ID"].strip("`"): r for r in rs})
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
    if sorted(g["id"] for g in st["gait"]) != sorted(GAIT):
        err(f"步态要正好是 {'、'.join(GAIT)}")
    names = [p["name"] for p in st["params"]]
    for want in PARAMS:
        if want not in names:
            err(f"参数表没有「{want}」")
    # 官方线和官方参数的取值对得上；留余量的线比官方线严（用时更短就算阳性）
    for g in st["gait"]:
        pid = GAIT.get(g["id"])
        if g["official"] != pid:
            err(f"{g['where']}：「{g['id']}」的官方参数是 {pid}")
            continue
        val = official.get(pid, {}).get("取值", "")
        if not re.search(rf"(?<![\d.]){re.escape(str(g['line']))}(?![\d.])", val):
            err(f"{g['where']}：官方线 {g['line']} 和官方参数 {pid} 的取值「{val}」对不上")
        limit = g["distance"] / g["line"] if g["id"] == "walk4m" and g.get("distance") else g["line"]
        if g["id"] == "walk4m" and not g.get("distance"):
            err(f"{g['where']}：4 m 步速要写距离")
        if not (g["margin"] < limit):
            err(f"{g['where']}：留余量的线 {g['margin']} 秒要比官方线（{limit:g} 秒）严")
        txt = design.get("A65_TIMING_MARGIN", "")
        if not re.search(rf"(?<![\d.]){re.escape(str(g['margin']))}(?![\d.])", txt):
            err(f"{g['where']}：留余量的线 {g['margin']} 不在设计值 A65_TIMING_MARGIN 的取值里")
    frail_min = next((p for p in st["params"] if p["name"] == "衰弱条数"), None)
    if frail_min and not re.search(rf"{frail_min.get('number')} 条及以上", official.get("FALL_FRAIL", {}).get("取值", "")):
        err(f"{frail_min['where']}：衰弱条数 {frail_min.get('number')} 和官方参数 FALL_FRAIL 对不上")
    # 设计值、官方参数 ID 登记过；数字在设计值的取值里
    for r in st["questions"] + st["frail"] + st["noHomeGait"] + st["gait"] + st["params"]:
        for i in DESIGN_ID.findall(r["note"]):
            if i not in design and i not in official:
                err(f"{r['where']}：{i} 没有登记在 设计值.md 或 官方参数.md")
        nums = [str(r[k]) for k in ("number", "min", "max") if k in r]
        if nums and not r["quotes"]:
            texts = [design[i] for i in DESIGN_ID.findall(r["note"]) if i in design]
            for n in nums:
                if not any(re.search(rf"(?<!\d){n}(?!\d)", t) for t in texts):
                    err(f"{r['where']}：值 {n} 在设计值的取值里找不到")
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
    """放进 rules.json 的 "fallRisk"（没有规则表时不放）。"""
    st = load()
    if st is None:
        return {}
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    par = {p["name"]: p for p in st["params"]}
    return {"fallRisk": {
        "effective": par["生效日期"]["value"],
        "questions": clean(st["questions"]), "frail": clean(st["frail"]), "noHomeGait": clean(st["noHomeGait"]),
        "gait": clean(st["gait"]), "frailMin": par["衰弱条数"]["number"], "midDays": par["中风险再查天数"]["number"],
        "askedValidDays": par["问卷有效天数"]["number"], "officialRecentDays": par["正式评估合并天数"]["number"],
        "highFollowup": {"min": par["高风险随访提醒天数"]["min"], "max": par["高风险随访提醒天数"]["max"]},
    }}
