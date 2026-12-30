"""周三下肢灵活性旧案的隔离对照，与周五全身拉伸分开。只读成品，不接收个人资料，不生成可发布安排。"""
import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from itertools import combinations
import json
import re
import sys

from research.walking import PRODUCT, ROOT, build, read_basis
import stretches
import week_guides

LOWER = ("股四头肌", "腘绳肌", "臀肌 · 仰卧 4 字", "髋屈肌 · 跪姿弓步", "小腿 · 弓步压墙")
ACTIVATION = ("猫牛式", "髋绕环", "前后摆腿", "空蹲", "臀桥")
# 仅核角色和动作，不选择某一条条件分支，也不推断本人做过。
MARKERS = {"A": ("squat", "split-squat", "glute-bridge", "sl-rdl", "wall-sit", "plank"),
           "B": ("pushup", "db-shoulder-press", "lateral-raise", "chair-dip", "side-plank"),
           "C": ("sa-db-row", "rear-fly", "ytw", "superman"),
           "D": ("（动感单车）", "squat", "pushup", "sa-db-row", "glute-bridge", "plank")}
FLEX = "五项比较"
EXPECTED = {"lunch": 900, "walk": 1200, "mindful": 1200, "stretch": 720, "ride": 1200}
PREPARATION = 5 * 60  # 候选下限，出处与外推范围见 flex-day.md。与午间散步分开。
EVENING = ("20:00", "20:20")  # 非训练日原恢复预留，不能推算各转位时长。
SAMPLE_LUNCH = ("12:40", "12:55")  # 仅匹配合成试点初始状态，不限制原午间的排法。
SAMPLE_DATE = "2026-11-04"
SHANGHAI = timezone(timedelta(hours=8))  # 只对照这一日，非生产时区规则
EXITS = ("松手放下脚", "坐直", "松开", "髋退回来", "身体回正")
CHAIR = (LOWER[0], "椅坐腘绳肌", "椅坐臀肌", "站姿髋屈肌", LOWER[4])
GROUPED = (LOWER[0], "站姿髋屈肌", LOWER[4], "椅坐4字", "椅坐腘绳肌")
SEATED_ID = "wall-first-seated-v2"
OLD_SEATED_ID = "wall-first-seated-v1"
WALL_FIRST = (LOWER[0], LOWER[4], "站姿髋屈肌", "椅坐4字", "椅坐腘绳肌")
HAND_POSITION = "搭起腿一手在踝附近，另一手在膝附近，不向下压膝"
# 三个算术对照均按同一日、同项内做完再换项。无默认处方，不收自定次数。
CASES = {"single": (1, 1, 1, 1, 1), "figureTwice": (1, 1, 1, 2, 1), "allTwice": (2, 2, 2, 2, 2)}
# 这里仅核每次保持的单项出处。昆士兰页的重复次数单独比较，不据此推断每侧一遍。
GROUPED_COMPARATORS = {
    LOWER[0]: ("原恢复 · 股四头肌", 30),
    "站姿髋屈肌": ("TAMUT 第 1 页 Standing Hip Flexor Stretch", 30),
    LOWER[4]: ("俄勒冈州立大学第 10 页", 30),
    "椅坐4字": ("昆士兰 Seated figure 4 stretch 单次保持下限", 30),
    "椅坐腘绳肌": ("Mayo 椅坐第二项", 30),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "重复字段或编号")
    return obj


def sources(dist=ROOT / "dist"):
    text, plan, rules = read_basis(dist)
    spec = rules["readiness"]["byProduct"][PRODUCT]
    require((plan["code"], plan["phase"], spec["age"], spec["venue"]) ==
            ("a18·home", "起始", "a18", "home"), "适用人群改变")
    # 按既有解析逻辑从同一份正文还原，避免拿错同名拉伸的用量。
    rebuilt = deepcopy(spec)
    rebuilt["stretches"] = stretches.data(text, "a18", "home", plan["lessonCatalog"])
    week_guides.add(rebuilt, plan, text)
    require(rebuilt == spec, "周表、热身或拉伸与原成品不一致")
    split = rules["training"]["byProduct"][plan["code"]]["split"]
    require(split["eachPart"] == ["warmup", "course", "stretch"] and
            split["count"] == "sameDayOnce" and split["acrossDays"] is False,
            "前周培训的拆课与计次规则改变")
    steady, = [row for row in rules["cardio"] if plan["code"] in row["products"]
               and row["weeks"] == [1, 2] and row["when"] == "always"]
    require(steady["mode"] == "稳态" and all(q["text"] in text.replace("**", "")
            for q in steady["quotes"]), "前后两次单车需按配套成品重核")
    return text, plan, spec


