"""培训期（v4 阶段 9）：规则层 content/rules/培训期.md、成品里的《培训期：第 1 周怎么练》一章、动作库末尾的《跟练要领卡》。

- load()：读规则表，检查写法；
- needed(entry)：一份成品（plans.json 的一项）进跟练的动作 ID，和要写"难度级怎么摆"的级；
- read_cues(text, entry, index)：从一份成品正文读《跟练要领卡》，返回 ({动作 ID: 卡}, 问题列表)；
- check(products, read_product, st=None, plans_data=None)：规则、原句、要领卡、上屏红线、正文的课程上的提醒和规则表逐条一致；
- read_reminders(text)：从一份成品正文读"课程上的提醒"（"- 什么时候：原文"）；
- data(products)：rules.json 的 "training"（含课程上的提醒：byProduct[家族].explain.reminders、breathing.reminders）、
  "breathCue" 和 "assess" 里的 "mastery"；
  cues_for(text, entry, index)：plans.json 每份成品的 "cues"。

判断逻辑（谁有培训期、重复第 1 周、掌握评估的结论、怎么拆课、呼吸提示的下限）写在主仓库课程核心库，
这里只放参数和出处。上屏文字（要领卡、呼吸练习、课程上的提醒、自查项、呼吸节奏）按字幕和画面的红线核对，不用否定语境白名单。
只用 Python 标准库。
"""
import re

from build import CONTENT, DIST, BuildError, md_tables
import equipment

PATH = CONTENT / "rules" / "培训期.md"
CHAPTER = "培训期：第 1 周怎么练"         # 成品里的章名（不编章号）
CUE_SECTION = "跟练要领卡"                  # 动作库末尾的小节
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")

WHO_COLS = ["规则", "成品", "结论", "来源", "解读"]
PARAM_COLS = ["参数", "成品", "值", "来源", "解读"]
BREATH_COLS = ["成品", "原文", "吸", "呼", "次数", "姿势", "解读"]
CUE_RULE_COLS = ["时候", "成品", "breathLead", "breathAfter", "来源", "解读"]
SPEECH_COLS = ["报数规则", "成品", "取值", "来源", "解读"]
FLOOR_COLS = ["给谁", "成品", "范围", "下限", "来源", "解读"]
ITEM_COLS = ["自查项", "成品", "必做", "原文", "解读"]
REMINDER_COLS = ["提醒", "成品", "什么时候", "原文", "来源", "解读"]

CUE_HEAD = ["动作", "做法", "要点", "常见错误", "发力"]
LEVEL_HEAD = ["动作", "难度级", "做法"]
CUE_KEYS = {"做法": "how", "要点": "points", "常见错误": "errors", "发力": "force"}
CELL_MAX, CARD_MAX, CELL_MIN = 60, 150, 4      # 设计值 CUE_LEN

# 谁有培训期：规则 ID 固定，主仓库逐条实现；按 ORDER 的顺序判定，先命中的算
WHO = {"firstInFamily": "required", "seniorNewSegment": "required", "unfinished": "required",
       "choose": "choose", "none": "none"}
ORDER = ["none", "firstInFamily", "seniorNewSegment", "unfinished", "choose"]
RESULT = {"一定有": "required", "本人选": "choose", "没有": "none"}
SENIOR_ONLY = ("seniorNewSegment",)
ALL_FAMS = ("firstInFamily", "none")       # 其余两条（unfinished、choose）不登记 65 岁以上

# 参数：名字 → (数据里的键, 类型, 允许的值)；类型 int / bool / enum / text。enum 的值对应发布的取值
AFTER_MAX = {"next": 2, "keep": ["breathing", "cue", "explain"], "assess": False}
PARAMS = {
    "培训周": ("week", "int", None),
    "判定时机": ("decideAt", "enum", {"一段开始之前": "segmentStart"}),
    "没问没记": ("chooseDefault", "enum", {"按不要": "none"}),
    "没有课程的日子": ("plainDay", "enum", {"不做呼吸练习和讲解": "plain"}),
    "最多重复次数": ("maxRepeats", "int", None),
    "没做评估": ("missingAssessment", "enum", {"没掌握": "notMastered"}),
    "重复周照": ("repeatWeek", "enum", {"第 1 周": "week1"}),
    "重复周算进段末统计": ("countRepeats", "bool", None),
    "用完次数以后": ("afterMax", "enum", {"进第 2 周、保留培训期提示": AFTER_MAX}),
    "有不适的那一周": ("symptomWeek", "enum", {"不往第 2 周走、算进重复次数": {"advance": False, "countsAsRepeat": True}}),
    "建议找谁": ("refer", "text", None),
    "专项热身": ("warmupSet", "enum", {"照原文": "asWritten"}),
    "讲解每秒字数": ("charsPerSecond", "int", None),
    "课程最长分钟": ("split.maxMinutes", "int", None),
    "拆分·用在": ("split.scope", "enum", {"培训期": "training"}),
    "拆分·在哪拆": ("split.at", "enum", {"动作之间": "betweenItems"}),
    "拆分·每部分": ("split.eachPart", "enum", {"热身、课程、拉伸": ["warmup", "course", "stretch"],
                                           "热身、课程、整理": ["warmup", "course", "cooldown"]}),
    "拆分·每部分呼吸练习": ("split.breathingEachPart", "bool", None),
    "拆分·不在课程里的": ("split.outside", "enum", {"照原来的顺序": "inOrder"}),
    "拆分·超时先砍": ("split.cut", "enum", {"照常由本人定": "asWritten"}),
    "拆分·几部分算几次": ("split.count", "enum", {"同一天算一次": "sameDayOnce"}),
    "拆分·隔天": ("split.acrossDays", "bool", None),
    "拆分·半量课": ("split.half", "enum", {"先减半再拆": "halveFirst"}),
    "拆分·轮换": ("split.rotation", "enum", {"用同一个选择": "samePick"}),
    "掌握评估·什么时候": ("mastery.when", "enum", {"第 1 周的周末复盘": "week1Review"}),
    "掌握评估·判定线": ("mastery.line", "enum", {"必做项全是是": "allMust"}),
    "掌握评估·练习记录": ("mastery.feel", "text", None),
    "掌握评估·家人在场": ("mastery.companion", "bool", None),
}
OPTIONAL = {"专项热身", "掌握评估·家人在场", "拆分·轮换", "没问没记", "没有课程的日子"}
MUST_VALUE = {"重复周算进段末统计": False, "拆分·隔天": False, "拆分·每部分呼吸练习": True}
WHEN = {"培训期": "training", "培训期之后": "after", "没有培训期": "untrained"}
WANT_CUE = {"training": ("all", "pluck"), "after": (2, "quiet"), "untrained": (2, "pluck")}
# 同一份播报规则适用于全部训练家族。取值和支撑它的原句一起核对，特别区分报次和计时的退路。
SPEECH = {
    "modes": (["reps", "alternating"], ("普通课自动报次数",)),
    "ordinary": ("numbersOnly", ("没选过领读次数", "逐次只念数字", "最后三次也照数念", "按你选的次数领读", "不会改领读次数")),
    "directionReps": (2, ("每组前 2 次用不同的提示音提醒吸气和呼气",)),
    "lead": ("breathOnly", ("重练第 1 周和保留培训期提示", "保留教学的课整组都领呼吸",
                           "按原节拍听“吸”或“呼”", "很短的拍子或组末收尾，也可能用提示音提醒换气")),
    "countWhileLeading": ("displayOnly", ("领读的每一次", "整次都不念数字，也不说“最后三次”", "有空拍也不补报",
                                         "次数照常显示，动作节拍和计组不变", "组间的“本组完成”和休息提示照旧",
                                         "从下一次起按实际次数报数", "只领前 2 次，做到第 3 次才听到“三”",
                                         "选了不领读，就从“一”开始报")),
    "timedCountdown": ("numberWithPluck", ("最后 5 秒的倒数要听得全", "倒数碰上换气，准时报出这一秒的数字",
                                          "同时用提示音提醒吸气或呼气，不再念换气口令")),
}
LEAD = re.compile(r"^(?:all|\d+)$")
AFTER = ("quiet", "pluck")
FLOOR_WHO = {"65 岁以上": "age", "高血压": "condition", "撑住类": "mode"}
FLOOR_SCOPE = {"整节课": "course", "这个动作": "item"}
ITEMS = ("covered", "breath", "form", "force")
# 课程上的提醒：ID 固定，什么时候固定（设计值 TRAINING_REMINDERS）。(给谁, 什么时候, 原文里一定要有的词)
REMINDER_WHEN = {"呼吸练习": "breathing", "讲解开头": "explainStart", "讲解结尾": "explainEnd"}
REMINDERS = {"dizzy": ("all", {"breathing", "explainEnd"}, ("头晕", "停下来", "正常呼吸")),
             "seated": ("a65", {"explainStart"}, ("坐在 B 椅上", "扶好椅子", "站起来"))}
