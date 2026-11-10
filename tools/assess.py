"""评估层：content/rules/评估.md、下一轮.md、打卡.md（阶段 2）。

- load()：读三张规则表，逐格检查写法，把条件、习惯目标解析成结构；
- check()：原句逐字核对（在成品标明的那一小节里）、设计值 ID 登记过、数字对得上、规则表自洽
  （每份成品每种段型的"下一轮"按训练数从上往下覆盖所有情况、条件里的打卡项在打卡表里、身体数据只给 18–64 岁）；
- data()：放进 dist/data/rules.json 的 "assess"、"nextRound"、"habits"。

判断逻辑（结论怎么算）写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import re

from build import CONTENT, BuildError, md_tables

RULES = CONTENT / "rules"
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")

TEST_COLS = ["测试", "成品", "时机", "字段", "判定", "来源", "解读"]
PRE_COLS = ["前提", "成品", "怎么问", "来源", "解读"]
PARAM_COLS = ["参数", "成品", "值", "来源", "解读"]
CROSS_COLS = ["参数", "值", "解读"]
NEXT_COLS = ["成品", "段型", "顺序", "条件", "结论", "往上", "下一段", "习惯目标", "来源", "解读"]
HABIT_COLS = ["成品", "段型", "打卡项", "达标", "算哪几周", "来源", "解读"]

TESTS = ("pushup-test", "wallsit-test", "bike-test", "gym-weights", "chair-stand-30s", "body")
FIELDS = ("level", "value", "depth", "mode", "move", "hands", "done", "stopReason", "height", "weight", "waist")
TIMINGS = ("入门", "段末")
JUDGE = re.compile(r"^(前后比·.+|只记录|BMI 分档)$")
PREREQS = ("checkup", "bpOk")
PARAMS = ("高血压静蹲上限", "测试要有人在旁", "中断提醒天数", "长时间中断天数", "半量", "筛查有效天数", "一段的周数",
          "每周排的训练", "减量段每周排的训练")
CROSSING = ("换 40–64 岁版", "换 65 岁以上版", "换成人版", "升学日期", "六三制", "五四制", "不在校按年龄", "跨段提前警告天数")
SEGMENTS = ("标准", "减量")
CONCLUSIONS = ("添装备", "进入下一阶段", "原样", "减量", "回标准段", "先看医生", "加一项", "降那一项", "不评重来")
NEXT_SEG = ("标准", "减量", "不开", "重来", "—")
BODY_AGES = ("a18", "a40")          # 身高、体重、腰围只给 18–64 岁（总方案第十一节第 3 条）
# 每个测试能记哪些字段（固定，不让规则表随手加）
TEST_FIELDS = {"pushup-test": {"level", "value"}, "wallsit-test": {"value", "depth"}, "bike-test": {"mode", "value"},
               "gym-weights": {"move", "value"}, "chair-stand-30s": {"value", "hands", "done", "stopReason"}, "body": {"height", "weight", "waist"}}
# 结论和"往上"、"下一段"的固定搭配
UPWARD = ("添装备", "进入下一阶段", "加一项", "回标准段")
NEXT_OF = {"先看医生": ("不开",), "不评重来": ("重来",), "减量": ("减量",), "回标准段": ("标准",), "原样": ("标准",), "添装备": ("标准",),
           "进入下一阶段": ("标准",), "加一项": ("标准",), "降那一项": ("标准", "—")}
UP_WORDS = re.compile(r"升级|加量|添装备|加装备|进入下一阶段|加一项")

COND_PATTERNS = [
    (re.compile(r"^训练 ≥ (\d+)$"), lambda m: {"kind": "trainings", "min": int(m[1]), "max": None}),
    (re.compile(r"^训练 (\d+)–(\d+)$"), lambda m: {"kind": "trainings", "min": int(m[1]), "max": int(m[2])}),
    (re.compile(r"^训练 < (\d+)$"), lambda m: {"kind": "trainings", "min": 0, "max": int(m[1]) - 1}),
    (re.compile(r"^摔倒或头晕$"), lambda m: {"kind": "fallsOrDizzy"}),
    (re.compile(r"^生病 > (\d+)$"), lambda m: {"kind": "sickOver", "value": int(m[1])}),
    (re.compile(r"^有一周没达标：(.+)$"), lambda m: {"kind": "habitWeekMiss", "habits": [h.strip() for h in m[1].split("、")]}),
    (re.compile(r"^每条 ≥ 成功线$"), lambda m: {"kind": "allAtLine"}),
    (re.compile(r"^有一条 < 成功线$"), lambda m: {"kind": "anyBelowLine"}),
    (re.compile(r"^(\S+) ≥ 成功线 \+ (\d+)$"), lambda m: {"kind": "habitAboveLine", "habit": m[1], "plus": int(m[2])}),
]
TARGET_PATTERNS = [
    (re.compile(r"^那一项每周 (\d+) 天$"), lambda m: {"kind": "weekDays", "days": int(m[1])}),
    (re.compile(r"^那一条成功线 (\d+) 天$"), lambda m: {"kind": "line", "days": int(m[1])}),
    (re.compile(r"^(\S+) −(\d+) 分钟（最少 (\d+)）$"), lambda m: {"kind": "minutesDown", "habit": m[1], "step": int(m[2]), "min": int(m[3])}),
    (re.compile(r"^(\S+) (\d+) 分钟$"), lambda m: {"kind": "minutes", "habit": m[1], "value": int(m[2])}),
]
HABIT_LINE = re.compile(r"^(每周|四周) (\d+) 天$")
WEEKS = re.compile(r"^(\d)(?:–(\d))?$")


def _split(text, sep="、"):
    return [x.strip() for x in text.split(sep) if x.strip()]


def _codes(text, codes, where):
    prods = _split(text)
    if not prods:
        raise BuildError(f"{where}：成品不能空")
    for c in prods:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    return prods


def _quotes(text):
    return [{"section": a, "text": b} for a, b in QUOTE.findall(text)]


def _need_source(r, quotes, where):
    if not quotes and "设计值" not in r["解读"]:
        raise BuildError(f"{where}：来源要写原句；成品没写的，解读写设计值 ID")


def _parse(text, patterns, what, where):
    for pat, make in patterns:
        m = pat.match(text.strip())
        if m:
            return make(m)
    raise BuildError(f"{where}：{what}「{text}」的写法不认识（见表上方的说明）")


def _tables(name, wanted):
    path = RULES / name
    if not path.exists():
        raise BuildError(f"content/rules/{name} 不存在")
    out = {tuple(w): [] for w in wanted}
    for head, rs in md_tables(path):
        if tuple(head) in out:
            out[tuple(head)] = rs
        elif head and head[0] in {w[0] for w in wanted}:
            raise BuildError(f"{name}：表头「{' | '.join(head)}」不认识")
    return [out[tuple(w)] for w in wanted]


def load(codes):
    """三张规则表 → {"tests", "prereqs", "params", "crossing", "next", "habits"}。"""
    tests, pres, params, cross = _tables("评估.md", [TEST_COLS, PRE_COLS, PARAM_COLS, CROSS_COLS])
    nxt, = _tables("下一轮.md", [NEXT_COLS])
    habs, = _tables("打卡.md", [HABIT_COLS])
    if not (tests and pres and params and cross and nxt and habs):
        raise BuildError("评估.md 要有测试项、开工前提、评估参数、跨段四张表；下一轮.md、打卡.md 各一张表")
    out = {"tests": [], "prereqs": [], "params": [], "crossing": [], "next": [], "habits": []}
    for i, r in enumerate(tests, 1):
        where = f"评估.md 测试项第 {i} 行"
        if r["测试"] not in TESTS:
            raise BuildError(f"{where}：测试「{r['测试']}」不认识（可用：{'、'.join(TESTS)}）")
        timing = _split(r["时机"])
        fields = _split(r["字段"])
        if not timing or any(t not in TIMINGS for t in timing):
            raise BuildError(f"{where}：时机只能写 入门、段末")
        if not fields or any(f not in FIELDS for f in fields):
            raise BuildError(f"{where}：字段只能用 {'、'.join(FIELDS)}")
        if not JUDGE.match(r["判定"]):
            raise BuildError(f"{where}：判定写 前后比·<前提>、只记录 或 BMI 分档")
        q = _quotes(r["来源"])
        if not q:
            raise BuildError(f"{where}：来源要写原句（测试项都来自成品原文）")
        out["tests"].append({"id": r["测试"], "products": _codes(r["成品"], codes, where), "timing": timing,
                             "fields": fields, "judge": r["判定"], "quotes": q, "note": r["解读"], "where": where})
    for i, r in enumerate(pres, 1):
        where = f"评估.md 开工前提第 {i} 行"
        if r["前提"] not in PREREQS:
            raise BuildError(f"{where}：前提「{r['前提']}」不认识（可用：{'、'.join(PREREQS)}）")
        q = _quotes(r["来源"])
        if not q:
            raise BuildError(f"{where}：来源要写原句")
        out["prereqs"].append({"id": r["前提"], "products": _codes(r["成品"], codes, where), "ask": r["怎么问"],
                               "quotes": q, "note": r["解读"], "where": where})
    for i, r in enumerate(params, 1):
        where = f"评估.md 评估参数第 {i} 行"
        if r["参数"] not in PARAMS:
            raise BuildError(f"{where}：参数「{r['参数']}」不认识（可用：{'、'.join(PARAMS)}）")
        q = _quotes(r["来源"])
        _need_source(r, q, where)
        v = r["值"]
        item = {"name": r["参数"], "products": _codes(r["成品"], codes, where), "value": v,
                "quotes": q, "note": r["解读"], "where": where}
        if v.isdigit():
            item["number"] = int(v)
        out["params"].append(item)
    for i, r in enumerate(cross, 1):
        where = f"评估.md 跨段第 {i} 行"
        if r["参数"] not in CROSSING:
            raise BuildError(f"{where}：参数「{r['参数']}」不认识（可用：{'、'.join(CROSSING)}）")
        if "设计值" not in r["解读"]:
            raise BuildError(f"{where}：跨段参数是模板定的，解读写设计值 ID")
        item = {"name": r["参数"], "value": r["值"], "note": r["解读"], "where": where}
        if r["值"].isdigit():
            item["number"] = int(r["值"])
        out["crossing"].append(item)
    for i, r in enumerate(nxt, 1):
        where = f"下一轮.md 第 {i} 行"
        segs = _split(r["段型"])
        if not segs or any(s not in SEGMENTS for s in segs):
            raise BuildError(f"{where}：段型写 标准、减量")
        order = r["顺序"]
        if order != "附加" and not order.isdigit():
            raise BuildError(f"{where}：顺序写数字或 附加")
        conds = [_parse(c, COND_PATTERNS, "条件", where) for c in r["条件"].split(" 且 ")]
        if r["结论"] not in CONCLUSIONS:
            raise BuildError(f"{where}：结论「{r['结论']}」不认识（可用：{'、'.join(CONCLUSIONS)}）")
        if r["往上"] not in ("是", "否"):
            raise BuildError(f"{where}：往上写 是 / 否")
        if r["下一段"] not in NEXT_SEG:
            raise BuildError(f"{where}：下一段写 {'、'.join(NEXT_SEG)}")
        if (order == "附加") != (r["下一段"] == "—"):
            raise BuildError(f"{where}：附加行的下一段写 —，其他行不能写 —")
        targets = [_parse(t, TARGET_PATTERNS, "习惯目标", where) for t in _split(r["习惯目标"], "；")]
        if (r["结论"] == "降那一项") != bool(targets):
            raise BuildError(f"{where}：结论是 降那一项 的要写习惯目标，别的结论不写")
        q = _quotes(r["来源"])
        _need_source(r, q, where)
        out["next"].append({"products": _codes(r["成品"], codes, where), "segments": segs,
                            "order": None if order == "附加" else int(order), "extra": order == "附加",
                            "when": conds, "result": r["结论"], "upward": r["往上"] == "是", "next": r["下一段"],
                            "targets": targets, "quotes": q, "note": r["解读"], "where": where})
    for i, r in enumerate(habs, 1):
        where = f"打卡.md 第 {i} 行"
        segs = _split(r["段型"])
        if not segs or any(s not in SEGMENTS for s in segs):
            raise BuildError(f"{where}：段型写 标准、减量")
        m = HABIT_LINE.match(r["达标"])
        if not m:
            raise BuildError(f"{where}：达标写 每周 N 天 或 四周 N 天")
        w = WEEKS.match(r["算哪几周"])
        if not w:
            raise BuildError(f"{where}：算哪几周写 1–4 这样的周次")
        q = _quotes(r["来源"])
        if not q:
            raise BuildError(f"{where}：来源要写原句")
        out["habits"].append({"products": _codes(r["成品"], codes, where), "segments": segs, "habit": r["打卡项"],
                              "per": "week" if m[1] == "每周" else "segment", "days": int(m[2]),
                              "weeks": list(range(int(w[1]), int(w[2] or w[1]) + 1)),
                              "quotes": q, "note": r["解读"], "where": where})
    return out


def _all_rows(a):
    return a["tests"] + a["prereqs"] + a["params"] + a["next"] + a["habits"]


def _in_section(quotes, text, where):
    import plans
    out = []
    for q in quotes:
        try:
            _, body = plans.find_section(text, q["section"], f"{where}：")
        except BuildError as e:
            out.append(str(e))
            continue
        if plans.norm(q["text"]) not in plans.norm(body):
            out.append(f"{where} 的原句不在《{q['section']}》里：「{q['text'][:40]}」")
    return out


def _design_ok(row, design, official, where):
    """解读里写到的 ID 要登记过（设计值或官方参数）；数值参数的值要在原句或设计值的取值里。"""
    out = []
    ids = DESIGN_ID.findall(row["note"])
    for i in ids:
        if i not in design and i not in official:
            out.append(f"{where}：{i} 没有登记在 设计值.md 或 官方参数.md")
    num = row.get("number")
    if num is not None:
        texts = [q["text"] for q in row.get("quotes", [])] + [design[i] for i in ids if i in design]
        if not any(re.search(rf"(?<!\d){num}(?!\d)", t) for t in texts):
            out.append(f"{where}：值 {num} 在原句和设计值的取值里都找不到")
    return out


def load_official_ids():
    out = set()
    for head, rs in md_tables(CONTENT / "params" / "官方参数.md"):
        if "ID" in head:
            out |= {r["ID"].strip("`") for r in rs}
    return out


def _coverage(a, code, segment, where):
    """一份成品一种段型的"下一轮"：从上往下按训练数能覆盖 0–40 的所有情况，顺序不重复；条件里的打卡项要登记。"""
    out = []
    rows = [r for r in a["next"] if code in r["products"] and segment in r["segments"]]
    if not rows:
        return [f"{where}：下一轮.md 没有 {code} {segment}段的规则"]
    orders = [r["order"] for r in rows if not r["extra"]]
    if len(orders) != len(set(orders)):
        out.append(f"{where}：下一轮.md {code} {segment}段的顺序有重复")
    habits = {h["habit"] for h in a["habits"] if code in h["products"] and segment in h["segments"]}
    for r in rows:
        for c in r["when"]:
            names = c.get("habits") or ([c["habit"]] if "habit" in c else [])
            for n in names:
                if n not in habits:
                    out.append(f"{where}：{r['where']} 的打卡项「{n}」不在打卡.md 的 {code} {segment}段里")
        for t in r["targets"]:
            if "habit" in t and t["habit"] not in habits:
                out.append(f"{where}：{r['where']} 习惯目标的打卡项「{t['habit']}」不在打卡.md 的 {code} {segment}段里")
    if not [r for r in rows if not r["extra"]]:
        return out + [f"{where}：下一轮.md {code} {segment}段只有附加行，没有从上往下选的规则"]
    pure = [r for r in rows if not r["extra"] and all(c["kind"] == "trainings" for c in r["when"])]
    if code.split("·")[0] != "a06" and not pure:
        out.append(f"{where}：下一轮.md {code} {segment}段没有按训练数选的规则")
    if pure:
        for n in range(0, 41):
            hit = [r for r in pure if all(c["min"] <= n and (c["max"] is None or n <= c["max"]) for c in r["when"])]
            if len(hit) != 1:
                out.append(f"{where}：下一轮.md {code} {segment}段，训练 {n} 次对上了 {len(hit)} 条规则（要正好 1 条）")
                break
    return out


def _row_numbers(r):
    """规则行里写的数字（从解析后的结构取，改了结构也能查出来）：训练数的界、生病天数、多几天、习惯目标的天数和分钟。"""
    out = []
    for c in r.get("when", []):
        if c["kind"] == "trainings":
            if c["max"] is None:
                out.append(c["min"])
            elif c["min"] == 0:
                out.append(c["max"] + 1)
            else:
                out += [c["min"], c["max"]]
        elif c["kind"] == "sickOver":
            out.append(c["value"])
        elif c["kind"] == "habitAboveLine":
            out.append(c["plus"])
    for t in r.get("targets", []):
        out += [t[k] for k in ("days", "step", "min", "value") if k in t]
    if "days" in r and "per" in r:   # 打卡项的达标线
        out.append(r["days"])
    return out


def _numbers_bound(r, design, where):
    """规则行的每个数字都要在本行原句或解读里写到的设计值取值里。"""
    texts = [q["text"] for q in r.get("quotes", [])] + [design[i] for i in DESIGN_ID.findall(r.get("note", "")) if i in design]
    return [f"{where}：数字 {n} 在本行原句和设计值的取值里都找不到" for n in _row_numbers(r)
            if not any(re.search(rf"(?<!\d){n}(?!\d)", t) for t in texts)]


def _flags(a, codes):
    """固定搭配：结论和往上、下一段；原句说升级、加量的要往上；有往上的就要有不往上的"原样"；测试字段；安全参数都在。"""
    out = []
    for r in a["next"]:
        w = r["where"]
        if r["result"] in UPWARD and not r["upward"]:
            out.append(f"{w}：结论「{r['result']}」是往上的，往上要写 是")
        qt = " ".join(q["text"] for q in r["quotes"])
        if UP_WORDS.search(qt) and not r["upward"]:
            out.append(f"{w}：原句说了往上（{UP_WORDS.search(qt).group(0)}），往上要写 是")
        if r["next"] not in NEXT_OF.get(r["result"], (r["next"],)):
            out.append(f"{w}：结论「{r['result']}」的下一段要是 {' / '.join(NEXT_OF[r['result']])}")
    for code in codes:
        for sg in SEGMENTS:
            rows = [r for r in a["next"] if code in r["products"] and sg in r["segments"] and not r["extra"]]
            down = "减量" if sg == "减量" else "原样"   # 有不适时降到哪一条：标准段降为原样，减量段再来一段减量段
            if any(r["upward"] for r in rows) and not any(r["result"] == down and not r["upward"] for r in rows):
                out.append(f"下一轮.md {code} {sg}段有往上的结论，要有一条不往上的「{down}」（有不适时降到它）")
    # 安全行固定：65 岁以上每种段型第 1 条是"摔倒或头晕 → 先看医生、不开"；6–12 岁第 0 条是"生病 > 7 → 不评重来"
    for code in codes:
        age = code.split("·")[0]
        for sg in SEGMENTS:
            rows = sorted([r for r in a["next"] if code in r["products"] and sg in r["segments"] and not r["extra"]], key=lambda r: r["order"])
            if not rows:
                continue
            first = rows[0]
            if age == "a65" and not (first["when"] and first["when"][0]["kind"] == "fallsOrDizzy" and first["result"] == "先看医生"):
                out.append(f"下一轮.md {code} {sg}段：第一条要是\"摔倒或头晕 → 先看医生\"（成品：本轮摔倒过，或者出现过头晕、差点摔倒）")
            if age == "a06" and not (first["when"] and first["when"][0]["kind"] == "sickOver" and first["result"] == "不评重来"):
                out.append(f"下一轮.md {code} {sg}段：第一条要是\"生病 > 7 → 不评重来\"（成品：生病超过 7 天，这一轮不评）")
            # 附加行：13–17 岁、65 岁以上必须有；条件里的打卡项要正好是这种段型每周考核的那几项
            weekly = {h["habit"] for h in a["habits"] if code in h["products"] and sg in h["segments"] and h["per"] == "week"}
            extras = [r for r in a["next"] if code in r["products"] and sg in r["segments"] and r["extra"]]
            if age in ("a13", "a65") and weekly and not extras:
                out.append(f"下一轮.md {code} {sg}段：要有附加行（哪一周没达标就降那一项）")
            for r in extras:
                for c in r["when"]:
                    if c["kind"] == "habitWeekMiss" and set(c["habits"]) != weekly:
                        out.append(f"{r['where']}：条件里的打卡项要是 {'、'.join(sorted(weekly))}（打卡.md 这种段型每周考核的项）")
    # 打卡项的周次不是整段的，要在原句里
    for h in a["habits"]:
        if h["weeks"] != [1, 2, 3, 4]:
            span = f"{h['weeks'][0]}–{h['weeks'][-1]}"
            if not any(span in q["text"] for q in h["quotes"]):
                out.append(f"{h['where']}：算第 {span} 周，原句里要写到")
    for t in a["tests"]:
        bad = set(t["fields"]) - TEST_FIELDS[t["id"]]
        if bad:
            out.append(f"{t['where']}：「{t['id']}」只能记 {'、'.join(sorted(TEST_FIELDS[t['id']]))}，多了 {'、'.join(sorted(bad))}")
    has = lambda name, code: any(x["name"] == name and code in x["products"] for x in a["params"])
    for code in codes:
        age = code.split("·")[0]
        mine = [t for t in a["tests"] if code in t["products"]]
        if any(t["id"] == "wallsit-test" for t in mine) and not has("高血压静蹲上限", code):
            out.append(f"评估.md：{code} 有静蹲测试，要有「高血压静蹲上限」")
        if age == "a65" and mine and not has("测试要有人在旁", code):
            out.append(f"评估.md：{code} 有测试，要有「测试要有人在旁」")
        if any(code in r["products"] for r in a["next"]):
            if not has("筛查有效天数", code):
                out.append(f"评估.md：{code} 要有「筛查有效天数」")
            if age != "a06":
                for n in ("中断提醒天数", "长时间中断天数", "每周排的训练", "减量段每周排的训练"):
                    if not has(n, code):
                        out.append(f"评估.md：{code} 要有「{n}」")
    return out


def check(products, read_product, a=None):
    """返回问题列表 [(成品或文件, 说明)]。a 给了就用它（自检时传改坏的规则）。"""
    import exercises
    import plans
    codes = {exercises.product_code(p): p for p in products}
    if a is None:
        try:
            a = load(codes)
        except BuildError as e:
            return [("评估规则", str(e))]
    design, official = plans.load_design_ids(), load_official_ids()
    out = []
    for r in _all_rows(a) + a["crossing"]:
        out += [("评估规则", m) for m in _design_ok(r, design, official, r["where"])]
    for r in a["next"] + a["habits"]:
        out += [("评估规则", m) for m in _numbers_bound(r, design, r["where"])]
    out += [("评估规则", m) for m in _flags(a, [c for c in codes if c.split("·")[0] != "fam"])]
    for r in a["tests"]:
        if r["id"] == "body" and any(c.split("·")[0] not in BODY_AGES for c in r["products"]):
            out.append(("评估规则", f"{r['where']}：身高、体重、腰围只给 18–64 岁的成品"))
        if r["id"] == "bike-test" and "入门" in r["timing"]:
            out.append(("评估规则", f"{r['where']}：单车的起始值是第 1 周的训练记录，只在段末记"))
    for code, p in codes.items():
        mine = [r for r in _all_rows(a) if code in r["products"]]
        if not mine:
            continue
        text = read_product(p["文件名"])
        for r in mine:
            out += [(p["文件名"], m) for m in _in_section(r["quotes"], text, r["where"])]
        segs = {"a06": ("标准",)}.get(code.split("·")[0], SEGMENTS)
        for sg in segs:
            out += [(p["文件名"], m) for m in _coverage(a, code, sg, p["文件名"])]
    return out


def data(products):
    """放进 rules.json 的部分。"""
    import exercises
    codes = {exercises.product_code(p): p for p in products}
    a = load(codes)
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    return {
        "assess": {"tests": clean(a["tests"]), "prereqs": clean(a["prereqs"]), "params": clean(a["params"]),
                   "crossing": clean(a["crossing"])},
        "nextRound": clean(a["next"]),
        "habits": clean(a["habits"]),
    }