def original_day(text, spec):
    """只继承原无主课日的生活安排，不把其全部可选活动推定为可与新课并存。"""
    body = text.replace("**", "")
    for clause in ("训练日（四节主课）", "非训练日晚餐 19:00 前吃完", "加餐（训练日必备）",
                   "20:00–20:20 | 主动恢复", "19:10 | 餐后散步 20–30 分钟",
                   "非训练日＝完成主动恢复（拉伸 / 正念散步 / 慢骑）", "至少完成晚餐后那一次",
                   "至少 4 天做到午餐、晚餐后两次散步", "标准段本周考核 5 项，做到 4 项算达标",
                   "5 项：加上 ⑤ 冥想、⑦ 动了", "散步和冥想一次做完"):
        require(clause in body, "原用餐、打卡或专项依据变化：" + clause)
    schedule = spec["schedule"]
    seconds = unique([(o["id"], o["seconds"]) for o in spec["relax"]
                      if o["id"] in schedule["recoveries"]])
    require(seconds == EXPECTED and len(schedule["recoveries"]) == len(seconds), "原活动或时段改变")
    require(schedule["exclusiveGroups"] == [["walk", "mindful"], ["stretch", "ride"]], "互斥关系改变")
    return dict(meals="非训练日", addTrainingSnack=False, automaticHabits=[],
                movedByOriginal=["stretch", "mindful", "ride"],
                lunchIsPreparation=False, recoverySeconds=seconds,
                exclusiveGroups=deepcopy(schedule["exclusiveGroups"]))


def exposure(plan, spec):
    """只计有明文的同名、同侧计划保持秒数。热身、主练和转位另列。"""
    require(plan["segments"]["标准"]["days"] == list("ABCD") and
            spec["schedule"]["standard"] == [1, 2, 4, 6], "原周次序或主课日期变化")
    result = {}
    for day in (*"ABCD", "rest"):
        rows = spec["stretches"][day]["steps"]
        steps = unique([(s["name"], s) for s in rows])
        expected = {"A": LOWER, "B": (), "C": (), "D": (LOWER[0], LOWER[1], LOWER[3]), "rest": LOWER}[day]
        require(set(steps).intersection(LOWER) == set(expected), day + " 同名动作改变")
        for name in expected:
            step = steps[name]
            require(step["perSide"] is True and type(step["seconds"]) is int
                    and step["seconds"] == (30 if day == "rest" else 20), "原表每侧用量改变")
        per_side = {name: steps[name]["seconds"] for name in expected}
        result[day] = dict(perSide=per_side, lowerSeconds=2 * sum(per_side.values()))
        if day == "rest":
            require(tuple(steps) == LOWER + ("背阔肌", "二头 · 墙面", "胸椎旋转 · 穿针", "婴儿式", "猫牛式和婴儿式"),
                    "原恢复缺项或顺序改变")
            others = sum(s["seconds"] * (2 if s["perSide"] else 1) for s in rows[5:-1])
            require(others == 180 and rows[-1]["seconds"] == 240 and not rows[-1]["perSide"]
                    and result[day]["lowerSeconds"] + others + rows[-1]["seconds"] == EXPECTED["stretch"],
                    "原恢复其他内容或共用段改变")
            entries = 0
            for step in rows[:5]:
                enter, hold, leave = (part.strip() for part in step["breathing"].split("→"))
                estimate = re.search(r"（约 (\d+) 秒）$", enter)
                require(estimate and int(estimate[1]) > 0 and enter.startswith("呼气，")
                        and hold.startswith(f"停住 {step['seconds']} 秒") and leave.startswith("吸气，"),
                        "未能核对原文进入、保持与回位")
                entries += 2 * int(estimate[1])
            result[day].update(otherSeconds=others, sharedSeconds=rows[-1]["seconds"],
                               approximateEntrySeconds=entries)
            continue
        rows = [row for row in plan["rows"] if day == row["day"] and "标准" in row["segments"]
                and 2 in row["weeks"]]
        moves = {m for row in rows if row["trim"]["kind"] == "keep" for m in row["moves"]}
        skipped = [m for row in rows if row["trim"]["kind"] == "skip" for m in row["moves"]]
        choices = [row["moves"] for row in rows if row["trim"]["kind"] == "choose"]
        require(set(MARKERS[day]) <= moves and not moves.intersection(skipped) and
                skipped == {"A": ["calf-raise"], "C": ["db-curl"]}.get(day, []) and
                choices == ([["table-row", "（门框划船）"]] if day == "C" else []),
                day + " 需重核第 2 周主练内容或裁剪")
        warmup = unique([(s["name"], s["text"]) for s in spec["warmups"][day]["steps"]])
        if day in "ABC":
            lunge = warmup.get("世界最伟大的拉伸", "")
            require(set(ACTIVATION) <= set(warmup) and "左手撑地" in lunge and "弓步" in lunge,
                    day + " 动态激活不全")
        if day == "B":
            require("跪姿，手掌贴地" in steps.get("手腕", {}).get("text", ""), "B 课后腕部承托改变")
        if day == "C":
            require("四足跪姿" in steps.get("胸椎旋转 · 穿针", {}).get("text", "") and
                    any(r["moves"] == ["ytw"] and r["export"]["ok"] is False for r in rows),
                    "C 课后承托或文字动作改变")
        result[day].update(title=plan["lessonCatalog"][day]["title"],
                           warmup=list(warmup), mainExamples=list(MARKERS[day]),
                           skippedByDefault=skipped, alternatives=choices)
    return result