# 正文《培训期每次训练怎么练》里的"课程上的提醒"：一条一行"- 什么时候：原文"，什么时候用这几种说法（几个用、连起来），逐条和规则表核对
REMINDER_SECTION = "培训期每次训练怎么练"
REMINDER_HEAD = "**课程上的提醒**："
REMINDER_TEXT_WHEN = {"呼吸练习的时候": "breathing", "每个动作讲解的开头": "explainStart", "每个动作讲解的最后": "explainEnd"}
# 要领卡里写的数字（秒、次、组、分钟、kg、cm、ml、L、步、°、%）要在这个动作的条目里找得到：不加原文没有的要求
CARD_NUM = re.compile(r"\d+(?:\.\d+)?(?:\s*[–-]\s*\d+(?:\.\d+)?)?\s*(?:秒|次|组|分钟|kg|cm|ml|L|步|°|%)")
# 要领卡不写节奏的秒数（停几秒、下放几秒）：节奏由讲解先念的呼吸节奏原文给，只改节奏的级、循环里的行节奏不一样
CARD_TEMPO = re.compile(r"(?:\d+(?:\.\d+)?|半)\s*秒")


def _split(cell):
    return [x.strip() for x in cell.split("、") if x.strip()]


def _quotes(text):
    return [{"section": a, "text": b} for a, b in QUOTE.findall(text)]


def _int(text, where):
    if not re.fullmatch(r"\d+", text.strip()):
        raise BuildError(f"{where}：要写整数，写的是「{text}」")
    return int(text)


