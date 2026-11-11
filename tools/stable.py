"""稳定期（v4 阶段 3）：content/rules/稳定期.md、有氧.md 的参数；稳定期成品里由训练单生成的 12 周表；
把起始期标准段的训练单派生成稳定段。

稳定期不新写处方：徒手、居家每 4 周照起始期第 1–4 周的训练单走一轮，12 周 3 轮；新定的只有周期、周期末评估、
回起始期的条件（设计值）。判断逻辑写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import re

from build import CONTENT, BuildError, md_tables

RULES = CONTENT / "rules"
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")
ROUND_WEEKS = 4
CYCLE_WEEKS = 12

PARAM_COLS = ["参数", "成品", "值", "来源", "解读"]
NEXT_COLS = ["顺序", "条件", "结论", "下一段", "来源", "解读"]
CARDIO_COLS = ["成品", "周", "做法", "什么时候", "来源", "解读"]
DERIVED_COLS = ["组合条件", "由什么组成", "解读"]

PARAMS = ("周期周数", "每轮周数", "进稳定期的结论", "找级窗口天数", "回起始期的中断天数", "周期达标训练数", "习惯达标周数",
          "有基础每周力量天数", "有基础俯卧撑级", "有基础俯卧撑次数", "不适按轮")
CYCLE_WHEN = {"训练 < 达标数": [{"kind": "trainingsBelow"}],
              "习惯没达标 且 上一个周期也没达标": [{"kind": "habitsMiss"}, {"kind": "prevMiss"}],
              "习惯没达标": [{"kind": "habitsMiss"}],
              "其余": []}
CYCLE_NEXT = {"起始期减量段": {"phase": "起始", "type": "减量"}, "起始期标准段": {"phase": "起始", "type": "标准"},
              "下一周期（第一轮不升级）": {"phase": "稳定", "hold": True}, "下一周期": {"phase": "稳定"}}
CARDIO_MODES = ("稳态", "间歇")
CARDIO_WHEN = {"": "always", "自查过了": "selfCheckPassed", "自查没过": "selfCheckFailed", "高血压没问过医生": "hypertensionNoDoctor"}


def _split(text, sep="、"):
    return [x.strip() for x in text.split(sep) if x.strip()]


def _codes(text, codes, where):
    out = _split(text)
    if not out:
        raise BuildError(f"{where}：成品不能空")
    for c in out:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    return out


def _quotes(text):
    return [{"section": a, "text": b} for a, b in QUOTE.findall(text)]


def _weeks(text, where):
    m = re.match(r"^(\d)(?:–(\d))?$", text)
    if not m:
        raise BuildError(f"{where}：周写成 1–2 这样")
    return list(range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1))


def stable_products(products):
    """[(稳定期成品, 同一家族的起始期成品)]"""
    import exercises
    base = {exercises.family_code(p): p for p in products if not exercises.is_stable(p)}
    out = []
    for p in products:
        if exercises.is_stable(p):
            b = base.get(exercises.family_code(p))
            if not b:
                raise BuildError(f"稳定期成品「{p['文件名']}」没有同一年龄段、同一场地的起始期成品")
            out.append((p, b))
    return out


def load(codes):
    """content/rules/稳定期.md、有氧.md → {"params", "next", "cardio", "derived"}。codes 是家族代码（a18·bw）。"""
    out = {"params": [], "next": [], "cardio": [], "derived": []}
    f = RULES / "稳定期.md"
    if not f.exists():
        return out
    for head, rs in md_tables(f):
        if head == PARAM_COLS:
            for i, r in enumerate(rs, 1):
                where = f"稳定期.md 稳定期参数第 {i} 行"
                if r["参数"] not in PARAMS:
                    raise BuildError(f"{where}：参数「{r['参数']}」不认识（可用：{'、'.join(PARAMS)}）")
                q = _quotes(r["来源"])
                if not q and "设计值" not in r["解读"]:
                    raise BuildError(f"{where}：来源要写原句；没有原句的，解读写设计值 ID")
                item = {"name": r["参数"], "products": _codes(r["成品"], codes, where), "value": r["值"], "quotes": q,
                        "note": r["解读"], "where": where}
                if r["值"].isdigit():
                    item["number"] = int(r["值"])
                out["params"].append(item)
        elif head == NEXT_COLS:
            for i, r in enumerate(rs, 1):
                where = f"稳定期.md 下一周期第 {i} 行"
                if not r["顺序"].isdigit() or r["条件"] not in CYCLE_WHEN or r["下一段"] not in CYCLE_NEXT:
                    raise BuildError(f"{where}：顺序写数字；条件只能是 {' / '.join(CYCLE_WHEN)}；下一段只能是 {' / '.join(CYCLE_NEXT)}")
                q = _quotes(r["来源"])
                if not q:
                    raise BuildError(f"{where}：来源要写稳定期成品里的原句")
                out["next"].append({"order": int(r["顺序"]), "when": CYCLE_WHEN[r["条件"]], "result": r["结论"],
                                    "next": CYCLE_NEXT[r["下一段"]], "quotes": q, "note": r["解读"], "where": where})
    f = RULES / "有氧.md"
    if f.exists():
        for head, rs in md_tables(f):
            if head == CARDIO_COLS:
                for i, r in enumerate(rs, 1):
                    where = f"有氧.md 第 {i} 行"
                    if r["做法"] not in CARDIO_MODES or r["什么时候"] not in CARDIO_WHEN:
                        raise BuildError(f"{where}：做法写 稳态 / 间歇；什么时候只能是 {' / '.join(k or '（空）' for k in CARDIO_WHEN)}")
                    q = _quotes(r["来源"])
                    if not q:
                        raise BuildError(f"{where}：来源要写原句")
                    out["cardio"].append({"products": _codes(r["成品"], codes, where), "weeks": _weeks(r["周"], where),
                                          "mode": r["做法"], "when": CARDIO_WHEN[r["什么时候"]], "quotes": q,
                                          "note": r["解读"], "where": where})
            elif head == DERIVED_COLS:
                for i, r in enumerate(rs, 1):
                    parts = []
                    for x in _split(r["由什么组成"]):
                        m = re.match(r"^(.+)=(是|否)$", x)
                        if not m:
                            raise BuildError(f"有氧.md 组合条件第 {i} 行：写成 条件=是、条件=否")
                        parts.append({"name": m.group(1), "value": m.group(2) == "是"})
                    out["derived"].append({"name": r["组合条件"], "all": parts, "note": r["解读"], "where": f"有氧.md 组合条件第 {i} 行"})
    return out


def _family_codes(products):
    import exercises
    return {exercises.family_code(p): p["文件名"] for p in products if not exercises.is_stable(p)}


def _plan_context(products):
    import exercises
    import plans
    index = exercises.load()
    codes = {exercises.product_code(p): p["文件名"] for p in products}
    conditions = plans.load_conditions(codes)
    rows, ladders, segs = plans.load(index, codes, conditions)
    rules = plans.load_rules(codes, index)
    return rows, rules


def round_week(week):
    """稳定期第几周 → (第几轮, 这一轮的第几周)。"""
    return (week - 1) // ROUND_WEEKS + 1, (week - 1) % ROUND_WEEKS + 1


def plan_table(product):
    """稳定期成品的 12 周表（Markdown 行）：组数、节奏、难度级、有氧，都从训练单和规则参数来。"""
    import exercises
    from build import load_products
    products = load_products()
    fam = exercises.family_code(product)
    rows, rules = _plan_context(products)
    st = load(_family_codes(products))
    mine = [r for r in rows if fam in r["products"] and "标准" in r["segments"] and r["block"] == "sets"
            and r["trim"]["kind"] == "keep" and r["sets"]]
    if not mine:
        raise BuildError(f"{product['文件名']}：训练单里没有 {fam} 标准段的行，生成不了 12 周表")
    prog = {r["rule"]: r["value"] for r in rules["progress"] if fam in r["products"]}
    out = ["| 周 | 这一轮的第几周 | 力量（每个动作） | 节奏 | 难度级 | 有氧 |", "|---|---|---|---|---|---|"]
    for w in range(1, CYCLE_WEEKS + 1):
        rnd, k = round_week(w)
        sets = [r["sets"] for r in mine if k in r["weeks"]]
        n = max(set(sets), key=sets.count)
        slow = [s for s in rules["slowdown"] if fam in s["products"] and s["moves"] is None and k in s["weeks"]]
        tempo = f"下放放慢到 {slow[0]['down']} 秒" if slow else "正常速度"
        find, up = prog.get("找级周"), prog.get("升级周")
        if find and find["min"] <= k <= find["max"]:
            level = "接着用上一轮的；找级只给三种人（见下）"
        elif up and up["min"] <= k <= up["max"]:
            level = "达标的动作升一级"
        else:
            level = "不动"
        modes = [c for c in st["cardio"] if fam in c["products"] and k in c["weeks"]]
        if any(c["mode"] == "间歇" for c in modes):
            cardio = "间歇（先自查；有高血压先问医生）"
        elif modes:
            cardio = "稳态"
        else:
            cardio = "照第七章"
        out.append(f"| 第 {w} 周 | 第 {rnd} 轮 · 第 {k} 周 | {n} 组 | {tempo} | {level} | {cardio} |")
    return out


def derive_product(base, stable_name):
    """起始期成品在 plans.json 里的条目 → 同一家族稳定期成品的条目：标准段第 1–4 周的行照抄到第 1–4、5–8、9–12 周，
    "级"列原样照抄（第 2 轮起放开哪些级由轮次逻辑和阶梯表的"以后"决定）。"""
    import copy
    if base["venue"] == "gym":
        raise BuildError("健身房的稳定段（连续双进阶）在阶段 3b 做")
    rows = []
    for r in base["rows"]:
        if "标准" not in r["segments"]:
            continue
        x = copy.deepcopy(r)
        x["segments"] = ["稳定"]
        x["weeks"] = sorted(w + ROUND_WEEKS * i for w in r["weeks"] for i in range(CYCLE_WEEKS // ROUND_WEEKS))
        if "evidence" in x:
            x["evidence"] = {str(int(w) + ROUND_WEEKS * i): v for w, v in r["evidence"].items()
                             for i in range(CYCLE_WEEKS // ROUND_WEEKS)}
        rows.append(x)
    std = base["segments"]["标准"]
    return {"code": base["code"], "age": base["age"], "venue": base["venue"], "phase": "稳定", "base": None,
            "segments": {"稳定": {"days": std["days"], "quotes": std["quotes"],
                                  "note": "稳定期：每 4 周照起始期标准段第 1–4 周走一轮，12 周 3 轮"}},
            "rows": rows, "ladders": copy.deepcopy(base["ladders"]), "_name": stable_name}


def _in_text(quotes, text, where):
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


def check(products, read_product, st=None):
    """稳定期规则和成品的核对，返回 [(成品或文件, 说明)]。st 给了就用它（自检时传改坏的规则）。"""
    import exercises
    import plans
    out = []
    fams = _family_codes(products)
    try:
        st = st or load(fams)
        pairs = stable_products(products)
    except BuildError as e:
        return [("稳定期规则", str(e))]
    design = plans.load_design_ids()
    for r in st["params"] + st["next"] + st["cardio"]:
        ids = DESIGN_ID.findall(r["note"])
        for i in ids:
            if i not in design:
                out.append(("稳定期规则", f"{r['where']}：{i} 没有登记在 设计值.md"))
        if "number" in r:
            texts = [q["text"] for q in r["quotes"]] + [design[i] for i in ids if i in design]
            if not any(re.search(rf"(?<!\d){r['number']}(?!\d)", t) for t in texts):
                out.append(("稳定期规则", f"{r['where']}：值 {r['number']} 在原句和设计值的取值里都找不到"))
    names = [x["name"] for x in st["params"]]
    for sp, bp in pairs:
        fam = exercises.family_code(sp)
        name = sp["文件名"]
        text = read_product(name)
        # 稳定期参数、下一周期：原句在稳定期成品里；每个参数都要有；周期和每轮的周数和这里的常数一致
        for r in st["params"]:
            if fam in r["products"]:
                out += [(name, m) for m in _in_text(r["quotes"], text, r["where"])]
        for want in PARAMS:
            if not any(x["name"] == want and fam in x["products"] for x in st["params"]):
                out.append((name, f"稳定期.md 没有 {fam} 的「{want}」"))
        val = {x["name"]: x for x in st["params"] if fam in x["products"]}
        if val.get("周期周数", {}).get("number") != CYCLE_WEEKS or val.get("每轮周数", {}).get("number") != ROUND_WEEKS:
            out.append((name, f"稳定期.md：周期周数要是 {CYCLE_WEEKS}、每轮周数要是 {ROUND_WEEKS}（12 周表和派生的稳定段按它生成）"))
        for r in st["next"]:
            out += [(name, m) for m in _in_text(r["quotes"], text, r["where"])]
        orders = sorted(r["order"] for r in st["next"])
        whens = [tuple(c["kind"] for c in r["when"]) for r in sorted(st["next"], key=lambda r: r["order"])]
        if orders != list(range(1, len(orders) + 1)) or whens != [("trainingsBelow",), ("habitsMiss", "prevMiss"), ("habitsMiss",), ()]:
            out.append(("稳定期规则", "稳定期.md 下一周期要正好四行、按这个顺序：训练没达标 → 连续两个周期习惯没达标 → 习惯没达标 → 其余"))
        # 有氧：这一轮每一周都有做法；间歇那几周要有自查没过、高血压没问过医生时的稳态；原句在两份成品里都有
        mine = [c for c in st["cardio"] if fam in c["products"]]
        for k in range(1, ROUND_WEEKS + 1):
            wk = [c for c in mine if k in c["weeks"]]
            if not wk:
                out.append((name, f"有氧.md 没有 {fam} 第 {k} 周的做法"))
            elif any(c["mode"] == "间歇" for c in wk):
                for need in ("selfCheckFailed", "hypertensionNoDoctor"):
                    if not any(c["mode"] == "稳态" and c["when"] == need for c in wk):
                        out.append((name, f"有氧.md {fam} 第 {k} 周有间歇，要写明「{[a for a, b in CARDIO_WHEN.items() if b == need][0]}」时做稳态"))
                if any(c["mode"] == "间歇" and c["when"] != "selfCheckPassed" for c in wk):
                    out.append((name, f"有氧.md {fam} 第 {k} 周的间歇要写「自查过了」才做"))
        for c in mine:
            for nm in (name, bp["文件名"]):
                out += [(nm, m) for m in _in_text(c["quotes"], read_product(nm), c["where"])]
        # 稳定期成品：照起始期正文走——起始期成品的每一章（除了"下一轮的方向"）都要原样在里面
        base_secs = {t: (i, e) for lv, t, i, e in plans.sections(read_product(bp["文件名"])) if lv == 2}
        stab_secs = {t for lv, t, i, e in plans.sections(text) if lv == 2}
        for t in base_secs:
            if t.startswith("下一轮的方向") or t.startswith("附：依据版本"):
                continue
            if t not in stab_secs:
                out.append((name, f"稳定期成品要照起始期正文走，少了起始期的《{t}》一章"))
        if "<!-- 训练单" in text:
            out.append((name, "12 周表的标记没有被替换"))
    # 组合条件由登记过的条件组成
    conds = set()
    for head, rs in md_tables(RULES / "条件.md"):
        if "条件" in head:
            conds |= {r["条件"] for r in rs}
    for d in st["derived"]:
        for part in d["all"]:
            if part["name"] not in conds:
                out.append(("稳定期规则", f"{d['where']}：「{part['name']}」不在 条件.md 里"))
    if any(c["when"] == "hypertensionNoDoctor" for c in st["cardio"]) and not any(d["name"] == "高血压没问过医生" for d in st["derived"]):
        out.append(("稳定期规则", "有氧.md 用了「高血压没问过医生」，要在组合条件表里写明它由哪两项组成"))
    return out


def data(products):
    """放进 rules.json 的 stable、cardio、derivedConditions。"""
    st = load(_family_codes(products))
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    return {
        "stable": {"cycleWeeks": CYCLE_WEEKS, "roundWeeks": ROUND_WEEKS, "params": clean(st["params"]),
                   "nextCycle": clean(sorted(st["next"], key=lambda r: r["order"]))},
        "cardio": clean(st["cardio"]),
        "derivedConditions": clean(st["derived"]),
    }
