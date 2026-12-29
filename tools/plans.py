"""处方层：content/plans/*.md（训练单 + 阶梯表）和 content/rules/*.md（规则参数）。

- load()：读训练单、阶梯表，逐格检查写法；
- derive_*()：从构建好的成品正文里，按表格**独立**推出每一周每一天的清单（动作、组数、次数区间、休息、取舍）；
- compare()：训练单和推出来的清单逐项比对；
- check_quotes()：训练单"来源"里的原句，要在它标明的那一小节里逐字出现；
- check_coverage()：训练相关章节里写着处方的句子，要么被训练单引用，要么登记在"不影响训练单"里；
- data()：生成 dist/data/plans.json、rules.json。

格式说明见 docs/训练单格式.md。只用 Python 标准库。
"""
import re

from build import CONTENT, BuildError, md_tables
import lesson_catalog

PLANS = CONTENT / "plans"
RULES = CONTENT / "rules"
PLAN_COLS = ["成品", "段", "周", "日", "序", "动作", "组", "次数", "次数来源", "级", "休息", "条件", "取舍", "导出", "来源", "解读"]
LADDER_COLS = ["阶梯", "级", "名称", "动作", "成品", "以后", "起始", "导出", "来源", "解读"]
SEG_COLS = ["段", "成品", "日", "来源", "解读"]
COND_COLS = ["条件", "怎么问", "成品", "没确认时", "正文按", "每次确认", "来源", "解读"]
SEGMENTS = ("标准", "减量")
DASH = "–"
TRIM = re.compile(r"^(必做|本周不做|有富余才加|按器材选一个|超时按顺序砍\((\d)\)|轮换\((每次|每周)·([^)]+)\))$")
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
WEEKS = re.compile(r"^(\d+)(?:–(\d+))?$")
REPS = re.compile(r"^(\d+)(?:–(\d+))? (次|秒)$")


def _range(text, what, where):
    m = WEEKS.match(text)
    if not m:
        raise BuildError(f"{where}：{what}「{text}」要写成 3 或 3–4")
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    if b < a:
        raise BuildError(f"{where}：{what}「{text}」前大后小")
    return list(range(a, b + 1))


def split(text, sep="、"):
    return [x.strip() for x in text.split(sep) if x.strip()]


# ---------- 读训练单 ----------

def plan_files():
    return sorted(p for p in PLANS.glob("*.md") if p.name != "不影响训练单.md")


def load(index, codes, conditions):
    """读 content/plans/*.md。index：动作索引（exercises.load()）；codes：成品代码 → 成品名；
    conditions：条件名集合。返回 (rows, ladders)，每行都已经检查过写法。"""
    ids = {e["id"] for e in index}
    rows, ladders, segs = [], [], []
    for path in plan_files():
        tables = md_tables(path)
        found = {"plan": False, "ladder": False, "seg": False}
        for head, rs in tables:
            if head == SEG_COLS:
                found["seg"] = True
                for i, r in enumerate(rs, 1):
                    segs.append(_seg_row(r, f"{path.name} 段第 {i} 行", codes))
            elif head == PLAN_COLS:
                found["plan"] = True
                for i, r in enumerate(rs, 1):
                    row = _plan_row(r, f"{path.name} 训练单第 {i} 行", ids, codes, conditions)
                    row["file"] = path.stem
                    rows.append(row)
            elif head == LADDER_COLS:
                found["ladder"] = True
                for i, r in enumerate(rs, 1):
                    lv = _ladder_row(r, f"{path.name} 阶梯第 {i} 行", ids, codes)
                    lv["file"] = path.stem
                    ladders.append(lv)
            elif head and head[0] in ("成品", "阶梯", "段"):
                want = {"成品": PLAN_COLS, "阶梯": LADDER_COLS, "段": SEG_COLS}[head[0]]
                raise BuildError(f"{path.name}：表头要写成 {' | '.join(want)}")
        if not found["plan"] or not found["seg"]:
            raise BuildError(f"{path.name}：要有「段」和「训练单」两张表格")
    lids = {(lv["file"], lv["ladder"]) for lv in ladders}
    for r in rows:
        for m in r["moves"]:
            if m not in ids and (r["file"], m) not in lids and not m.startswith("（"):
                raise BuildError(f"{r['where']}：动作「{m}」既不在动作索引里，也不是本文件的阶梯 ID")
        if r["levels"] and not any((r["file"], m) in lids for m in r["moves"]):
            raise BuildError(f"{r['where']}：写了级，但动作没有阶梯")
        if r["levels"]:
            top = max(lv["level"] for lv in ladders if lv["file"] == r["file"] and lv["ladder"] in r["moves"])
            if max(r["levels"]) > top:
                raise BuildError(f"{r['where']}：级写到 {max(r['levels'])}，阶梯只有 {top} 级")
            for c in r["products"]:
                usable = {lv["level"] for lv in ladders if lv["file"] == r["file"] and lv["ladder"] in r["moves"] and c in lv["products"]}
                if not usable & set(r["levels"]):
                    raise BuildError(f"{r['where']}：{c} 在第 {r['levels'][0]}–{r['levels'][-1]} 级里一级都用不了（阶梯表的成品列）")
    _check_unique(rows)
    _check_ladders(ladders)
    _check_segments(rows, segs)
    return rows, ladders, segs


def _seg_row(r, where, codes):
    if r["段"] not in SEGMENTS:
        raise BuildError(f"{where}：段只能是 {'、'.join(SEGMENTS)}")
    prods = split(r["成品"])
    for c in prods:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    days = split(r["日"])
    if not days or any(not re.fullmatch(r"[A-D](\+[A-D])*", d) for d in days):
        raise BuildError(f"{where}：日写成 A、B+C、D")
    quotes = [{"section": a, "text": b} for a, b in QUOTE.findall(r["来源"])]
    if not quotes:
        raise BuildError(f"{where}：来源要写原句")
    return {"where": where, "segment": r["段"], "products": prods, "days": days, "quotes": quotes, "note": r["解读"]}


def _check_segments(rows, segs):
    """每一段的每一天、每一周都要有行；没登记的段、日不能出现。"""
    declared = {}
    for sg in segs:
        for c in sg["products"]:
            if (c, sg["segment"]) in declared:
                raise BuildError(f"{sg['where']}：{c} 的{sg['segment']}段登记了两次")
            declared[(c, sg["segment"])] = sg["days"]
    have = {}
    for r in rows:
        for c in r["products"]:
            for s in r["segments"]:
                if (c, s) not in declared:
                    raise BuildError(f"{r['where']}：{c} 没有登记{s}段（见本文件「段」表）")
                if r["day"] not in declared[(c, s)]:
                    raise BuildError(f"{r['where']}：{c} 的{s}段没有 {r['day']} 日")
                for w in r["weeks"]:
                    have.setdefault((c, s, r["day"]), set()).add(w)
    for (c, s), days in declared.items():
        for d in days:
            miss = sorted(set(range(1, 5)) - have.get((c, s, d), set()))
            if miss:
                raise BuildError(f"训练单：{c} {s}段 {d} 日缺第 {'、'.join(map(str, miss))} 周")


RULE_COLS = ["规则", "成品", "值", "来源", "解读"]
SLOW_COLS = ["成品", "周", "动作", "下放", "范围", "来源", "解读"]
RULE_NAMES = ("找级周", "升级周", "下一轮升级", "下一轮升级窗口", "达标", "加次数", "加次数余力", "减次数", "调重量周", "加重周", "重量不动周", "每档加重上限",
              "双进阶加次数余力", "双进阶加一档余力")


def load_rules(codes, index):
    """content/rules/进度.md → {"progress": [...], "slowdown": [...]}，逐格检查写法。"""
    ids = {e["id"] for e in index}
    path = RULES / "进度.md"
    prog, slow = [], []
    for head, rs in md_tables(path):
        if head == RULE_COLS:
            for i, r in enumerate(rs, 1):
                where = f"进度.md 进度规则第 {i} 行"
                if r["规则"] not in RULE_NAMES:
                    raise BuildError(f"{where}：规则「{r['规则']}」不认识（可用：{'、'.join(RULE_NAMES)}）")
                prods = _codes(r["成品"], codes, where)
                quotes = [{"section": a, "text": b} for a, b in QUOTE.findall(r["来源"])]
                if not quotes and "设计值" not in r["解读"]:
                    raise BuildError(f"{where}：来源要写原句；成品没写的，解读写设计值 ID")
                value = r["值"]
                if r["规则"] in ("找级周", "升级周", "下一轮升级", "下一轮升级窗口", "加次数", "加次数余力", "减次数", "调重量周", "加重周", "重量不动周", "每档加重上限",
                                "双进阶加次数余力", "双进阶加一档余力"):
                    if value == "无":
                        value = None
                    else:
                        m = WEEKS.match(value)
                        if not m:
                            raise BuildError(f"{where}：值「{value}」要写成 2、1–2 或 无")
                        value = {"min": int(m.group(1)), "max": int(m.group(2) or m.group(1))}
                prog.append({"rule": r["规则"], "products": prods, "value": value, "quotes": quotes,
                             "note": r["解读"], "where": where})
        elif head == SLOW_COLS:
            for i, r in enumerate(rs, 1):
                where = f"进度.md 下放放慢第 {i} 行"
                prods = _codes(r["成品"], codes, where)
                weeks = _range(r["周"], "周", where)
                if r["动作"] == "（有下放的计次动作）":
                    moves = None
                else:
                    moves = split(r["动作"])
                    bad = [m for m in moves if m not in ids]
                    if bad:
                        raise BuildError(f"{where}：动作 {'、'.join(bad)} 不在动作索引里")
                if not r["下放"].isdigit() or r["范围"] not in ("组", "组和循环"):
                    raise BuildError(f"{where}：下放写秒数，范围写 组 或 组和循环")
                quotes = [{"section": a, "text": b} for a, b in QUOTE.findall(r["来源"])]
                if not quotes:
                    raise BuildError(f"{where}：来源要写原句")
                slow.append({"products": prods, "weeks": weeks, "moves": moves, "down": int(r["下放"]),
                             "circuits": r["范围"] == "组和循环", "quotes": quotes, "note": r["解读"], "where": where})
        elif head and head[0] in ("规则",) or (head and head[:2] == ["成品", "周"]):
            raise BuildError(f"进度.md：表头要写成 {' | '.join(RULE_COLS)} 或 {' | '.join(SLOW_COLS)}")
    if not prog or not slow:
        raise BuildError("进度.md 要有「进度规则」和「下放放慢」两张表")
    return {"progress": prog, "slowdown": slow}


def _codes(text, codes, where):
    prods = split(text)
    if not prods:
        raise BuildError(f"{where}：成品不能空")
    for c in prods:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    return prods


def load_conditions(codes):
    """content/rules/条件.md → {条件名: {ask, products, default, quotes, note}}"""
    out = {}
    path = RULES / "条件.md"
    for head, rs in md_tables(path):
        if head != COND_COLS:
            continue
        for i, r in enumerate(rs, 1):
            where = f"条件.md 第 {i} 行"
            if any(r[k] not in ("是", "否") for k in ("没确认时", "正文按", "每次确认")):
                raise BuildError(f"{where}：没确认时、正文按、每次确认只能写 是 / 否")
            prods = split(r["成品"])
            for c in prods:
                if c not in codes:
                    raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
            quotes = [{"section": a, "text": b} for a, b in QUOTE.findall(r["来源"])]
            if not quotes:
                raise BuildError(f"{where}：来源要写原句")
            out[r["条件"]] = {"ask": r["怎么问"], "products": prods, "default": r["没确认时"] == "是",
                              "text": r["正文按"] == "是", "per_session": r["每次确认"] == "是",
                              "quotes": quotes, "note": r["解读"], "where": where}
    if not out:
        raise BuildError("content/rules/条件.md 里没有条件表")
    check_condition_defs(out)
    return out


def check_condition_defs(conditions):
    """没确认时要取正文以外的那一边：正文写的是一般情况，保守版本是正文用文字补的那一边。"""
    for name, c in conditions.items():
        if c["default"] == c["text"]:
            raise BuildError(f"{c['where']}：「{name}」没确认时要取正文以外的那一边（保守版本），不能和正文按一样")