def runs(load):
    """独立显示两组三日和连续四日。比较值不回填缺失的实际量。"""
    work = list("AB") + [FLEX, "C"]
    totals = {key: item["lowerSeconds"] for key, item in load.items()}
    totals[FLEX] = totals["rest"]
    result = []
    for seq in (work[1:3], work[2:], work[:3], work[1:], work):
        base = sum(totals[k] for k in seq if k != FLEX)
        result.append(dict(sequence=seq, withoutWednesdayStretch=base, separateWalkSeconds=PREPARATION,
                           withOriginalStretch=base + totals["rest"],
                           fiveOnlyComparison=base + totals[FLEX],
                           activationDays=[k for k in seq if k != FLEX and
                                           set(ACTIVATION) <= set(load[k]["warmup"])]))
    return result


@dataclass(frozen=True)
class Activity:
    key: str
    kind: str
    start: str
    end: str
    state: str = "已排"
    can_change: bool = False


def minutes(clock):
    require(isinstance(clock, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock), "时刻不明")
    return int(clock[:2]) * 60 + int(clock[3:])


def no_manual_room(load, reserved_seconds):
    """只能排除没有余量的时段。差额为正也不能证明能从容完成。"""
    rest = load["rest"]
    return reserved_seconds <= PREPARATION + rest["lowerSeconds"] + rest["approximateEntrySeconds"]


def lunch_comparison(morning, at_open, at_close, *, other_activity):
    """三份合成快照。晨间只选原午间，晚间前后核原号和状态，不由完成推算散步时长。"""
    require(morning.kind == "lunch" and morning.key.strip() and morning.state == "已排" and
            (morning.start, morning.end) == SAMPLE_LUNCH, "不属于晨间原例")
    same = other_activity is False and at_open.state in ("已排", "完成") and (
        at_open.key, at_open.kind, at_open.start, at_open.end
    ) == (morning.key, morning.kind, morning.start, morning.end)
    if not same:
        result = "超出原组合"
    elif at_close != at_open:
        result = "开练后情况改变，保留事实待核"
    else:
        result = "仅原组合相符"
    return dict(comparison=result, original=asdict(morning), atOpen=asdict(at_open),
                atClose=asdict(at_close), actualWalkSeconds=None,
                preparationCredit=0, automaticallyCompleted=False, publishable=False)


