"""周五未采用的两门旧案。运行 python3 -B -m research.walk_friday，仅读模板和合成例。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
import json

from research.walk_admission import REFERENCE, build, minute, require, source, timetable
from research.walk_friday_load import (
    FRI, SEATED, WALK, adjacent_cases, gaps_around_meals, seven_windows,
)
from research.walk_scenarios import EARLY, Recall, TURNS, route_note
from research.walking import option_changes


@dataclass(frozen=True)
class Slot:
    """保留发布原件。时分按档案当地日，预留不是实做。"""
    key: str
    activity: str
    start: str
    end: str
    status: str = "已排未做"
    day: date = FRI


LUNCH = Slot("noon", "lunch", "12:30", "12:45")
EVENING = Slot("evening", "walk", "19:10", "19:30")
ORIGINAL = (LUNCH, EVENING)


def minimum_seconds(spec):
    allowed = spec["schedule"]["recoveries"]
    return {o["id"]: o["seconds"] for o in spec["relax"] if o["id"] in allowed}


def activity_matrix(spec):
    """对照现有清单。只列时间，不把其他活动借给新课。"""
    base = minimum_seconds(spec)
    schedule = spec["schedule"]
    main = {o["id"]: o["seconds"] for o in schedule["trainingOptions"]}
    require(set(base) == {"lunch", "walk", "mindful", "stretch", "ride"}
            and set(main) == {"lunch", "walk", "mindful"}
            and schedule["exclusiveGroups"] == [["walk", "mindful"], ["stretch", "ride"]],
            "原日型变化")
    cases = []
    order = ("lunch", "walk", "mindful", "stretch", "ride")
    for group, changes in option_changes(spec):
        ids = [key for key in order if key in group]
        seconds = sum(base[k] for k in ids)
        lost = [k for k in ids if k not in main]
        shortened = [k for k in ids if k in changes and k in main and main[k] < base[k]]
        cases.append(dict(activities=ids, originalSeconds=seconds,
                          hypotheticalWalkSeconds=seconds + sum(REFERENCE) * 60,
                          lost=lost, shortened=shortened,
                          impact="失去选项" if lost else "仅缩短" if shortened else "不变"))
    return cases


def inspect_original(spec, slots, candidates, *, draft=False, blank=False, restricted=None):
    """只筛同一份周五上午样例，保留结果与不确定项。未传入限制状态时不作肯定判断。"""
    reasons = []
    if restricted is not False:
        reasons.append("停止优先" if restricted is True else "状态待核")
    if len(candidates) != 1 or candidates[0] not in (SEATED, WALK):
        reasons.append("只比较一门旧案候选")
    if draft is not False:
        reasons.append("草稿另核")
    if blank is not False:
        reasons.append("保留明确留空" if blank is True else "留空意向待核")
    rows = tuple(slots) if slots is not None else ()
    if not rows:
        reasons.append("原件未取齐" if slots is None else "未列活动")
    base = minimum_seconds(spec)
    keys, activities = set(), set()
    windows = []
    for s in rows:
        require(type(s.day) is date and s.day == FRI and s.key.strip() and s.key not in keys, "原日或原号待核")
        keys.add(s.key)
        if s.activity not in base or s.activity in activities:
            reasons.append("不在原清单或重复")
        activities.add(s.activity)
        if s.activity in ("stretch", "ride"):
            reasons.append("保留已有恢复")
        if s.status != "已排未做":
            reasons.append("保留原状态，不在已开始后追加")
        a, b = minute(s.start), minute(s.end)
        if a >= b:
            reasons.append("原时段倒置或跨日")
        elif s.status == "已排未做" and s.activity in base and (b-a)*60 < base[s.activity]:
            reasons.append("未开始项预留不足")
        if any(a < end and b > start for start, end in windows):
            reasons.append("原时段重叠")
        windows.append((a, b))
    if any(len(activities.intersection(group)) > 1 for group in spec["schedule"]["exclusiveGroups"]):
        reasons.append("原活动互斥")
    if set(rows) != set(ORIGINAL):
        reasons.append("与双散步原例不同")
    return dict(kept=[{**asdict(s), "day": s.day.isoformat()} for s in rows],
                firstChoiceForReview=not reasons, reasons=list(dict.fromkeys(reasons)), publishable=False)


def before_dinner(times, slots, window, unavailable):
    """同日半开区间，单位为分钟。扣除重叠后的占用，并取最长连续段。"""
    if window is None or unavailable is None or slots is None:
        return dict(netMinutes=None, fitsReference=None, overlapsOriginal=None)
    start, end = map(minute, window)
    require(start < end <= times["dinner"], "只核当日晚餐前连续空档")
    slots = tuple(slots)
    taken = [(minute(s.start), minute(s.end)) for s in slots]
    require(all(s.day == FRI for s in slots), "非原周五时段")
    conflict = any(start < b and a < end for a, b in taken)
    taken.extend((minute(a), minute(b)) for a, b in unavailable)
    cursor, longest = start, 0
    for a, b in sorted(taken):
        require(a < b, "占用区间倒置或跨日")
        if a >= end or b <= cursor:
            continue
        longest = max(longest, a - cursor)
        cursor = max(cursor, b)
    longest = max(longest, end - cursor)
    # 扣掉相交部分后即使另有足够长的区间，也不能据此自动挪走原占用或移动候选起点。
    return dict(netMinutes=longest, fitsReference=longest >= sum(REFERENCE), overlapsOriginal=conflict)


def walking_review(answer: Recall, *, safe_route, method_verified, marks, left_or_waited,
                   first_step_at=None, ended_at=None):
    """以登记为零点，另核实际起步、已过边界和实际结束。空字典表示未到第一处，None 表示缺证。"""
    outcome = answer.outcome()
    if outcome == "停止优先":
        return outcome
    # 各时点来自同一次观察。不得把补传、回执或播放器结束时刻用作实走结束。
    if type(ended_at) is not int or ended_at < 0 or (left_or_waited is not None and type(left_or_waited) is not bool):
        return "待核"
    expected = {"未起步": 0, "准备段停下": 0, "稳定段停下": 1, "收尾未完": 2, "三段走完": 3}
    if answer.stage not in expected or not isinstance(marks, dict):
        return "待核"
    keys = TURNS[:expected[answer.stage]]
    if set(marks) != set(keys):
        return "待核"
    if answer.stage == "未起步":
        return "待核" if first_step_at is not None or left_or_waited is True else outcome
    if type(first_step_at) is not int or not 0 <= first_step_at < ended_at:
        return "待核"
    previous = first_step_at
    for key in keys:
        current = marks[key]
        if type(current) is not int or not previous < current <= ended_at:
            return "待核"
        previous = current
    if answer.stage in EARLY:
        # 仅「结束」边界可与结案同刻。刚进入某段就结束，不能推定走过该段。
        return outcome if previous < ended_at else "待核"
    if left_or_waited is True:
        if answer.continuity not in ("离开步道", "停走等候"):
            return "待核"
        return outcome
    if left_or_waited is not False or answer.continuity != "全程连续":
        return "待核"
    if safe_route is not True or method_verified is not True:
        return "待核"
    return "本人自述已核对" if outcome == "完整样例" else outcome


def report():
    text, plan, spec = source()
    times = timetable(text, spec)
    require((times["noon"], times["evening"], times["recovery"], times["dinner"])
            == (minute(LUNCH.start), minute(EVENING.start), (1200, 1220), 1110), "周五对照时刻已变")
    first = {k: inspect_original(spec, ORIGINAL, [k], restricted=False) for k in (SEATED, WALK)}
    return dict(
        notice=build.DISCLAIMER, reviewOnly=True,
        scope="周五未采用的两门旧案，分别对照。现行恢复选修沿用原全身拉伸，表列时间不作训练依据。",
        date=FRI.isoformat(), original=first, dayCases=activity_matrix(spec),
        mealGaps=gaps_around_meals(text, times),
        combinations=adjacent_cases(spec), evidence=seven_windows(plan, spec, retained=ORIGINAL),
        beforeDinner=before_dinner(times, ORIGINAL, None, None),
        timeExamples=[before_dinner(times, ORIGINAL, ("18:10", "18:30"), [("18:10", bound)])
                      for bound in ("18:15", "18:16")],
        screenless=route_note(None, None, {}), activeMinutes=None, totalLoad=None,
        unresolved=["下肢组合、独立退出与实耗", "两次原活动和相邻三日实际负荷",
                    "步行频次、可用路线、餐前连续空档与三时点"],
        publishable=False)


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