def _plan_row(r, where, ids, codes, conditions):
    out = {"where": where}
    out["products"] = split(r["成品"])
    for c in out["products"]:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    out["segments"] = split(r["段"])
    if not out["segments"] or any(s not in SEGMENTS for s in out["segments"]):
        raise BuildError(f"{where}：段只能是 {'、'.join(SEGMENTS)}")
    out["weeks"] = _range(r["周"], "周", where)
    if not re.fullmatch(r"[A-D](\+[A-D])*", r["日"]):
        raise BuildError(f"{where}：日「{r['日']}」要写成 A 或 B+C")
    out["day"] = r["日"]
    m = re.fullmatch(r"(循环)?(\d+)", r["序"])
    if not m:
        raise BuildError(f"{where}：序「{r['序']}」要写成 3 或 循环3")
    out["block"] = "circuit" if m.group(1) else "sets"
    out["order"] = int(m.group(2))
    out["moves"] = split(r["动作"], " / ")
    if not out["moves"]:
        raise BuildError(f"{where}：动作是空的")
    for mv in out["moves"]:
        if not (re.fullmatch(r"[a-z0-9-]+", mv) or re.fullmatch(r"（[^）]+）", mv)):
            raise BuildError(f"{where}：动作「{mv}」要写动作 ID，照成品做的写成（名称）")
    m = re.fullmatch(r"(\d+)( 轮)?", r["组"])
    if r["组"] == "" and not r["导出"].startswith("可导出"):
        out["sets"] = None
    elif not m:
        raise BuildError(f"{where}：组「{r['组']}」要写成 3 或 3 轮（照成品做的行可以空着）")
    elif bool(m.group(2)) != (out["block"] == "circuit"):
        raise BuildError(f"{where}：循环里的动作组数写成 N 轮，别的写整数")
    else:
        out["sets"] = int(m.group(1))
    if r["次数"]:
        m = REPS.match(r["次数"])
        if not m:
            raise BuildError(f"{where}：次数「{r['次数']}」要写成 15–20 次、30 秒")
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if hi < lo:
            raise BuildError(f"{where}：次数「{r['次数']}」前大后小")
        out["reps"] = {"min": lo, "max": hi, "unit": "reps" if m.group(3) == "次" else "seconds"}
    else:
        out["reps"] = None
    if r["次数来源"] not in ("进度", "周表", ""):
        raise BuildError(f"{where}：次数来源只能是 进度 / 周表")
    out["reps_from"] = {"进度": "progress", "周表": "week", "": None}[r["次数来源"]]
    if out["reps"] and not out["reps_from"]:
        raise BuildError(f"{where}：写了次数就要写次数来源")
    out["levels"] = _range(r["级"], "级", where) if r["级"] else None
    if r["休息"] and not r["休息"].isdigit():
        raise BuildError(f"{where}：休息写秒数（区间写上限）")
    out["rest"] = int(r["休息"]) if r["休息"] else None
    out["condition"] = None
    if r["条件"]:
        name, value = (r["条件"][1:], False) if r["条件"].startswith("非") else (r["条件"], True)
        if name not in conditions:
            raise BuildError(f"{where}：条件「{name}」不在 content/rules/条件.md 里")
        out["condition"] = {"name": name, "value": value}
    m = TRIM.match(r["取舍"])
    if not m:
        raise BuildError(f"{where}：取舍「{r['取舍']}」不是五种写法之一（见 docs/训练单格式.md）")
    kind = m.group(1)
    if kind.startswith("超时"):
        out["trim"] = {"kind": "cut-if-late", "n": int(m.group(2))}
    elif kind.startswith("轮换"):
        out["trim"] = {"kind": "rotate", "unit": "session" if m.group(3) == "每次" else "week", "group": m.group(4)}
    else:
        out["trim"] = {"kind": {"必做": "keep", "本周不做": "skip", "有富余才加": "add-if-time",
                                "按器材选一个": "choose"}[kind]}
    if out["trim"]["kind"] == "choose" and len(out["moves"]) < 2:
        raise BuildError(f"{where}：按器材选一个，动作要写两个以上（a / b）")
    if len(out["moves"]) > 1 and out["trim"]["kind"] not in ("choose",):
        raise BuildError(f"{where}：写了几个动作，取舍要写 按器材选一个")
    if r["导出"] == "可导出":
        out["export"] = {"ok": True}
    elif r["导出"].startswith("照成品做：") and len(r["导出"]) > 5:
        out["export"] = {"ok": False, "reason": r["导出"][5:]}
    else:
        raise BuildError(f"{where}：导出写 可导出，或 照成品做：原因")
    if out["moves"][0] in ("（徒手有氧）", "（动感单车）", "（坡度快走或椭圆机）", "（D5 有氧）"):
        if out["export"].get("reason") != "有氧按本周核定的方式和时长做":
            raise BuildError(f"{where}：有氧行不能自行指定稳态、间歇或时长")
        out["cardio"] = True
    if out["moves"] == ["a65-01-sit-to-stand"]:
        if out["export"].get("reason") != "坐站起按原文换气，坐稳后手动确认" or out["order"] != 1:
            raise BuildError(f"{where}：坐站起须在开头手动进行")
        out["manualStand"] = True
    # 旧端按文字显示，不能把交替解读成两侧整组或只做一侧。
    if out["moves"] == ["dead-bug"]:
        first = {"leftLeg" if c == "a13·bw" else "rightLeg" for c in out["products"]}
        if len(first) != 1 or out["export"].get("reason") != "需交替报数":
            raise BuildError(f"{where}：死虫式须按年龄分行、标需交替报数")
        out["alternate"] = {"first": first.pop()}
    if out["moves"] == ["shoulder-tap"]:
        if out["export"].get("reason") != "碰肩停顿未写秒数，按原文左右交替":
            raise BuildError(f"{where}：平板肩点须手动交替")
        out["manualAlternate"] = True
    if ("alternate" in out or "manualAlternate" in out) and (
            not out["sets"] or not out["reps"] or out["reps"]["unit"] != "reps" or not out["rest"]):
        raise BuildError(f"{where}：交替动作须有组数、每侧次数和组间休息")
    if out["export"]["ok"]:
        if any(mv.startswith("（") for mv in out["moves"]) and out["trim"]["kind"] != "choose":
            raise BuildError(f"{where}：（名称）只能照成品做，或者作为按器材选一个里的一项")
        if not out["reps"] or out["rest"] is None:
            raise BuildError(f"{where}：可导出的行要写次数和休息")
    out["quotes"] = [{"section": s, "text": t} for s, t in QUOTE.findall(r["来源"])]
    rest = QUOTE.sub("", r["来源"]).strip(" ；;")
    if rest:
        raise BuildError(f"{where}：来源要写成《小节》「原句」，多条用；隔开（多出来：{rest[:20]}）")
    out["note"] = r["解读"]
    if out["quotes"] and not out["note"]:
        raise BuildError(f"{where}：写了原句，解读必填")
    return out


def _ladder_row(r, where, ids, codes):
    if not re.fullmatch(r"[a-z0-9-]+", r["阶梯"]):
        raise BuildError(f"{where}：阶梯 ID「{r['阶梯']}」只能用小写字母、数字和 -")
    if not r["级"].isdigit():
        raise BuildError(f"{where}：级写整数")
    if r["动作"] not in ids:
        raise BuildError(f"{where}：动作「{r['动作']}」不在动作索引里")
    prods = split(r["成品"])
    for c in prods:
        if c not in codes:
            raise BuildError(f"{where}：成品代码「{c}」不在 products.md 里")
    if r["起始"] not in ("", "✓"):
        raise BuildError(f"{where}：起始只能写 ✓ 或留空")
    if r["导出"] == "可导出":
        export = {"ok": True}
    elif r["导出"].startswith("照成品做：") and len(r["导出"]) > 5:
        export = {"ok": False, "reason": r["导出"][5:]}
    else:
        raise BuildError(f"{where}：导出写 可导出，或 照成品做：原因")
    later = {}
    for item in split(r["以后"]):
        m = re.fullmatch(r"([a-z0-9]+·[a-z]+):(\d+)", item)
        if not m or m.group(1) not in codes or int(m.group(2)) < 2:
            raise BuildError(f"{where}：以后写成 a40·bw:2（从第几段起这份成品能用这一级，段号 ≥ 2）")
        if m.group(1) in prods:
            raise BuildError(f"{where}：{m.group(1)} 这一轮已经能用，不用再写在以后里")
        later[m.group(1)] = int(m.group(2))
    quotes = [{"section": a, "text": b} for a, b in QUOTE.findall(r["来源"])]
    if QUOTE.sub("", r["来源"]).strip(" ；;"):
        raise BuildError(f"{where}：来源要写成《小节》「原句」")
    if quotes and not r["解读"]:
        raise BuildError(f"{where}：写了原句，解读必填")
    return {"where": where, "ladder": r["阶梯"], "level": int(r["级"]), "name": r["名称"], "exercise": r["动作"],
            "products": prods, "later": later, "start": r["起始"] == "✓", "export": export, "tempo": level_tempo(r["名称"]),
            "quotes": quotes, "note": r["解读"]}


def level_tempo(name):
    """从级的名称里读出这一级改了哪一段节奏：下放 3 秒、底部停 2 秒、顶点停 3 秒。"""
    out = {}
    for pat, key in ((r"下放\s*(\d)\s*秒", "down"), (r"底部停\s*(\d)\s*秒", "bottom"), (r"顶点停\s*(\d)\s*秒", "top")):
        m = re.search(pat, name)
        if m:
            out[key] = int(m.group(1))
    return out


def _check_unique(rows):
    """同一份成品、同一段、同一周、同一天、同一个位置只能有一行；带条件的位置要"是""否"两行都有，不能和不带条件的混用。"""
    slots = {}
    for r in rows:
        cond = r["condition"]
        for p in r["products"]:
            for s in r["segments"]:
                for w in r["weeks"]:
                    slots.setdefault((p, s, w, r["day"], r["block"], r["order"]), []).append((cond, r["where"]))
    for key, items in slots.items():
        conds = {(c["name"], c["value"]) if c else None for c, _ in items}
        if len(items) > 1:
            names = {c[0] for c in conds if c}
            if None in conds or len(names) != 1 or len(conds) != 2 or len(items) != 2:
                raise BuildError(f"{items[0][1]}：{key[0]} {key[1]}段 第 {key[2]} 周 {key[3]} 日 序 {key[5]} "
                                 f"有 {len(items)} 行（{'、'.join(w for _, w in items)}），条件要正好是 X 和 非X 两行")
        elif items[0][0]:
            c = items[0][0]
            raise BuildError(f"{items[0][1]}：{key[0]} 第 {key[2]} 周 {key[3]} 日 序 {key[5]} 只写了"
                             f"{'' if c['value'] else '非'}{c['name']}，另一种情况也要写一行")
    seen = {}
    for r in rows:
        cond = (r["condition"]["name"], r["condition"]["value"]) if r["condition"] else None
        for p in r["products"]:
            for s in r["segments"]:
                for w in r["weeks"]:
                    key = (p, s, w, r["day"], r["block"], r["order"], cond)
                    if key in seen:
                        raise BuildError(f"{r['where']}：和 {seen[key]} 重复（{p} {s}段 第 {w} 周 {r['day']} 日 序 {r['order']}）")
                    seen[key] = r["where"]


def _check_ladders(ladders):
    by = {}
    for lv in ladders:
        by.setdefault((lv["file"], lv["ladder"]), []).append(lv)
    for lid, lvs in by.items():
        nums = [lv["level"] for lv in lvs]
        if nums != list(range(1, len(nums) + 1)):
            raise BuildError(f"阶梯 {lid}：级要从 1 起连续排列（现在是 {nums}）")
        codes = {c for lv in lvs for c in lv["products"]}
        for c in codes:
            starts = [lv for lv in lvs if lv["start"] and c in lv["products"]]
            if len(starts) != 1:
                raise BuildError(f"阶梯 {lid}：{c} 要有且只有一个起始级（现在 {len(starts)} 个）")
        for lv in lvs:
            # 起始级不是第 1 级、这一级有的成品不能用、以后几段才能用：都要有正文原句
            if lv["start"] and lv["level"] != 1 and not lv["quotes"]:
                raise BuildError(f"{lv['where']}：起始级不是第 1 级，来源要写正文原句")
            if (set(lv["products"]) != codes or lv["later"]) and not lv["quotes"]:
                raise BuildError(f"{lv['where']}：这一级只给 {'、'.join(lv['products']) or '（这一轮谁都不用）'}，来源要写正文原句说明为什么")


def rows_for(rows, code, segment="标准"):
    return [r for r in rows if code in r["products"] and segment in r["segments"]]


def default_plan(rows, code, week, day, segment="标准", unconfirmed=None):
    """某一天的标准清单：不带条件的行，加上"条件没确认时"用的那一版。unconfirmed：条件名 → 没确认时当作是 / 否。"""
    out = []
    for r in rows_for(rows, code, segment):
        if week not in r["weeks"] or r["day"] != day:
            continue
        c = r["condition"]
        if c and (unconfirmed is None or unconfirmed.get(c["name"]) != c["value"]):
            continue
        out.append(r)
    return sorted(out, key=lambda r: (r["block"] == "circuit", r["order"]))


# ---------- 成品正文：按小节切 ----------

HEAD = re.compile(r"^(#{2,4}) (.+?)\s*$")
CHAPTER_NO = re.compile(r"^[一二三四五六七八九十〇]+(?:之[一二三四五六七八九十])?、")


def norm(s):
    """原句比对用：去掉加粗，表格的格子分隔（| 或全角｜，Markdown 表格里的原句只能写全角）统一成｜。"""
    return re.sub(r"\s*[|｜]\s*", "｜", strip_md(s))


def strip_md(s):
    return re.sub(r"\*\*|`", "", s).strip()


def heading_name(title):
    return CHAPTER_NO.sub("", strip_md(title))