def route_comparison(text, spec):
    """以五个主要体位为单位比较。支撑面变化、左右换侧和地面往返分别核对。"""
    body = text.replace("**", "")
    for guard in ("跪着膝盖还是疼，就换站姿版", "髋屈肌改成站姿弓步",
                  "先侧身坐起来，停两三口气再站起来", "每次的收尾", "再加 4 分钟的猫牛式和婴儿式"):
        require(guard in body, "起身、原替代或收尾依据变化：" + guard)
    for name, contact in (("股四头肌", "站立扶墙，手抓同侧脚踝"), (LOWER[4], "双手扶墙"),
                          ("椅上臂屈伸", "双手撑椅面边缘"), ("侧撑", "下面的手肘在肩正下方"),
                          ("单臂哑铃划船", "一手一膝撑在沙发或床沿上"), ("俯身反向飞鸟", "屈髋前倾"),
                          ("超人式", "趴着")):
        require(any(line.startswith("| " + name + " |") and contact in line for line in body.splitlines()),
                "原动作或前后主课的支撑依据变化：" + name)
    exits = {}
    for name, ending, step in zip(LOWER, EXITS, spec["stretches"]["rest"]["steps"]):
        release = step["breathing"].split("→")[-1].strip()
        require(step["name"] == name and step["perSide"] is True and release == "吸气，" + ending,
                "原五项侧别或退出改变：" + name)
        exits[name] = dict(returnCue=release, holdPerSide=step["seconds"])
    require(len(exits) == len(LOWER), "缺原动作")

    def describe(names, poses):
        floor = [pose in ("坐地", "仰卧", "跪姿") for pose in poses]
        shared = [name for name in names if name in exits]
        # 未更换项只计原表参照，不能由参照量推导第二套用量。
        return dict(names=names, poses=poses, changed=[key for key in names if key not in exits],
                    majorChanges=sum(a != b for a, b in zip(poses, poses[1:])),
                    floorDown=sum(not a and b for a, b in zip(floor, floor[1:])),
                    floorUp=sum(a and not b for a, b in zip(floor, floor[1:])),
                    chairDown=sum(a != "椅坐" and b == "椅坐" for a, b in zip(poses, poses[1:])),
                    chairUp=sum(a == "椅坐" and b == "站立" for a, b in zip(poses, poses[1:])),
                    finalPose=poses[-1], movementBoundaries=len(names) - 1,
                    matchingReferenceSeconds=sum(2 * exits[name]["holdPerSide"] for name in shared),
                    courseSeconds=None, publishable=False)

    grouped = describe(GROUPED, ("站立", "站立", "站立", "椅坐", "椅坐"))
    require(tuple(GROUPED_COMPARATORS) == GROUPED, "分组对照缺原始参照或次序改变")
    comparisons = [dict(name=name, source=ref, comparisonPerSide=seconds)
                   for name, (ref, seconds) in GROUPED_COMPARATORS.items()]
    standing = sum(2 * item["comparisonPerSide"] for item in comparisons[:3])
    sitting = sum(2 * item["comparisonPerSide"] for item in comparisons[3:])

    # 只数相邻项目的静态支撑类别，不能由此推算换手次数、途中支撑或安全性。
    def support_example(names):
        surface = {LOWER[0]: "墙", LOWER[4]: "墙", "站姿髋屈肌": "椅背",
                   "椅坐4字": "椅座", "椅坐腘绳肌": "椅座"}
        points = tuple(surface[name] for name in names)
        modes = tuple({LOWER[0]: "单手扶墙", LOWER[4]: "双手扶墙"}.get(n, p)
                      for n, p in zip(names, points))
        edges = list(zip(points, points[1:]))
        return dict(names=names, surfaces=points,
                    equipmentChanges=sum((a == "墙") != (b == "墙") for a, b in edges),
                    surfaceChanges=sum(a != b for a, b in edges),
                    supportChanges=sum(a != b for a, b in zip(modes, modes[1:])),
                    backToSeat=("椅背", "椅座") in edges,
                    wallHandChange=(LOWER[0], LOWER[4]) in zip(names, names[1:]),
                    majorChanges=sum((a == "椅座") != (b == "椅座") for a, b in edges),
                    actualHandChanges=None, publishable=False)

    # 比较结束时都是椅坐，不改 GROUPED 的单项或用量。
    calf_first = (GROUPED[0], GROUPED[2], GROUPED[1], *GROUPED[3:])
    wall_first = support_example(calf_first)
    wall_first.update(route=SEATED_ID, handPosition=HAND_POSITION)
    grouped.update(items=comparisons, standingComparison=standing, seatedComparison=sitting,
                   supportComparison=dict(baseline=support_example(GROUPED),
                                          calfBeforeHip=wall_first),
                   conditionalSubtotal=PREPARATION + standing + sitting,
                   firstSeatedAfterKnown=PREPARATION + standing,
                   entrySeconds=None, fitsWindow=None, requiresStandToFinish=False,
                   evidence="各项量级对照，无整课授权")
    return dict(returns=exits,
                original=describe(LOWER, ("站立", "坐地", "仰卧", "跪姿", "站立")),
                chairStudy=describe(CHAIR, ("站立", "椅坐", "椅坐", "站立", "站立")),
                groupedSeated=grouped)


def surrounding_days(text, plan, load, *, observed=None):
    """核对两个周六之间的原主课位置。空档只指没有主课，不推断当日活动。"""
    body = text.replace("**", "")
    for phrase in ("只有“腿臀训练”后接“胸肩与核心”可以连着两天练",
                   "其他组合至少隔一天", "不做提踵", "不做弯举", "每一部分都照常热身",
                   "同一天做完，几部分合起来算一次训练", "单车自带 5 分钟热身段"):
        require(phrase in body, "相邻负荷依据变化：" + phrase)
    bikes = {}
    for week in (1, 2):
        rows = [r for r in plan["rows"] if r["day"] == "D" and "标准" in r["segments"]
                and week in r["weeks"] and r["trim"]["kind"] == "keep"]
        require(tuple(r["moves"][0] for r in rows) == MARKERS["D"] and
                rows[0].get("cardio") and not rows[0]["export"]["ok"] and
                all(r["block"] == "circuit" for r in rows[1:]), "前后周六的单车和循环需重核")
        match = re.search(rf"(?m)^\| 第 {week} 周 \|[^\n]*\| 稳态 (\d+) 分钟", body)
        require(match and int(match[1]) == (15 if week == 1 else 20), "单车周次改变")
        bikes[week] = int(match[1])

    start = datetime.fromisoformat(SAMPLE_DATE).date() - timedelta(days=4)
    require(start.isoweekday() == 6, "样例应从前周六开始")
    dates = [(start + timedelta(days=i)).isoformat() for i in range(8)]
    lessons = ("D", None, "A", "B", None, "C", None, "D")
    expected = dict(zip(dates, lessons))
    different = None
    if observed is not None:
        # 只比较这个日期范围的主课，重复日不能隐式覆盖。缺日期不能当作无课。
        present = unique(list(observed))
        different = sorted(d for d in set(expected) | set(present)
                           if d not in present or d not in expected or present[d] != expected[d])
    days = []
    for i, (date, lesson) in enumerate(expected.items()):
        week = 1 if i < 2 else 2
        days.append(dict(date=date, week=week, main=lesson,
                         mainHoldPerStretchBlock=load[lesson]["lowerSeconds"] if lesson else None,
                         steadyMinutes=bikes[week] if lesson == "D" else None,
                         actualStretchBlocks=None, actualSeconds=None))
    return dict(referenceDays=days, differentDates=different, actualTotalSeconds=None,
                currentMainHoldReference=sum(load[k]["lowerSeconds"] for k in lessons[2:] if k),
                publishable=False)


