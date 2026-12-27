"""从当天规则表生成分成品的练前问题和可用版本。每个来源必须能在点选的成品中找到。"""
import json

from build import CONTENT, BuildError, load_params, md_tables, strip_generated
import redlines
import equipment
import stretches
import week_guides
import lesson_catalog

PATH = CONTENT / "rules" / "当天状态.md"
SCOPE = {
    "全部": lambda p: True,
    "成人": lambda p: p["age"] in ("a18", "a40"),
    "家或徒": lambda p: p["age"] in ("a18", "a40") and p["venue"] in ("home", "bw"),
    "居家": lambda p: p["venue"] == "home",
    "徒手": lambda p: p["age"] in ("a18", "a40") and p["venue"] == "bw",
    "健身房": lambda p: p["venue"] == "gym",
    "青少年": lambda p: p["age"] == "a13",
    "老年": lambda p: p["age"] == "a65",
}
ORDER = ["今天不练", "生病停练", "按非训练日过", "最低可行", "精简版", "照常"]
COMMON = {"pain", "calf", "dizzy", "chest", "ill", "painMedical", "dizzyMedical", "otherMedical"}
SYMPTOMS = {"pain": "pain", "calf": "pain", "painMedical": "pain", "dizzy": "dizzy",
            "dizzyMedical": "dizzy", "chest": "chest", "illChest": "chest",
            "glucoseChest": "chest", "glucoseDizzy": "dizzy"}
MEDICAL = {"otherMedical", "calf", "chest", "painMedical", "dizzyMedical", "postIll", "illChest",
           "glucoseChest", "glucoseDizzy", "glucoseSpeech", "head-medical"}
# 字段为消费方已实现的派生方式。数值照原文和规则表双重核对。
VARIANTS = {
    "short": {"take": 3, "sets": 2},
    "pe": {"day": "A", "moves": ["squat", "split-squat"], "sets": 2},
    "hot": {"setsLess": 1},
    "lower": {"levelsDown": 1, "setsLess": 1},
    "minimum-push": {"move": "pushup", "sets": 1},
    "minimum-squat": {"move": "squat", "sets": 1},
    "grip": {"day": "D", "order": 3, "move": "superman", "reps": 15,
             "breathing": "呼气，抬起约 1 秒 → 吸气，放下约 1 秒。"},
}


def require(ok, msg):
    if not ok:
        raise BuildError("当天状态：" + msg)


def unique(items):
    ids = [x["id"] for x in items]
    require(len(ids) == len(set(ids)), f"重复编号 {ids}")
    return set(ids)


# 原句不光要存在，还须支持所写的判断。尤其不能把病后半量、感冒强度减半和精简版互换。
SUPPORT = {
    "pain": "关节肿痛", "calf": "小腿突然又肿又疼", "dizzy": "眼前发黑",
    "illChest": "胸", "glucoseChest": "心慌", "glucoseDizzy": "头晕",
    "glucoseSpeech": "说话糊涂", "glucoseSymptoms": "出冷汗",
    "chest": "胸", "postIll": "病", "overtime": "加班", "late": "晚归",
    "alcohol": "喝了酒", "pressure": "血压", "glucose": "降糖药",
    "hit-head": "撞过头当天不再运动", "head-medical": "等症状完全消失、医生同意后再恢复训练",
    "hot": "这天每个动作少做一组",
    "testSoon": "不做 A 日", "exam": "考试周", "pe": "体育课",
    "short": "各 2 组", "lower": "少做一组", "minimum-push": "做一组", "minimum-squat": "做一组",
}


def evidence(row, name, body):
    quotes = row["依据"].split("／")
    for q in quotes:
        require(q and q in body, f"{name} 找不到依据「{q}」")
    key = row.get("编号")
    term = SUPPORT.get(key)
    if key == "pe" and "派生参数" in row:
        term = "只做深蹲、分腿蹲"
    if key == "ill":
        term = "发烧" if "adult" not in row["标记"].split() else "退烧后 48 小时"
    if key == "cold":
        term = "少做一组" if row["变体"] == "lower" else "强度减半"
    if term:
        require(any(term in q for q in quotes), f"{name} {key} 的依据没有「{term}」")
    return quotes