def sections(text):
    """[(级别, 标题, 起始行号, 结束行号)]，行号从 0 起，结束不含。小节到下一个同级或更高级标题为止。"""
    lines = text.split("\n")
    heads = []
    fence = False
    for i, ln in enumerate(lines):
        if ln.startswith("```"):
            fence = not fence
        m = None if fence else HEAD.match(ln)
        if m:
            heads.append((len(m.group(1)), heading_name(m.group(2)), i))
    out = []
    for k, (lv, title, i) in enumerate(heads):
        end = len(lines)
        for lv2, _, j in heads[k + 1:]:
            if lv2 <= lv:
                end = j
                break
        out.append((lv, title, i, end))
    return out


def find_section(text, name, where=""):
    """按标题找小节：标题等于 name，或以 name 开头（后面跟括号说明等）。只能找到一个。"""
    secs = sections(text)
    exact = [s for s in secs if s[1] == name]
    hits = exact or [s for s in secs if s[1].startswith(name)]
    if len(hits) != 1:
        raise BuildError(f"{where}找不到唯一的小节《{name}》（找到 {len(hits)} 个）")
    lines = text.split("\n")
    _, title, i, end = hits[0]
    return title, "\n".join(lines[i:end])


def section_tables(body):
    """小节里的表格（含引用块里的表格）：[(表头, [行])]，单元格去掉加粗。"""
    tables, cur = [], None
    for ln in body.split("\n"):
        s = re.sub(r"^>\s?", "", ln).strip()
        if s.startswith("|"):
            cells = [strip_md(c) for c in s.strip("|").split("|")]
            if cur is None:
                cur = (cells, [])
            elif set("".join(cells)) <= set("-: "):
                continue
            else:
                cur[1].append(cells)
        else:
            if cur:
                tables.append(cur)
            cur = None
    if cur:
        tables.append(cur)
    return tables


def table_with(body, first, where):
    hits = [t for t in section_tables(body) if t[0] and t[0][0] == first]
    if len(hits) != 1:
        raise BuildError(f"{where}：找不到唯一一张第一列是「{first}」的表格（找到 {len(hits)} 张）")
    return hits[0]


def weeks_of(label):
    """'第 3–4 周（3 组 + 下放 3 秒）' → [3, 4]"""
    m = re.search(r"第\s*(\d)(?:\s*[–-]\s*(\d))?\s*周", label)
    if not m:
        return []
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    return list(range(a, b + 1))


# ---------- 处方原文里的数字 ----------

RX = re.compile(r"(?:每侧\s*)?(\d+)\s*组(?:（第\s*1\s*周\s*(\d+)\s*组）)?\s*×\s*(?:每侧\s*)?(\d+)(?:–(\d+))?\s*(次|秒)")
RX_LETTER = re.compile(r"每个字母\s*(\d+)\s*次\s*×\s*(\d+)\s*组")
RX_ONLY = re.compile(r"^(?:每侧\s*)?(\d+)(?:–(\d+))?\s*(次|秒)")


def parse_rx(rx):
    """'3 组 × 15–20 次' → {sets, week1, reps}；'每侧 12 次' → {reps}。读不出来返回 None。"""
    s = strip_md(rx)
    m = RX.search(s)
    if m:
        lo, hi = int(m.group(3)), int(m.group(4) or m.group(3))
        return {"sets": int(m.group(1)), "week1": int(m.group(2)) if m.group(2) else None,
                "reps": {"min": lo, "max": hi, "unit": "reps" if m.group(5) == "次" else "seconds"}}
    m = re.search(r"各\s*(\d+)\s*次算\s*1\s*组，共\s*(\d+)\s*组", s)
    if m:
        return {"sets": int(m.group(2)), "week1": None,
                "reps": {"min": int(m.group(1)), "max": int(m.group(1)), "unit": "reps"}}
    m = RX_LETTER.search(s)
    if m:
        return {"sets": int(m.group(2)), "week1": None,
                "reps": {"min": int(m.group(1)), "max": int(m.group(1)), "unit": "reps"}}
    m = RX_ONLY.search(s)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        return {"sets": None, "week1": None, "reps": {"min": lo, "max": hi, "unit": "reps" if m.group(3) == "次" else "seconds"}}
    return None


def fmt_reps(r):
    if not r:
        return "—"
    unit = "次" if r["unit"] == "reps" else "秒"
    return f"{r['min']}{unit}" if r["min"] == r["max"] else f"{r['min']}–{r['max']}{unit}"


# ---------- 比对 ----------

def compare(code, rows, derived, where, conditions):
    """derived：{(周, 日): [条目]}，条目 {order, block, names, ids, sets, reps, rest, trim}。
    训练单这一天不带条件的行，加上条件取"正文按"那一边的行，要和推出来的逐项一致。"""
    problems = []
    for (week, day), want in sorted(derived.items()):
        got = [r for r in rows_for(rows, code)
               if week in r["weeks"] and r["day"] == day
               and (not r["condition"] or r["condition"]["value"] == conditions[r["condition"]["name"]]["text"])]
        got = sorted(got, key=lambda r: (r["block"] == "circuit", r["order"]))
        tag = f"{where} 第 {week} 周 {day} 日"
        gk = [(r["block"], r["order"]) for r in got]
        wk = [(d["block"], d["order"]) for d in want]
        if gk != wk:
            problems.append(f"{tag}：训练单的动作顺序 {gk} 和正文推出来的 {wk} 不一致")
            continue
        for r, d in zip(got, want):
            t = f"{tag} 序 {'循环' if d['block'] == 'circuit' else ''}{d['order']}"
            real = [m for m in r["moves"] if not m.startswith("（")]
            extra = len(real) < len(r["moves"]) and r["quotes"] and r["trim"]["kind"] == "choose"
            if d["ids"] is not None and set(real if extra else r["moves"]) != set(d["ids"]):
                problems.append(f"{t}：训练单写的是 {' / '.join(r['moves'])}，正文是 {' / '.join(d['ids'])}（{d['names']}）")
            for key, label in (("sets", "组数"), ("rest", "休息")):
                if d.get(key) is not None and r[key] != d[key]:
                    problems.append(f"{t}：{label}训练单写 {r[key]}，正文推出来是 {d[key]}")
            if d.get("reps_from") and r["reps"] and r["reps_from"] != d["reps_from"]:
                problems.append(f"{t}：次数来源训练单写 {r['reps_from']}，正文推出来是 {d['reps_from']}（动作标题给区间的是进度，表格、循环写死次数的是周表）")
            if d.get("reps") is not None and r["reps"] != d["reps"]:
                problems.append(f"{t}：次数训练单写 {fmt_reps(r['reps'])}，正文是 {fmt_reps(d['reps'])}")
            if extra and d.get("trim") and d["trim"]["kind"] == "keep":
                pass   # 正文用一句话补了一个选项（如"家里没有合适的餐桌：换成门框划船"），原句已在来源里核对
            elif d.get("trim") is not None and r["trim"]["kind"] != d["trim"]["kind"]:
                problems.append(f"{t}：取舍训练单写 {r['trim']['kind']}，正文推出来是 {d['trim']['kind']}")
            elif d.get("trim") and d["trim"]["kind"] == "cut-if-late" and r["trim"].get("n") != d["trim"]["n"]:
                problems.append(f"{t}：超时砍的顺序训练单写 {r['trim'].get('n')}，正文是 {d['trim']['n']}")
    return problems


def check_quotes(code, rows, text, where):
    """原句要在它标明的那一小节里逐字出现（去掉加粗后比）。"""
    problems = []
    for r in rows:
        if code not in r["products"]:
            continue
        for q in r["quotes"]:
            try:
                _, body = find_section(text, q["section"], f"{r['where']}：")
            except BuildError as e:
                problems.append(f"{where}：{e}")
                continue
            if norm(q["text"]) not in norm(body):
                problems.append(f"{where}：{r['where']} 的原句不在《{q['section']}》里：「{q['text'][:40]}」")
    return problems


# ---------- 从正文推出清单：成人居家版、纯徒手版 ----------

def _names(index):
    out = {}
    for e in index:
        for n in [e["name"], *e["aliases"]]:
            out[n] = e["id"]
    return out


def _sets_for(week, table_sets, rx):
    """组数怎么定（成人居家、徒手，13–17 岁）：第 1 周用递进表（动作自己写了"第 1 周 N 组"就用它，自己写的组数更少就用更少的）；
    第 2 周起用动作自己写的组数（递进表的"3 组"是一般情况，墙面天使、YTW 写的是 2 组，划船写的是 4 组）。"""
    t = table_sets[week]
    if rx is None or rx.get("sets") is None:
        return t
    if week == 1:
        return rx["week1"] if rx.get("week1") else min(t, rx["sets"])
    return rx["sets"]


def _src(w, week_src, table_sets, rx, raw_rx, rest_src):
    """这一项的组数、次数、休息摘自正文哪几句（导出课程时填进 quote，起点课程拿它再跑一遍原文核对）。"""
    out = [week_src[w]]                       # 本周那一行（组数、节奏）
    if raw_rx and strip_md(raw_rx) not in out:
        out.append(strip_md(raw_rx))          # 动作标题的处方（次数；标题写的组数）
    out.append(rest_src)
    return out


def _rest_rule(text, where):
    """'大动作（深蹲、分腿蹲、俯卧撑、划船）休息 90 秒，小动作 45–60 秒' → (大动作名, 90, 60)。休息取上限。"""
    m = re.search(r"(?:组间休息：)?大动作\**（([^）]+)）\**\s*(?:休息\s*)?(\d+)\s*秒[，,]\s*(?:小动作|其他)\s*(\d+)(?:–(\d+))?\s*秒", strip_md(text))
    if not m:
        raise BuildError(f"{where}：找不到大动作、小动作的组间休息")
    return split(m.group(1)), int(m.group(2)), int(m.group(4) or m.group(3)), m.group(0)


def _is_big(name, big):
    """名字以大动作名结尾的算大动作（'徒手深蹲'算深蹲、'毛巾自阻划船'算划船），休息取较长的那一档。"""
    return any(name == b or name.endswith(b) for b in big)


def _match(entries, short, where):
    hits = [e for e in entries if e["name"] == short or e["name"].endswith(short)]
    if len(hits) != 1:
        raise BuildError(f"{where}：「{short}」对应的动作找到 {len(hits)} 个")
    return hits[0]


def _parse_cut(cell, where):
    """取舍表的一格 → (本周不做的名字, 超时按顺序砍的名字)。读不出来就报错，不猜。"""
    skip, late = [], []
    for part in re.split(r"[；;]", strip_md(cell)):
        part = part.strip()
        if not part:
            continue
        if part.startswith("全做"):
            continue
        m = re.fullmatch(r"(?:还)?超时(?:先|就)?不做(.+?)(?:，再不做(.+))?", part)
        if m:
            late += [x for x in m.groups() if x]
            continue
        m = re.fullmatch(r"不做(.+)", part)
        if m:
            skip += re.split(r"和|、", m.group(1))
            continue
        raise BuildError(f"{where}：取舍表的格子「{part}」读不出来")
    return skip, late


def _indexed(names, mv, where):
    """正文里的选项、分级要在动作索引里登记，否则给一句能看懂的报错。"""
    if mv["name"] not in names:
        raise BuildError(f"{where}：动作「{mv['title']}」（第 {mv['line']} 行）不在动作索引里，先登记到 content/动作索引.md")
    return names[mv["name"]]


def _day_entries(body, names, groups, where, same_as=None):
    """一个训练日小节 → 条目列表（按正文顺序）：编号动作、分组（下面的选项或分级）、核心（- **平板支撑** …）。"""
    import exercises
    out = []
    for mv in exercises.parse_moves(body):
        if mv["kind"] in (0, 4, 6):
            ent = {"name": mv["name"], "title": mv["title"], "rx": mv["rx"], "options": [], "levels": [], "breathing": mv["breathing"]}
            if mv["name"] in groups:
                ent["group"] = True
            elif mv["name"] in names:
                ent["id"] = names[mv["name"]]
            else:
                raise BuildError(f"{where}：动作「{mv['title']}」不在动作索引里")
            out.append(ent)
        elif mv["kind"] == 1 and out:
            out[-1]["options"].append(_indexed(names, mv, where))
        elif mv["kind"] == 2 and out:
            out[-1]["levels"].append(_indexed(names, mv, where))
            out[-1]["breathing"] = out[-1]["breathing"] or mv["breathing"]
    for ent in out:
        m = re.search(r"和\s*([A-D])(\d)\s*同一个动作", ent["title"])
        if ent.get("group") and m and same_as is not None:
            src = same_as.get(m.group(1))
            if not src or len(src) < int(m.group(2)):
                raise BuildError(f"{where}：「{ent['title']}」要引用的 {m.group(1)}{m.group(2)} 还没读到")
            ent["ids"] = src[int(m.group(2)) - 1]["ids"]
        elif ent.get("group"):
            if ent["options"]:
                ent["ids"] = ent["options"]
            elif ent["levels"]:
                ent["ids"] = [ent["levels"][0]]
            else:
                raise BuildError(f"{where}：分组「{ent['title']}」下面没有选项或分级")
        else:
            ent["ids"] = [ent["id"]]
    return out