def load():
    """读培训规则表；没有这个文件返回 None。"""
    if not PATH.exists():
        return None
    st = {"who": [], "params": [], "breathing": [], "reminders": [], "cue": [], "speech": [], "floor": [], "items": []}
    for head, rs in md_tables(PATH):
        for i, r in enumerate(rs, 1):
            if head == WHO_COLS:
                where = f"培训期.md 谁有培训期第 {i} 行"
                if r["结论"] not in RESULT:
                    raise BuildError(f"{where}：结论写 {' / '.join(RESULT)}")
                st["who"].append({"id": r["规则"], "result": RESULT[r["结论"]], "products": _split(r["成品"]),
                                  "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == PARAM_COLS:
                where = f"培训期.md 参数第 {i} 行（{r['参数']}）"
                if r["参数"] not in PARAMS:
                    raise BuildError(f"{where}：不认识的参数（可用：{'、'.join(PARAMS)}）")
                key, kind, allowed = PARAMS[r["参数"]]
                v = r["值"]
                if kind == "int":
                    v = _int(v, where)
                elif kind == "bool":
                    if v not in ("是", "否"):
                        raise BuildError(f"{where}：值写 是 / 否")
                    v = v == "是"
                elif kind == "enum" and v not in allowed:
                    raise BuildError(f"{where}：值只能是 {' / '.join(allowed)}")
                elif not v:
                    raise BuildError(f"{where}：值不能空")
                code = allowed[v] if kind == "enum" else v
                st["params"].append({"name": r["参数"], "key": key, "kind": kind, "value": v, "code": code, "products": _split(r["成品"]),
                                     "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == BREATH_COLS:
                where = f"培训期.md 呼吸练习第 {i} 行"
                st["breathing"].append({"products": _split(r["成品"]), "text": r["原文"], "inhale": _int(r["吸"], where),
                                        "exhale": _int(r["呼"], where), "count": _int(r["次数"], where),
                                        "posture": r["姿势"], "note": r["解读"], "where": where})
            elif head == REMINDER_COLS:
                where = f"培训期.md 课程上的提醒第 {i} 行"
                when = _split(r["什么时候"])
                if not when or any(w not in REMINDER_WHEN for w in when) or len(set(when)) != len(when):
                    raise BuildError(f"{where}：什么时候写 {' / '.join(REMINDER_WHEN)}（几个用、连起来，不重复）")
                if not r["原文"]:
                    raise BuildError(f"{where}：原文不能空")
                st["reminders"].append({"id": r["提醒"], "products": _split(r["成品"]), "when": [REMINDER_WHEN[w] for w in when],
                                        "text": r["原文"], "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == CUE_RULE_COLS:
                where = f"培训期.md 呼吸提示第 {i} 行"
                if r["时候"] not in WHEN:
                    raise BuildError(f"{where}：时候写 {' / '.join(WHEN)}")
                lead = r["breathLead"].strip("`")
                if not LEAD.match(lead) or r["breathAfter"].strip("`") not in AFTER:
                    raise BuildError(f"{where}：breathLead 写 all 或整数，breathAfter 写 quiet / pluck")
                st["cue"].append({"when": WHEN[r["时候"]], "products": _split(r["成品"]),
                                  "breathLead": lead if lead == "all" else int(lead), "breathAfter": r["breathAfter"].strip("`"),
                                  "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == SPEECH_COLS:
                key = r["报数规则"]
                where = f"培训期.md 报数和换气第 {i} 行（{key}）"
                value = r["取值"]
                if key == "modes":
                    value = _split(value)
                elif key == "directionReps":
                    value = _int(value, where)
                st["speech"].append({"key": key, "value": value, "products": _split(r["成品"]),
                                     "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == FLOOR_COLS:
                where = f"培训期.md 呼吸提示下限第 {i} 行"
                if r["给谁"] not in FLOOR_WHO or r["范围"] not in FLOOR_SCOPE or r["下限"].strip("`") != "pluck":
                    raise BuildError(f"{where}：给谁写 {' / '.join(FLOOR_WHO)}，范围写 {' / '.join(FLOOR_SCOPE)}，下限写 pluck")
                st["floor"].append({"who": FLOOR_WHO[r["给谁"]], "label": r["给谁"], "products": _split(r["成品"]),
                                    "scope": FLOOR_SCOPE[r["范围"]], "floor": "pluck",
                                    "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
            elif head == ITEM_COLS:
                where = f"培训期.md 掌握评估第 {i} 行"
                if r["必做"] not in ("是", "否"):
                    raise BuildError(f"{where}：必做写 是 / 否")
                st["items"].append({"id": r["自查项"], "products": _split(r["成品"]), "must": r["必做"] == "是",
                                    "text": r["原文"], "note": r["解读"], "where": where})
            else:
                raise BuildError(f"培训期.md 里有不认识的表格，表头：{head}")
    return st


def families(st):
    """有培训期内容的家族（按规则表里出现的顺序）。"""
    out = []
    for r in st["who"]:
        for c in r["products"]:
            if c not in out:
                out.append(c)
    return out


def _rep_speech(st):
    """从规则表生成独立的报数约定。缺行、错值或原句没有覆盖取舍时，不替读取方补默认值。"""
    fams = families(st)
    rows = {r["key"]: r for r in st["speech"]}
    if set(rows) != set(SPEECH) or len(rows) != len(st["speech"]):
        raise BuildError(f"报数和换气：{'、'.join(SPEECH)} 要各有一行")
    result = {"products": fams}
    quotes = []
    for key, (want, terms) in SPEECH.items():
        row = rows[key]
        if sorted(row["products"]) != sorted(fams):
            raise BuildError(f"{row['where']}：每个训练家族要登记一次")
        if row["value"] != want:
            raise BuildError(f"{row['where']}：取值应为 {want}")
        for term in terms:
            if not any(term in q["text"] for q in row["quotes"]):
                raise BuildError(f"{row['where']}：来源缺少「{term}」")
        result[key] = row["value"]
        quotes.extend(row["quotes"])
    result["quotes"] = quotes
    return result


# ---------- 要领卡 ----------

def _usable(lv, code):
    return lv["export"]["ok"] and (lv.get("usable", True) or code in (lv.get("later") or {}))


def needed(entry):
    """(进跟练的动作 ID 集合, 要写做法的级 {(阶梯, 级): 级}, 每个同 ID 的级组 [(阶梯, 动作 ID, 起点级, [级…])])。
    进跟练：训练单可导出的行用到的动作；阶梯行展开成能导出的每一级（这一轮以后才用的也算）；括号写的不算。"""
    code = entry["code"]
    ids, used = equipment.extra_moves(code), []
    for r in entry["rows"]:
        if not (r["export"]["ok"] or r.get("alternate") or r.get("manualAlternate") or r.get("manualStand")):
            continue
        for mv in r["moves"]:
            if mv.startswith("（"):
                continue
            lad = entry["ladders"].get(mv) if r.get("levels") else None
            if lad:
                ids.update(lv["exercise"] for lv in lad if _usable(lv, code))
                if mv not in used:
                    used.append(mv)
            else:
                ids.add(mv)
    need, groups = {}, []
    for mv in used:
        lvls = [lv for lv in entry["ladders"][mv] if _usable(lv, code)]
        by = {}
        for lv in lvls:
            by.setdefault(lv["exercise"], []).append(lv)
        for eid, g in by.items():
            if len(g) < 2:
                continue
            start = [lv for lv in g if lv["start"]]
            ref = start[0] if start else min(g, key=lambda x: x["level"])
            groups.append((mv, eid, ref, sorted(g, key=lambda x: x["level"])))
            for lv in g:
                if lv is not ref and not lv.get("tempo"):
                    need[(mv, lv["level"])] = lv
    return ids, need, groups


def _cue_tables(text):
    """《跟练要领卡》里的两张表：(卡表的行, 难度级表的行)；没有这一节返回 (None, None)。"""
    import plans
    try:
        _, body = plans.find_section(text, CUE_SECTION)
    except BuildError:
        return None, None
    cards, levels = [], []
    for head, rows in plans.section_tables(body):
        if head == CUE_HEAD:
            cards += rows
        elif head == LEVEL_HEAD:
            levels += rows
    return cards, levels


def read_cues(text, entry, index):
    """({动作 ID: 卡}, 问题列表)。卡：{name, how, points, errors, force, levels?}；levels 只给同一 ID 的几级。"""
    probs = []
    cards, lrows = _cue_tables(text)
    if cards is None:
        return {}, [f"动作库里没有《{CUE_SECTION}》一节"]
    by_short = {e["short"]: e for e in index}
    out = {}
    for cells in cards:
        if len(cells) != len(CUE_HEAD):
            probs.append(f"《{CUE_SECTION}》有一行格子数不对：{'｜'.join(cells)[:40]}")
            continue
        name = cells[0]
        e = by_short.get(name)
        if not e:
            probs.append(f"《{CUE_SECTION}》的「{name}」不是动作索引里的短名")
            continue
        if e["id"] in out:
            probs.append(f"《{CUE_SECTION}》的「{name}」写了两行")
            continue
        out[e["id"]] = {"name": name, **{CUE_KEYS[h]: c for h, c in zip(CUE_HEAD[1:], cells[1:])}}
    ids, need, groups = needed(entry)
    written = {}
    for cells in lrows:
        if len(cells) != len(LEVEL_HEAD):
            probs.append(f"《{CUE_SECTION}》难度级表有一行格子数不对：{'｜'.join(cells)[:40]}")
            continue
        name, lname, how = cells
        e = by_short.get(name)
        hits = [(mv, lv) for mv, eid, _, g in groups for lv in g if e and eid == e["id"] and lv["name"] == lname]
        if not hits:
            probs.append(f"《{CUE_SECTION}》难度级表的「{name}·{lname}」不是这份成品里同一个动作的几级之一（不用写，或者名字和阶梯表对不上）")
            continue
        if len(hits) > 1:
            probs.append(f"《{CUE_SECTION}》难度级表的「{name}·{lname}」对上了好几个阶梯")
            continue
        mv, lv = hits[0]
        if not any(k == (mv, lv["level"]) for k in need):
            why = "起点级的做法就是要领卡那一行" if any(lv is ref for m2, _, ref, _ in groups if m2 == mv) else "只改节奏的级照它下面那一级的做法"
            probs.append(f"《{CUE_SECTION}》难度级表的「{name}·{lname}」不用写（{why}）")
            continue
        if (mv, lv["level"]) in written:
            probs.append(f"《{CUE_SECTION}》难度级表的「{name}·{lname}」写了两行")
            continue
        written[(mv, lv["level"])] = how
    for key, lv in need.items():
        if key not in written:
            short = next((x["short"] for x in index if x["id"] == lv["exercise"]), lv["exercise"])
            probs.append(f"《{CUE_SECTION}》少了难度级「{short}·{lv['name']}」的做法（同一个动作几级做法不同）")
    # 同一 ID 的几级：起点级用卡的做法；只改节奏的级取往下最近一级有做法的
    for mv, eid, ref, g in groups:
        card = out.get(eid)
        if not card:
            continue
        lst = []
        for lv in g:
            if lv is ref:
                continue
            if (mv, lv["level"]) in written:
                lst.append({"ladder": mv, "level": lv["level"], "name": lv["name"], "how": written[(mv, lv["level"])]})
                continue
            src = None
            for lo in sorted([x for x in g if x["level"] < lv["level"]], key=lambda x: -x["level"]):
                if lo is ref or (mv, lo["level"]) in written:
                    src = lo
                    break
            how = card["how"] if src is None or src is ref else written[(mv, src["level"])]
            lst.append({"ladder": mv, "level": lv["level"], "name": lv["name"], "how": how,
                        "from": src["level"] if src is not None else ref["level"]})
        if lst:
            card.setdefault("levels", []).extend(lst)
    return out, probs


def cues_for(text, entry, index):
    """plans.json 每份成品的 "cues"（问题由 check() 报）。"""
    cards, _ = read_cues(text, entry, index)
    return cards


# ---------- 核对 ----------

def _entries(text, index):
    """{动作 ID: [条目正文…]}：动作库里这个动作的条目（标题到下一个动作或标题为止）。"""
    import exercises
    import plans
    names = {}
    for e in index:
        for n in [e["name"], *e["aliases"]]:
            names[n] = e["id"]
    lines = text.split("\n")
    moves = exercises.parse_moves(text)
    groups = exercises.group_titles()
    out = {}
    group_start = None
    for k, mv in enumerate(moves):
        if mv["name"] in groups:
            group_start = k
            continue
        if mv["kind"] not in exercises.SUB_KINDS:
            group_start = None
        eid = names.get(mv["name"])
        if not eid:
            continue
        start = mv["line"] - 1
        end = moves[k + 1]["line"] - 1 if k + 1 < len(moves) else len(lines)
        body = []
        for j in range(start, end):
            if j > start and exercises.HEADING.match(lines[j].strip()):
                break
            body.append(lines[j])
        out.setdefault(eid, []).append(plans.norm("\n".join(body)))
        if group_start is not None:
            # 分组下的选项、分级（"做法和原地分腿蹲一样"）：整个分组也算这个动作的条目
            g0 = moves[group_start]["line"] - 1
            g1 = next((m["line"] - 1 for m in moves[group_start + 1:] if m["kind"] not in exercises.SUB_KINDS), len(lines))
            out[eid].append(plans.norm("\n".join(lines[g0:g1])))
    return out


def _onscreen(rules, age, text):
    import redlines
    return redlines.hits(rules, age, text, False)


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


def read_reminders(text):
    """正文《培训期每次训练怎么练》里"课程上的提醒"：({(什么时候, 原文)}, 问题列表)；没有小标题时第一项是 None。"""
    import plans
    try:
        _, body = plans.find_section(text, REMINDER_SECTION)
    except BuildError as e:
        return None, [str(e)]
    lines = body.split("\n")
    at = [i for i, ln in enumerate(lines) if ln.strip() == REMINDER_HEAD]
    if len(at) != 1:
        return None, [f"《{REMINDER_SECTION}》要有一个小标题「{REMINDER_HEAD}」，现在 {len(at)} 个"]
    got, probs = set(), []
    for ln in lines[at[0] + 1:]:
        s = ln.strip()
        if not s:
            continue
        if not s.startswith("- "):
            break
        head, sep, t = s[2:].partition("：")
        whens = head.split("、")
        if not sep or not t.strip() or len(set(whens)) != len(whens) or any(w not in REMINDER_TEXT_WHEN for w in whens):
            probs.append(f"「{REMINDER_HEAD}」下面一条写一行\"- 什么时候：原文\"，什么时候写 {' / '.join(REMINDER_TEXT_WHEN)}（几个用、连起来）：「{s[:40]}」")
            continue
        got |= {(REMINDER_TEXT_WHEN[w], plans.norm(t.strip())) for w in whens}
    if not got and not probs:
        probs.append(f"「{REMINDER_HEAD}」下面没有提醒")
    return got, probs


def _chapter(text):
    import plans
    try:
        _, body = plans.find_section(text, CHAPTER)
        return body
    except BuildError:
        return None


def check_cards(name, age, text, entry, index, rl, own_breathing=None):
    """一份成品的要领卡：每个进跟练的动作都有、没有多的、长度、发力是原话、上屏红线、呼吸节奏上屏红线。"""
    import plans
    own_breathing = own_breathing or {}
    out = []
    cards, probs = read_cues(text, entry, index)
    out += probs
    if probs and probs[0].startswith("动作库里没有"):
        return out
    ids, _, _ = needed(entry)
    short = {e["id"]: e["short"] for e in index}
    for eid in sorted(ids):
        if eid not in short:
            out.append(f"训练单里进跟练的「{eid}」不在动作索引里")
        elif eid not in cards:
            out.append(f"《{CUE_SECTION}》少了「{short[eid]}」（这个动作进跟练）")
    for eid in cards:
        if eid not in ids:
            out.append(f"《{CUE_SECTION}》的「{short.get(eid, eid)}」在这份成品里不进跟练，不用写")
    entries = _entries(text, index)
    for eid, c in cards.items():
        nm = c["name"]
        total = 0
        for h, k in CUE_KEYS.items():
            v = c[k]
            total += len(v)
            if len(v) < CELL_MIN or len(v) > CELL_MAX:
                out.append(f"《{CUE_SECTION}》「{nm}」的{h}要 {CELL_MIN}–{CELL_MAX} 字，现在 {len(v)} 字")
            for w in _onscreen(rl, age, v):
                out.append(f"《{CUE_SECTION}》「{nm}」的{h}有上屏红线词「{w}」（上屏不用否定语境白名单）")
        if total > CARD_MAX:
            out.append(f"《{CUE_SECTION}》「{nm}」四格合计 {total} 字，超过 {CARD_MAX} 字")
        bodies = entries.get(eid, [])
        if not bodies:
            out.append(f"《{CUE_SECTION}》「{nm}」在动作库里找不到这个动作的条目，发力没法核对原话")
        for frag in [x.strip().rstrip("。") for x in c["force"].split("；") if x.strip()]:
            if bodies and not any(plans.norm(frag) in b for b in bodies):
                out.append(f"《{CUE_SECTION}》「{nm}」的发力「{frag[:30]}」不是这个动作条目里的原话（发力要引原话，几段用「；」连起来）")
        flat = [re.sub(r"\s+", "", b) for b in bodies]
        def nums_ok(label, v):
            for m in CARD_NUM.findall(v):
                if flat and not any(re.sub(r"\s+", "", m) in b for b in flat):
                    out.append(f"《{CUE_SECTION}》「{label}」写了「{m}」，这个动作的条目里没有（要领卡不加原文没有的要求）")
        for h in ("做法", "要点", "常见错误"):
            nums_ok(f"{nm}」的「{h}", c[CUE_KEYS[h]])
        for h in ("做法", "发力"):          # 要点、常见错误里的秒数是安全检查（如"挂上去 5–10 秒"），不是节奏
            k = CUE_KEYS[h]
            if CARD_TEMPO.search(c[k]):
                out.append(f"《{CUE_SECTION}》「{nm}」的{h}写了「{CARD_TEMPO.search(c[k]).group(0)}」：要领卡不写节奏的秒数（节奏照呼吸节奏原文，只改节奏的级、循环里不一样）")
        for lv in c.get("levels", []):
            if "from" in lv:
                continue
            if len(lv["how"]) < CELL_MIN or len(lv["how"]) > CELL_MAX:
                out.append(f"《{CUE_SECTION}》难度级「{nm}·{lv['name']}」的做法要 {CELL_MIN}–{CELL_MAX} 字，现在 {len(lv['how'])} 字")
            for w in _onscreen(rl, age, lv["how"]):
                out.append(f"《{CUE_SECTION}》难度级「{nm}·{lv['name']}」有上屏红线词「{w}」")
            nums_ok(f"{nm}·{lv['name']}」的「做法", lv["how"])
            if CARD_TEMPO.search(lv["how"]):
                out.append(f"《{CUE_SECTION}》难度级「{nm}·{lv['name']}」的做法写了「{CARD_TEMPO.search(lv['how']).group(0)}」：要领卡不写节奏的秒数")
    # 讲解的"呼吸"念的是呼吸节奏原文：进跟练的行、进跟练的动作在这份成品里自己的呼吸节奏都要过上屏红线
    # （主仓库按器材选一个的逐组训练、难度级换了动作 ID 的，用动作自己的那一条）
    for r in entry["rows"]:
        if (r["export"]["ok"] or r.get("alternate") or r.get("manualAlternate") or r.get("manualStand")) and r.get("breathing"):
            for w in _onscreen(rl, age, r["breathing"]):
                out.append(f"{'/'.join(r['moves'])} 的呼吸节奏有上屏红线词「{w}」（讲解时会上屏）")
    for eid in sorted(ids):
        for u in own_breathing.get(eid, []):
            for w in _onscreen(rl, age, u):
                out.append(f"「{short.get(eid, eid)}」的呼吸节奏有上屏红线词「{w}」（讲解时会上屏）")
    return out


def check(products, read_product, st=None, plans_data=None, index=None, manifest=None):
    """返回 [(文件, 说明)]。st、plans_data 给了就用（自检时传改坏的）。"""
    import json
    import exercises
    import plans
    import redlines
    try:
        st = st or load()
    except BuildError as e:
        return [("培训期规则", str(e))]
    if st is None:
        return []
    out = []
    err = lambda m: out.append(("培训期规则", m))
    design = plans.load_design_ids()
    official = set()
    for head, rs in md_tables(CONTENT / "params" / "官方参数.md"):
        if "ID" in head:
            official |= {r["ID"].strip("`") for r in rs}
    if plans_data is None:
        plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))
    if manifest is None and (DIST / "manifest.json").exists():
        manifest = json.loads((DIST / "manifest.json").read_text(encoding="utf-8"))
    index = index or exercises.load()
    rl = redlines.load()
    fams = families(st)
    by_fam = {}          # 家族 → 起始期成品
    stable_of = {}       # 家族 → 稳定期成品
    for p in products:
        code = exercises.family_code(p)
        if exercises.is_stable(p):
            stable_of[code] = p
        elif (p.get("类型") or "起始").strip() == "起始":
            by_fam.setdefault(code, p)
    texts = {}
    def text_of(p):
        if p["文件名"] not in texts:
            texts[p["文件名"]] = read_product(p["文件名"])
        return texts[p["文件名"]]

    # 1. 家族：规则里的家族要有起始期训练成品和《培训期》一章；有这一章的起始期成品都要在规则里；稳定期成品没有这一章
    planned = {e["code"] for e in plans_data["products"].values()}
    for c in fams:
        if c not in by_fam or c not in planned:
            err(f"「{c}」不是有训练单的起始期成品")
    for code, p in by_fam.items():
        has = _chapter(text_of(p)) is not None
        if has and code not in fams:
            out.append((p["文件名"], f"有《{CHAPTER}》一章，但培训期.md 没有登记这个家族"))
        if code in fams and not has:
            out.append((p["文件名"], f"培训期.md 登记了这个家族，成品里没有《{CHAPTER}》一章"))
    for code, p in stable_of.items():
        if _chapter(text_of(p)) is not None:
            out.append((p["文件名"], f"稳定期成品不该有《{CHAPTER}》一章（培训期只在起始期）"))
    for r in st["who"] + st["params"] + st["reminders"] + st["cue"] + st["floor"]:
        for c in r["products"]:
            if c not in fams:
                err(f"{r['where']}：「{c}」不在谁有培训期的家族里")

    # 2. 谁有培训期：规则 ID 正好是固定的一组（同一条可以按家族分几行，家族不重复）；结论对；65 岁以上那一条只给 65 岁以上
    ids = {r["id"] for r in st["who"]}
    if ids != set(WHO):
        err(f"谁有培训期要正好是 {'、'.join(WHO)} 这几条，写的是 {'、'.join(sorted(ids))}")
    seniors = sorted(c for c in fams if c.startswith("a65"))
    for rid in WHO:
        rows = [r for r in st["who"] if r["id"] == rid]
        got = [c for r in rows for c in r["products"]]
        want = seniors if rid in SENIOR_ONLY else sorted(fams) if rid in ALL_FAMS else sorted(c for c in fams if c not in seniors)
        if rows and (sorted(got) != want or len(got) != len(set(got))):
            err(f"谁有培训期「{rid}」要用在 {'、'.join(want)}（每个家族一次），写的是 {'、'.join(got)}")
    for r in st["who"]:
        if r["id"] in WHO and r["result"] != WHO[r["id"]]:
            err(f"{r['where']}：「{r['id']}」的结论不对")
        if not r["quotes"]:
            err(f"{r['where']}：要写成品原句")

    # 3. 参数：每个家族每个参数正好一行（可选的最多一行）；数值在原句或设计值里
    for c in fams:
        for name in PARAMS:
            n = sum(1 for r in st["params"] if r["name"] == name and c in r["products"])
            if n > 1 or (n == 0 and name not in OPTIONAL):
                err(f"参数「{name}」在 {c} 要正好一行，现在 {n} 行")
    for r in st["params"]:
        if r["name"] in MUST_VALUE and r["value"] != MUST_VALUE[r["name"]]:
            err(f"{r['where']}：值要是{'是' if MUST_VALUE[r['name']] else '否'}")
        if r["name"] == "最多重复次数" and not (1 <= r["value"] <= 4):
            err(f"{r['where']}：最多重复次数要在 1–4 之间")
        if r["name"] == "培训周" and r["value"] != 1:
            err(f"{r['where']}：培训期就是第 1 周")
        if r["name"] == "掌握评估·家人在场" and (r["value"] is not True or any(not c.startswith("a65") for c in r["products"])):
            err(f"{r['where']}：家人在场只登记 65 岁以上，值是「是」")
        if r["kind"] == "int":
            texts_ = [q["text"] for q in r["quotes"]] + [design[i] for i in DESIGN_ID.findall(r["note"]) if i in design]
            if not any(re.search(rf"(?<![\d.]){r['value']}(?![\d.])", t) for t in texts_):
                err(f"{r['where']}：值 {r['value']} 在原句和设计值的取值里都找不到")
        if not r["quotes"] and not DESIGN_ID.findall(r["note"]):
            err(f"{r['where']}：没有原句的要在解读里写设计值 ID")
    for c in fams:
        if c.startswith("a65") and not any(r["name"] == "掌握评估·家人在场" and c in r["products"] for r in st["params"]):
            err(f"65 岁以上（{c}）要登记「掌握评估·家人在场」")

    # 4. 不改三组偏好。普通自动计次前两次用什么声音单独核对。
    try:
        _rep_speech(st)
    except BuildError as e:
        err(str(e))
    if "REP_SPEECH" not in design:
        err("报数和换气：REP_SPEECH 没有登记在设计值.md")
    for c in fams:
        for when, want in WANT_CUE.items():
            rows = [r for r in st["cue"] if r["when"] == when and c in r["products"]]
            if len(rows) != 1:
                err(f"呼吸提示：{c} 的「{when}」要正好一行")
                continue
            r = rows[0]
            if (r["breathLead"], r["breathAfter"]) != want:
                err(f"{r['where']}：{c} 的 {when} 应为 breathLead {want[0]}、breathAfter {want[1]}")
    # 下限：65 岁以上、高血压（成品和条件.md 一致）、撑住类（所有家族）；同一种可以分几行写，家族不重复
    conds = plans.load_conditions({exercises.product_code(p): p["文件名"] for p in products})
    want_floor = {"age": (sorted(c for c in fams if c.startswith("a65")), "course", "65 岁以上的下限给所有 65 岁以上的家族、整节课"),
                  "condition": (sorted(c for c in conds.get("高血压", {}).get("products", []) if c in fams), "course",
                                "高血压的下限要用在条件.md「高血压」写了的家族、整节课"),
                  "mode": (sorted(fams), "item", "撑住类的下限给所有家族、只管这个动作")}
    for label, who in FLOOR_WHO.items():
        rows = [r for r in st["floor"] if r["who"] == who]
        got = [c for r in rows for c in r["products"]]
        want, scope, msg = want_floor[who]
        if not rows:
            err(f"呼吸提示下限要有「{label}」")
        elif sorted(got) != want or len(got) != len(set(got)) or any(r["scope"] != scope for r in rows):
            err(f"呼吸提示下限「{label}」：{msg}（{'、'.join(want)}），写的是 {'、'.join(got)}")

    # 5. 呼吸练习：每个家族一行；秒数次数在原文里；不屏息；上屏红线
    for c in fams:
        rows = [r for r in st["breathing"] if c in r["products"]]
        if len(rows) != 1:
            err(f"呼吸练习：{c} 要正好一行")
    for r in st["breathing"]:
        t = r["text"]
        for pat, v, what in ((r"吸气\s*{}\s*秒", r["inhale"], "吸"), (r"呼气\s*{}\s*秒", r["exhale"], "呼"), (r"(?<!\d){}\s*次", r["count"], "次数")):
            if not re.search(pat.format(v), t):
                err(f"{r['where']}：{what} {v} 在原文里读不出来（原文要写秒数和次数）")
        if "屏" in t or "憋" in t:
            err(f"{r['where']}：呼吸练习的原文不写屏息、憋气（所有年龄段都不屏息，原文用\"中间不停住\"）")
        if not (2 <= r["inhale"] <= 6 and 2 <= r["exhale"] <= 8 and 1 <= r["count"] <= 12):
            err(f"{r['where']}：秒数、次数超出合理范围")
        if not DESIGN_ID.findall(r["note"]):
            err(f"{r['where']}：解读要写设计值 ID")

    # 5b. 课程上的提醒：ID 正好是固定的一组；每个家族该有的都有、各一行，不该有的没有；什么时候对；原文要有关键的词、不屏息、长度
    rids = {r["id"] for r in st["reminders"]}
    if rids != set(REMINDERS):
        err(f"课程上的提醒要正好是 {'、'.join(REMINDERS)} 这几条，写的是 {'、'.join(sorted(rids)) or '（没有）'}")
    for rid, (who, when, words) in REMINDERS.items():
        for c in fams:
            n = sum(1 for r in st["reminders"] if r["id"] == rid and c in r["products"])
            want = 1 if who == "all" or c.startswith(who) else 0
            if n != want:
                err(f"课程上的提醒「{rid}」在 {c} 要{'正好一行' if want else '没有（只给 65 岁以上）'}，现在 {n} 行")
    for r in st["reminders"]:
        if r["id"] not in REMINDERS:
            continue
        _, when, words = REMINDERS[r["id"]]
        if set(r["when"]) != when:
            names = {v: k for k, v in REMINDER_WHEN.items()}
            err(f"{r['where']}：「{r['id']}」的什么时候要是 {'、'.join(names[w] for w in sorted(when))}")
        t = r["text"]
        for w in words:
            if w not in plans.norm(t):
                err(f"{r['where']}：原文要写到「{w}」")
        if "屏" in t or "憋" in t:
            err(f"{r['where']}：提醒的原文不写屏息、憋气（所有年龄段都不屏息）")
        if len(t) < CELL_MIN or len(t) > CELL_MAX:
            err(f"{r['where']}：原文要 {CELL_MIN}–{CELL_MAX} 字，现在 {len(t)} 字")
        if not r["quotes"]:
            err(f"{r['where']}：要写成品原句")
        if not DESIGN_ID.findall(r["note"]):
            err(f"{r['where']}：解读要写设计值 ID")

    # 6. 掌握评估：每个家族正好四项，都是必做项
    for c in fams:
        got = sorted(i["id"] for i in st["items"] if c in i["products"])
        if got != sorted(ITEMS):
            err(f"掌握评估：{c} 要正好 {'、'.join(ITEMS)} 四项，写的是 {'、'.join(got)}")
    for i in st["items"]:
        if not i["must"]:
            err(f"{i['where']}：四项都是必做项")

    # 设计值、官方参数 ID 都登记过
    for r in st["who"] + st["params"] + st["breathing"] + st["reminders"] + st["cue"] + st["floor"] + st["items"]:
        for i in DESIGN_ID.findall(r["note"]):
            if i not in design and i not in official:
                err(f"{r['where']}：{i} 没有登记在 设计值.md 或 官方参数.md")

    # 7. 原句、原文逐字在成品里（每个家族的起始期成品）；上屏红线
    for c in fams:
        p = by_fam.get(c)
        if not p:
            continue
        text, age = text_of(p), p["年龄段"]
        chap = _chapter(text) or ""
        for r in st["who"] + st["params"] + st["reminders"] + st["cue"] + st["speech"] + st["floor"]:
            if c in r["products"]:
                out += [(p["文件名"], m) for m in _in_section(r["quotes"], text, r["where"])]
        for r in [x for x in st["breathing"] + st["reminders"] + st["items"] if c in x["products"]]:
            if plans.norm(r["text"]) not in plans.norm(chap):
                out.append((p["文件名"], f"{r['where']} 的原文不在《{CHAPTER}》里：「{r['text'][:40]}」"))
            for w in _onscreen(rl, age, r["text"]) + (_onscreen(rl, age, r.get("posture", "")) if "posture" in r else []):
                out.append((p["文件名"], f"{r['where']} 有上屏红线词「{w}」"))
            if "posture" in r and plans.norm(r["posture"]) not in plans.norm(chap):
                out.append((p["文件名"], f"{r['where']} 的姿势不在《{CHAPTER}》里：「{r['posture'][:40]}」"))
        # 正文"课程上的提醒"逐条和规则表核对：时机、原文一一对上，少了、多了都报
        got, probs = read_reminders(text)
        out += [(p["文件名"], m) for m in probs]
        if got is not None:
            names = {v: k for k, v in REMINDER_TEXT_WHEN.items()}
            want = {(w, plans.norm(r["text"])) for r in st["reminders"] if c in r["products"] for w in r["when"]}
            for w, t in sorted(want - got):
                out.append((p["文件名"], f"规则表的提醒在「{names[w]}」，《{REMINDER_SECTION}》的「{REMINDER_HEAD}」里没这样写：「{t[:40]}」"))
            for w, t in sorted(got - want):
                out.append((p["文件名"], f"《{REMINDER_SECTION}》的「{REMINDER_HEAD}」写了「{names[w]}」，规则表里没有：「{t[:40]}」"))

    # 8. 要领卡：起始期、稳定期成品都要有；稳定期和起始期一样
    entries = plans_data["products"]
    for c in fams:
        bp0 = by_fam.get(c)
        for p in [bp0, stable_of.get(c)]:
            if not p or p["文件名"] not in entries:
                continue
            # 稳定期成品的卡照起始期成品核（进跟练的动作按起始期的训练单算）
            ent = entries[bp0["文件名"]] if bp0 and bp0["文件名"] in entries else entries[p["文件名"]]
            own = {}
            for e in (manifest or {}).get("exercises", []):
                own[e["id"]] = [u["breathing"] for u in e.get("used_in", []) if u.get("product") == p["文件名"] and u.get("breathing")]
            for m in check_cards(p["文件名"], p["年龄段"], text_of(p), ent, index, rl, own):
                out.append((p["文件名"], m))
        bp, sp = by_fam.get(c), stable_of.get(c)
        if bp and sp and bp["文件名"] in entries and sp["文件名"] in entries:
            a = cues_for(text_of(bp), entries[bp["文件名"]], index)
            b = cues_for(text_of(sp), entries[bp["文件名"]], index)
            if a != b:
                out.append((sp["文件名"], "稳定期成品的《跟练要领卡》要和起始期成品的一样"))
    return out


# ---------- 发布 ----------

def _set(d, key, v):
    parts = key.split(".")
    for k in parts[:-1]:
        d = d.setdefault(k, {})
    d[parts[-1]] = v


def data(products):
    """rules.json 的 "training"、"breathCue"，和 "assess" 里的 "mastery"（没有规则表时返回 {}）。
    每个家族的取值放在 byProduct；每条规则另带原句（quotes）和解读（note），照 fallRisk 的写法。"""
    st = load()
    if st is None:
        return {}
    fams = families(st)
    clean = lambda r: {k: v for k, v in r.items() if k not in ("where", "code", "kind", "key")}
    byp = {c: {"explain": {"order": ["breathing", "how", "points", "errors", "force"], "firstSetOnly": True,
                           "circuit": "beforeBlock", "breathingSource": "item"}} for c in fams}
    mastery_byp = {c: {} for c in fams}
    for r in st["params"]:
        for c in r["products"]:
            if r["key"].startswith("mastery."):
                mastery_byp[c][r["key"][len("mastery."):]] = r["code"]
            elif r["key"] == "charsPerSecond":
                byp[c]["explain"]["charsPerSecond"] = r["code"]
            else:
                _set(byp[c], r["key"], r["code"])
    for r in st["breathing"]:
        for c in r["products"]:
            byp[c]["breathing"] = {"text": r["text"], "inhale": r["inhale"], "exhale": r["exhale"], "count": r["count"],
                                   "seconds": (r["inhale"] + r["exhale"]) * r["count"], "posture": r["posture"]}
    # 课程上的提醒：讲解开头的排在前面（at: start），讲解结尾的排在后面（at: end），每个动作的讲解各带一次（循环里的也一样）；
    # 呼吸练习的跟呼吸练习原文一起上屏，念不念跟原文一样
    for c in fams:
        rows = [r for r in st["reminders"] if c in r["products"]]
        byp[c]["explain"]["reminders"] = (
            [{"id": r["id"], "at": "start", "text": r["text"]} for r in rows if "explainStart" in r["when"]]
            + [{"id": r["id"], "at": "end", "text": r["text"]} for r in rows if "explainEnd" in r["when"]])
        byp[c].setdefault("breathing", {})["reminders"] = [{"id": r["id"], "text": r["text"]} for r in rows if "breathing" in r["when"]]
    cue = {c: {} for c in fams}
    for r in st["cue"]:
        for c in r["products"]:
            cue[c][r["when"]] = {"breathLead": r["breathLead"], "breathAfter": r["breathAfter"]}
    floors = []
    for r in st["floor"]:
        f = {"who": r["who"], "label": r["label"], "products": r["products"], "scope": r["scope"], "floor": r["floor"]}
        if r["who"] == "age":
            f["age"] = "a65"
        elif r["who"] == "condition":
            f.update({"condition": "高血压", "when": "notFalse"})
        elif r["who"] == "mode":
            f["mode"] = "timed"
        f.update({"quotes": r["quotes"], "note": r["note"]})
        floors.append(f)
    items = []
    for r in st["items"]:
        items.append({"id": r["id"], "products": r["products"], "must": r["must"], "text": r["text"], "note": r["note"]})
    return {
        "training": {
            "products": fams,
            "order": ORDER,
            "who": [clean(r) for r in st["who"]],
            "byProduct": byp,
            "params": [clean(r) for r in st["params"]],
            "reminders": [clean(r) for r in st["reminders"]],
        },
        "breathCue": {
            "byProduct": cue,
            "floor": floors,
            "rows": [clean(r) for r in st["cue"]],
            "repSpeech": _rep_speech(st),
        },
        "mastery": {
            "kind": "培训",
            "results": ["掌握", "没掌握"],
            "next": {"mastered": "week2", "notMastered": "repeatWeek1", "maxReached": "week2KeepTraining"},
            "feel": {"blocks": "form"},
            "record": {"tests": {"id": "自查项 ID", "value": {"1": "是", "0": "否"}},
                       "companion": [c for c in fams if mastery_byp[c].get("companion")]},
            "items": items,
            "byProduct": mastery_byp,
        },
    }
