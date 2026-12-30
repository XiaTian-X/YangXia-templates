"""仅核对周三归档研究、现行发布物和合成周。没有读取档案、认可处方或写入发布物的入口。"""
import argparse
import hashlib
import json
import re
import sys
from datetime import date, timedelta
from collections import Counter
from itertools import permutations
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import stretches

PRODUCT = "18-39岁-居家版"
WED = date(2026, 11, 4)
FLEX = "下肢灵活性"
WALK = "稳态步行"
# 右侧例为独立核对项。左右对调只用来验证反例，不生成动作或修改原文。
CUES = (
    ("股四头肌", "右手抓右脚踝，拉右大腿前侧", "站立扶墙", "mayo"),
    ("腘绳肌", "右腿伸直，左腿屈膝，拉右大腿后侧", "坐地", "floor"),
    ("臀肌 · 仰卧 4 字", "右脚踝搭左膝，抱左大腿后侧，拉右臀", "仰卧", "nhs"),
    ("髋屈肌 · 跪姿弓步", "右膝在后跪地，拉右大腿根前侧", "膝下垫好", "hip"),
    ("小腿 · 弓步压墙", "右腿后撤伸直，拉右小腿肚", "双手扶墙", "mayo"),
)
TRANSITIONS = ("准备", "扶墙站立 → 坐地", "坐地 → 仰卧", "仰卧 → 单膝跪地", "跪姿 → 扶墙站立", "结束")
SIDES = tuple((name, side) for name, *_ in CUES for side in ("左", "右"))
RISING = "先侧身坐起来，停两三口气再站起来"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "重复字段")
    return result