def derive_adult(text, index, groups, where):
    """成人居家版、纯徒手版：训练日小节的动作 + 递进表的组数 + 取舍表 + 大小动作的休息 + D 日循环。"""
    names = _names(index)
    if where not in lesson_catalog.PRODUCTS:
        raise BuildError(f"{where}：不适用成人居家或纯徒手课名")
    catalog = lesson_catalog.for_product(where, *lesson_catalog.PRODUCTS[where])
    frame = lesson_catalog.section(text, "## 五、训练框架")
    flow = lesson_catalog.section(frame, "### 每次训练的固定流程")
    prog = lesson_catalog.section(frame, "### 4 周强度递进")
    big, rest_big, rest_small, rest_src = _rest_rule(flow, where)
    head, body = table_with(prog, "周次", where)
    col = next((i for i, h in enumerate(head) if h.startswith("组数")), None)
    if col is None:
        raise BuildError(f"{where}：递进表没有「组数」列")
    table_sets, week_src = {}, {}
    for cells in body:
        for w in weeks_of(cells[0]):
            m = re.search(r"(\d+)\s*组", cells[col])
            if not m:
                raise BuildError(f"{where}：递进表「{cells[0]}」的组数读不出来")
            table_sets[w] = int(m.group(1))
            week_src[w] = " | ".join(cells[:col + 2] if col + 1 < len(head) and head[col + 1] == "节奏" else cells[:col + 1])
    if sorted(table_sets) != [1, 2, 3, 4]:
        raise BuildError(f"{where}：递进表的周次不是 1–4（{sorted(table_sets)}）")
    head, cuts = table_with(flow, "训练日", where)
    cut_cols = [(i, weeks_of(h)) for i, h in enumerate(head) if weeks_of(h)]
    lib = lesson_catalog.section(text, "## 七、动作库（做法 · 阶梯 · 常见错误）")
    titles = [catalog[d]["title"] for d in "ABCD"]
    if [c[0] for c in cuts] != titles[:3] or [t for t in re.findall(r"^### (.+)$", lib, re.M) if t in titles] != titles:
        raise BuildError(f"{where}：取舍表与动作库课名、顺序不符")
    bodies = {}
    for day, title in zip("ABCD", titles):
        bodies[day] = lesson_catalog.section(lib, "### " + title)
        if (text.count("\n### " + title + "\n") != 1 or
                not bodies[day].strip().startswith(catalog[day]["category"] + " · ")):
            raise BuildError(f"{where}：重复的课名或类别不符「{title}」")
    out = {}
    for day, cells in zip("ABC", cuts):
        dbody = bodies[day]
        ents = _day_entries(dbody, names, groups, f"{where} {day} 日")
        for i, wks in cut_cols:
            skip, late = _parse_cut(cells[i], f"{where} 取舍表 {day} 日")
            marks = {}
            for n in skip:
                marks[id(_match(ents, n, f"{where} {day} 日"))] = {"kind": "skip"}
            for k, n in enumerate(late, 1):
                marks[id(_match(ents, n, f"{where} {day} 日"))] = {"kind": "cut-if-late", "n": k}
            for w in wks:
                lst = []
                for k, e in enumerate(ents, 1):
                    rx = parse_rx(e["rx"])
                    lst.append({"order": k, "block": "sets", "names": e["name"], "ids": e["ids"],
                                "sets": _sets_for(w, table_sets, rx), "reps": rx["reps"] if rx else None,
                                "rest": rest_big if _is_big(e["name"], big) else rest_small,
                                "trim": marks.get(id(e), {"kind": "choose" if len(e["ids"]) > 1 else "keep"}),
                                "src": _src(w, week_src, table_sets, rx, e["rx"], rest_src), "breathing": e["breathing"],
                                "reps_from": "progress"})
                out[(w, day)] = lst
    out.update(_circuit_day(bodies["D"], "D", names, groups, out, where))
    return out


def _circuit_day(body, day, names, groups, derived, where):
    """D 日：第一部分有氧（照成品做）+ 第二部分全身循环（第 1–2 周 N 轮，第 3–4 周 M 轮，一轮结束休息 X 秒）。"""
    import exercises
    flat = strip_md(body)
    rounds = {}
    heads = [h for h in re.findall(r"全身循环（([^）]*)）", flat) if "轮" in h]
    if len(heads) != 1:
        raise BuildError(f"{where} {day} 日：找不到唯一一处「全身循环（第 N–M 周 K 轮…）」")
    for a, b, n in re.findall(r"第\s*(\d)–(\d)\s*周\s*(\d)\s*轮", heads[0]):
        for w in range(int(a), int(b) + 1):
            rounds[w] = int(n)
    if sorted(rounds) != [1, 2, 3, 4]:
        raise BuildError(f"{where} {day} 日：循环的轮数读不出来")
    m = re.search(r"一轮结束休息\s*(\d+)\s*秒", flat)
    if not m:
        raise BuildError(f"{where} {day} 日：循环一轮之后休息多久读不出来")
    rest = int(m.group(1))
    ms = re.search(r"连着做完算一轮，中间不休息，一轮结束休息\s*\d+\s*秒", flat)
    mr = re.search(r"第\s*1–2\s*周做[^（。]+", flat)
    if not ms or not mr:
        raise BuildError(f"{where} {day} 日：循环的轮数、休息原句读不出来")
    lines = body.split("\n")
    options = {}
    for (w, d), lst in derived.items():
        for e in lst:
            if len(e["ids"]) > 1:
                options[e["names"]] = e["ids"]
    items = []
    for mv in exercises.parse_moves(body):
        if mv["kind"] != 5:
            continue
        nm = mv["name"]
        if nm in options:
            ids = options[nm]
        elif nm in names:
            ids = [names[nm]]
        else:
            raise BuildError(f"{where} {day} 日：循环里的「{mv['title']}」不在动作索引里")
        m = re.match(r"(?:每侧\s*)?(\d+)(?:\s*(秒))?", strip_md(mv["rx"]))
        reps = {"min": int(m.group(1)), "max": int(m.group(1)), "unit": "seconds" if m.group(2) else "reps"}
        line = re.sub(r"^\d+\.\s*", "", strip_md(lines[mv["line"] - 1].strip()))
        items.append((nm, ids, reps, line, mv["breathing"]))
    out = {}
    for w in range(1, 5):
        lst = [{"order": 1, "block": "sets", "names": "有氧", "ids": None, "sets": None, "reps": None, "rest": None, "trim": None}]
        for k, (nm, ids, reps, line, breath) in enumerate(items, 1):
            lst.append({"order": k, "block": "circuit", "names": nm, "ids": ids, "sets": rounds[w], "reps": reps,
                        "rest": rest, "trim": {"kind": "choose" if len(ids) > 1 else "keep"},
                        "src": [mr.group(0).strip(), ms.group(0), line], "breathing": breath, "reps_from": "week"})
        out[(w, day)] = lst
    return out


# ---------- 阶梯：和正文"难度阶梯""难度调节"逐级比对 ----------

def _top_level_split(text, sep):
    """按 sep 切开，括号里的不切：'1.5 次深蹲（蹲到底 → 起到一半）→ 背包' → 两段。"""
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth -= 1
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def _level_names(block):
    """一个动作的正文 → 难度阶梯里每一级的名称（去掉加粗、括号说明、句号后的话）。"""
    import exercises
    lines = block.split("\n")
    for i, ln in enumerate(lines):
        s = ln.strip()
        m = re.match(r"^-\s*\*\*(难度阶梯|难度调节)\*\*[^：]*：\s*(.*)$", s)
        if not m:
            continue
        rest = m.group(2)
        if m.group(1) == "难度调节":
            return [strip_md(x) for x in re.findall(r"\*\*([^*]+)\*\*", rest)]
        if rest:
            out = []
            for part in _top_level_split(rest, "→"):
                name = strip_md(part).split("。")[0].strip()
                out.append(exercises.base_name(name))
            return out
        out = []
        for ln2 in lines[i + 1:]:
            m2 = re.match(r"^\s+\d+\.\s*\*\*([^*]+)\*\*", ln2)
            if not m2:
                break
            out.append(strip_md(m2.group(1)))
        return out
    return None


def check_ladder_text(code, ladders, index, text, where):
    """阶梯表的每一级名称，要和这份成品里那个动作的"难度阶梯"（或分级标题）逐级一致。"""
    import exercises
    by = {}
    for lv in ladders:
        by.setdefault((lv["file"], lv["ladder"]), []).append(lv)
    names = {e["id"]: [e["name"], *e["aliases"]] for e in index}
    _, lib = find_section(text, "动作库", where)
    moves = exercises.parse_moves(lib)
    lines = lib.split("\n")
    problems = []
    for (_, lid), lvs in sorted(by.items()):
        if not any(code in lv["products"] for lv in lvs):
            continue
        lvs = sorted(lvs, key=lambda x: x["level"])
        ex = {lv["exercise"] for lv in lvs}
        if len(ex) > 1:
            got = []
            for lv in lvs:
                hit = [m for m in moves if m["kind"] == 2 and m["name"] in names[lv["exercise"]]]
                got.append(hit[0]["name"] if hit else None)
            want = [names[lv["exercise"]][0] if lv["name"] in names[lv["exercise"]] else lv["name"] for lv in lvs]
        else:
            idx = [k for k, m in enumerate(moves) if m["name"] in names[lid] and m["kind"] in (0, 1, 4)] if lid in names else []
            if len(idx) < 1:
                problems.append(f"{where}：阶梯 {lid} 在动作库里找不到对应的动作")
                continue
            k = idx[0]
            end = moves[k + 1]["line"] - 1 if k + 1 < len(moves) else len(lines)
            got = _level_names("\n".join(lines[moves[k]["line"] - 1:end]))
            want = [lv["name"] for lv in lvs]
            if got is None:
                problems.append(f"{where}：阶梯 {lid} 对应的动作没有写难度阶梯")
                continue
        if got != want:
            problems.append(f"{where}：阶梯 {lid} 训练单写的是 {want}，正文是 {got}")
    return problems


def check_product(p, text, rows, ladders, segs, conditions, index, groups, rules=None, registry=None):
    """一份训练成品的全部核对，返回问题列表。"""
    import exercises
    code = exercises.product_code(p)
    where = p["文件名"]
    problems = []
    try:
        derived = DERIVE[p["场地"] if p["年龄段"] in ("a18", "a40") else p["年龄段"]](text, index, groups, where)
        problems += compare(code, rows, derived, where, conditions)
    except BuildError as e:
        problems.append(str(e))
    problems += check_quotes(code, rows, text, where)
    for sg in segs:
        if code in sg["products"]:
            problems += _quotes_in(sg["quotes"], text, f"{where}：{sg['where']}")
    for name, c in conditions.items():
        if code in c["products"]:
            problems += _quotes_in(c["quotes"], text, f"{where}：条件.md「{name}」")
    for r in (rules or {}).get("progress", []) + (rules or {}).get("slowdown", []):
        if code in r["products"]:
            problems += _quotes_in(r["quotes"], text, f"{where}：{r['where']}")
    for r in rows:
        if code in r["products"] and r["condition"] and code not in conditions[r["condition"]["name"]]["products"]:
            problems.append(f"{where}：{r['where']} 用了条件「{r['condition']['name']}」，条件.md 里这个条件没写用在 {code}")
    problems += check_ladder_text(code, ladders, index, text, where)
    problems += check_ladder_rules(code, ladders, rows, text, index, where)
    problems += check_variants(code, rows, conditions, where, index, ladders)
    problems += check_reduced(code, rows, conditions, where)
    if code in ("a18·home", "a40·home", "a18·bw", "a40·bw") and any(
        code in sg["products"] and sg["segment"] == "减量" for sg in segs
    ):
        problems += check_combined(code, rows, where)
    problems += check_checkin(text, where)
    if rules:
        problems += check_rule_numbers(code, rules, load_design_ids(), text, where)
    if registry is not None:
        quotes = [q["text"] for r in rows if code in r["products"] for q in r["quotes"]]
        quotes += [q["text"] for sg in segs if code in sg["products"] for q in sg["quotes"]]
        quotes += [q["text"] for c in conditions.values() if code in c["products"] for q in c["quotes"]]
        quotes += [q["text"] for r in (rules or {}).get("progress", []) + (rules or {}).get("slowdown", [])
                   if code in r["products"] for q in r["quotes"]]
        quotes += [q["text"] for lv in ladders if code in lv["products"] or code in lv["later"] for q in lv["quotes"]]
        import training
        try:
            tst = training.load()
        except BuildError:
            tst = None                    # 规则表写错由 training.check 报
        if tst:
            quotes += [q["text"] for r in tst["who"] + tst["params"] + tst["cue"] + tst["speech"] + tst["floor"]
                       if code in r["products"] for q in r["quotes"]]
            quotes += [r["text"] for r in tst["breathing"] + tst["items"] if code in r["products"]]
        problems += check_coverage(code, text, quotes, registry, where)
    return problems


def _quotes_in(quotes, text, where):
    out = []
    for q in quotes:
        try:
            _, body = find_section(text, q["section"], f"{where}：")
        except BuildError as e:
            out.append(str(e))
            continue
        if norm(q["text"]) not in norm(body):
            out.append(f"{where} 的原句不在《{q['section']}》里：「{q['text'][:40]}」")
    return out


# ---------- 从正文推出清单：13–17 岁 ----------