def seated_pilot(grouped, comparison="single"):
    """用量仅为纸面对照。手部、站姿等标签引用同一保持，不估算实际受力。"""
    route = grouped["supportComparison"]["calfBeforeHip"]
    require(route.get("route") == SEATED_ID and route.get("handPosition") == HAND_POSITION,
            "版本与手位须一致，不能用旧稿补证")
    require(comparison in CASES, "未核对的组合")
    quad, calf, hip, figure, ham = route["names"]
    require(route["names"] == WALL_FIRST, "优先对照的次序改变")
    refs = unique([(i["name"], i["comparisonPerSide"]) for i in grouped["items"]])
    require(set(refs) == set(route["names"]) and all(type(v) is int and v == 30 for v in refs.values()),
            "单项参照改变")
    require(all(i["source"] == GROUPED_COMPARATORS[i["name"]][0] for i in grouped["items"]),
            "每次保持的来源改变")
    counts = dict(zip(route["names"], CASES[comparison]))
    per_side = {key: count * refs[key] for key, count in counts.items()}
    wall, split = {quad, calf}, {calf, hip}
    standing = wall | split

    def holds(keys):
        return sum(2 * per_side[k] for k in keys)

    subtotal = PREPARATION + holds(refs)
    return dict(route=SEATED_ID, handPosition=HAND_POSITION, order=route["names"],
                comparison=comparison, reviewOnly=True, publishable=False,
                repetitionsPerSide=counts, secondsPerHold=refs, secondsPerSide=per_side,
                holdsBothSides=holds(refs), distinctCandidateDays=1, releaseChecks=2 * sum(counts.values()),
                changes={k: route[k] for k in ("equipmentChanges", "surfaceChanges", "supportChanges",
                                               "majorChanges", "actualHandChanges")},
                holdComparison=dict(singleLeg=holds({quad}), wall=holds(wall), splitStance=holds(split),
                                    chairBack=holds({hip}), wallAndSplit=holds(wall & split),
                                    standing=holds(standing), seated=holds({figure, ham}),
                                    unchanged=holds({quad, calf}), changed=holds({hip, figure, ham})),
                beforeSeatComparison=PREPARATION + holds(standing), subtotal=subtotal,
                roomBeforeOtherSteps=(minutes(EVENING[1]) - minutes(EVENING[0])) * 60 - subtotal,
                entrySeconds=None, firstSeatSeconds=None, continuousUprightSeconds=None,
                actualHandLoad=None, courseSeconds=None, fitsWindow=None, stoodUp=None)


def dose_windows(load, pilot):
    """包含周三的七个七日窗口。只纳入本周表列的同做法项，窗口外及实做均不填零。"""
    require(pilot.get("route") == SEATED_ID and pilot.get("handPosition") == HAND_POSITION
            and pilot.get("order") == WALL_FIRST, "不能跨版本合计")
    comparison = pilot["comparison"]
    require(comparison in CASES and pilot["secondsPerSide"] ==
            {name: count * GROUPED_COMPARATORS[name][1] for name, count in zip(WALL_FIRST, CASES[comparison])},
            "单侧比较值与场景不符")
    focus = datetime.fromisoformat(SAMPLE_DATE).date()
    monday = focus - timedelta(days=2)
    calendar = {monday + timedelta(days=i): day for i, day in zip((0, 1, 3, 5), "ABCD")}
    windows = []
    for offset in range(-6, 1):
        dates = [focus + timedelta(days=offset + i) for i in range(7)]
        items = []
        for name in pilot["order"]:
            # 仅原股四头肌、弓步压墙可按原状态对照。站髋与跪姿、椅坐与地面分别保留。
            shared = name in (LOWER[0], LOWER[4])
            by_date = {}
            for date in dates:
                if date == focus:
                    by_date[SAMPLE_DATE] = pilot["secondsPerSide"][name]
                elif shared and date in calendar:
                    original = load[calendar[date]]["perSide"]
                    if name in original:
                        by_date[date.isoformat()] = original[name]
            items.append(dict(name=name, matchesOriginal=shared, perSideByDate=by_date,
                              daysInComparison=len(by_date), secondsPerSide=sum(by_date.values()),
                              actualLeft=None, actualRight=None, actualDays=None))
        windows.append(dict(start=dates[0].isoformat(), end=dates[-1].isoformat(), items=items,
                            outsideWeek=[d.isoformat() for d in dates if not 0 <= (d - monday).days < 7],
                            unverified=[d.isoformat() for d in dates], actualTotal=None))
    return windows