def sources(dist):
    """按构建器口径核对正文与机器数据，另保留原字节摘要供跨仓逐件比对。"""
    hashes = {}

    def read(name):
        raw = (dist / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8")

    manifest = json.loads(read("manifest.json"), object_pairs_hook=unique)
    entry, = [p for p in manifest["products"] if p["name"] == PRODUCT]
    require(entry["file"] == PRODUCT + ".md" and entry["age"] == "a18"
            and entry["venue"] == "home" and entry["phase"] == "起始", "目标成品不符")
    text = read(PRODUCT + ".md")
    require(build.product_digest(text) == entry["contentSha256"], "成品摘要不符")
    require(build.DISCLAIMER in text and "只有“腿臀训练”后接“胸肩与核心”可以连着两天练" in text,
            "缺声明或相邻依据")
    require(any("有高血压（包括吃药控制住的）" in line and
                "做完趴着、躺着的动作，" + RISING in line
                for line in text.replace("**", "").splitlines()), "原起身保护已变，请重核地面转位")

    def machine(name):
        row, = [r for r in manifest["data"] if r["file"] == name]
        raw = read(name)
        data = json.loads(raw, object_pairs_hook=unique)
        require(data["format"] == row["format"] and data["version"] == manifest["version"]
                and build.data_digest(raw) == row["contentSha256"], name + " 与清单不符")
        return data

    plan = machine("data/plans.json")["products"][PRODUCT]
    ready = machine("data/rules.json")["readiness"]
    spec = ready["byProduct"][PRODUCT]
    machine("data/motions.json")
    require(plan["code"] == "a18·home" and plan["phase"] == "起始"
            and plan["segments"]["标准"]["days"] == list("ABCD")
            and set(plan["lessonCatalog"]) == {"A", "B", "C", "D", "B+C"}, "主课范围改变")
    require(spec["age"] == "a18" and spec["venue"] == "home"
            and spec["stretches"] == stretches.data(text, "a18", "home", plan["lessonCatalog"]),
            "拉伸表与正文不一致")
    require("每个 30 秒（需要分左右的两边各做一次）" in text and "各做一遍" in text
            and "20:00–20:20 | **主动恢复**" in text and "全身拉伸一轮（12 分钟" in text,
            "原非训练日用量或窗口已变，重核教学比较")
    return hashes, plan, spec


def table(md, start):
    header, = [line for line in md.splitlines() if line.startswith("| " + start + " |")]
    lines = md.split(header + "\n", 1)[1].split("\n\n", 1)[0].splitlines()
    require(all(s.startswith("|") and s.endswith("|") and s.count("|") == header.count("|")
                for s in lines), "核对表列数不符")
    return [[cell.strip() for cell in line[1:-1].split("|")] for line in lines[1:]]


def check_text(md, steps):
    require(md.startswith("# 周三下肢灵活性研究归档\n\n**仅供审阅，暂不排课。"
                          + build.DISCLAIMER + "** 原案未采用，不能照稿试练。")
            and "现行周五恢复选修沿用第六章全身拉伸整轮" in md, "缺归档状态或未区分现行全身拉伸")
    for phrase in ("不弹震、不憋气", "立即停止整次练习", "不等缓解、保存或同步",
                   "在中国大陆立即拨打 120", "不自行走去医院或驾车", "今天就不开始",
                   "不拼接两个结尾", "首版途中无声、无振动", "不能从计时、图示、点击顺序推定已做"):
        require(phrase in md, "缺保护文字：" + phrase)
    require("第三项吸气慢慢松开，稳定后再换侧" in md and "交腿" not in md, "核对仰卧退出原句")
    require("A → B → 候选、B → 候选 → C 两组三日" in md, "受影响的三日组合不全")
    require(md.count("| 顺序与动作 | 右侧例 | 左侧例 | 每侧保持秒 | 比较遍数 | 回位与换项 | 单项出处 |") == 1,
            "站椅版左右侧表头不符")
    require(not any(t in md for t in ("可以排课", "可以发布", "已获准开练")),
            "候选稿不得授权")
    for phrase in ("膝不能承托、手腕或肩不能撑地", "不能把跪姿换站姿当作整套问题已解",
                   "首版步行不撤换任何餐后活动", "不能可靠辨认就不开始", "不能补零",
                   "320 → 620 秒，净增 300 秒", "620 → 620 秒，净增零", "620 → 920 秒"):
        require(phrase in md, "候选限制或对照变更：" + phrase)
    refs = unique(re.findall(r"^\[([a-z]+)\]: (\S+)$", md, re.M))
    require(set(re.findall(r"\]\[([a-z]+)\]", md)) == set(refs), "核对来源引用")
    require(all(url.startswith("https://") or url in ("../../dist/" + PRODUCT + ".md",
                                                      "../../dist/data/rules.json")
                for url in refs.values()), "核对来源地址")
    rows = table(md, "动作")
    require(len(steps) >= len(CUES) and len(rows) == len(CUES)
            and "| 动作 | 右侧例 | 左侧例 | 吸气慢慢退出 | 支撑与限制 |" in md,
            "核对逐侧表")
    for row, (name, right, support, source), step in zip(rows, CUES, steps):
        exit_cue = step["breathing"].split("→")[-1].strip()
        require(step["name"] == name and step["perSide"] is True and row[0] == name, "原动作或顺序不符")
        require(row[1:3] == [right, right.translate(str.maketrans("左右", "右左"))], name + " 侧别不符")
        require("吸气，" + row[3] == exit_cue and support in row[4]
                and "][" + source + "]" in row[4], name + " 退出、支撑或来源不符")
    reading = table(md, "阅读顺序")
    require([r[0] for r in reading[1::2]] == list(TRANSITIONS[1:]), "桌面正文的转位或结束不全")
    transfers = table(md, "环节")
    require(tuple(r[0] for r in transfers) == TRANSITIONS, "准备、转位或结束不全")
    for row, source in zip(transfers, ("aha", "down", "down", "up", "up", "finish")):
        require("][" + source + "]" in row[1] and row[2], "缺转位依据或限制")


def comparison(md, spec):
    seq = spec["stretches"]
    rest = seq["rest"]["steps"]
    check_text(md, rest)
    by_day = {}
    for day in (*"ABCD", "rest"):
        steps = seq[day]["steps"]
        paired = unique([(s["name"], s["seconds"]) for s in steps if s["perSide"]])
        by_day[day] = [paired.get(n, 0) for n, *_ in CUES]
    total = [sum(col) for col in zip(*(by_day[d] for d in "ABCD"))]
    combined = [a + b for a, b in zip(total, by_day["rest"])]
    a, b, c, d, r = (by_day[key] for key in (*"ABCD", "rest"))
    require(b == c == [0] * 5, "原上肢课有同名保持，需重核")
    table_rows = table(md, "原场景")
    require(len(table_rows) == 6, "缺原场景")
    for row, counts in zip(table_rows, (a, b, d, total, r, combined)):
        x, y, z, hip, calf = counts
        require(x == y == hip and z == calf and row[1:] == list(map(str, (x, z, 2 * sum(counts)))),
                "每侧用量或合计不符：" + row[0])
    lower = sum(r) * 2
    other = sum(s["seconds"] * (2 if s["perSide"] else 1) for s in rest[5:-1])
    end = rest[-1]
    require((lower, other, end["name"], end["perSide"], end["seconds"]) ==
            (300, 180, "猫牛式和婴儿式", False, 240), "原恢复共用段或分项不符")
    full = lower + other + end["seconds"]
    require("五项 300 秒、另四项 180 秒、猫牛式和婴儿式共用 240 秒，原表共 720 秒" in md,
            "核对原恢复分项说明")
    return dict(moves=[n for n, *_ in CUES], perSide=by_day, lower=lower, rest=full,
                remaining=full - lower, afterTotal=2 * sum(total), withRest=2 * sum(combined))


SUPPORTS = ("可轻松走动", "脚下防滑", "扶墙单脚站稳", "同侧抓踝", "肩腕支撑", "膝下承托",
            "坐地仰卧和抱腿", "能侧身坐起并稳住", "上下地面有固定支撑", "熟悉换膝和四次转位", "左右都能扶稳换膝", "椅子不挡膝脚且不用移椅",
            "任一侧能独立安全退出", "在地面也能求助")


def review_conditions(supports, *, day_normal, prior_stop=False, alternatives=()):
    """仅比较合成条件。不作筛查，不记录个人答案，也不向课表授权。"""
    return _support_check(SUPPORTS, supports, day_normal, prior_stop, alternatives)


def _support_check(required, supports, day_normal, prior_stop, alternatives):
    if prior_stop is True:
        return "停止"
    if prior_stop is not False or day_normal is not True:
        return "按原限制或待核"
    if alternatives not in ((), []) or not isinstance(supports, dict) or set(supports) != set(required):
        return "不开始"
    if any(ok is not True for ok in supports.values()):
        return "不开始"
    return "仅支撑条件齐全"


ORIGINAL = ("站", "地坐", "仰卧", "跪", "站")
CHAIR = ("站", "椅坐", "椅坐", "站", "站")
GROUPED = ("站", "站", "站", "椅坐", "椅坐")
FLOOR = {"地坐", "仰卧", "跪"}


def route_counts(positions, finish="站"):
    """从站立开始，按指定结束姿势计数。换侧及承托变化另列。"""
    require(len(positions) == len(CUES) and set(positions) <= FLOOR | {"站", "椅坐"}
            and finish in ("站", "椅坐"), "姿势表不全")
    pairs = list(zip(("站", *positions), (*positions, finish)))
    return dict(down=sum(a not in FLOOR and b in FLOOR for a, b in pairs),
                up=sum(a in FLOOR and b not in FLOOR for a, b in pairs),
                changes=sum(a != b for a, b in pairs),
                sit=pairs.count(("站", "椅坐")), rise=pairs.count(("椅坐", "站")))


def contact_comparison(items, order, *, chair_only=False):
    """只数连续动作之间的器物和接触位置。手、脚及负重方式须另外核对。"""
    require(sorted(order) == list(range(len(GROUPED))), "对照必须保留五项")
    if chair_only:
        surfaces = ["椅背", "椅背", "椅背", "椅座", "椅座"]
        supports = ["单手扶椅背", "双手扶椅背", "单手扶椅背", "椅面", "椅面"]
    else:
        surfaces = ["墙", "椅背", "墙", "椅座", "椅座"]
        supports = ["单手扶墙", "扶椅背", "双手扶墙", "椅面", "椅面"]
    surfaces = [surfaces[i] for i in order]
    objects = ["墙" if s == "墙" else "椅" for s in surfaces]
    supports = [supports[i] for i in order]

    def changes(seq):
        return sum(a != b for a, b in zip(seq, seq[1:]))

    names = [items[i]["name"] for i in order]
    if chair_only:
        names = [name.replace("扶墙", "扶椅背") for name in names]
    return dict(moves=names, surfaces=surfaces,
                objectChanges=changes(objects), surfaceChanges=changes(surfaces),
                postureChanges=route_counts([GROUPED[i] for i in order], "椅坐")["changes"],
                supportChanges=changes(supports), handChanges=None, clearApproachRequired=True, approved=False)


def grouped_example(md, refs):
    """三站两坐只对照单项来源。不能复用原五项的入口、计时或结案判定。"""
    examples = (
        ("扶墙股四头肌", "左手扶墙，右手抓右脚踝", "右大腿前侧", "双脚站稳", "rest", "mayostand"),
        ("站姿髋屈肌", "一手扶椅背，另一手扶髋", "右侧髋前", "退回原前后站姿", "tamu", "osuhip"),
        ("扶墙小腿", "双手扶墙，右脚后撤", "右小腿后侧", "收回后脚", "osucalf", "five"),
        ("椅坐四字", "右脚踝搭左大腿，左脚踩稳", "右臀", "先坐直，再解开搭腿", "tamu", "qchair"),
        ("椅坐腘绳肌", "左脚踩地，双手轻扶左大腿", "右大腿后侧", "收回伸出的脚", "osuham", "mayosit"),
    )
    for key, suffix in (("osucalf", "walkwitheaseleaderguide.pdf#page=10"),
                        ("osuham", "walkwitheaseleaderguide.pdf#page=11"),
                        ("osuhip", "walkwitheaseleaderguide.pdf#page=12"),
                        ("pitt", "reboot-4-move-muscles.pdf#page=16"), ("tamu", "deskexercises.pdf#page=1"),
                        ("qchair", "/seated-figure-4-stretch/")):
        require(refs.get(key, "").endswith(suffix), "核对站椅原始出处：" + key)
    section = md.split("### 旧三站两坐顺序对照", 1)[-1].split("### 预读", 1)[0]
    for clause in ("一次坐下，课内不要求起立", "另一手不压膝", "最后坐稳、自然呼吸",
                   "髋关节置换后两种四字均不做", "不能确认适用", "不导出原因",
                   "椅子无轮、不滑", "新动作不套原约 2 秒进入", "用量须另行核定",
                   "不能把五个出处合为授课依据", "不靠试做取得资格"):
        require(clause in section, "免下地限制缺失：" + clause)
    rows = table(section, "三站两坐")
    require(len(rows) == len(examples), "三站两坐缺项")
    items = []
    for row, (name, support, side, exit_cue, ref, other) in zip(rows, examples):
        move, text, leave, seconds, basis = row
        require(move == name and support in text and side in text and exit_cue in leave and seconds == "30"
                and all("][" + k + "]" in basis for k in (ref, other)), "站椅版的支撑、辨侧、退出或证据改变：" + name)
        items.append(dict(name=name, support=support, rightTarget=side, exit=exit_cue,
                          examplePerSide=int(seconds), exampleRef=ref))
    counts = Counter(route_counts(order, "椅坐")["changes"] for order in permutations(GROUPED))
    base = contact_comparison(items, (0, 1, 2, 3, 4))
    nearby = contact_comparison(items, (0, 2, 1, 3, 4))
    require(" → ".join(nearby["moves"]) in section and all(" → ".join(x["surfaces"]) in section
            for x in (base, nearby)) and "跨器物从三次减到一次" in section and
            "接触位置计，从三次减到两次" in section and "由单手扶墙变双手扶墙" in section and
            "主要支撑方式都变三次" in section and
            "绕到椅前再平稳落座" in section and "不据此选课" in section, "不能把换器物等同换手或坐站")
    return dict(positions=list(GROUPED), transitions=route_counts(GROUPED, "椅坐"),
                contacts=base, wallTogether=nearby,
                withLaterStand=route_counts(GROUPED), items=items,
                numberOfOrdersByChanges={str(k): v for k, v in sorted(counts.items())},
                exampleHolds=sum(item["examplePerSide"] * 2 for item in items),
                entrySeconds=None, fullDuration=None, inheritDose=False, autoReplace=False,
                approved=False, finish="坐稳结束，不要求起立", requiresSeparateReview=True)


# 送审稿用原动作名称核对，不能用原地面动作的索引、退出或时间预算。
SEATED_ID = "wall-first-seated-v2"
PREVIOUS_SEATED_ID = "wall-first-seated-v1"
PREVIOUS_DRAFT = "8418951a467af8d9b7dde1447c92afbddbaa808e5dbd498d6741757a979cedad"
FIGURE_IMAGE = "eba75dd6af0c732e7f44b44f512f42fcda8de8f70f0d6582801ff5b2d5411427"
FIGURE_HANDS = "搭起的腿，一手在踝附近，另一手在膝附近，不向下压膝"
SEATED_KEYS = ("quad", "calf", "hipFlexor", "glute", "hamstring")
SEATED_MOVES = ("扶墙股四头肌", "扶墙小腿", "站姿髋屈肌", "椅坐四字", "椅坐腘绳肌")
SEATED_RETURNS = {
    "椅坐四字": ("坐直", "解除搭腿", "双脚放平", "坐稳"),
    "椅坐腘绳肌": ("坐直", "收回伸出的脚", "双脚放平", "坐稳"),
}
SEATED_STAGES = ("准备", "双脚回稳改双手扶墙", "离墙到椅后", "椅后回稳", "绕到椅前定位",
                 "可控落座", "解腿放脚后在椅面靠前坐稳", "坐稳、自然呼吸并核对不适")
SEATED_SUPPORTS = ("平地走动与防滑", "两侧单脚扶墙抓踝", "双手扶墙", "椅背稳定支撑",
                   "独立松手绕行和定位", "自主慢坐和离座", "无轮无扶手且不滑的椅子",
                   "两侧搭腿与解开", "坐稳伸腿和回正", "站坐都能求助", "既有限制已核且适用")
SEATED_GAPS = ("椅后到坐稳、两侧退出及独立离开的适用性未实核", "教学量有分项和组合旁证，完整组合适用性待核定",
               "含转位、回稳、重读和结束的实际时长未知", "同周实际负荷和相邻组合待核")


def seated_conditions(supports, *, route=None, day_normal, prior_stop=False, alternatives=()):
    """合成反例专用。既有条件不明时不要求试做，也不回传个人答案。"""
    if prior_stop is not True and route != SEATED_ID:
        return "不开始"
    return _support_check(SEATED_SUPPORTS, supports, day_normal, prior_stop, alternatives)


def dose_comparison(section, items, prep):
    """从各行的单次保持量逐项算。三行都是对照，不产生排课次数、用时或替代方案。"""
    for clause in ("用途限教学熟悉", "不能称为改善柔韧性的最低有效剂量", "同一轮五项每侧各一次 30 秒",
                   "11 名有活动基础的男大学生", "伸髋肌一项不是椅坐四字", "由实验者在仰卧或俯卧位协助",
                   "20 秒间隔和 500 秒整段均不移用", "它没列本稿站髋", "本稿一遍不适用，退回重审",
                   "当次增加活动范围建议至少两次", "不能把两侧的 30 秒相加", "窗口剩余不能转成重复额度"):
        require(clause in section, "组合用量依据或适用范围不符：" + clause)
    scenarios = (("teaching", "教学熟悉", (1, 1, 1, 1, 1)),
                 ("repeatFigureFour", "仅四字重复", (1, 1, 1, 2, 1)),
                 ("repeatAll", "全部重复", (2, 2, 2, 2, 2)))
    rows = table(section, "方案")
    require(len(rows) == len(scenarios) and prep == 300, "对照档位或准备量不符")
    result = []
    for row, (scenario, title, reps) in zip(rows, scenarios):
        bilateral = [item["examplePerSide"] * 2 * n for item, n in zip(items, reps)]
        turns, hold = 2 * sum(reps), sum(bilateral)
        standing, subtotal = prep + sum(bilateral[:3]), prep + hold
        purpose = "旧案主对照" if title == "教学熟悉" else "只作对照"
        require(row == [title, "、".join(map(str, reps)), str(turns), str(hold), str(standing), str(subtotal), purpose],
                "重复次数、单侧用量或已知小计不符：" + title)
        result.append(dict(route=SEATED_ID, scenario=scenario, name=title, purpose=purpose,
                           timesPerSide=list(reps), holdCount=turns,
                           bilateralSeconds=bilateral, holdSeconds=hold, standingSubtotalSeconds=standing,
                           subtotalSeconds=subtotal, exitSeconds=None, fullDuration=None, fitsSlot=None,
                           publishable=False))
    require(result[0]["timesPerSide"] == [x["timesPerSide"] for x in items], "正文与送审量不符")
    return result


def seated_load(md, items, comparison):
    """仅以原课后表各一遍为对照。方案中换做法的三项绝不对齐原名相加。"""
    by_day = comparison["perSide"]
    aligned = {}
    for i, source_index in enumerate((0, 4)):
        name = comparison["moves"][source_index]
        require(name == ("股四头肌", "小腿 · 弓步压墙")[i] and items[i]["name"] == SEATED_MOVES[i],
                "同名项目定位不符")
        individual = {d: by_day[d][source_index] for d in "ABCD"}
        before = sum(individual.values())
        added = items[i]["examplePerSide"] * items[i]["timesPerSide"]
        require(added == by_day["rest"][source_index] and
                f"{name.split()[0]}每侧从 {before} 秒到 {before + added} 秒" in md, "核对同名保持：" + name)
        aligned[SEATED_KEYS[i]] = dict(originalPerSide=individual, before=before, added=added, after=before + added)
    separate = {k: 2 * item["examplePerSide"] * item["timesPerSide"] for k, item in zip(SEATED_KEYS[2:], items[2:])}
    before, after = (2 * sum(a[k] for a in aligned.values()) for k in ("before", "after"))
    require(f"两项双侧合计从 {before} 秒到 {after} 秒" in md and
            f"三个换姿势项目的 {sum(separate.values())} 秒另列，不并入原动作" in md, "主课和换姿项目混计")
    return dict(alignedPerSide=aligned, separateBilateral=separate, actualSeconds=None,
                observedSupportLoad=None, replacesLunch=False, adjacentApproved=False)


def seated_candidate(md, route, teaching):
    """一份研究对照，校验动作、证据、两侧退出和时长的口径；不生成任何课件。"""
    refs = unique(re.findall(r"^\[([a-z]+)\]: (\S+)$", md, re.M))
    ucb = "https://uhs.berkeley.edu/sites/default/files/wellness-mindfulstretchingguide.pdf"
    targets = {
        "ucham": ucb + "#page=16", "ucpretzel": ucb + "#page=17",
        "hss": "https://www.hss.edu/health-library/move-better/seated-stretches",
        "turnchair": "https://www.uhsussex.nhs.uk/resources/how-do-i-use-my-crutches-fully-weight-bearing/",
        "aaoschair": "https://www.orthoinfo.org/bodypart/kneelower-leg/knee-conditioning-program/",
        "unmcchair": "https://www.unmc.edu/cctr/community/proactive/fourtypes/flexibility_3_standing_quad_stretch.pdf",
        "chairbase": "https://www.nhs.uk/live-well/exercise/strength-exercises/",
        "qchair": "https://hw.qld.gov.au/physical-activity/seated-figure-4-stretch/",
        "qphoto": "https://hw.qld.gov.au/wp-content/uploads/2026/09/HWQld-Exercise-SeatedFigure4Pose-1240x750px-1.jpg",
        "hokkaido": "https://eprints.lib.hokudai.ac.jp/repo/huscap/all/17085/JS%26CR8-48.pdf#page=6",
        "hoktable": "https://eprints.lib.hokudai.ac.jp/repo/huscap/all/17085/JS%26CR8-48.pdf#page=24",
        "consensus": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12305623/",
        "tamu": "https://tamut.edu/administration/human-resources/benefits/wellness-files/deskexercises.pdf#page=1",
    }
    for key, link in targets.items():
        require(refs.get(key) == link, "三站两坐引用失配：" + key)
    section = md.split("## 周三原案的三站两坐\n", 1)[-1].split("## 原地面版对照与退出", 1)[0]
    require(md.count("## 周三原案的三站两坐\n") == 1 and f"旧案以三站两坐为主对照，编号 `{SEATED_ID}`" in md and
            "原五项与其他排法仅作对照" in md and "### 旧三站两坐顺序对照" in md and
            "旧排列只供比较" in md and "只作桌面核定，禁止据此试练" in section, "旧案主对照与其他路线未分开")
    for clause in ("尚未作选择、午间原项保留", "无轮、无扶手、靠背可靠、椅脚不滑不翘",
                   "站坐两处均可求助", "需要连续支撑", "髋关节置换后不做四字", "髋膝有伤、不能交叉腿",
                   "不采集或导出原因", "单独轻松走动的比较值是 5 分钟", "不与午间散步共用",
                   "不设固定换侧秒数", "未移用拐杖", "不能充作同一落点的直接证据",
                   "图示只辨位置，不推断承重、握力或指定左右手", "不能靠手压膝、抬腿或强拉",
                   "该页列 30–60 秒、建议重复 2–4 次，不能将一次写成它的完整建议",
                   f"原图 1240 × 750，SHA-256 为 `{FIGURE_IMAGE}`", f"旧稿摘要 `{PREVIOUS_DRAFT}`",
                   f"`{PREVIOUS_SEATED_ID}` 的“双手轻放大腿”仅供核对旧稿", "不得借旧版证明新版",
                   "先解腿放脚，能够稳坐调整才继续",
                   "仍在保持前，不能把它当退出", "仅旁证退出先后，不移用手位、座面、搭腿位置或用量",
                   "最后一侧放松回正、收回伸出的脚、双脚放平、坐稳并自然呼吸",
                   "课内不强制起立，不加一轮", "仍需能安全起身", "失稳、疼痛或其他不适先停",
                   "急症不等回位、保存或同步", "整课时长未知", "此对照不继承剂量"):
        require(clause in section, "缺三站两坐的适用边界：" + clause)
    bridge = ("双脚稳稳承重，已能独立站稳，才松开椅背", "沿净空一侧绕到座面前",
              "小步转身，确认腿后方是椅座，双脚站稳", "缓慢坐下，确认坐稳、双脚放平才搭腿")
    places = [section.find(c) for c in bridge]
    require(all(a < b for a, b in zip([-1] + places, places)), "松手、定位和慢坐不能省略或倒置")
    grouped = route["grouped"]
    require(grouped["wallTogether"]["moves"] == list(SEATED_MOVES), "墙边相邻路线不符")
    expected = (
        ("左手扶墙，右手抓右踝，膝靠拢，认右大腿前侧", ("慢慢松手放脚", "双脚站稳后才换扶墙手"), ("rest", "five", "mayo")),
        ("双手扶墙，右脚后撤，右脚跟贴地，左膝微屈，认右小腿后侧", ("前膝不越脚尖", "收回后脚", "双脚站稳后再换边"), ("rest", "five", "osucalf")),
        ("左脚在前，右脚在后，右脚尖略向内，认右髋前侧", ("一手扶稳椅背，另一手扶髋", "退回原前后站姿", "收脚站稳再换侧"), ("tamu", "osuhip")),
        ("右脚踝搭左大腿，左脚踩稳，认右臀", (FIGURE_HANDS, "先坐直，再解开搭腿，双脚放平、坐稳再换侧"),
         ("qchair", "qphoto", "tamu")),
        ("右腿前伸，右脚跟着地，左脚踩稳，双手轻扶左大腿，认右大腿后侧",
         ("背部平直", "先回正，再收回伸出的脚，双脚放平、坐稳再换侧", "不应有压迫感"),
         ("osuham", "mayosit", "ucham", "hss")),
    )
    items = []
    rows = table(section, "顺序与动作")
    require(len(rows) == len(expected), "三站两坐必须有且仅有五项")
    for name, row, (right, controls, evidence) in zip(SEATED_MOVES, rows, expected):
        move, a, b, seconds, repeats, exit_text, basis = row
        require(move == name and a == right and b == right.translate(str.maketrans("左右", "右左")),
                "三站两坐次序、支撑或实际侧别不符：" + name)
        require((seconds, repeats) == ("30", "1") and all(t in exit_text for t in controls)
                and tuple(re.findall(r"\]\[([a-z]+)\]", basis)) == evidence, "比较量、退出或出处改变：" + name)
        if name == "椅坐四字":
            require(exit_text == f"从坐直、双脚放平开始。{FIGURE_HANDS}。肩放松，挺胸，舒适时才从髋轻缓前倾。"
                    "先坐直，再解开搭腿，双脚放平、坐稳再换侧或调整坐姿", "椅坐四字版本或退出手位不符")
        items.append(dict(name=name, right=a, left=b, examplePerSide=int(seconds), timesPerSide=int(repeats),
                          exit=exit_text, doseRef="tamu" if name == "椅坐四字" else evidence[0], references=list(evidence)))
    prep = teaching["preparation"]["comparisonSeconds"]
    bilateral = [2 * x["examplePerSide"] * x["timesPerSide"] for x in items]
    hold, upright = sum(bilateral), prep + sum(bilateral[:3])
    require(hold == grouped["exampleHolds"] and f"十侧共 {hold} 秒" in section and
            f"已知小计为 {prep + hold} 秒" in section and f"准备合计 {upright} 秒" in section,
            "已知时长与站立小计不符")
    chair = contact_comparison(items, range(5), chair_only=True)
    require("器物变换由一次减至零" in section and "椅背承受连续三项不同方向的力" in section and
            "不能假设和墙一样可靠" in section, "全椅对照缺少限制")
    evidence = {k for row in items for k in row["references"]}
    evidence.update(("light", "aha", "chairbase", "turnchair", "chairglute", "pitt", "cool", "aaoschair", "unmcchair"))
    evidence.update(("hokkaido", "hoktable", "adulttrial", "consensus", "acsm", "ucpretzel"))
    require(all("][" + key + "]" in section for key in evidence), "缺站椅核对来源")
    return dict(route=SEATED_ID, reviewOnly=True, publishable=False, approved=False, autoReplace=False,
                handBasis=dict(steps="qchair", illustration="qphoto", sha256=FIGURE_IMAGE, position=FIGURE_HANDS,
                               pressureInferred=False, fixedLeftRight=False, observed=None),
                previous=dict(route=PREVIOUS_SEATED_ID, sha256=PREVIOUS_DRAFT, historicalOnly=True, reusable=False),
                doseComparison=dose_comparison(section, items, prep),
                independentExitObserved=False, scheduleEnabled=False,
                order=list(SEATED_MOVES), keys=list(SEATED_KEYS), items=items, references={k: refs[k] for k in sorted(evidence)},
                contacts=grouped["wallTogether"], transitions=grouped["transitions"],
                stages=list(SEATED_STAGES), seatTransfer=list(bridge), requiredSupports=list(SEATED_SUPPORTS),
                returnChecks={name: list(checks) for name, checks in SEATED_RETURNS.items()},
                finish="回正、收脚、双脚放平、坐稳、自然呼吸、核对不适，不强制起立",
                withLaterStand=grouped["withLaterStand"],
                timing=dict(preparationSeconds=prep, holdSeconds=hold, standingSubtotalSeconds=upright,
                            subtotalSeconds=prep + hold, entrySeconds=None, transferSeconds=None,
                            exitSeconds=None, fullDuration=None, fitsSlot=None),
                oneChairComparison=dict(contacts=chair, inheritDose=False, loadVerified=False,
                                        fullDuration=None, alternateAllowed=False),
                blockers=list(SEATED_GAPS), replacesLunch=False, actualDoseVerified=False, earnsCredit=False)


def route_proof(md, summary):
    refs = unique(re.findall(r"^\[([a-z]+)\]: (\S+)$", md, re.M))
    require(refs.get("michigan") == "https://hr.umich.edu/benefits-wellness/health-well-being/mhealthy/faculty-staff-well-being/health-conditions/back-pain-care/about-back-pain-self-care-practices/back-care-guide/stretching" and
            refs.get("apda", "").endswith("#page=27") and
            refs.get("ptstand", "").endswith("/getting-on-and-off-the-floor-from-a-standing-position-using-a-chair") and
            refs.get("ptseated", "").endswith("/getting-on-and-off-the-floor-from-a-seated-position-using-a-chair"),
            "原路、椅坐或剂量资料对应不符")
    for phrase in ("跨项变姿四次，只有一次下地、一次回站", "椅子不滑不翻、不挡膝脚",
                   "有可靠承托才能卸去前脚的负荷", "收回前腿回到双膝跪稳", "另一脚向前踩实",
                   "不能从当前侧安全离开，整节不开始", "在地面也够得着", "失稳和不适优先停止",
                   "不拿确认页冒充收尾", "过点不能反推未练", "缺退出性质的旧件先待核", "不按预留截止时间改写结果",
                   "未回位却有后续转位", "转位未完成却有下一项", "同项可任一侧先做",
                   "原页还要求骨质疏松、椎管狭窄或背部术后先咨询医疗人员", "髋关节置换者不要做该项",
                   "与本候选不压膝的边界冲突", "零次上下地面，一次坐下、一次起立，两次跨项变姿"):
        require(phrase in md, "路径、退出或免下地对照已变：" + phrase)
    exits = table(md, "所在位置")
    require([e[0] for e in exits] == ["走动或扶墙站立", "坐地或仰卧", "手膝支撑、双膝跪或半跪", "已停止或摔倒"],
            "退出位置不全")
    for (_, normal, stop), (a, b) in zip(exits, (("松手放脚", "不忙着操作手机"),
                                                ("原起身停顿照旧", "不要求先按图起身"),
                                                ("不必练另一侧", "不硬撑起身"),
                                                ("先保安全", "无法起身"))):
        require(a in normal and b in stop, "不能混用正常结束与失稳求助")
    chair = table(md, "对照动作")
    changes = []
    expected = (("椅坐腘绳肌", 30, "2–4", "伸直腿后侧", "chairham"),
                ("椅坐梨状肌", 30, "2–4", "搭腿侧臀部", "chairglute"),
                ("站姿髋屈肌", 20, "3", "后腿前侧", "standhip"))
    require(len(chair) == len(expected), "仅对照中间三个动作")
    for i, ((name, description, seconds, count, total, limit), (label, hold, repeats, side, ref)) in enumerate(
            zip(chair, expected), 1):
        lower = hold * int(repeats.split("–")[0]) * 2
        require((name, seconds, count, total) == (label, str(hold), repeats, str(lower))
                and side in description and "][" + ref + "]" in limit, "免下地姿势、剂量或出处变化")
        changes.append(dict(original=CUES[i][0], comparison=name, lowerBothSides=lower))
    original = 2 * sum(summary["perSide"]["rest"][1:4])
    alternative = sum(c["lowerBothSides"] for c in changes)
    require(f"三项对照共 {alternative} 秒，原三项 {original} 秒" in md, "不能把少下地当作减量")
    # 相同站姿的第一、五项仍是两种不同动作，不对排列去重。
    by_visits = Counter(route_counts(order)["down"] for order in permutations(ORIGINAL))
    evidence = ("ptstand", "ptseated", "ortho", "aurora", "backchain", "supported", "apda",
                "switch", "rise", "fall", "urgent", "china", "cool", "nhs", "michigan",
                "chairbase", "chairham", "chairglute", "standhip", "ucla", "tamu", "osucalf", "osuham",
                "osuhip", "mayostand", "mayosit", "rrc", "qchair", "pitt", "rest", "five")
    return dict(reviewOnly=True, publishable=False, sources={k: refs[k] for k in evidence},
                grouped=grouped_example(md, refs),
                original=dict(positions=list(ORIGINAL), transitions=route_counts(ORIGINAL),
                              numberOfOrdersByFloorVisits={str(k): v for k, v in sorted(by_visits.items())},
                              sideChanges=len(CUES), exits=len(SIDES), exitCases=exits,
                              teachFirstTransfer=False, preserveSupport=True, finishWithLastSide=True),
                chair=dict(positions=list(CHAIR), transitions=route_counts(CHAIR), changes=changes,
                           originalThree=original, externalThree=alternative,
                           inheritDose=False, autoReplace=False, courseSeconds=None))


# 三、四项的体位和用量来源不同。外部材料只对照原表，不能据论文组数开课。
def teaching_case(md, spec, summary):
    references = unique(re.findall(r"^\[([a-z]+)\]: (\S+)$", md, re.M))
    expected = {
        "light": "https://www.mayoclinic.org/healthy-lifestyle/fitness/in-depth/stretching/art-20047931",
        "adulttrial": "https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2024.1486901/full",
        "hiptrial": "https://link.springer.com/article/10.1186/s12891-024-07988-9",
        "interval": "https://pubmed.ncbi.nlm.nih.gov/31088753/",
        "ortho": "https://www.orthopedicone.com/wp-content/uploads/2021/04/Ortho-ONE_Instructions-Getting-Up-Down.pdf",
    }
    require(all(references.get(k) == link for k, link in expected.items()), "核对准备、重复次数与间隔来源")
    for phrase in ("先轻松走动 5 分钟", "每侧保持 30 秒，各做一次", "没有固定秒数，不表示零秒",
                   "不能与午餐后散步共用一次记录", "仅限这次教学收尾，不推定身体已恢复", "三者只取一项",
                   "不能把上限、估计或窗口写成整课时长", "出现不适按前页停止提示处理", "不自行延时补量",
                   "已经熟悉这些转位、能独立完成", "转换前先有承托", "不能证明换手时可以无支撑",
                   "午间原单 12:40–12:55 照旧", "20:00–20:20 是主动恢复窗口",
                   "给下面五项同一轮中的用量", "不设固定休息或强制起身",
                   "自行补记的其他运动即使没有不适也须另核", "原草稿单列，不默默覆盖"):
        require(phrase in md, "缺教学条件：" + phrase)
    reading = table(md, "阅读顺序")
    dose = table(md, "分项")
    names = summary["moves"]
    require([row[0] for row in reading] == [item for pair in zip(names, TRANSITIONS[1:]) for item in pair],
            "正文须逐项列退出、四次转位与结束")
    require([row[0] for row in dose] == names, "五项教学量的动作与顺序")
    steps = spec["stretches"]["rest"]["steps"]
    positions = []
    for index, (name, _, _, pose) in enumerate(CUES):
        row = dose[index]
        _, words, source = reading[index * 2]
        step = steps[index]
        start, hold, exit_cue = [s.strip() for s in step["breathing"].split("→")]
        seconds = step["seconds"]
        require(step["name"] == name and step["perSide"] is True and type(seconds) is int
                and seconds == 30 and row[1:3] == [str(seconds), "1"], "每侧一次，按原恢复核对：" + name)
        require(start.endswith("（约 2 秒）") and hold == "停住 30 秒：慢慢深呼吸，呼气时再放松一点",
                "进入和保持不能合并：" + name)
        require("吸气" in words and exit_cue.split("，")[-1] in words and "][" + pose + "]" in source,
                "正文退出或动作来源不符：" + name)
        research = "hiptrial" if name == "髋屈肌 · 跪姿弓步" else "adulttrial"
        require("][" + research + "]" in row[3] and "][" + pose + "]" in row[3], "剂量和体位来源不符：" + name)
        require("两组" in row[4] if research == "hiptrial" else "同量" in row[4], "外部用量适用限度：" + name)
        positions.append(dict(name=name, perSide=seconds, timesPerSide=1, approximateEntry=2,
                              exit=exit_cue, source="rest", pose=pose, comparison=research,
                              limit=row[4]))
    require(RISING in md and "不换算成秒数，不屏息" in md and "也适用于中途退出" in md and
            "未确认时保留同一提示是本项目的保守取舍" in md and
            "明确没有高血压也要核对支撑、侧身坐稳、换膝和回站条件" in md and
            "不提问、不保存、不导出个人条件" in md and
            "每个人都要核对侧身坐起时的承托" in reading[5][1] and
            "有高血压（包括吃药控制住的）或情况不确定时，先侧身坐起来，停两三口气。" in reading[5][1] and
            "头晕或不稳就停，不勉强起身" in reading[5][1] and "][rise]" in reading[5][2] and
            references.get("rise", "").endswith("/dist/" + PRODUCT + ".md#L705-L711"),
            "回站和中途退出均须核对原起身保护")
    transfers = []
    links = (("ptstand", "把腿伸到身前"), ("ptstand", "双臂承托着慢慢降到侧卧"),
             ("aurora", "靠手肘和手臂承托"), ("ortho", "双脚着地"))
    for row, (ref, anchor) in zip(reading[1:-1:2], links):
        require("][ortho]" in row[2] and "][" + ref + "]" in row[2] and anchor in row[1]
                and "秒" not in row[1], "缺转位来源或添加倒数")
        transfers.append(dict(change=row[0], reference=ref, boundary=row[2], autoAdvance=False))
    require("右脚踝搭在左膝上，双手抱左大腿后侧" in reading[4][1]
            and "换边后抱右大腿，拉左臀" in reading[4][1]
            and "稳稳回到原跪姿后" in reading[6][1]
            and "不另加一组" in reading[-1][2] and "双脚站稳、呼吸自然" in reading[-1][1], "正文侧别、换膝或收尾不符")
    for day in ("B", "C"):
        warm = {x["name"] for x in spec["warmups"][day]["steps"]}
        require({"猫牛式", "髋绕环", "前后摆腿", "空蹲", "臀桥"} <= warm,
                "不能从同名静态保持为零推断原热身，重新核对 " + day)
    # 仅对比时间构成。转位、回位和等待都按实际发生，不分配固定秒数。
    warm_seconds = 5 * 60
    entry = sum(p["approximateEntry"] * 2 for p in positions)
    held = sum(p["perSide"] * p["timesPerSide"] * 2 for p in positions)
    known = warm_seconds + entry + held
    require(held == summary["lower"] and f"已知部分约 {known} 秒" in md
            and f"窗口余约 {20 * 60 - known} 秒" in md
            and f"12 分钟余约 {summary['rest'] - known} 秒" in md, "核对时段差额")
    return dict(purpose="辨认、控制和回位的教学对照", positions=positions, transfers=transfers,
                requiredSupports=list(SUPPORTS), alternatives=[], noAutomaticResume=True,
                originalLunch=["12:40", "12:55"],
                evidence={k: references[k] for k in ("five", "rest", "clock", "light", "aha", "mayo",
                          "floor", "nhs", "hip", "switch", "adulttrial", "hiptrial", "down",
                          "up", "may", "kpath", "ortho", "interval", "cool", "china", "safety", "rise",
                          "ptstand", "aurora", "apda", "fall")},
                risingGuard=dict(source="rise", original=RISING, keepIfUnknown=True, includesEarlyExit=True,
                                 supportRequiredForAll=True),
                preparation=dict(kind="单独轻松走动", comparisonSeconds=warm_seconds,
                                 reference="light", replacesLunch=False),
                timing=dict(approximateEntrySeconds=entry, holdSeconds=held, approximateSubtotal=known,
                            originalWindow=["20:00", "20:20"], approximateRemainder=20 * 60 - known,
                            fixedTransferCountdown=False, fitsWindow=None, courseSeconds=None),
                ending="第五项兼作温和收尾。最后一侧平稳回位，自然呼吸，核不适。提前退出单列",
                dayChoice=["stretch", "ride", FLEX], maxEveningChoices=1, publishable=False)


def week_proof(title, schedule):
    """穷举原规则下的相邻冲突。不添加任何获准方向，不生成可排的备选周。"""
    require(title in (FLEX, WALK), "无此候选")
    require(schedule["adjacent"] == [["A", "B"]] and schedule["standard"] == [1, 2, 4, 6],
            "原周或有向相邻规则变化，需重核")
    allowed = {tuple(p) for p in schedule["adjacent"]}

    def conflicts(slots):
        ordered = sorted(zip(slots, (*"ABCD", title)))
        return [[a, b] for (i, a), (j, b) in zip(ordered, ordered[1:])
                if j == i + 1 and (a, b) not in allowed]

    pairs = conflicts([*schedule["standard"], 3])
    require(pairs == [["B", title], [title, "C"]], "仅检查固定三日的有向组合")
    sizes = [len(conflicts(days)) for days in permutations(range(1, 8), 5)]
    calendar = dict(zip(schedule["standard"], "ABCD"))
    calendar[3] = title

    def covering(length):
        return [[calendar[i] for i in range(first, first + length)]
                for first in range(4 - length, 4)
                if all(i in calendar for i in range(first, first + length))]

    four, = covering(4)
    return dict(title=title, missingDirections=pairs, threeDays=covering(3),
                fourDays=four, formalCount=len(calendar),
                permutations=dict(tried=len(sizes), compatible=sizes.count(0), minConflicts=min(sizes)))


def windows(facts, day=WED):
    """仅核合成日历的覆盖、去重与量纲，未知不补零。每个原号只取同一快照。"""
    seen = {}
    for key, when, item, state in facts:
        require(type(key) is str and key.strip() and type(when) is date and item
                and state in ("已排", "实做待核", "部分", "已核", "草稿"),
                "缺原号、日期或状态")
        if state == "草稿":
            continue
        if key in seen:
            old_date, old_item, old_state = seen[key]
            require((old_date, old_item) == (when, item), "原号所指日期或项目不同")
            if state == "已排":
                continue
            require(old_state in ("已排", state), "同号异文不能合并")
        seen[key] = (when, item, state)
    result = []
    for offset in range(-6, 1):
        start = day + timedelta(days=offset)
        end = start + timedelta(days=6)
        items = [{"id": key, "date": when.isoformat(), "item": item, "state": state}
                 for key, (when, item, state) in seen.items()
                 if start <= when <= end]
        result.append({"from": start.isoformat(), "to": end.isoformat(), "items": items})
    return result


def check_day(spec):
    s = spec["schedule"]
    lunch, walk, mindful = "lunch", "walk", "mindful"
    original = unique([(a["id"], a.get("seconds")) for a in spec["relax"]])
    on_main = unique([(a["id"], a["seconds"]) for a in s["trainingOptions"]])
    require(on_main == {lunch: 900, walk: 900, mindful: 900} and
            {k: original[k] for k in (lunch, walk, mindful, "stretch", "ride")} ==
            {lunch: 900, walk: 1200, mindful: 1200, "stretch": 720, "ride": 1200},
            "午间、晚间或原恢复的时长变化")
    require(set(s["recoveries"]) == {lunch, walk, mindful, "stretch", "ride"} and
            set(s["onTrainingDays"]) == set(on_main) and
            s["exclusiveGroups"] == [[walk, mindful], ["stretch", "ride"]], "日型或互斥组变化")
    return dict(lunchSeconds=original[lunch], eveningSeconds=original[walk],
                eveningOnMainSeconds=on_main[walk], lunchIsWarmup=False)


def ledger(summary, original, *, replace=False):
    """合成反例。扣掉的是计划中尚未发生的原恢复，绝不从实做中扣量。"""
    require(original in ("午间已排", "慢骑已排", "原拉伸可撤", "原拉伸不可撤"), "原活动量未知")
    require(type(replace) is bool, "择一说明缺失")
    if replace:
        require(original == "原拉伸可撤", "没有可扣除的原拉伸计划量")
    lower = summary["lower"]
    before = summary["afterTotal"] + (lower if original.startswith("原拉伸") else 0)
    after = before + lower - (lower if replace else 0)
    return dict(original=original, before=before, after=after, delta=after - before,
                removedOtherSeconds=summary["remaining"] if replace else 0)


def close_example(rows, *, stages, confirmed, stopped=False, evidence=None, unstable=False, emergency=False,
                  exit_kind=None):
    """旧地面路线独立保留，不能套用三站两坐记录。"""
    return _close_case(rows, stages, confirmed, stopped, evidence, unstable, emergency, exit_kind,
                       TRANSITIONS, tuple(c[0] for c in CUES) + (None,))


def close_seated_example(rows, *, route, stages, confirmed, scenario=None, contacts=None, returns=None,
                         stopped=False, evidence=None, unstable=False, emergency=False, exit_kind=None):
    """只核合成事实的次序。某侧称已回位时，单看双脚放平或后面的收尾不能代证。"""
    if exit_kind == "stop" or any(x is True for x in (stopped, unstable, emergency)):
        return "停止"
    if route != SEATED_ID or scenario != "teaching":
        return "待核"
    rows = list(rows)
    sequence = (*SEATED_MOVES[:3], None, None, *SEATED_MOVES[3:], None)
    result = _close_case(rows, stages, confirmed, stopped, evidence, unstable, emergency, exit_kind,
                         SEATED_STAGES, sequence)
    if result == "待核":
        return result
    checks = {} if returns is None else returns
    if not isinstance(checks, dict):
        return "待核"
    seated = {(name, side): state for name, side, state in rows if name in SEATED_RETURNS and state != "未做"}
    if not checks.keys() <= seated.keys():
        return "待核"
    # 版本和声称回位不能证明当侧搭腿与双手位置。已退出者不追补观察，也不复用另一侧。
    observed = {} if contacts is None else contacts
    figure = {side: state for (name, side), state in seated.items() if name == "椅坐四字"}
    if not isinstance(observed, dict) or not observed.keys() <= figure.keys():
        return "待核"
    for side, state in figure.items():
        if side not in observed and state != "已回位并确认":
            continue
        c = observed.get(side)
        if not (isinstance(c, dict) and c.get("raisedLeg") == side and c.get("ankleOn") == "对侧大腿" and
                c.get("hands") == "踝附近和膝附近" and c.get("pressesKnee") is False):
            return "待核"
    for key, state in seated.items():
        expected = SEATED_RETURNS[key[0]]
        marks = checks.get(key, ())
        if not isinstance(marks, (list, tuple)) or tuple(marks) != expected[:len(marks)]:
            return "待核"
        returned = len(marks) == len(expected)
        if (state == "已回位并确认" and not returned) or (state == "未回位" and returned):
            return "待核"
    return result


def _close_case(rows, stages, confirmed, stopped, evidence, unstable, emergency, exit_kind, transitions, sequence):
    """仅核一次已开始的合成结案。confirmed 只指本人确认整节，evidence 为原件核对结果。"""
    signals = (stopped, unstable, emergency)
    if exit_kind == "stop" or any(flag is True for flag in signals):
        return "停止"
    require(all(flag is False for flag in signals), "不能推测停止状态")
    if evidence != "matched" or exit_kind not in ("early", "finished"):
        return "待核"
    require(type(confirmed) is bool and set(stages).issubset(transitions), "不能推测确认状态")
    expected = {(name, side) for name in sequence if name for side in ("左", "右")}
    require(all(s in ("已完成", "部分", "未做", "待核") for s in stages.values()), "环节证据无效")
    checks = {}
    for name, side, result in rows:
        key = name, side
        require(key in expected and result in ("已回位并确认", "未回位", "部分", "未做", "待核"), "动作或侧别证据无效")
        require(key not in checks, "重复一侧不能补另一侧")
        checks[key] = result
    facts = [*checks.values(), *stages.values()]
    if set(checks) != expected or set(stages) != set(transitions) or "待核" in facts:
        return "待核"
    if all(v == "未做" for v in facts):
        return "已开始未实练" if exit_kind == "early" and not confirmed else "待核"
    # 档案中没有左右先后。按整项查能否连续，不能把字典顺序当作实际顺序。
    # “结束”只指正常收尾。为安全离开而移动，不能算作通往下一项的转位。
    ended = False
    require(len(transitions) == len(sequence), "路径与动作列表不对应")
    for stage, move in zip(transitions, sequence):
        state = stages[stage]
        if ended and state != "未做":
            return "待核"
        if state != "已完成":
            ended = True
        if move is None:
            continue
        sides = [checks[move, side] for side in ("左", "右")]
        if ended and any(s != "未做" for s in sides):
            return "待核"
        if sum(s in ("部分", "未回位") for s in sides) > 1:
            return "待核"
        if any(s != "已回位并确认" for s in sides):
            ended = True
    if ended:
        return "未完整" if exit_kind == "early" and not confirmed else "待核"
    return "结构齐全，未核处方" if exit_kind == "finished" and confirmed else "待核"


def review(dist=ROOT / "dist", draft=HERE / "lower-body.md"):
    hashes, plan, spec = sources(dist)
    raw = draft.read_bytes()
    md = raw.decode("utf-8")
    summary = comparison(md, spec)
    day = check_day(spec)
    schedule = spec["schedule"]
    facts = [(key, WED + timedelta(days=n - 3), plan["lessonCatalog"][key]["title"],
              "实做待核" if n < 3 else "已排") for key, n in zip("ABCD", schedule["standard"])]
    facts.append(("lunch", WED, "午餐后散步", "已排"))
    teaching = teaching_case(md, spec, summary)
    route = route_proof(md, summary)
    seated = seated_candidate(md, route, teaching)
    seated["weeklyComparison"] = seated_load(md, seated["items"], summary)
    common = ["午间和其他活动须按原件核对", "联合复核相邻、连续四日、跨周与实际负荷"]
    trials = []
    for title, missing in (
            (FLEX, list(SEATED_GAPS)),
            (WALK, ["此处只核共用周规则", "单次步行剂量及无声转段另核"])):
        trial = week_proof(title, schedule)
        # 研究报告不提供正向授权。就算抹去某一阻断项，也没有变成处方的路径。
        trial.update(blockers=missing + common, publishable=False)
        trials.append(trial)
    return dict(archived=True, reviewOnly=True, publishable=False, notice=build.DISCLAIMER,
                product=PRODUCT, week=2, segment="起始标准",
                scope="周三旧案的合成对照，仅限本人自管，培训掌握且复盘放行", actualDoseVerified=False,
                date=WED.isoformat(), baseFiles=hashes, candidateSha256=hashlib.sha256(raw).hexdigest(),
                seatedCandidate=seated, comparison=summary, teachingCase=teaching, route=route,
                day=day, windows=windows(facts), trials=trials,
                counterfactuals=dict(lunchOnly=ledger(summary, "午间已排"),
                                     replaceRest=ledger(summary, "原拉伸可撤", replace=True),
                                     duplicate=ledger(summary, "原拉伸不可撤")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-publishable", action="store_true", help="未核定时返回 2")
    args = parser.parse_args()
    try:
        result = review()
    except (ValueError, KeyError, IndexError, TypeError, OSError, build.BuildError) as exc:
        message = "无法读取归档或发布物" if isinstance(exc, OSError) else str(exc)
        print(json.dumps(dict(archived=True, reviewOnly=True, publishable=False, error=message), ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if args.require_publishable and not result["publishable"] else 0


if __name__ == "__main__":
    sys.exit(main())