def derive_teen(text, index, groups, where):
    """13–17 岁：训练日小节的动作 + 递进表的组数 + 大动作和其他的休息。取舍（第 3 周起不做臀桥、超时往前砍、
    核心每周轮换、划船三选一）是文字写的，不在这里推（训练单记原句）。"""
    names = _names(index)
    _, flow = find_section(text, "每次训练的流程", where)
    _, prog = find_section(text, "4 周递进", where)
    big, rest_big, rest_small, rest_src = _rest_rule(flow, where)
    head, body = table_with(prog, "周次", where)
    col = next((i for i, h in enumerate(head) if h.startswith("组数")), None)
    table_sets, week_src = {}, {}
    for cells in body:
        m = re.search(r"(\d+)\s*组", cells[col])
        for w in weeks_of(cells[0]):
            table_sets[w] = int(m.group(1))
            week_src[w] = " | ".join(cells[:col + 2] if col + 1 < len(head) and head[col + 1] == "节奏" else cells[:col + 1])
    if sorted(table_sets) != [1, 2, 3, 4]:
        raise BuildError(f"{where}：递进表的周次不是 1–4")
    _, lib = find_section(text, "动作库", where)
    ents_by_day = {}
    for day in "CAB":   # B 日的"划船（和 C1 同一个动作）"要先读 C 日
        _, dbody = find_section(lib, f"{day} ·", where)
        ents_by_day[day] = _day_entries(dbody, names, groups, f"{where} {day} 日", same_as=ents_by_day)
    out = {}
    for day, ents in ents_by_day.items():
        for w in range(1, 5):
            lst = []
            for k, e in enumerate(ents, 1):
                rx = parse_rx(e["rx"])
                lst.append({"order": k, "block": "sets", "names": e["name"], "ids": e["ids"],
                            "sets": _sets_for(w, table_sets, rx), "reps": rx["reps"] if rx else None,
                            "rest": rest_big if _is_big(e["name"], big) else rest_small, "trim": None,
                            "src": _src(w, week_src, table_sets, rx, e["rx"], rest_src), "breathing": e["breathing"],
                            "reps_from": "progress"})
            out[(w, day)] = lst
    return out


# ---------- 从正文推出清单：65 岁以上 ----------

SENIOR_HEAD = re.compile(r"^(\d+)\.\s*(.+?)（(?:每侧\s*|每次\s*)?(\d+)(?:–(\d+))?\s*(次|秒|小步|步)）$")


def derive_senior(text, index, groups, where):
    """65 岁以上：训练单表格（一行一个动作、一列一周）+ "力量动作每组之间坐下歇 60 秒；平衡动作之间歇 30 秒"。
    三次练同一套，记作 A 日。平衡动作写的是"每侧 N 次""来回 N 次"，组数不推（训练单照成品做）。"""
    import exercises
    names = _names(index)
    title, sheet = find_section(text, "训练单", where)
    flat = strip_md(sheet)
    m = re.search(r"力量动作每组之间坐下歇\s*(\d+)\s*秒；平衡动作之间歇\s*(\d+)\s*秒", flat)
    if not m:
        raise BuildError(f"{where}：《{title}》里找不到力量、平衡动作的休息")
    rest_strength, rest_balance = int(m.group(1)), int(m.group(2))
    rest_src = {False: re.search(r"力量动作每组之间坐下歇\s*\d+\s*秒", flat).group(0),
                True: re.search(r"平衡动作之间歇\s*\d+\s*秒", flat).group(0)}
    _, lib = find_section(text, "动作库", where)
    _, bal = find_section(lib, "平衡", where)
    balance = {names.get(mv["name"]) for mv in exercises.parse_moves(bal)}
    breath = {names.get(mv["name"]): mv["breathing"] for mv in exercises.parse_moves(lib)}
    head, body = table_with(sheet, "动作", where)
    cols = [(i, weeks_of(h)) for i, h in enumerate(head) if weeks_of(h)]
    out = {(w, "A"): [] for w in range(1, 5)}
    for cells in body:
        hm = SENIOR_HEAD.match(strip_md(cells[0]))
        if not hm:
            raise BuildError(f"{where}：训练单「{cells[0]}」读不出动作和次数")
        nm = hm.group(2).strip()
        eid = names.get(nm)
        if not eid:
            raise BuildError(f"{where}：训练单的「{nm}」不在动作索引里")
        lo, hi = int(hm.group(3)), int(hm.group(4) or hm.group(3))
        reps = {"min": lo, "max": hi, "unit": "seconds" if hm.group(5) == "秒" else "reps"}
        is_bal = eid in balance
        per_week = {}
        for i, wks in cols:
            cell = strip_md(cells[i])
            same = re.fullmatch(r"同第\s*(\d)\s*周", cell)
            if same:
                per_week[wks[0]] = per_week[int(same.group(1))]
                continue
            if cell == "不做":
                per_week[wks[0]] = {"sets": None, "trim": {"kind": "skip"}, "cell": cell}
                continue
            sm = re.match(r"(\d+)\s*组", cell)
            if not is_bal and not sm:
                raise BuildError(f"{where}：训练单「{nm}」{head[i]}的组数读不出来：{cell}")
            per_week[wks[0]] = {"sets": int(sm.group(1)) if (sm and not is_bal) else None, "trim": {"kind": "keep"}, "cell": cell}
        for w in range(1, 5):
            pw = per_week[w]
            out[(w, "A")].append({"order": int(hm.group(1)), "block": "sets", "names": nm, "ids": [eid],
                                  "sets": pw["sets"], "reps": reps,
                                  "rest": rest_balance if is_bal else rest_strength, "trim": pw["trim"],
                                  "src": [pw["cell"], strip_md(cells[0]), rest_src[is_bal]], "breathing": breath.get(eid, ""),
                                  "reps_from": "progress"})
    return out


# ---------- 从正文推出清单：成人健身房版 ----------

GYM_CODE = re.compile(r"^\*\*([A-D]\d)\.\s*([^*]+?)\*\*")


def derive_gym(text, index, groups, where):
    """健身房版：训练日速查表（顺序、休息）+ 递进表（组数 × 次数）+ "按动作库里写的次数或秒数做"的那几个。
    A 日第 2 周起的轮换、有富余才加，B、C 日超时砍哪个，是文字写的，不在这里推（训练单记原句）。"""
    names = _names(index)
    _, lib = find_section(text, "动作库", where)
    code_id = {}
    import exercises
    breath = {names.get(mv["name"]): mv["breathing"] for mv in exercises.parse_moves(lib) if mv["kind"] == 0}
    for ln in lib.split("\n"):
        m = GYM_CODE.match(ln.strip())
        if m:
            import exercises
            nm = exercises.base_name(m.group(2))
            code_id[m.group(1)] = names.get(nm)
    _, quick = find_section(text, "训练日速查", where)
    _, prog = find_section(text, "4 周强度递进", where)
    head, body = table_with(prog, "周次", where)
    col = next((i for i, h in enumerate(head) if h.startswith("组数")), None)
    plan = {}
    for cells in body:
        m = re.search(r"(\d+)\s*组\s*×\s*(\d+)\s*次", cells[col])
        if not m:
            raise BuildError(f"{where}：递进表「{cells[0]}」的组数 × 次数读不出来")
        for w in weeks_of(cells[0]):
            plan[w] = (int(m.group(1)), int(m.group(2)), f"{cells[0]} | {cells[col]}")
    if sorted(plan) != [1, 2, 3, 4]:
        raise BuildError(f"{where}：递进表的周次不是 1–4")
    flat = strip_md(quick)
    own = set()
    for ln in flat.split("\n"):
        if "按动作库里写的次数或秒数做" in ln:
            head_part = re.split(r"[；。]", ln.split("按动作库里写的次数或秒数做")[0])[-1]
            own |= set(re.findall(r"[A-D]\d", head_part))
    aerobic_after = "A/B/C 三天的有氧接在最后一个动作之后做" in flat
    head, days = table_with(quick, "训练日", where)
    out = {}
    for cells in days:
        day = strip_md(cells[0])[:1]
        ents = []
        for part in _top_level_split(strip_md(cells[1]), "→"):
            m = re.fullmatch(r"\s*(.+?)(?:（(\d+)″[^）]*）)?\s*", part)
            rest = int(m.group(2)) if m.group(2) else None
            for sub in m.group(1).split(" / "):
                mm = re.match(r"([A-D]\d)\s*(.+)", sub.strip())
                if not mm:
                    raise BuildError(f"{where}：速查表「{sub}」读不出来")
                ents.append((mm.group(1), mm.group(2), rest, part.strip()))
        for w in range(1, 5):
            sets, reps, wsrc = plan[w]
            lst = []
            for k, (c, nm, rest, part) in enumerate(ents, 1):
                eid = code_id.get(c)
                lst.append({"order": k, "block": "sets", "names": f"{c} {nm}", "ids": [eid] if eid else None,
                            "sets": sets if eid else None,
                            "reps": None if (c in own or not eid) else {"min": reps, "max": reps, "unit": "reps"},
                            "rest": rest, "trim": None, "src": [wsrc, part], "breathing": breath.get(eid, "") if eid else "",
                            "reps_from": ("progress" if c in own else "week") if eid else None})
            if aerobic_after and day in "ABC":
                lst.append({"order": len(ents) + 1, "block": "sets", "names": "有氧", "ids": None, "sets": None,
                            "reps": None, "rest": None, "trim": None})
            out[(w, day)] = lst
    return out


# ---------- 漏转：处方句要么被训练单引用，要么登记"不影响训练单" ----------

COVER_CHAPTERS = ("安全须知", "训练框架", "动作库", "每周打卡", "下一轮的方向", "培训期")   # 培训期：阶段 9 的新章，原句由 rules/培训期.md 引用
# 处方句：数字 + 组次秒轮，或者成品写安全限制、取舍、进阶时用的说法
RX_SENTENCE = re.compile(r"\d+(?:\s*[–-]\s*\d+)?\s*(?:组|次|秒|轮)|不做|换成|砍|轮换|先别|别做|不要做|不要练|不练|别练|跳过|停做|留到下一轮|这一轮(?:都)?不用|升一级|背包|负重")
# 写着组数、周次的句子必须逐句登记，不能靠"行首：标签"整类放行
MUST_SENTENCE = re.compile(r"\d+\s*组|第\s*\d\s*周")
PARSED_TABLES = ("周次", "训练日", "环节", "动作", "本周设定")   # 递进表、取舍表 / 速查表、流程表、65 岁以上训练单：由 derive_* 逐格读
SKIP_LABELS = ("呼吸节奏", "难度阶梯", "难度调节")   # 呼吸节奏归主仓库节奏核对；阶梯归阶梯表


def sentences(text, chapters=COVER_CHAPTERS):
    """训练相关章节里的处方句：[(小节标题, 句子)]。表格行、动作标题、呼吸节奏、阶梯行不算（另有核对）。"""
    import exercises
    out = []
    lines = text.split("\n")
    for lv, title, i, end in sections(text):
        if lv != 2 or not any(title.startswith(c) for c in chapters):
            continue
        sub = title
        table_head = None
        for ln in lines[i + 1:end]:
            m = HEAD.match(ln)
            if m:
                sub = heading_name(m.group(2))
                continue
            s = re.sub(r"^(?:>\s*)+", "", ln).strip()
            if s.startswith("|"):
                cells = [strip_md(c) for c in s.strip("|").split("|")]
                if table_head is None:
                    table_head = cells[0]
                if table_head in PARSED_TABLES or set("".join(cells)) <= set("-: "):
                    continue
                s = " | ".join(cells)
            else:
                table_head = None
            if not s or any(p.match(s) for p in exercises.TITLES):
                continue
            plain = strip_md(s)
            m = re.match(r"^(?:[-*]|\d+\.)\s*([^：:，。]{1,14})[：:]", plain)
            label = m.group(1).strip() if m else ""
            if label in SKIP_LABELS or label.startswith("呼吸节奏"):
                continue
            for sent in re.split(r"(?<=[。；！？])", plain):
                sent = sent.strip()
                if sent and RX_SENTENCE.search(sent):
                    out.append((sub, sent, label))
    return out


def load_registry(codes):
    """content/plans/不影响训练单.md：[{products, section, text, label, why}]"""
    path = PLANS / "不影响训练单.md"
    out = []
    if not path.exists():
        return out
    for head, rs in md_tables(path):
        if head != ["成品", "小节", "句子", "为什么不影响"]:
            continue
        for i, r in enumerate(rs, 1):
            where = f"不影响训练单.md 第 {i} 行"
            prods = _codes(r["成品"], codes, where)
            if not r["为什么不影响"]:
                raise BuildError(f"{where}：要写为什么不影响训练单")
            txt = r["句子"]
            label = txt[3:] if txt.startswith("行首：") else None
            if not txt:
                raise BuildError(f"{where}：句子不能空")
            out.append({"products": prods, "section": r["小节"], "text": None if label else txt.strip("「」"),
                        "label": label, "why": r["为什么不影响"], "where": where, "used": False})
    return out