def check_emergency(name, age, question):
    """补记旧事不等于此刻发病。急救条件和动作须在同一条提示内，不能靠其他题补齐。"""
    key, notice, quotes = question["id"], question["notice"], question["evidence"]

    def backed(phrase):
        return phrase in notice and any(phrase in quote for quote in quotes)

    if key == "dizzyMedical":
        require(notice.startswith("如有人晕倒，马上打 120") and "就医" in notice,
                f"{name} {key} 须区分当下晕倒急救和既往情况就医")
    if age == "a13":
        if key in ("chest", "illChest"):
            trigger = "突发胸痛、胸闷或喘不上气，马上停下，在中国大陆打 120，同时喊身边的大人"
            require(notice.startswith("若现在" + trigger) and backed(trigger) and backed("不等家长赶来")
                    and backed("告诉家长，去医院检查") and "几分钟" not in notice
                    and (key != "illChest" or "恢复前还要核对病后条件" in notice),
                    f"{name} {key} 青少年急救、家长或病后提示与依据不符")
        return
    if key in ("sleep", "tired"):
        require("今天不练" in notice and not any(w in notice for w in ("走", "散步", "120")),
                f"{name} {key} 不能建议走动或把疲劳当急症")
    if key in ("chest", "glucoseChest", "glucoseSpeech"):
        trigger = ("突然说话不清，马上打 120" if key == "glucoseSpeech" else
                   "突发胸痛、胸闷、胸口发紧或喘不上气，马上打 120")
        require(notice.startswith("若现在" + trigger) and backed(trigger) and "几分钟" not in notice
                and ("不自行驾车" in notice if key == "chest" else backed("不要等吃糖后再看")),
                f"{name} {key} 长者急救必须先于等候、联系家人或吃糖")
    if key in ("dizzy", "chest", "glucoseChest", "glucoseDizzy", "glucoseSpeech", "glucoseSymptoms"):
        require(backed("先扶稳，确认有稳固的座位再坐下") and "马上停下、坐下" not in notice,
                f"{name} {key} 缺少安全落座条件或依据")
    if key in ("glucoseChest", "glucoseDizzy", "glucoseSpeech", "glucoseSymptoms"):
        stop = "意识不清或不能安全吞咽时，不要喂食、喂水，马上打 120"
        allow = "只有意识清醒、能安全吞咽时才可以吃糖"
        require(backed(stop) and backed(allow) and notice.index(stop) < notice.index(allow),
                f"{name} {key} 缺少口服条件或急救提示")