def _instant(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "实做时刻必须带时区")
    return stamp.astimezone(SHANGHAI)


def review_window(started, settled):
    """隔离核对实际起步至安全退场的外层时段。不接收讲解、结案、回执或保持计数。"""
    start = _instant(started)
    require(start.date().isoformat() == SAMPLE_DATE, "实做不属于本例原日")
    a, b = [datetime.fromisoformat(SAMPLE_DATE + "T" + hm).replace(tzinfo=SHANGHAI) for hm in EVENING]
    if settled is None:
        return dict(wallSeconds=None, insideReservation=None, fitsDuration=None, overrunSeconds=None)
    end = _instant(settled)
    require(end > start, "安全退场应晚于实际开始")
    return dict(wallSeconds=(end - start).total_seconds(), insideReservation=a <= start < end <= b,
                fitsDuration=end - start <= b - a,
                overrunSeconds=max(0, (end - b).total_seconds()))


def seated_clock(started, *, route, first_contact=None, first_stable=None, finished=None,
                 upright_unbroken=None, contacts=(), independent_transfer=None, independent_departure=None):
    """合成观测。首触椅座、首次坐稳和收尾坐稳是三个事实。支撑片段不加到经过时间。"""
    require(route == SEATED_ID, "旧稿或缺版本不可用于本次测时")
    start = _instant(started)
    touch, sit, end = (_instant(v) if v is not None else None for v in (first_contact, first_stable, finished))
    require(upright_unbroken is None or type(upright_unbroken) is bool, "连续站走情况不明")
    observed = [t for t in (touch, sit, end) if t is not None]
    require(all(t > start for t in observed) and
            all(end is None or t is None or t <= end for t in (touch, sit)), "落座或坐稳超出实际时段")
    # 同刻或逆序不能核定落座段，保留外层实耗和已知的独立性限制。
    ordered = None if touch is None or sit is None else touch < sit
    require(all(x is None or type(x) is bool for x in (independent_transfer, independent_departure)),
            "独立落座和离椅证据须分别核对")
    transfer = independent_transfer if independent_transfer is False or ordered is True else None
    evidence = (transfer, independent_departure)
    independent = False if False in evidence else (True if all(evidence) else None)
    # 单腿或分腿状态与手的接触可重叠，左右手也可同时扶同一物体。
    spans = []
    for label, begin, finish in contacts:
        a, b = _instant(begin), _instant(finish)
        require(label in ("扶墙", "扶椅背", "单脚", "分腿") and start <= a < b
                and all(b <= t for t in observed), "站姿观察越界或标签不符")
        spans.append((a, b, label))

    def covered(labels):
        through, seconds = start, None
        for a, b, label in sorted(spans):
            if label in labels:
                seconds = (seconds or 0) + max(0, (b - max(through, a)).total_seconds())
                through = max(b, through)
        return seconds

    before = (touch - start).total_seconds() if touch and ordered is not False else None
    return dict(timing=review_window(started, finished), firstSeatSeconds=before,
                continuousUprightSeconds=before if upright_unbroken is True else None,
                seatOrderKnown=ordered is True, settleSeconds=(sit - touch).total_seconds() if ordered else None,
                independentTransfer=transfer, independentDeparture=independent_departure, independent=independent,
                observedHandContactSeconds=covered({"扶墙", "扶椅背"}),
                observedSupportSeconds=covered({"扶墙", "扶椅背", "单脚", "分腿"}),
                actualHandLoad=None, stoodUp=None, automaticallyCompleted=False)


def review_exit(*, last_side, returned, stable, symptoms_checked, situation):
    """只核收尾。完整性、身份、原件和本人确认由各自规则核，不接受时钟作为证据。"""
    if situation in ("急症", "不适", "失去支撑"):
        return "先求助" if situation == "急症" else "先停止，不强行起身"
    if situation not in ("正常", "提前结束"):
        return "待核"
    checks = (last_side, returned, stable, symptoms_checked)
    if stable is False:
        return "先停止，不强行起身"
    if not all(type(flag) is bool for flag in checks):
        return "待核"
    if situation == "提前结束" or not all(checks):
        return "保留已做部分，未核完整收尾"
    return "收尾已核，整节另核"