def check_coverage(code, text, quotes, registry, where):
    """每个处方句：包含某条原句（或被某条原句包含），或者登记在"不影响训练单"里。"""
    problems = []
    quotes = [norm(q) for q in quotes]
    for sec, sent, label in sentences(text):
        ns = norm(sent)
        if any(q in ns or ns in q for q in quotes):
            continue
        hit = False
        for reg in registry:
            if code not in reg["products"] or not sec.startswith(reg["section"]):
                continue
            if reg["label"] is not None:
                hit = label == reg["label"] and not MUST_SENTENCE.search(sent)
            else:
                hit = reg["text"] in sent
            if hit:
                reg["used"] = True
                break
        if not hit:
            problems.append(f"{where}：《{sec}》里的处方句没有被训练单引用，也没登记在不影响训练单.md：「{sent[:60]}」")
    return problems


# ---------- 训练单里人工写的部分：条件变体、减量段、阶梯、规则参数，各自和正文核对 ----------

WEEK_MENTION = re.compile(r"第\s*(\d)(?:\s*[–-]\s*(\d))?\s*周(起|开始|以后|之后)?")


def _num_pat(lo, hi, unit):
    if lo == hi:
        return re.compile(rf"(?<![\d–-]){lo}\s*{unit}")
    return re.compile(rf"(?<!\d){lo}\s*[–-]\s*{hi}\s*{unit}")


def _in_quotes(r, lo, hi, unit):
    text = " ".join(strip_md(q["text"]) for q in r["quotes"])
    return bool(_num_pat(lo, hi, unit).search(text))


SKIP_WORDS = r"(?:整个不做|不做|跳过|先别做|别做|停做)"


def check_variants(code, rows, conditions, where, index=None, ladders=None):
    """带条件的那一边（不是正文那一边）只能按原句改：不能比正文那一边更重；改了的数字要在原句里。
    正文那一边由表格比对管；这里管另一边。"""
    problems = []
    ladders_by = None
    if ladders is not None:
        ladders_by = {}
        for lv in ladders:
            if code in lv["products"] or code in lv["later"] or any(code in x["products"] for x in ladders if x["file"] == lv["file"] and x["ladder"] == lv["ladder"]):
                ladders_by.setdefault(lv["ladder"], []).append(lv)
    slots = {}
    for r in rows:
        if code not in r["products"] or not r["condition"]:
            continue
        for sg in r["segments"]:
            for w in r["weeks"]:
                slots.setdefault((sg, w, r["day"], r["block"], r["order"]), []).append(r)
    seen = set()
    for key, rs in slots.items():
        name = rs[0]["condition"]["name"]
        text_side = conditions[name]["text"]
        T = next((r for r in rs if r["condition"]["value"] == text_side), None)
        V = next((r for r in rs if r["condition"]["value"] != text_side), None)
        if not T or not V or (id(V), id(T)) in seen:
            continue
        seen.add((id(V), id(T)))
        tag = f"{where}：{V['where']}（{'' if V['condition']['value'] else '非'}{name}，对照 {T['where']}）"
        if not V["quotes"]:
            problems.append(f"{tag}：条件变体要写正文原句")
            continue
        vr = [m for m in V["moves"] if not m.startswith("（")]
        tr = [m for m in T["moves"] if not m.startswith("（")]
        same = set(V["moves"]) == set(T["moves"])
        # 原句写明某个动作"不做 / 跳过"的，这一边不能还做它
        qt = " ".join(strip_md(q["text"]) for q in V["quotes"])
        named = {e["id"]: [e["name"], e["short"], *e["aliases"]] for e in (index or [])}
        for m in tr:
            labels = [n for n in named.get(m, []) if len(n) >= 2] + [f"{V['order']} 号"]   # 65 岁以上按编号说"9 号不做"
            if any(re.search(re.escape(n) + r".{0,6}" + SKIP_WORDS, qt) for n in labels):
                if m in V["moves"] and V["trim"]["kind"] != "skip":
                    problems.append(f"{tag}：原句写明「{m}」不做，这一边还在做")
        keys = ("moves", "sets", "reps", "reps_from", "levels", "rest", "trim", "export")
        if all(V[k] == T[k] for k in keys):
            # 两边都照成品做的，差别写在解读里（如"家里没有别人时每侧多站一次"）
            if V["export"]["ok"] or not V["note"] or V["note"] == T["note"]:
                problems.append(f"{tag}：和正文那一边一模一样，原句说的改动没有写进来")
            continue
        if V["export"]["ok"] and not T["export"]["ok"]:
            problems.append(f"{tag}：正文那一边照成品做，这一边不能改成可导出")
        if T["trim"]["kind"] == "skip" and V["trim"]["kind"] != "skip":
            problems.append(f"{tag}：正文那一边本周不做，这一边不能做")
        elif V["trim"]["kind"] not in (T["trim"]["kind"], "skip"):
            problems.append(f"{tag}：取舍只能和正文那一边一样，或者本周不做")
        if V["trim"]["kind"] == "choose" and T["trim"]["kind"] == "choose":
            if not set(vr) <= set(tr):
                problems.append(f"{tag}：按器材选的选项只能比正文那一边少（多了 {'、'.join(set(vr) - set(tr))}）")
            same = True
        if not same and V["export"]["ok"]:
            # 换成别的动作还能导出：组数要在原句里，次数要和这个动作在标准段的处方一样
            std = [x for x in rows if code in x["products"] and "标准" in x["segments"] and not x["condition"] and x["moves"] == V["moves"]]
            if not std or any(V["reps"] != x["reps"] for x in std):
                problems.append(f"{tag}：换成的动作次数要和它在标准段的处方一样")
            if V["sets"] is not None and not _in_quotes(V, V["sets"], V["sets"], "组"):
                problems.append(f"{tag}：换成的动作做 {V['sets']} 组，原句里没有")
            continue
        if not same or V["trim"]["kind"] == "skip":   # 本周不做的行，数字不用比
            continue
        if V["sets"] is not None and T["sets"] is not None and V["sets"] != T["sets"]:
            if V["sets"] > T["sets"]:
                problems.append(f"{tag}：组数 {V['sets']} 比正文那一边的 {T['sets']} 多")
            elif not _in_quotes(V, V["sets"], V["sets"], "组"):
                problems.append(f"{tag}：组数 {V['sets']} 原句里没有")
        if V["reps"] and T["reps"] and V["reps"] != T["reps"]:
            if V["reps"]["unit"] != T["reps"]["unit"] or V["reps"]["max"] > T["reps"]["max"] or V["reps"]["min"] > T["reps"]["min"]:
                problems.append(f"{tag}：次数 {fmt_reps(V['reps'])} 比正文那一边的 {fmt_reps(T['reps'])} 重")
            elif not _in_quotes(V, V["reps"]["min"], V["reps"]["max"], "次" if V["reps"]["unit"] == "reps" else "秒"):
                problems.append(f"{tag}：次数 {fmt_reps(V['reps'])} 原句里没有")
        if V["rest"] is not None and T["rest"] is not None and V["rest"] < T["rest"]:
            problems.append(f"{tag}：休息 {V['rest']} 秒比正文那一边的 {T['rest']} 秒短")
        if V["levels"] and T["levels"] and not set(V["levels"]) <= set(T["levels"]):
            problems.append(f"{tag}：级 {V['levels']} 超出正文那一边的 {T['levels']}")
        if T["levels"] and not V["levels"]:
            problems.append(f"{tag}：正文那一边有难度级，这一边不能没有（没有就等于不限级）")
        if V["levels"] and ladders_by is not None and V["levels"] != T["levels"]:
            # 变体把级收窄了：原句要写到最高那一级（名字里的某一段），而且不能有哪一级的名字在原句里被说成"不…"
            lad = next((ladders_by[m] for m in V["moves"] if m in ladders_by), None)
            if lad:
                parts = lambda lv: [x for x in re.split(r"[、，,+\s]+", lv["name"]) if len(x) >= 2]
                top = max(V["levels"])
                top_lv = next((lv for lv in lad if lv["level"] == top), None)
                if top_lv and not any(x in qt for x in parts(top_lv)):
                    problems.append(f"{tag}：级收到第 {top} 级「{top_lv['name']}」，原句里没写到这一级")
                for lv in lad:
                    if lv["level"] in V["levels"] and any(re.search(r"(?:不|别|先不|先别)\s*" + re.escape(x), qt) for x in parts(lv)):
                        problems.append(f"{tag}：第 {lv['level']} 级「{lv['name']}」原句说的是不这样做，不能留在这一边")
        if V["levels"] and not T["levels"]:
            problems.append(f"{tag}：正文那一边没有难度级，这一边不能加")
        if V["reps_from"] != T["reps_from"]:
            problems.append(f"{tag}：次数来源要和正文那一边一样")
    return problems


def check_reduced(code, rows, conditions, where):
    """只在减量段的行：能导出的，要和标准段同一周、同一个动作的那一行一样（原句里写了的数字除外）。"""
    problems = []
    for r in rows:
        if code not in r["products"] or "标准" in r["segments"] or not r["export"]["ok"]:
            continue
        cond = r["condition"]
        std = [x for x in rows if code in x["products"] and "标准" in x["segments"] and x["moves"] == r["moves"]
               and x["block"] == r["block"] and x["condition"] == cond and set(r["weeks"]) & set(x["weeks"])]
        tag = f"{where}：{r['where']}（减量段）"
        if not r["quotes"]:
            problems.append(f"{tag}：减量段专有的行要写正文原句")
        if not std:
            problems.append(f"{tag}：标准段里找不到同一个动作，减量段不能自己定处方")
            continue
        for x in std:
            for w in set(r["weeks"]) & set(x["weeks"]):
                for k, unit in (("sets", "组"),):
                    if r[k] != x[k] and not _in_quotes(r, r[k], r[k], unit):
                        problems.append(f"{tag}：第 {w} 周组数 {r[k]} 和标准段（{x[k]}）不一样，原句里也没有")
                if r["reps"] != x["reps"] or r["rest"] != x["rest"] or r["levels"] != x["levels"] or r["reps_from"] != x["reps_from"]:
                    problems.append(f"{tag}：第 {w} 周的次数、休息、级要和标准段 {x['where']} 一样")
    return problems


def check_combined(code, rows, where):
    """B+C 五项逐个核对原日和条件。不能用 D 日循环，或用另一条原句碰巧有的组数。"""
    problems = []
    positions = [("B", 1), ("C", 1), ("B", 2), ("C", 3 if code.endswith("·bw") else 4), ("A", 7)]
    for w in range(1, 5):
        current = [r for r in rows if code in r["products"] and w in r["weeks"]]
        combined = [r for r in current if "减量" in r["segments"] and r["day"] == "B+C"]
        if {r["order"] for r in combined} != set(range(1, 6)):
            problems.append(f"{where} 第 {w} 周 B+C 顺序或项数不对")
        for i, (day, order) in enumerate(positions, 1):
            originals = [r for r in current if "标准" in r["segments"] and r["day"] == day and r["order"] == order]
            selected = [r for r in combined if r["order"] == i]
            if not originals or len(selected) != len(originals) or any(
                sum(r["condition"] == o["condition"] for r in selected) != 1 for o in originals
            ):
                problems.append(f"{where} 第 {w} 周 B+C 第 {i} 项条件分支不全")
            for r in selected:
                original = next((o for o in originals if o["condition"] == r["condition"]), None)
                keys = ("moves", "block", "reps", "reps_from", "levels", "rest", "export")
                if (not original or original["sets"] is None or any(r[k] != original[k] for k in keys)
                        or r["sets"] != min(original["sets"], 3)):
                    problems.append(f"{where} 第 {w} 周 B+C 第 {i} 项应沿用 {day}{order} 的条件和做法，组数不超过合并日上限")
    return problems


def _weeks_covered(quote, text, section):
    """原句覆盖哪几周：写着"第 N 周 / 第 N–M 周 / 第 N 周起"的；或者原句是"一列一周"表格里的格子（"同第 N 周"跟着走）。"""
    out = set()
    for m in WEEK_MENTION.finditer(quote):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else (4 if m.group(3) else a)
        out |= set(range(a, b + 1))
    try:
        _, body = find_section(text, section)
    except BuildError:
        return out
    for head, rws in section_tables(body):
        cols = {i: weeks_of(h) for i, h in enumerate(head)}
        for cells in rws:
            hit = [i for i, c in enumerate(cells) if c and (c == quote or quote in c) and cols.get(i)]
            for i in hit:
                out |= set(cols[i])
                for j, c in enumerate(cells):
                    m = re.fullmatch(r"同第\s*(\d)\s*周", c)
                    if m and int(m.group(1)) in cols[i] and cols.get(j):
                        out |= set(cols[j])
    return out


