"""稳定期（v4 阶段 3）：content/rules/稳定期.md、有氧.md 的参数；稳定期成品里由训练单生成的 12 周表；
把起始期标准段的训练单派生成稳定段。

稳定期不新写处方：徒手、居家每 4 周照起始期第 1–4 周的训练单走一轮，12 周 3 轮；新定的只有周期、周期末评估、
回起始期的条件（设计值）。判断逻辑写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import copy
import re

from build import CONTENT, BuildError, md_tables

RULES = CONTENT / "rules"
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")
ROUND_WEEKS = 4
CYCLE_WEEKS = 12

PARAM_COLS = ["参数", "成品", "值", "来源", "解读"]
NEXT_COLS = ["成品", "顺序", "条件", "结论", "下一段", "来源", "解读"]
CARDIO_COLS = ["成品", "阶段", "周", "做法", "时长", "什么时候", "来源", "解读"]
ADD_COLS = ["成品", "加项", "动作", "改什么", "值", "二选一", "要条件", "每次要求", "来源", "解读"]
ADD_KINDS = {"次数上限": "repsMax", "组数": "sets", "照成品做": "follow"}
DERIVED_COLS = ["组合条件", "由什么组成", "解读"]

PARAMS = ("周期周数", "每轮周数", "进稳定期的结论", "直接进入", "找级窗口天数", "回起始期的中断天数", "周期达标训练数", "习惯达标周数",
          "有基础每周力量天数", "有基础俯卧撑级", "有基础俯卧撑次数", "不适按轮", "进稳定期要习惯达标",
          "加项医生同意有效天数", "加项每轮最多")
# "直接进入"每个家族都要显式登记：是 → 下面三项都要有；否 → 三项都不登记（不靠"缺了就是不放开"倒推）
BASE_PARAMS = ("有基础每周力量天数", "有基础俯卧撑级", "有基础俯卧撑次数")
# 可选：登记了才生效（设计值 STABLE_ENTRY_HABITS）
OPTIONAL_PARAMS = ("进稳定期要习惯达标",)
# 加项（65 岁以上，设计值 A65_ADD_ONE）：登记了"加项"表的家族这两项都要有，没有的不登记
ADD_PARAMS = ("加项医生同意有效天数", "加项每轮最多")
# 每周照起始期第 4 周练、不分轮的家族（健身房另有双进阶；65 岁以上，设计值 A65_STABLE_WEEK4）
WEEK4_VENUES = ("gym", "chair")
# 起始期没有单独的有氧处方（13–17 岁每天动够 60 分钟、65 岁以上饭后散步）：有氧.md 不登记，稳定期也不要求
NO_CARDIO_AGES = ("a13", "a65")
# 健身房稳定段：周表定次数的动作（第 4 周 3 组 × 10 次）改成走个人进度，区间 10–12（设计值 GYM_STABLE_PLAN）
GYM_REPS = {"min": 10, "max": 12, "unit": "reps"}
GYM_SETS_QUOTE = {"section": "12 周怎么走", "text": "组数照第 4 周那一行：每个动作 3 组"}
GYM_QUOTES = [{"section": "12 周怎么走", "text": "从起始期第 4 周的重量开始，每个动作 3 组 × 10 次"},
              {"section": "12 周怎么走", "text": "3 组都做到 12 次、最后 2 次有点难但动作不变形，下一次就加一档、回到 10 次"}]
CYCLE_WHEN = {"摔倒或头晕": [{"kind": "fallsOrDizzy"}],
              "训练 < 达标数": [{"kind": "trainingsBelow"}],
              "习惯没达标 且 上一个周期也没达标": [{"kind": "habitsMiss"}, {"kind": "prevMiss"}],
              "习惯没达标": [{"kind": "habitsMiss"}],
              "其余": []}
CYCLE_NEXT = {"起始期减量段": {"phase": "起始", "type": "减量"}, "起始期标准段": {"phase": "起始", "type": "标准"},
              "下一周期（第一轮不升级）": {"phase": "稳定", "hold": True}, "下一周期": {"phase": "稳定"}, "不开": {"phase": "不开"}}
CARDIO_MODES = ("稳态", "间歇")
CARDIO_WHEN = {"": "always", "自查过了": "selfCheckPassed", "自查没过": "selfCheckFailed", "高血压没问过医生": "hypertensionNoDoctor",
               "重度肥胖没问过医生": "severeObeseNoDoctor"}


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
    out = {"params": [], "next": [], "cardio": [], "derived": [], "addOns": []}
    f = RULES / "稳定期.md"
    if not f.exists():
        raise BuildError("缺少稳定期.md")
    for head, rs in md_tables(f):
        if any(set(r) != set(head) for r in rs):
            raise BuildError(f"稳定期.md 的「{head[0]}」表格缺列")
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
                fams = _codes(r["成品"], codes, where)
                if not r["顺序"].isdigit() or r["条件"] not in CYCLE_WHEN or r["下一段"] not in CYCLE_NEXT:
                    raise BuildError(f"{where}：顺序写数字；条件只能是 {' / '.join(CYCLE_WHEN)}；下一段只能是 {' / '.join(CYCLE_NEXT)}")
                q = _quotes(r["来源"])
                if not q:
                    raise BuildError(f"{where}：来源要写稳定期成品里的原句")
                out["next"].append({"products": fams, "order": int(r["顺序"]), "when": copy.deepcopy(CYCLE_WHEN[r["条件"]]), "result": r["结论"],
                                    "next": CYCLE_NEXT[r["下一段"]].copy(), "quotes": q, "note": r["解读"], "where": where})
        elif head == ADD_COLS:
            for i, r in enumerate(rs, 1):
                where = f"稳定期.md 加项第 {i} 行"
                if not re.fullmatch(r"[a-z][a-z0-9]*", r["加项"]) or r["改什么"] not in ADD_KINDS:
                    raise BuildError(f"{where}：加项写小写英文 ID；改什么只能是 {' / '.join(ADD_KINDS)}")
                if ADD_KINDS[r["改什么"]] != "follow" and not r["值"].isdigit():
                    raise BuildError(f"{where}：次数上限、组数的值要写数字")
                q = _quotes(r["来源"])
                if not q:
                    raise BuildError(f"{where}：来源要写原句（起始期《下一轮的方向》和《稳定期说明》各一句）")
                item = {"products": _codes(r["成品"], codes, where), "id": r["加项"], "move": r["动作"], "kind": ADD_KINDS[r["改什么"]],
                        "quotes": q, "note": r["解读"], "where": where}
                if r["值"].isdigit():
                    item["number"] = int(r["值"])
                if r["二选一"]:
                    item["group"] = r["二选一"]
                if r["要条件"]:
                    m = re.fullmatch(r"(.+)=(是|否)", r["要条件"])
                    if not m:
                        raise BuildError(f"{where}：要条件写成 条件=是 / 条件=否")
                    item["requires"] = {"name": m.group(1), "value": m.group(2) == "是"}
                if r["每次要求"]:
                    if not any(r["每次要求"] in quote["text"] for quote in q):
                        raise BuildError(f"{where}：每次要求要引用原句")
                    item["requiresEachTime"] = r["每次要求"]
                if item["id"] == "step" and (
                    item.get("requires") != {"name": "家里没有别人", "value": False}
                    or item.get("requiresEachTime") != "每次都有家人在旁边"
                ):
                    raise BuildError(f"{where}：上下台阶同时要求家里有人、每次都有家人在旁边")
                out["addOns"].append(item)
    f = RULES / "有氧.md"
    if f.exists():
        for head, rs in md_tables(f):
            if any(set(r) != set(head) for r in rs):
                raise BuildError(f"有氧.md 的「{head[0]}」表格缺列")
            if head == CARDIO_COLS:
                for i, r in enumerate(rs, 1):
                    where = f"有氧.md 第 {i} 行"
                    if r["做法"] not in CARDIO_MODES or r["什么时候"] not in CARDIO_WHEN or r["阶段"] not in ("", "起始", "稳定"):
                        raise BuildError(f"{where}：做法写 稳态 / 间歇；阶段写 起始 / 稳定 或空着；什么时候只能是 {' / '.join(k or '（空）' for k in CARDIO_WHEN)}")
                    q = _quotes(r["来源"])
                    if not q:
                        raise BuildError(f"{where}：来源要写原句")
                    item = {"products": _codes(r["成品"], codes, where), "weeks": _weeks(r["周"], where),
                            "mode": r["做法"], "when": CARDIO_WHEN[r["什么时候"]], "quotes": q, "note": r["解读"], "where": where}
                    if r["阶段"]:
                        item["phase"] = r["阶段"]
                    if r["时长"]:
                        item["duration"] = r["时长"]
                    out["cardio"].append(item)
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
    return rows, rules, conditions, {e["id"]: e["short"] for e in index}


def _sets_summary(rows, week, conditions, names, catalog):
    """周表列正文逐组动作的例外。替换和循环另有规则，避免把替换项列成加练。"""
    by_sets = {}
    for row in rows:
        cond = row["condition"]
        if week not in row["weeks"] or (cond and cond["value"] != conditions[cond["name"]]["text"]):
            continue
        day = row["day"]
        prefix = f"“{catalog[day]['title']}”的" if catalog else day + " 日"
        label = prefix + "或".join(names.get(m, m).strip("（）") for m in row["moves"])
        by_sets.setdefault(row["sets"], []).append(label)
    usual = max(by_sets, key=lambda n: len(by_sets[n]))
    notes = [f"通常 {usual} 组"]
    notes.extend(f"{'、'.join(by_sets[n])} {n} 组" for n in sorted(by_sets) if n != usual)
    return "，".join(notes)


def round_week(week):
    """稳定期第几周 → (第几轮, 这一轮的第几周)。"""
    return (week - 1) // ROUND_WEEKS + 1, (week - 1) % ROUND_WEEKS + 1


def plan_table(product):
    """稳定期成品的 12 周表（Markdown 行）：组数、节奏、难度级、有氧，都从训练单和规则参数来。"""
    import exercises
    from build import load_products
    products = load_products()
    fam = exercises.family_code(product)
    rows, rules, conditions, names = _plan_context(products)
    st = load(_family_codes(products))
    _policy(st, stable_products(products), conditions)
    mine = [r for r in rows if fam in r["products"] and "标准" in r["segments"] and r["block"] == "sets"
            and r["sets"]]
    if not mine:
        raise BuildError(f"{product['文件名']}：训练单里没有 {fam} 标准段的行，生成不了 12 周表")
    if product["场地"] == "gym":
        return _gym_table(product, fam, mine, st)
    if product["场地"] == "chair":
        return _week4_table(product, fam, mine)
    import lesson_catalog
    catalog = lesson_catalog.for_product(product["文件名"], product["年龄段"], product["场地"], "稳定")
    prog = {r["rule"]: r["value"] for r in rules["progress"] if fam in r["products"]}
    direct = next((x["value"] for x in st["params"] if x["name"] == "直接进入" and fam in x["products"]), "是")
    who = "找级只给两种人（见下）" if direct == "是" else "找级只给断了四周以上回来的人（见下）"
    cardio_col = product["年龄段"] not in NO_CARDIO_AGES
    out = (["| 周 | 这一轮的第几周 | 力量组数 | 节奏 | 难度级 | 有氧 |", "|---|---|---|---|---|---|"] if cardio_col
           else ["| 周 | 这一轮的第几周 | 力量组数 | 节奏 | 难度级 |", "|---|---|---|---|---|"])
    out[:0] = ["组数只看当天选中的逐组动作。选做、替换、循环和减量照对应说明。", ""]
    for w in range(1, CYCLE_WEEKS + 1):
        rnd, k = round_week(w)
        volume = _sets_summary(mine, k, conditions, names, catalog)
        slow = [s for s in rules["slowdown"] if fam in s["products"] and s["moves"] is None and k in s["weeks"]]
        some = [s for s in rules["slowdown"] if fam in s["products"] and s["moves"] is not None and k in s["weeks"]]
        tempo = (f"下放放慢到 {slow[0]['down']} 秒" if slow else f"有下放的动作放慢到 {some[0]['down']} 秒" if some else "正常速度")
        find, up, win = prog.get("找级周"), prog.get("升级周"), prog.get("下一轮升级窗口")
        if win and win["min"] <= k <= win["max"]:
            level = ("从起始期升上来的：上一轮达标的动作可以升一级（每周最多一个）；直接开始的人第 1 轮不升" if rnd == 1
                     else "上一轮达标的动作可以升一级（每周最多一个）") + f"；{who}；上一周期习惯没达标的，这个周期第 1 轮不升"
        elif find and find["min"] <= k <= find["max"]:
            level = f"接着用上一轮的；{who}"
        elif up and up["min"] <= k <= up["max"]:
            level = "达标的动作升一级" + ("（上一周期习惯未达标的，本轮不升）" if rnd == 1 else "")
        else:
            level = "不动"
        if not cardio_col:
            out.append(f"| 第 {w} 周 | 第 {rnd} 轮 · 第 {k} 周 | {volume} | {tempo} | {level} |")
            continue
        modes = cardio_rows(st, fam, "稳定", k)
        if any(c["mode"] == "间歇" for c in modes):
            cardio = "自查通过才做间歇。有高血压或 BMI ≥ 37.5 还需医生同意，否则继续稳态"
        elif modes:
            cardio = "稳态"
        else:
            cardio = "照第七章"
        out.append(f"| 第 {w} 周 | 第 {rnd} 轮 · 第 {k} 周 | {volume} | {tempo} | {level} | {cardio} |")
    return out


def cardio_rows(st, fam, phase, week):
    """这一阶段、这一轮第 week 周的有氧行（阶段空着的两个阶段都用）。"""
    return [c for c in st["cardio"] if fam in c["products"] and week in c["weeks"] and c.get("phase", phase) == phase]


def _gym_table(product, fam, mine, st):
    """健身房稳定期的表：不分轮，每周一样（第 4 周的组数，主项双进阶）。"""
    sets = [r["sets"] for r in mine if 4 in r["weeks"]]
    if len(set(sets)) != 1:
        raise BuildError(f"{product['文件名']}：第 4 周组数不统一，需在周表列出动作例外")
    n = sets[0]
    fixed = sorted({r["moves"][0] for r in mine if 4 in r["weeks"] and r.get("reps_from") == "week"})
    if not fixed:
        raise BuildError(f"{product['文件名']}：训练单第 4 周没有周表定次数的动作，生成不了双进阶的表")
    normal = [c for c in cardio_rows(st, fam, "稳定", 1) if c["when"] == "always"]
    hyper = [c for c in cardio_rows(st, fam, "稳定", 1) if c["when"] == "hypertensionNoDoctor"]
    cardio = (normal[0].get("duration") or "照第五章") + (f"（有高血压没问过医生：{hyper[0]['duration']}）" if hyper and hyper[0].get("duration") else "")
    return ["| 周 | 力量（每个动作） | 次数和重量 | 有氧 |", "|---|---|---|---|",
            f"| 第 1–12 周（每周一样） | {n} 组（照第 4 周） | 主项 {GYM_REPS['min']}–{GYM_REPS['max']} 次，双进阶：每次尽量多做 1 下，3 组都做到 {GYM_REPS['max']} 次就加一档、回到 {GYM_REPS['min']} 次；"
            f"提踵、平板支撑、死虫式、面拉、农夫行走照动作库 | {cardio} |"]


def _week4_table(product, fam, mine):
    """65 岁以上稳定期的表（设计值 A65_STABLE_WEEK4）：不分轮，每周照第 4 周；扶法照训练单第 4 周那一列。"""
    sets = [r["sets"] for r in mine if 4 in r["weeks"]]
    if not sets:
        raise BuildError(f"{product['文件名']}：训练单第 4 周没有力量动作的行，生成不了每周照第 4 周的表")
    if len(set(sets)) != 1:
        raise BuildError(f"{product['文件名']}：第 4 周组数不统一，需在周表列出动作例外")
    n = sets[0]
    return ["| 周 | 力量（每个动作） | 节奏 | 平衡（全程扶着，不松手） |", "|---|---|---|---|",
            f"| 第 1–12 周（每周一样） | {n} 组（照第 4 周） | 照第 4 周（坐站起坐下数 3 秒、踮脚放下数 3 秒） | 照第五章训练单第 4 周那一列的扶法 |"]


def derive_product(base, stable_name):
    """起始期成品在 plans.json 里的条目 → 同一家族稳定期成品的条目：标准段第 1–4 周的行照抄到第 1–4、5–8、9–12 周，
    "级"列原样照抄（第 2 轮起放开哪些级由轮次逻辑和阶梯表的"以后"决定）。"""
    if base["venue"] == "gym":
        return _derive_gym(base, stable_name)
    if base["venue"] == "chair":
        return _derive_week4(base, stable_name)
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


def _derive_week4(base, stable_name):
    """65 岁以上（设计值 A65_STABLE_WEEK4）：标准段第 4 周的行照抄到第 1–12 周，出处、条件变体、取舍都照第 4 周；不加新处方。"""
    rows = []
    for r in base["rows"]:
        if "标准" not in r["segments"] or 4 not in r["weeks"]:
            continue
        x = copy.deepcopy(r)
        x["segments"] = ["稳定"]
        x["weeks"] = list(range(1, CYCLE_WEEKS + 1))
        if "evidence" in x:
            x["evidence"] = {str(w): list((r.get("evidence") or {}).get("4", [])) for w in range(1, CYCLE_WEEKS + 1)}
        rows.append(x)
    std = base["segments"]["标准"]
    return {"code": base["code"], "age": base["age"], "venue": base["venue"], "phase": "稳定", "base": None,
            "segments": {"稳定": {"days": std["days"], "quotes": std["quotes"],
                                  "note": "65 岁以上稳定期：每周照起始期标准段第 4 周练，不分轮；医生同意后一轮加一项（加项表，训练单不动）"}},
            "rows": rows, "ladders": copy.deepcopy(base["ladders"]), "_name": stable_name}


def _derive_gym(base, stable_name):
    """健身房（设计值 GYM_STABLE_PLAN）：标准段第 4 周的行照抄到第 1–12 周；周表定次数的动作改成走个人进度、10–12 次，
    出处换成《稳定期说明》里双进阶的原话（起始期"下一轮的方向"）；其余（休息、取舍、轮换、条件变体）不变。"""
    rows = []
    for r in base["rows"]:
        if "标准" not in r["segments"] or 4 not in r["weeks"]:
            continue
        x = copy.deepcopy(r)
        x["segments"] = ["稳定"]
        x["weeks"] = list(range(1, CYCLE_WEEKS + 1))
        # 第 4 周表里那一句（"第 4 周 | 3 组 × 10 次，保持重量"）换成《稳定期说明》的"组数照第 4 周那一行"；动作那一句（"A1 深蹲（90″）"）留着
        ev = [GYM_SETS_QUOTE["text"]] + [t for t in (r.get("evidence") or {}).get("4", []) if "第 4 周" not in t]
        if r.get("reps_from") == "week" and r["reps"] and r["reps"]["unit"] == "reps":
            if r["reps"]["min"] != GYM_REPS["min"] or r["reps"]["max"] != GYM_REPS["min"]:
                raise BuildError(f"{stable_name}：第 4 周「{r['moves'][0]}」不是 3 组 × {GYM_REPS['min']} 次，和双进阶的起点对不上")
            x["reps"] = dict(GYM_REPS)
            x["reps_from"] = "progress"
            x["double"] = True        # 双进阶只给这些行（原文的例外：提踵、平板支撑、死虫式、面拉、农夫行走照旧）
            ev = ev + [q["text"] for q in GYM_QUOTES]
        if "evidence" in x:
            x["evidence"] = {str(w): ev for w in range(1, CYCLE_WEEKS + 1)}
        if not x["export"]["ok"] and "有氧" in x["export"]["reason"]:
            x["export"] = {"ok": False, "reason": "有氧每次多久见《稳定期说明》（有高血压没问过医生的保持第 2 周）"}
        rows.append(x)
    std = base["segments"]["标准"]
    return {"code": base["code"], "age": base["age"], "venue": base["venue"], "phase": "稳定", "base": None,
            "segments": {"稳定": {"days": std["days"], "quotes": std["quotes"],
                                  "note": "健身房稳定期：每周照起始期标准段第 4 周练，主项次数走双进阶（10–12），不分轮"}},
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


# 对应《下一个周期怎么走》。第 0 条只给椅子辅助版，其余各版共用。
CYCLE_ROUTES = (
    ("摔倒或头晕", "先看医生", "不开"),
    ("训练 < 达标数", "训练没达标", "起始期减量段"),
    ("习惯没达标 且 上一个周期也没达标", "连续两个周期没达标", "起始期标准段"),
    ("习惯没达标", "习惯没达标", "下一周期（第一轮不升级）"),
    ("其余", "达标", "下一周期"),
)


def _cycle_routes(st, fam, senior):
    # 训练总数和达标周数的依据各在本项引文中，不能误用同一条设计值里的周期周数。
    for name in ("周期达标训练数", "习惯达标周数"):
        params = [r for r in st["params"] if r.get("name") == name and fam in r.get("products", [])]
        if len(params) != 1:
            raise BuildError(f"稳定期.md：{fam} 的「{name}」应有且只有一行")
        param = params[0]
        values = [q["text"] for q in param.get("quotes", []) if q["section"] == "周期末评估"]
        if senior and name == "习惯达标周数":
            matches = re.fullmatch(r"散步 (\d+)、放松 (\d+)", param.get("value", ""))
            if not matches or "number" in param or values != [f"≥ {v} 周为达标" for v in matches.groups()]:
                raise BuildError("稳定期.md：65 岁以上的散步、放松达标周数和周期末评估不符")
        else:
            n = param.get("number")
            unit = "周" if name == "习惯达标周数" else ""
            if type(n) is not int or n <= 0 or str(n) != param.get("value") or values != [f"≥ {n} {unit}为达标"]:
                raise BuildError(f"稳定期.md：{fam} 的「{name}」和周期末评估不符")
    rows = [r for r in st["next"] if fam in r["products"]]
    orders = [r.get("order") for r in rows]
    if any(type(n) is not int for n in orders) or sorted(orders) != list(range(0 if senior else 1, len(CYCLE_ROUTES))):
        if senior and 0 not in orders:
            raise BuildError(f"稳定期.md 下一周期 {fam}：65 岁以上要有第 0 行「摔倒或头晕 → 先看医生 → 不开」")
        if not senior and 0 in orders:
            raise BuildError(f"稳定期.md 下一周期 {fam}：「摔倒或头晕」只给 65 岁以上，下一段写「不开」")
        raise BuildError(f"稳定期.md 下一周期 {fam} 要按这个顺序：训练没达标 → 连续两个周期习惯没达标 → 习惯没达标 → 其余")
    for row in rows:
        condition, result, target = CYCLE_ROUTES[row["order"]]
        dest = row.get("next")
        if (row.get("when") != CYCLE_WHEN[condition] or row.get("result") != result
                or dest != CYCLE_NEXT[target] or ("hold" in dest and dest["hold"] is not True)):
            raise BuildError(f"稳定期.md 下一周期 {fam} 第 {row['order']} 行应为「{condition} → {result} → {target}」")


def _cardio_week(venue, phase, week):
    """按《4 周强度递进》《安全须知》和健身房稳定期《有氧》逐周核对适用的条件和原文时长。"""
    if venue == "gym":
        minutes = 20 if phase == "稳定" else (10, 15, 15, 20)[week - 1]
        expected = {"always": ("稳态", f"每次 {minutes} 分钟")}
        if phase == "稳定" or week >= 3:
            expected["hypertensionNoDoctor"] = ("稳态", "每次 15 分钟，坡度不再往上加")
        return expected
    if week < 3:
        return {"always": ("稳态", None)}
    return {"selfCheckPassed": ("间歇", None), "selfCheckFailed": ("稳态", "20 分钟"),
            "hypertensionNoDoctor": ("稳态", None), "severeObeseNoDoctor": ("稳态", None)}


def _policy(st, pairs, conditions):
    """在写入规则和独立校验时都拒绝条件缺失、互相冲突或去向错误的规则。"""
    import exercises
    if not isinstance(st, dict) or not all(isinstance(st.get(k), list) for k in ("params", "next", "cardio", "derived", "addOns")):
        raise BuildError("稳定期.md 或有氧.md 缺少必填规则表")
    families = {exercises.family_code(p): p for p, _ in pairs}
    for row in st["next"] + st["cardio"]:
        if not isinstance(row, dict) or "where" not in row or "note" not in row:
            raise BuildError("稳定期.md 或有氧.md 的行缺字段")
        codes = row.get("products")
        if (not isinstance(codes, list) or not codes or any(not isinstance(c, str) for c in codes)
                or len(set(codes)) != len(codes) or not set(codes) <= families.keys()
                or not row.get("quotes")):
            raise BuildError(f"{row['where']}：成品范围为空、重复、不适用，或缺少成品原句")
    for row in st["cardio"]:
        weeks = row.get("weeks")
        if (not isinstance(weeks, list) or not weeks or row.get("when") not in CARDIO_WHEN.values()
                or any(type(i) is not int or i not in range(1, ROUND_WEEKS + 1) for i in weeks)
                or len(weeks) != len(set(weeks)) or row.get("phase", "起始") not in ("起始", "稳定")):
            raise BuildError(f"{row['where']}：阶段或周次不符")
    for fam, p in families.items():
        _cycle_routes(st, fam, p["年龄段"] == "a65")
        if p["年龄段"] in NO_CARDIO_AGES:
            if any(fam in c["products"] for c in st["cardio"]):
                raise BuildError(f"有氧.md：{fam} 的起始期没有单独的有氧处方，不登记有氧行")
            continue
        for phase in ("起始", "稳定"):
            for week in range(1, ROUND_WEEKS + 1):
                rows = cardio_rows(st, fam, phase, week)
                where = f"有氧.md {fam} {phase}期第 {week} 周"
                if not rows:
                    raise BuildError(f"有氧.md 没有 {fam} {phase}期第 {week} 周的做法")
                if any(c.get("mode") == "间歇" and c.get("when") != "selfCheckPassed" for c in rows):
                    raise BuildError(f"{where}的间歇要写「自查过了」才做")
                by_condition = {c.get("when"): (c.get("mode"), c.get("duration")) for c in rows}
                if len(by_condition) != len(rows):
                    raise BuildError(f"{where}同一个条件写了两行")
                expected = _cardio_week(p["场地"], phase, week)
                if by_condition.keys() - expected.keys():
                    raise BuildError(f"{where}多出不适用的有氧条件")
                for label, key in CARDIO_WHEN.items():
                    if key in expected and by_condition.get(key) != expected[key]:
                        mode, duration = expected[key]
                        raise BuildError(f"{where}要写明「{label or '平时'}」时做{mode}，时长为{duration or '空'}")
    # 医生同意是单独一项。两种限制都要按“有该条件 且 没问过医生”判定。
    guards = {"高血压没问过医生": "高血压", "重度肥胖没问过医生": "重度肥胖"}
    if (len(st["derived"]) != len(guards)
            or any(not isinstance(d, dict) or not isinstance(d.get("name"), str) for d in st["derived"])
            or {d["name"] for d in st["derived"]} != set(guards)):
        raise BuildError("有氧.md 组合条件表要有「高血压没问过医生」「重度肥胖没问过医生」各一行")
    for d in st["derived"]:
        condition = guards[d["name"]]
        parts = d.get("all")
        if (not isinstance(parts, list) or len(parts) != 2
                or any(not isinstance(x, dict) or type(x.get("value")) is not bool or not isinstance(x.get("name"), str) for x in parts)
                or {x.get("name"): x["value"] for x in parts} != {condition: True, "有氧问过医生": False}):
            raise BuildError(f"{d['where']}：「{d['name']}」只能由{condition}=是、有氧问过医生=否组成")
    for name in (*guards.values(), "有氧问过医生"):
        condition = conditions.get(name, {})
        required = {fam for fam, p in families.items() if p["年龄段"] not in NO_CARDIO_AGES
                    and (name != "重度肥胖" or p["场地"] != "gym")}
        doctor = name == "有氧问过医生"
        default = not doctor
        if (condition.get("default") is not default or condition.get("text") is not doctor
                or set(condition.get("products", [])) != required):
            raise BuildError(f"条件.md：「{name}」缺失、成品范围或没确认时的做法不符")


def check(products, read_product, st=None):
    """稳定期规则和成品的核对，返回 [(成品或文件, 说明)]。st 给了就用它（自检时传改坏的规则）。"""
    import exercises
    import plans
    out = []
    fams = _family_codes(products)
    try:
        st = load(fams) if st is None else st
        pairs = stable_products(products)
    except BuildError as e:
        return [("稳定期规则", str(e))]
    design = plans.load_design_ids()
    try:
        _, prules, conditions, _ = _plan_context(products)
        _policy(st, pairs, conditions)
    except BuildError as e:
        return [("稳定期规则", str(e))]
    for r in st["params"] + st["next"] + st["cardio"]:
        ids = DESIGN_ID.findall(r["note"])
        for i in ids:
            if i not in design:
                out.append(("稳定期规则", f"{r['where']}：{i} 没有登记在 设计值.md"))
        if "number" in r:
            texts = [q["text"] for q in r["quotes"]] + [design[i] for i in ids if i in design]
            if not any(re.search(rf"(?<!\d){r['number']}(?!\d)", t) for t in texts):
                out.append(("稳定期规则", f"{r['where']}：值 {r['number']} 在原句和设计值的取值里都找不到"))
    for sp, bp in pairs:
        fam = exercises.family_code(sp)
        name = sp["文件名"]
        text = read_product(name)
        # 稳定期参数、下一周期：原句在稳定期成品里；每个参数都要有；周期和每轮的周数和这里的常数一致
        for r in st["params"]:
            if fam in r["products"]:
                out += [(name, m) for m in _in_text(r["quotes"], text, r["where"])]
        val = {x["name"]: x for x in st["params"] if fam in x["products"]}
        direct = val.get("直接进入", {}).get("value")
        if direct not in ("是", "否"):
            out.append((name, f"稳定期.md：{fam} 要登记「直接进入」，值写 是 / 否"))
        ladder = any(r["rule"] == "找级周" and fam in r["products"] for r in prules["progress"])
        for want in PARAMS:
            if want in OPTIONAL_PARAMS or want == "直接进入":
                continue
            has = any(x["name"] == want and fam in x["products"] for x in st["params"])
            adds = any(fam in a["products"] for a in st["addOns"])
            need = ((direct == "是") if want in BASE_PARAMS else ladder if want == "找级窗口天数" else adds if want in ADD_PARAMS else True)
            if need and not has:
                out.append((name, f"稳定期.md 没有 {fam} 的「{want}」"))
            if has and not need:
                why = ("直接进入写的是否" if want in BASE_PARAMS else "没有难度阶梯（进度.md 没有找级周）" if want == "找级窗口天数"
                       else "没有登记加项")
                out.append((name, f"稳定期.md：{fam} {why}，不登记「{want}」"))
        if val.get("周期周数", {}).get("number") != CYCLE_WEEKS or val.get("每轮周数", {}).get("number") != ROUND_WEEKS:
            out.append((name, f"稳定期.md：周期周数要是 {CYCLE_WEEKS}、每轮周数要是 {ROUND_WEEKS}（12 周表和派生的稳定段按它生成）"))
        mine_next = [r for r in st["next"] if fam in r["products"]]
        for r in mine_next:
            out += [(name, m) for m in _in_text(r["quotes"], text, r["where"])]
        # 加项：原句在稳定期成品里（《下一轮的方向》在起始期成品里）；动作在这个家族的训练单里；二选一的一组至少两项；要条件的条件在条件.md
        base_text = read_product(bp["文件名"])
        for a in [a for a in st["addOns"] if fam in a["products"]]:
            for q in a["quotes"]:
                src = base_text if q["section"].startswith("下一轮的方向") else text
                out += [(name, m) for m in _in_text([q], src, a["where"])]
            if "number" in a and not any(re.search(rf"(?<!\d){a['number']}(?!\d)", q["text"]) for q in a["quotes"]):
                out.append((name, f"{a['where']}：值 {a['number']} 在原句里找不到"))
        groups = {}
        for a in [a for a in st["addOns"] if fam in a["products"]]:
            if a.get("group"):
                groups.setdefault(a["group"], []).append(a["id"])
        for g, ids in groups.items():
            if len(ids) < 2:
                out.append((name, f"稳定期.md 加项：二选一的「{g}」只有一项"))
        # 有氧原句按登记者指定的阶段核对。
        for c in [c for c in st["cardio"] if fam in c["products"]]:
            for nm in {"起始": [bp["文件名"]], "稳定": [name]}.get(c.get("phase"), [name, bp["文件名"]]):
                out += [(nm, m) for m in _in_text(c["quotes"], read_product(nm), c["where"])]
        # 稳定期成品：照起始期正文走——起始期成品的每一章（除了"下一轮的方向"和只在起始期的《培训期》）都要原样在里面
        base_secs = {t: (i, e) for lv, t, i, e in plans.sections(read_product(bp["文件名"])) if lv == 2}
        stab_secs = {t for lv, t, i, e in plans.sections(text) if lv == 2}
        for t in base_secs:
            if t.startswith("下一轮的方向") or t.startswith("附：依据版本") or t.startswith("培训期"):
                continue
            if t not in stab_secs:
                out.append((name, f"稳定期成品要照起始期正文走，少了起始期的《{t}》一章"))
        if "<!-- 训练单" in text:
            out.append((name, "12 周表的标记没有被替换"))
        # 健身房：双进阶的起点和上限（10、12）要出自起始期"下一轮的方向"的原句；派生成双进阶的只能是周表定次数的那些行
        if sp["场地"] == "gym":
            try:
                _, nxt = plans.find_section(read_product(bp["文件名"]), "下一轮的方向", f"{bp['文件名']}：")
            except BuildError as e:
                out.append((name, str(e)))
                nxt = ""
            for want in (f"3 组 × {GYM_REPS['min']} 次", f"都做到 {GYM_REPS['max']} 次", f"回到 {GYM_REPS['min']} 次"):
                if nxt and plans.norm(want) not in plans.norm(nxt):
                    out.append((name, f"双进阶的「{want}」在起始期《下一轮的方向》里找不到：派生的次数区间没有原文出处"))
    for a in st["addOns"]:
        if a.get("requires") and a["requires"]["name"] not in conditions:
            out.append(("稳定期规则", f"{a['where']}：要条件「{a['requires']['name']}」不在 条件.md 里"))
    return out


def data(products):
    """放进 rules.json 的 stable、cardio、derivedConditions。"""
    import plans
    codes = _family_codes(products)
    st = load(codes)
    _policy(st, stable_products(products), plans.load_conditions(codes))
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    return {
        "stable": {"cycleWeeks": CYCLE_WEEKS, "roundWeeks": ROUND_WEEKS, "params": clean(st["params"]),
                   "nextCycle": clean(sorted(st["next"], key=lambda r: r["order"])), "addOns": clean(st["addOns"])},
        "cardio": clean(st["cardio"]),
        "derivedConditions": clean(st["derived"]),
    }