def review_seated_exit(*, fourth_released, last_side, torso_back, foot_returned=None, feet_flat,
                       seated_stable, symptoms_checked, situation, route=None):
    """第三条对照只核坐稳结束。没有起立输入，不能由坐稳或离椅推断另一个事实。"""
    # 第四项解除搭腿、第五项收回伸出的脚、双脚平放分别核对。旧观察缺项时留待核。
    complete = (fourth_released, torso_back, foot_returned, feet_flat, True if route == SEATED_ID else None)
    returned = all(complete) if all(type(flag) is bool for flag in complete) else None
    status = review_exit(last_side=last_side, returned=returned, stable=seated_stable,
                         symptoms_checked=symptoms_checked, situation=situation)
    return dict(exit=status, finalPose="椅坐" if seated_stable is True else None,
                stoodUp=None, automaticallyCompleted=False)


def timing_examples():
    """相同的退出核对可以早于或晚于窗口。均为合成反例，不估计真人移动速度。"""
    examples = {}
    for key, start, end, situation in (
            ("lateStart", "20:05", "20:21", "正常"), ("notSettled", "20:00", None, "正常"),
            ("overrun", "20:00", "20:21", "正常"), ("partial", "20:00", "20:15", "提前结束")):
        began = SAMPLE_DATE + "T" + start + ":00+08:00"
        settled = SAMPLE_DATE + "T" + end + ":00+08:00" if end else None
        examples[key] = dict(started=began, settled=settled, timing=review_window(began, settled),
                             exit=review_exit(last_side=situation == "正常", returned=True if end else None,
                                              stable=True if end else None, symptoms_checked=bool(end),
                                              situation=situation))
    return examples


def day_case(day, load, rows, *, compare_replacement=False, proposed_window=None):
    """仅演练保留与择一的边界。预留区间只查重叠，不代表新课用量、实走或实练。"""
    require(type(compare_replacement) is bool, "不得推测改选")
    seen = {}
    for row in rows:
        require(row.key.strip() and row.kind in day["recoverySeconds"], "缺原号或活动不适用")
        require(row.state in ("已排", "进行中", "部分", "部分待核", "完成", "未实练", "跳过", "待核", "待传", "草稿"),
                "原项状态不明")
        require(seen.setdefault(row.key, row) == row, "同号不同内容")
    active = [row for row in seen.values() if row.state != "草稿"]
    items = unique([(row.kind, row) for row in active])
    require(all(len(set(items).intersection(g)) <= 1 for g in day["exclusiveGroups"]), "原活动互斥")
    intervals = []
    for row in active:
        start, end = minutes(row.start), minutes(row.end)
        require((end - start) * 60 >= day["recoverySeconds"][row.kind], "原活动预留不足")
        require(all(end <= a or start >= b for a, b in intervals), "原时段重叠")
        intervals.append((start, end))

    reasons = []
    if "lunch" not in items:
        reasons.append("没有已排午间，超出本次场景")
    # 分开检查时段先后与内容。恢复窗之后同样不属于本例，不能只看交集。
    lunch = items.get("lunch")
    for row in active:
        if row.kind in ("lunch", "walk", "mindful") and minutes(row.end) > minutes(EVENING[0]):
            reasons.append("餐后活动须在恢复窗开始前结束：" + row.key)
        if lunch and row.kind in ("walk", "mindful") and minutes(row.start) < minutes(lunch.end):
            reasons.append("午间须在晚间之前")
    if "ride" in items:
        reasons.append("慢骑不撤换或抵扣")
    stretch = items.get("stretch")
    if compare_replacement:
        require(stretch is not None and stretch.state == "已排" and stretch.can_change is True,
                "只能对照尚未开始且可撤的原整套拉伸")
        reasons.append("替换需另核择一规则与本人同意，不能按首次选择处理")
    elif stretch is not None:
        reasons.append("已有拉伸，不能叠加")
    if proposed_window is not None:
        a, b = map(minutes, proposed_window)
        require(a < b, "候选时段不可跨日或为空")
        if tuple(proposed_window) != EVENING:
            reasons.append("超出本次原恢复时段")
        if no_manual_room(load, (b - a) * 60):
            reasons.append("未给手动换侧、转位及退出留出空间")
        for row in active:
            if compare_replacement and row.kind == "stretch":
                continue
            if a < minutes(row.end) and b > minutes(row.start):
                reasons.append("时段冲突：" + row.key)
    else:
        reasons.append("没有指定候选预留")
    day_matches = not reasons
    if lunch and ((lunch.start, lunch.end) != SAMPLE_LUNCH or lunch.state != "已排"):
        reasons.append("午间时段或状态与首个合成例不同，保留现状另核")
    if any(row.state == "草稿" for row in seen.values()):
        reasons.append("原草稿单列，先对比，不能当作已发布或默默覆盖")
    if any(row.state in ("进行中", "待核", "待传") for row in active):
        reasons.append("先核原活动，不删开始或待传事实")
    if "walk" in items or "mindful" in items:
        reasons.append("须另核晚间原走法和时段")
    # 与当天同存的原活动只在本次范围内比较，不能用课名或无重叠直接授权。
    first_choice = not reasons

    # 假设各项按表完成时的纸面对照，不能用来替代已发生的部分。
    main = sum(load[k]["lowerSeconds"] for k in "ABCD")
    ref = load["rest"]
    planned = main + (ref["lowerSeconds"] if stretch else 0)
    delta = 0 if compare_replacement else ref["lowerSeconds"]
    comparison = dict(before=planned, after=planned + delta, delta=delta,
                      omittedSeconds=(ref["otherSeconds"] + ref["sharedSeconds"]) if compare_replacement else 0)
    if stretch and stretch.state != "已排":
        comparison = None  # 已发生、不明或已结束的原项均不能按预留全量扣减
    return dict(kept=[asdict(row) for row in seen.values()], originalDay=deepcopy(day),
                dayMatches=day_matches, firstChoiceForReview=first_choice, dayIssues=reasons,
                hypotheticalSeconds=comparison, additionalPreparationSeconds=PREPARATION,
                publishable=False)