def check_rule_numbers(code, rules, design_ids, text, where):
    """规则参数的数字要在原句里（找级周 1–2、加次数 1–2、下放 3 秒……）；没有原句的要是登记过的设计值；
    下放放慢的周次要被原句覆盖。"""
    problems = []
    words = {"找级周": (r"找级", None), "升级周": (r"升一级|换下一级", r"不动|不升级"), "下一轮升级": (r"下一轮", None),
             "加次数": (r"多做", None), "减次数": (r"少做", None), "调重量周": (r"加一档|调一次", None),
             "加重周": (r"加重", None), "重量不动周": (r"保持重量", None)}
    for r in rules["progress"]:
        if code not in r["products"] or not r["quotes"] or r["rule"] not in words:
            continue
        qt = " ".join(strip_md(q["text"]) for q in r["quotes"])
        yes, no = words[r["rule"]]
        want = no if r["value"] is None else yes
        if want and not re.search(want, qt):
            problems.append(f"{where}：{r['where']}「{r['rule']}」{'是无' if r['value'] is None else ''}，原句里要有「{want}」这样的说法")
    for r in rules["progress"]:
        if code not in r["products"] or not isinstance(r["value"], dict):
            continue
        lo, hi = r["value"]["min"], r["value"]["max"]
        if r["quotes"]:
            qt = " ".join(strip_md(q["text"]) for q in r["quotes"])
            pat = re.compile(rf"(?<![\d–-]){lo}(?![\d–])") if lo == hi else re.compile(rf"(?<!\d){lo}\s*[–-]\s*{hi}(?!\d)")
            if not pat.search(qt):
                problems.append(f"{where}：{r['where']}「{r['rule']}」的值 {lo if lo == hi else f'{lo}–{hi}'} 在原句里找不到")
        else:
            ids = re.findall(r"[A-Z][A-Z0-9_]{3,}", r["note"])
            hit = [i for i in ids if i in design_ids]
            if not hit:
                problems.append(f"{where}：{r['where']}「{r['rule']}」没有原句，解读要写登记过的设计值 ID")
            elif not any((f"{lo}–{hi}" if lo != hi else str(lo)) in design_ids[i] for i in hit):
                problems.append(f"{where}：{r['where']}「{r['rule']}」的值和设计值 {hit[0]} 的取值对不上")
    for r in rules["slowdown"]:
        if code not in r["products"]:
            continue
        qt = " ".join(strip_md(q["text"]) for q in r["quotes"])
        if not re.search(rf"(?<!\d){r['down']}\s*秒", qt):
            problems.append(f"{where}：{r['where']} 下放 {r['down']} 秒在原句里找不到")
        covered = set()
        for q in r["quotes"]:
            covered |= _weeks_covered(strip_md(q["text"]).replace("｜", " | "), text, q["section"])
        miss = sorted(set(r["weeks"]) - covered)
        if miss:
            problems.append(f"{where}：{r['where']} 第 {'、'.join(map(str, miss))} 周放慢，原句里没写到这几周")
    return problems


def load_design_ids():
    """content/params/设计值.md：{ID: 取值}"""
    out = {}
    for head, rs in md_tables(CONTENT / "params" / "设计值.md"):
        if "ID" in head and "取值" in head:
            for r in rs:
                out[r["ID"].strip("`")] = r["取值"]
    return out


def check_ladder_rules(code, ladders, rows, text, index, where):
    """阶梯里人工写的部分和正文核对：
    - 来源原句要在相关成品里（这一级不给的、以后才给的成品）；
    - 成品标题写"下一轮才用""再下一轮才用"的级，这一轮不能用，以后几段要对得上；
    - 成品写"背包负重 / 额外负重这一轮都不用"的，名字带背包的级不能用；写"第 4 周给已经达标的动作加"的，第 4 周之前不能用；
    - 分级动作的"周次 | 做哪一级"表格：每一周允许的级要和训练单一致，"下一轮 / 再下一轮"那一行对上以后几段。"""
    import exercises
    problems = []
    names = {e["id"]: [e["name"], *e["aliases"]] for e in index}
    by = {}
    for lv in ladders:
        by.setdefault((lv["file"], lv["ladder"]), []).append(lv)
    _, lib = find_section(text, "动作库", where)
    moves = exercises.parse_moves(lib)
    plain_text = strip_md(text)
    load_ban = "背包负重这一轮都不用" in plain_text or "额外负重这一轮都不用" in plain_text
    # 40–64 岁居家版："单腿罗马尼亚硬拉、肩推……本来就用 2.5kg 哑铃，照常用"：这些动作带哑铃的级不算额外负重
    keep_db = set()
    m_keep = re.search(r"([^。；]*)本来就用[^。；]*哑铃[^。；]*照常用", plain_text)
    if m_keep:
        keep_db = {e["id"] for e in index if any(n and n in m_keep.group(1) for n in [e["name"], *e["aliases"]])}
    pack_w4 = "第 4 周给已经达标的动作加" in plain_text
    for (file, lid), lvs in by.items():
        if not any(code in lv["products"] or code in lv["later"] for lv in lvs):
            continue
        for lv in lvs:
            usable = code in lv["products"]
            tag = f"{where}：{lv['where']}（{lid} 第 {lv['level']} 级）"
            if (not usable or lv["start"] and lv["level"] != 1) and lv["quotes"]:
                if not any(norm(q["text"]) in norm(_section_or_empty(text, q["section"])) for q in lv["quotes"]):
                    problems.append(f"{tag}：来源的原句在这份成品里一句都找不到")
            gate = [m for m in moves if m["name"] in names.get(lv["exercise"], []) and m.get("from_round")]
            if gate and len({lv2["exercise"] for lv2 in lvs}) > 1:
                fr = max(m["from_round"] for m in gate)
                if usable:
                    problems.append(f"{tag}：成品写明{'再下一轮' if fr >= 3 else '下一轮'}才用，这一轮不能用")
                elif lv["later"].get(code) != fr:
                    problems.append(f"{tag}：成品写明从第 {fr} 段起才用，以后里写的是 {lv['later'].get(code)}")
            heavy = "背包" in lv["name"] or ("哑铃" in lv["name"] and lv["exercise"] not in keep_db and lid not in keep_db)
            if load_ban and heavy and usable:
                problems.append(f"{tag}：这份成品写明背包、额外负重这一轮都不用")
            if pack_w4 and "背包" in lv["name"] and usable:
                for r in rows:
                    if code in r["products"] and lid in r["moves"] and r["levels"] and lv["level"] in r["levels"] and min(r["weeks"]) < 4:
                        problems.append(f"{tag}：背包第 4 周起才加，{r['where']} 第 {min(r['weeks'])} 周就能用")
        # 分级动作（每级不同动作）的"周次 | 做哪一级"表格
        if len({lv["exercise"] for lv in lvs}) > 1:
            k = next((i for i, m in enumerate(moves) if m["name"] in names.get(lvs[0]["exercise"], []) and m["kind"] == 2), None)
            if k is None:
                continue
            g = max(i for i in range(k) if moves[i]["kind"] == 0)
            lines = lib.split("\n")
            block = "\n".join(lines[moves[g]["line"] - 1:moves[k]["line"] - 1])
            tables = [t for t in section_tables(block) if t[0] and t[0][0] == "周次"]
            if not tables:
                continue
            usable_lv = {lv["level"] for lv in lvs if code in lv["products"]}
            for cells in tables[0][1]:
                label, cell = cells[0], " ".join(cells[1:])
                mentioned = {lv["level"] for lv in lvs if any(n in cell for n in [lv["name"], *names.get(lv["exercise"], [])])}
                if weeks_of(label):
                    for w in weeks_of(label):
                        got = {x for r in rows if code in r["products"] and "标准" in r["segments"] and w in r["weeks"] and lid in r["moves"]
                               and not r["condition"] for x in (r["levels"] or []) if x in usable_lv}
                        if got != mentioned:
                            problems.append(f"{where}：{lid} 第 {w} 周正文写的是第 {sorted(mentioned)} 级，训练单是第 {sorted(got)} 级")
                elif label.startswith("下一轮") or label.startswith("再下一轮"):
                    n = 3 if label.startswith("再") else 2
                    for lvl in mentioned:
                        lv = next(x for x in lvs if x["level"] == lvl)
                        if code not in lv["products"] and lv["later"].get(code) != n:
                            problems.append(f"{where}：{lid} 第 {lvl} 级正文写{label}才用，以后里写的是 {lv['later'].get(code)}")
    return problems


def _section_or_empty(text, name):
    try:
        return find_section(text, name)[1]
    except BuildError:
        return ""


def check_checkin(text, where):
    """按周比对打卡设定。健身房稳定期每周照第 4 周组数，主项次数走双进阶。"""
    stable_gym = where.endswith("健身房版（稳定期）")
    checked = []
    problems = []
    try:
        _, prog = find_section(text, "4 周强度递进")
    except BuildError:
        try:
            _, prog = find_section(text, "4 周递进")
        except BuildError:
            return [f"{where}：缺少周次递进表"] if stable_gym else problems
    head, body = table_with(prog, "周次", where)
    col = next((i for i, h in enumerate(head) if h.startswith("组数")), None)
    want = {}
    for cells in body:
        for w in weeks_of(cells[0]):
            want[w] = " | ".join(cells)
    try:
        _, ck = find_section(text, "每周打卡")
    except BuildError:
        return [f"{where}：缺少每周打卡"] if stable_gym else problems
    for lv, title, i, end in sections(ck):
        m = re.match(r"第\s*(\d)\s*周", title)
        if not m:
            continue
        w = int(m.group(1))
        body2 = "\n".join(ck.split("\n")[i:end])
        for h, rws in section_tables(body2):
            if not h or h[0] != "本周设定":
                continue
            if stable_gym:
                checked.append(w)
                training = [r[1] for r in rws if len(r) == 2 and r[0] == "训练"]
                cardio = [r[1] for r in rws if len(r) == 2 and r[0] == "有氧"]
                if (len(training) != 1 or "双进阶" not in training[0] or "未达标不加重" not in training[0]
                        or re.findall(r"(\d+)\s*(组|次|秒)", training[0]) != [("3", "组")]):
                    problems.append(f"{where}：第 {w} 周训练须按稳定期 3 组、双进阶")
                if cardio != ["每次 20 分钟。有高血压或没确认的，未获医生同意前保持每次 15 分钟，坡度不再往上加"]:
                    problems.append(f"{where}：第 {w} 周稳定期有氧时长或限制不符")
            for cells in rws:
                if cells[0] != "训练":
                    continue
                if len(cells) != 2:
                    problems.append(f"{where}：每周打卡第 {w} 周训练栏缺失或多列")
                    continue
                # 这一格写的每个"N 组 / N 次 / N 秒"，都要在对应递进表里出现
                row_text = want.get(4 if stable_gym else w, "")
                for num, unit in re.findall(r"(\d+)\s*(组|次|秒)", cells[1]):
                    if not re.search(rf"(?<!\d){num}\s*{unit}", row_text):
                        problems.append(f"{where}：每周打卡第 {w} 周写 {num} {unit}，递进表第 {w} 周那一行没有")
    if stable_gym and checked != [1, 2, 3, 4]:
        problems.append(f"{where}：稳定期每周打卡要按顺序列全四张设定表")
    return problems


def draft(codes, deriveds):
    """把推出来的清单按训练单的格式打出来（写训练单时对照用）：几份成品一样的合成一行，连续几周一样的合成一个区间。"""
    trim = {None: "", "keep": "必做", "skip": "本周不做", "cut-if-late": "超时按顺序砍(%s)"}
    cells = {}
    for code, derived in zip(codes, deriveds):
        for (w, d), lst in derived.items():
            for e in lst:
                seq = ("循环" if e["block"] == "circuit" else "") + str(e["order"])
                sets = "" if e["sets"] is None else (f"{e['sets']} 轮" if e["block"] == "circuit" else str(e["sets"]))
                reps = "" if not e["reps"] else fmt_reps(e["reps"]).replace("次", " 次").replace("秒", " 秒")
                t = e["trim"]["kind"] if e["trim"] else None
                tt = trim[t] % e["trim"]["n"] if t == "cut-if-late" else trim[t]
                ids = " / ".join(e["ids"]) if e["ids"] else f"（{e['names']}）"
                rest = "" if e["rest"] is None else str(e["rest"])
                body = (ids, sets, reps, "进度" if reps else "", "", rest, "", tt)
                cells.setdefault((d, e["block"] == "circuit", e["order"], seq, body), {}).setdefault(code, []).append(w)
    lines = []
    for (d, _, _, seq, body), by in sorted(cells.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], min(min(v) for v in kv[1].values()))):
        groups = {}
        for code, ws in by.items():
            groups.setdefault(tuple(sorted(ws)), []).append(code)
        for ws, cs in sorted(groups.items()):
            runs, start = [], ws[0]
            for a, b in zip(ws, ws[1:] + (None,)):
                if b != a + 1:
                    runs.append(str(start) if start == a else f"{start}–{a}")
                    start = b
            for run in runs:
                lines.append(f"| {'、'.join(cs)} | 标准 | {run} | {d} | {seq} | " + " | ".join(body) + " |  |  |  |")
    return "\n".join(lines)


def breathing(code, rows, derived):
    """训练单每一行用哪一句呼吸节奏：这一行在正文里那个位置的（D 日循环用循环那里写的）；
    条件变体、减量段的行，用这份成品里同一个动作在同一种块里的。{行号: 原文}"""
    out = {}
    flat = [d for lst in derived.values() for d in lst if d.get("ids") and d.get("breathing")]
    for i, r in enumerate(rows):
        if code not in r["products"]:
            continue
        hit = [d for w in r["weeks"] for d in derived.get((w, r["day"]), [])
               if d["block"] == r["block"] and d["order"] == r["order"] and d.get("breathing") and set(d["ids"] or []) & set(r["moves"])]
        if not hit:
            hit = [d for d in flat if d["block"] == r["block"] and set(d["ids"]) & set(r["moves"])]
        if hit:
            out[i] = hit[0]["breathing"]
    return out