def product_spec(name, p, text, tables, params, bans):
    body = strip_generated(text)
    age, venue = p["age"], p["venue"]
    teen, senior = age == "a13", age == "a65"
    adult = not (teen or senior)
    gym = adult and venue == "gym"
    questions, variants, relax, schedule = [], [], [], []
    rest = ["stretch", "mindful", "breathe", "ride" if venue == "home" else "slow"]
    for head, rows in tables:
        for row in rows:
            require(row.get("范围") in SCOPE and len(row) == len(head), f"规则表的范围或列数有误 {row}")
            if not SCOPE[row["范围"]](p):
                continue
            quotes = evidence(row, name, body)
            if "挪课" in row:
                schedule.append(dict(moveDay=row["挪课"], recovery=row["恢复"], evidence=quotes))
                continue
            key = row["编号"]
            item = dict(id=key, evidence=quotes)
            if "派生参数" in row:
                data = json.loads(row["派生参数"])
                require(key in VARIANTS and data == VARIANTS[key] and
                        all(type(data[k]) is type(v) for k, v in VARIANTS[key].items()), f"{key} 派生与原文约定不符")
                item.update(label=row["名称"], **data)
                variants.append(item)
            elif "做法" in row:
                item.update(label=row["名称"], text=row["做法"], design="DAY_REST")
                for field, col in (("seconds", "秒"), ("week3Seconds", "第三周起秒")):
                    if row[col]:
                        item[field] = int(row[col])
                if key == "breathe":
                    item.update(inhaleSeconds=4, exhaleSeconds=6)
                relax.append(item)
            else:
                item.update(text=row["问题"], outcome=row["结论"], notice=row["提示"])
                if row["设计"]:
                    require(row["设计"] in params, f"未登记设计值 {key}")
                    item["design"] = row["设计"]
                for tag in row["标记"].split():
                    if tag == "medical":
                        field, value = "medical", True
                    elif tag in ("pain", "chest", "dizzy"):
                        field, value = "symptom", tag
                    elif tag in ("adult", "teen", "senior"):
                        field, value = "recovery", tag
                    else:
                        raise BuildError(f"当天状态：未知标记 {tag}")
                    require(field not in item, f"{name} {key} 重复标记 {field}")
                    item[field] = value
                if row["变体"]:
                    item["variants"] = row["变体"].split()
                if row["放松"]:
                    item["relax"] = rest if row["放松"] == "常用" else row["放松"].split()
                require(row["选休"] in ("", "是"), f"{key} 选休只能写是或留空")
                if row["选休"]:
                    item["optionalRest"] = True
                questions.append(item)
    require(len(schedule) == 1, f"{name} 挪课和恢复规则应有一条")
    # 急救提示会脱离正文独立显示。就医标记正确也不能把等待写成呼救的前提。
    if adult:
        emergency = "突发胸痛、胸闷、胸口压迫感或呼吸困难，在中国大陆立即拨打 120"
        no_wait = "不等症状缓解，不等保存、登录或同步"
        recovery_help = "突发胸痛、胸闷或呼吸困难，立即拨打 120，不等缓解，不自行驾车"
        require(recovery_help in schedule[0]["recovery"] and recovery_help in schedule[0]["evidence"],
                f"{name} 成人病后恢复缺少急救提示或依据")
        require("几分钟" not in schedule[0]["recovery"] and "胸痛、胸闷坐下休息" not in body,
                f"{name} 成人急救不能先等症状缓解")
    elif teen:
        help_first = "突发胸痛、胸闷、呼吸困难或晕倒，马上打 120，同时喊身边的大人"
        require(schedule[0]["recovery"].startswith(help_first) and help_first in schedule[0]["evidence"],
                f"{name} 青少年急救必须先于一般病后恢复提示")
    expected = ({"sleep", "pressure", "glucose", "glucoseChest", "glucoseDizzy",
                 "glucoseSymptoms", "glucoseSpeech", "tired"} if senior else
                {"testSoon", "tired", "cold", "pe", "exam", "hit-head", "head-medical", "hot"} if teen else
                {"overtime", "sleep", "alcohol", "cold", "tired", "reluctant", "time"} | (set() if gym else {"late"}))
    if not senior:
        expected.update(("postIll", "illChest"))
    require(unique(questions) == COMMON | expected, f"{name} 缺题或有不适用问题")
    expected_variants = ({"pe", "lower", "short", "hot"} if teen else set() if senior or gym else
                         {"short", "minimum-push", "minimum-squat"} | ({"grip"} if venue == "bw" else set()))
    vids, aids = unique(variants), unique(relax)
    require(vids == expected_variants, f"{name} 派生版本缺失或越界")
    if teen:
        # 配套程序按题号区分当日停练与跨日就医，按唯一原句核对减组课。
        hot = next(v for v in variants if v["id"] == "hot")
        require(hot["label"] == "天热少一组" and hot["evidence"] == [SUPPORT["hot"]],
                f"{name} 天热版名称或减组依据与配套程序不符")
        require(all(type(r.get("sets")) is int and r["sets"] > 1 for r in p["rows"]),
                f"{name} 天热少一组缺少适用依据，先核对单组或缺组数的动作")
    # 不允许漏掉恢复限制，也不能把原文限定为散步的一天改成自选训练。
    choices = ({"pe": ["pe"], "exam": ["short"], "cold": ["lower"], "hot": ["hot"]} if teen else
               {} if senior or gym else
               {"time": ["short"], "tired": ["short"], "reluctant": ["minimum-push", "minimum-squat"]})
    restrict = ({"testSoon": ["warmup"], "cold": ["warmup", "stretch"], "tired": ["stretch", "breathe"]}
                if teen else {} if senior else
                {"sleep": ["walk30"], "alcohol": ["stroll"], "cold": [],
                 **({} if gym else {"late": ["walk", "stretch"]})})
    times = ({"warmup": 360, "stretch": 240, "breathe": 180} if teen else {} if senior else
             {"stretch": 720, "mindful": 1200, "walk30": 1800, "breathe": 300, "stroll": None,
              "walk": 1200, "lunch": 900, **({"ride": 1200} if venue == "home" else {"slow": None})})
    require({x["id"]: x.get("seconds") for x in relax} == times and
            {x["id"]: x["week3Seconds"] for x in relax if "week3Seconds" in x} == ({"breathe": 300} if teen else {}),
            f"{name} 放松选项或计时与原文不符")
    kind = "teen" if teen else "senior" if senior else "adult"
    for q in questions:
        k = q["id"]
        require(q["text"] and q["notice"] and q["outcome"] in ORDER, f"{name} {k} 题目不完整")
        require(set(q.get("variants", [])) <= vids and set(q.get("relax", [])) <= aids, f"{name} {k} 选项不适用")
        require(q.get("symptom") == SYMPTOMS.get(k), f"{name} {k} 不适漏记或错记")
        require(q.get("medical", False) == (k in MEDICAL or (senior and k == "ill")), f"{name} {k} 就医标记错误")
        require(q.get("recovery") == (kind if k in ("ill", "postIll", "illChest") else None), f"{name} {k} 恢复条件错误")
        stop = k in COMMON or k in ("postIll", "illChest", "overtime", "hit-head", "head-medical") or senior
        outcome = ("生病停练" if k == "ill" else "今天不练" if stop else "按非训练日过" if k not in choices
                   else "最低可行" if k == "reluctant" else "精简版")
        optional = k in ({"cold", "pe"} if teen else set() if senior or gym else {"tired", "reluctant"})
        require(q["outcome"] == outcome and q.get("variants", []) == choices.get(k, [])
                and q.get("optionalRest", False) == optional, f"{name} {k} 结论或版本与规则不符")
        if adult and k in ("illChest", "chest"):
            require(all(t in q["evidence"] for t in (emergency, no_wait, "不要自己走去医院或自行驾车"))
                    and f"{emergency}。{no_wait}，不自行驾车。" in q["notice"]
                    and "几分钟" not in q["notice"],
                    f"{name} {k} 成人急救提示或依据不符")
        if k in ("hit-head", "head-medical"):
            question = "今天撞过头" if k == "hit-head" else "症状还没完全消失或医生还没同意恢复"
            require(question in q["text"] and all(t in q["notice"] for t in ("告诉家长", "马上打 120", "马上去医院")),
                    f"{name} {k} 缺少撞头停练条件或急救提示")
            if k == "head-medical":
                require("撞头后" in q["text"] and "症状完全消失且医生同意" in q["notice"], f"{name} 缺撞头后恢复条件")
        if k == "hot":
            require("天热" in q["text"] and "每个正式动作少做一组" in q["notice"], f"{name} 缺少天热减组提示")
        if teen or senior:
            check_emergency(name, age, q)
        expected_rest = restrict.get(k, rest if adult and (k in ("tired", "reluctant") or (gym and k == "time")) else [])
        require(q.get("relax", []) == expected_rest, f"{name} {k} 放松选项与规则不符")
    if not senior:
        require("新出现关节肿痛或一侧小腿突然又肿又疼，今天不要练" in body, f"{name} 漏了停练原句")
    require(p.get("lessonCatalog", {}) == lesson_catalog.for_plan(name, p), f"{name} 课名表不符")
    if "grip" in vids:
        rows = [r for r in p["rows"] if r["day"] == "D" and r["block"] == "circuit" and r["order"] == 3]
        grip = next(v for v in variants if v["id"] == "grip")
        require(grip["label"] == p["lessonCatalog"]["D"]["title"] + "中握力累了换超人式", f"{name} 握力替换课名不符")
        require(rows and all(set(r["moves"]) == {"table-row", "door-row"}
                             and grip["breathing"] in r["breathing"]
                             and any(q in r["breathing"] and grip["breathing"] in q for q in grip["evidence"])
                             and all(any(q in r["evidence"][str(w)] for q in grip["evidence"]) for w in r["weeks"])
                             for r in rows),
                f"{name} 握力替换的位置或节奏不符")
    spec = dict(age=age, venue=venue, questions=questions, variants=variants, relax=relax, **schedule[0])
    spec["moveRule"] = "peNextDay" if teen else "none" if senior else "sameWeekFreeDay"
    spec["recoveryRule"] = (dict(kind=kind, doctor=True, restartWeek=1) if senior else
                            dict(kind=kind, waitHoursAfterFever=48, firstHalf=True) if adult else
                            dict(kind=kind, waitDaysAfterEnergyAndAppetiteReturn=2, firstHalf=True))

    def line(fragment):
        lines = [s for s in body.splitlines() if fragment in s]
        require(len(lines) == 1, f"{name} 排课原句应唯一：{fragment}")
        spec["evidence"].append(lines[0])
        return lines[0].removeprefix("- ").replace("**", "")

    if senior:
        question = "记性明显变差、容易糊涂（这种情况要家人全程陪着练）"
        require("- " + question in body and "医生明确同意独练" in body and
                "任一项不满足或拿不准，要有人全程在旁，没人陪就先不练" in body, f"{name} 缺陪护条件")
        spec["companionQuestion"] = question
        spec["existingFallCheck"] = "最近摔倒过还没告诉医生的，今天不练。先看医生，同意后再练平衡动作。"
    if teen:
        spec["school"] = dict(exam=line("考试周练 2 次"), highSchool=line("周末挑一个没补课"),
                              beforeTest=line("不做 A 日，不换新动作"), movePE=line("体育课跑跳多的那天"))
    if adult:
        spec["moveDay"] += line("晚归（19:30 后才到家）")
    spec["stretches"] = stretches.data(body, age, venue, p.get("lessonCatalog"))
    week_guides.add(spec, p, body)
    equipment.add(spec, p, body)
    unique(spec["variants"])
    bad = redlines.hits(bans, age, json.dumps(spec, ensure_ascii=False), False)
    require(not bad, f"{name} 界面红线 {bad}")
    return spec