def report():
    text, plan, spec = sources()
    day = original_day(text, spec)
    load = exposure(plan, spec)
    # 原表给出的非训练日时刻仅供合成对照。午间用既定样例，未核实际开始或完成。
    lunch = Activity("lunch", "lunch", *SAMPLE_LUNCH)
    stretch = Activity("rest", "stretch", *EVENING, can_change=True)
    ride = Activity("bike", "ride", "20:00", "20:20")
    evening = Activity("evening", "walk", "19:10", "19:30")
    mindful = Activity("mindful", "mindful", "19:10", "19:30")
    all_rows = (lunch, evening, mindful, stretch, ride)
    cases = [group for size in range(len(all_rows) + 1) for group in combinations(all_rows, size)
             if all(len({x.kind for x in group}.intersection(g)) <= 1 for g in day["exclusiveGroups"])]
    compared = [day_case(day, load, group, proposed_window=EVENING) for group in cases]
    def sample(*activities, replace=False):
        return day_case(day, load, [lunch, *activities], proposed_window=EVENING, compare_replacement=replace)

    timed = load["rest"]["lowerSeconds"] + PREPARATION
    subtotal = timed + load["rest"]["approximateEntrySeconds"]
    routes = route_comparison(text, spec)
    comparisons = {key: seated_pilot(routes["groupedSeated"], key) for key in CASES}
    done = Activity(lunch.key, lunch.kind, lunch.start, lunch.end, "完成")
    return dict(notice=build.DISCLAIMER, scope="周三下肢灵活性旧案，不改变周五原全身拉伸。",
                reviewOnly=True, publishable=False, product=PRODUCT, week=2, date=SAMPLE_DATE,
                routes=routes, syntheticTiming=timing_examples(),
                lunchExamples=dict(before=lunch_comparison(lunch, done, done, other_activity=False),
                                   late=lunch_comparison(lunch, lunch, done, other_activity=False)),
                seatedPilot=comparisons["single"], neighbors=surrounding_days(text, plan, load),
                historicalRoute=dict(route=OLD_SEATED_ID, handPosition="双手放大腿", historyOnly=True),
                doseComparisons={key: dict(**pilot, windows=dose_windows(load, pilot))
                                 for key, pilot in comparisons.items()},
                needs=["核定实际支撑与退出", "完整用时待观察", "前后实际负荷和限制待核", "新动作组合未授权"],
                timingRoute="原五项", reserved=EVENING, knownSeconds=timed,
                knownScope=f"定量为准备与保持共 {timed} 秒，不含十次进入约 {subtotal - timed} 秒，非整节课长",
                approximateEntrySeconds=subtotal - timed, approximateSubtotal=subtotal,
                unallocated=(minutes(EVENING[1]) - minutes(EVENING[0])) * 60 - subtotal,
                manualSeconds=None, courseSeconds=None, fitsWindow=None,
                originalDay=day, form=load, windows=runs(load),
                originalCombinations=len(cases), withLunch=sum(lunch in g for g in cases),
                timetableMatches=sum(row["dayMatches"] for row in compared),
                firstChoiceCases=sum(row["firstChoiceForReview"] for row in compared),
                actualHoldSeconds=None,
                examples=dict(lunchOnly=sample(), ordinary=sample(evening), mindful=sample(mindful),
                              keepRide=sample(ride), compareOnly=sample(stretch, replace=True),
                              duplication=sample(stretch)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-publishable", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(report(), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError, build.BuildError) as exc:
        print("核对材料失败：" + str(exc), file=sys.stderr)
        return 1
    return 2 if args.require_publishable else 0


if __name__ == "__main__":
    sys.exit(main())