def evidence(code, rows, derived, conditions):
    """训练单每一行（标准段、条件取正文那一边）每一周的出处原文：{行号: {周: [原文…]}}。"""
    out = {}
    for i, r in enumerate(rows):
        if code not in r["products"] or "标准" not in r["segments"]:
            continue
        if r["condition"] and r["condition"]["value"] != conditions[r["condition"]["name"]]["text"]:
            continue
        for w in r["weeks"]:
            hit = [d for d in derived.get((w, r["day"]), []) if d["block"] == r["block"] and d["order"] == r["order"]]
            if hit and hit[0].get("src"):
                out.setdefault(i, {})[str(w)] = [x for x in hit[0]["src"] if x]
    return out


def gym_rotation(entry):
    """同一训练单按处方周排三天。减量的行也只发布该周可练的日子。"""
    reduced = entry["segments"]["减量"]
    schedule = {str(w): list(days) for w, days in enumerate(("ABC", "DAB", "CDA", "BCD"), 1)}
    source = "，".join(f"第 {w} 周 " + "、".join(days) for w, days in schedule.items())
    if reduced["days"] != list("ABCD") or source not in [q["text"] for q in reduced["quotes"]]:
        raise BuildError("健身房减量轮换须逐周对应下一轮原文")
    reduced["daysByWeek"] = schedule
    rows = []
    for r in entry["rows"]:
        if r["segments"] != ["标准", "减量"]:
            raise BuildError("健身房减量须共用标准段的当周训练单")
        rows.append(dict(r, segments=["标准"]))
        weeks = [w for w in r["weeks"] if r["day"] in schedule[str(w)]]
        if weeks:
            selected = dict(r, segments=["减量"], weeks=weeks)
            if "evidence" in r:
                selected["evidence"] = {w: refs for w, refs in r["evidence"].items() if int(w) in weeks}
            rows.append(selected)
    entry["rows"] = rows


def check_alternating(entry):
    """确认标记与年龄、原文方向和节奏相符。动作索引的旧 perSide 含义保持不变。"""
    teen = entry["age"] == "a13"
    for row in entry["rows"]:
        alternating, manual = row.get("alternate"), row.get("manualAlternate")
        if not (alternating or manual):
            continue
        words = " ".join(q["text"] for q in row["quotes"])
        breath = row.get("breathing", "")
        if alternating:
            first = "leftLeg" if teen else "rightLeg"
            start = "右手往头后方、左腿往前" if teen else "慢慢伸直右腿"
            ok = (not manual and row["moves"] == ["dead-bug"] and alternating == {"first": first}
                  and start in words and (teen or "左手" in words) and "换" in words
                  and "伸出去约 2 秒" in breath and ("收回约 2 秒" if teen else "收回来约 2 秒") in breath)
        else:
            ok = (manual is True and row["moves"] == ["shoulder-tap"] and
                  "碰到停一下" in words and "换另一只手" in breath)
        if not ok or row["export"]["ok"]:
            raise BuildError(f"{entry['code']} {row['moves']}：核对交替动作的起侧、做法和节奏")


def balance_advice(entry):
    """从当周平衡表取扶法和次数。独处替代行只有例外原文，先找到同周基础行。"""
    for row in entry["rows"]:
        if row["order"] not in (6, 7, 8, 9) or row["trim"]["kind"] == "skip":
            continue
        move = row["moves"][0]
        alone = row["condition"] and row["condition"]["value"]
        row["balance"] = {}
        for week in row["weeks"]:
            base, = [x for x in entry["rows"] if x["moves"] == [move] and week in x["weeks"]
                     and not (x["condition"] and x["condition"]["value"])]
            posture, title, rest = base["evidence"][str(week)]
            if alone and row["order"] == 6:
                if "每侧多站一次" not in row["note"] or not posture.endswith("每侧 2 次"):
                    raise BuildError("独处前后脚站的次数需要重新核对")
                posture = posture.removesuffix("每侧 2 次") + "每侧 3 次（已含替代的那一次）"
            if alone and row["order"] == 8:
                count = re.search(r"来回 [23] 次$", posture)
                if "保持两只手扶" not in row["note"] or not count:
                    raise BuildError("独处侧向走的扶法和次数需要重新核对")
                posture = "保持两只手扶，" + count.group()
            steps = "" if row["reps"]["unit"] == "seconds" else title.split("（", 1)[1].rstrip("）") + "。"
            row["balance"][str(week)] = steps + posture + "。" + rest + "。"


def data_json(products, version, read_product=None):
    """dist/data/plans.json 和 rules.json 的内容（字符串）。读的一方忽略不认识的字段。"""
    import json
    import exercises
    index = exercises.load()
    codes = {exercises.product_code(p): p["文件名"] for p in products}
    conditions = load_conditions(codes)
    rows, ladders, segs = load(index, codes, conditions)
    rules = load_rules(codes, index)
    groups = exercises.group_titles()
    clean = lambda d: {k: v for k, v in d.items() if k not in ("where", "file", "products")}
    out = {}
    for p in products:
        code = exercises.product_code(p)
        mine = [r for r in rows if code in r["products"]]
        if not mine:
            continue
        ev, br = {}, {}
        if read_product is not None:
            fn = DERIVE[p["场地"] if p["年龄段"] in ("a18", "a40") else p["年龄段"]]
            derived = fn(read_product(p["文件名"]), index, groups, p["文件名"])
            ev = evidence(code, rows, derived, conditions)
            br = breathing(code, rows, derived)
        files = {r["file"] for r in mine}
        lads = {}
        for lv in ladders:
            if lv["file"] in files and any(code in x["products"] for x in ladders
                                           if x["file"] == lv["file"] and x["ladder"] == lv["ladder"]):
                item = clean(lv)
                item["usable"] = code in lv["products"]
                item.pop("ladder")
                lads.setdefault(lv["ladder"], []).append(item)
        prow = []
        for r in mine:
            item = clean(r)
            if rows.index(r) in ev:
                item["evidence"] = ev[rows.index(r)]
            if rows.index(r) in br:
                item["breathing"] = br[rows.index(r)]
            if r["levels"]:
                usable = {lv["level"] for m in r["moves"] for lv in lads.get(m, []) if lv["usable"]}
                item["levels"] = [x for x in r["levels"] if x in usable]
            prow.append(item)
        out[p["文件名"]] = {
            "code": code, "age": p["年龄段"], "venue": p["场地"],
            "segments": {sg["segment"]: {"days": sg["days"], "quotes": sg["quotes"], "note": sg["note"]}
                         for sg in segs if code in sg["products"]},
            "rows": prow, "ladders": lads,
        }
        if p["场地"] == "gym":
            gym_rotation(out[p["文件名"]])
    # 稳定期成品：由同一家族起始期成品的标准段派生（tools/stable.py）
    import stable
    for sp, bp in stable.stable_products(products):
        if bp["文件名"] in out:
            entry = stable.derive_product(out[bp["文件名"]], sp["文件名"])
            entry.pop("_name")
            entry["base"] = bp["文件名"]
            # 和 stable.derive_product 的三种来源保持一致，消费端不得再猜节奏来自哪一周。
            fixed = entry["venue"] in ("gym", "chair")
            entry["sourceWeeks"] = [4 if fixed else i % stable.ROUND_WEEKS + 1 for i in range(stable.CYCLE_WEEKS)]
            out[sp["文件名"]] = entry
    for name, entry in out.items():
        entry.setdefault("phase", "起始")
        catalog = lesson_catalog.for_plan(name, entry)
        if catalog:
            entry["lessonCatalog"] = catalog
        if read_product is not None:
            check_alternating(entry)
            if entry["age"] == "a65":
                balance_advice(entry)
            for row in entry["rows"]:
                if row.get("manualStand") and not all(k in row.get("breathing", "") for k in
                        ("吸气，身体往前倾", "呼气，双腿用力站起来", "站直后照常换一口气", "吸气，慢慢坐下", "第 3 周起")):
                    raise BuildError(f"{name}：坐站起缺呼吸原文")
    # 阶段 9：每份训练成品的《跟练要领卡》（从成品正文读，问题由 check.py 报）
    import training
    if read_product is not None:
        for name, entry in out.items():
            # 稳定期成品的卡按同一家族起始期成品的训练单读（进跟练的动作、同一 ID 的几级都按起始期算）
            cues = training.cues_for(read_product(name), out.get(entry.get("base"), entry), index)
            if cues:
                entry["cues"] = cues
    plans = {"format": "yangxia.plans/1", "version": version, "products": out}
    rjson = {
        "format": "yangxia.rules/1", "version": version,
        "conditions": {k: {kk: vv for kk, vv in v.items() if kk != "where"} for k, v in conditions.items()},
        "progress": [{k: v for k, v in r.items() if k != "where"} for r in rules["progress"]],
        "slowdown": [{k: v for k, v in r.items() if k != "where"} for r in rules["slowdown"]],
    }
    import assess
    rjson.update(assess.data(products))
    rjson.update(stable.data(products))
    import fallrisk
    rjson.update(fallrisk.data())
    import goals
    rjson.update(goals.data(set(goal_families(products))))
    import motions
    rjson.update(motions.rules_data())
    tr = training.data(products)
    if tr:
        rjson["training"], rjson["breathCue"] = tr["training"], tr["breathCue"]
        rjson["assess"]["mastery"] = tr["mastery"]
    if read_product is not None:
        import readiness
        import external_moves
        rjson["readiness"] = readiness.data(out, read_product)
        rjson["externalMoves"] = external_moves.data(out, index, read_product)
    dump = lambda d: json.dumps(d, ensure_ascii=False, indent=1) + "\n"
    return {"plans.json": dump(plans), "rules.json": dump(rjson)}


def goal_families(products):
    """{家族代码: 稳定期成品文件名}：目标只给 18–64 岁的成人稳定期（tools/goals.py）；13–17 岁、65 岁以上的稳定期只有保持。"""
    import exercises
    import stable
    return {exercises.family_code(sp): sp["文件名"] for sp, _ in stable.stable_products(products) if sp["年龄段"] in ("a18", "a40")}


DERIVE = {"bw": derive_adult, "home": derive_adult, "gym": derive_gym, "a13": derive_teen, "a65": derive_senior}


def check_all(products, read_product):
    """check.py 调用：读训练单、规则，逐份成品核对。返回问题列表 [(成品或文件, 说明)]。"""
    import exercises
    index, groups = exercises.load(), exercises.group_titles()
    codes = {exercises.product_code(p): p["文件名"] for p in products}
    try:
        conditions = load_conditions(codes)
        rows, ladders, segs = load(index, codes, conditions)
        rules = load_rules(codes, index)
        registry = load_registry(codes)
    except BuildError as e:
        return [("训练单", str(e))]
    out = []
    planned = {c for r in rows for c in r["products"]}
    for p in products:
        code = exercises.product_code(p)
        if code not in planned:
            continue
        for msg in check_product(p, read_product(p["文件名"]), rows, ladders, segs, conditions, index, groups, rules, registry):
            out.append((p["文件名"], msg))
    import assess
    import stable
    out += assess.check(products, read_product)
    out += stable.check(products, read_product)
    import fallrisk
    out += fallrisk.check(read_product)
    import goals
    try:
        out += goals.check(goal_families(products), read_product)
    except BuildError as e:
        out.append(("目标规则", str(e)))
    # 稳定期成品照起始期正文走：用同一家族的训练单、规则，对稳定期成品的正文再核对一遍（表格推导、原句、阶梯）
    for sp, bp in stable.stable_products(products):
        if exercises.family_code(bp) not in planned:
            continue
        as_base = dict(bp, 文件名=sp["文件名"])
        std_rows = [r for r in rows if "标准" in r["segments"]]          # 稳定段只由标准段派生，减量段不在稳定期成品里
        std_segs = [sg for sg in segs if sg["segment"] == "标准"]
        for msg in check_product(as_base, read_product(sp["文件名"]), std_rows, ladders, std_segs, conditions, index, groups, rules, registry):
            out.append((sp["文件名"], msg))
    for reg in registry:
        if not reg["used"]:
            out.append(("不影响训练单.md", f"{reg['where']} 登记的「{reg['label'] or reg['text']}」在正文里已经找不到了，请删掉这一行"))
    return out


if __name__ == "__main__" and len(__import__("sys").argv) > 1 and __import__("sys").argv[1] == "check":
    from build import DIST, load_products
    probs = check_all(load_products(), lambda n: (DIST / f"{n}.md").read_text(encoding="utf-8"))
    for name, msg in probs:
        print(f"[错误] {name}：{msg}")
    print(f"{len(probs)} 个问题")
    raise SystemExit(1 if probs else 0)

if __name__ == "__main__":
    import sys
    import exercises
    from build import DIST, load_products
    prods = {p["文件名"]: p for p in load_products()}
    codes, ds = [], []
    for name in sys.argv[1:]:
        p = prods[name]
        text = (DIST / f"{name}.md").read_text(encoding="utf-8")
        fn = DERIVE[p["场地"]] if p["年龄段"] in ("a18", "a40") else DERIVE[p["年龄段"]]
        ds.append(fn(text, exercises.load(), exercises.group_titles(), name))
        codes.append(exercises.product_code(p))
    print(draft(codes, ds))