def data(plans, read_product):
    tables = md_tables(PATH)
    require([head for head, _ in tables] == [
        "范围 编号 问题 结论 标记 变体 放松 选休 提示 依据 设计".split(),
        "范围 编号 名称 派生参数 依据".split(),
        "范围 编号 名称 秒 第三周起秒 做法 依据".split(),
        "范围 挪课 恢复 依据".split(),
    ], "当天规则缺表或表头不匹配")
    params, bans = load_params(), redlines.load()
    require("WEEK_GUIDE" in params, "没有登记排课和热身依据")
    require("DAY_COUNT" in params, "没有登记计数设计值")
    require("BAR_SITE" in params and "REDUCED_WEEK" in params and "GYM_SWAP" in params, "没有登记器材或减量设计值")
    by_name = {n: product_spec(n, p, read_product(n), tables, params, bans) for n, p in plans.items()}
    # 只用于已经完成的一练。普通课原有的半量、中断和安全限制仍需单独核对。
    counts = {k: dict(training=True, advance=not k.startswith("minimum-"), increase=False,
                      breaksGap=True, rotation=True, mastery=False) for k in (*VARIANTS, *equipment.SWAPS, *equipment.SITE_SWAPS, "low-bar")}
    for k in ("rest", "activity"):
        counts[k] = dict(training=False, advance=False, increase=False, breaksGap=False, rotation=False, mastery=False)
    return dict(version=1, outcomeOrder=ORDER, byProduct=by_name, counts=counts, countDesign="DAY_COUNT",
                limits=dict(oneWorkoutPerLocalDay=True, mergeSymptoms=True, mergeRecovery=True, mergeMedical=True,
                            chooseBeforeFirstPart=True, combineVariants=False, variantsDuringTrainingWeek=False))
