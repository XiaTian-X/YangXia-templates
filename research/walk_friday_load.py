"""旧案中周五两门未采用的候选与原主课、原散步的隔离对照。只读现有训练单、规则与合成片段。"""
from collections import Counter
from datetime import date, timedelta

from research.stretch_relax import fragments_by_day, original_parts
from research.walk_admission import bounds, one, require, week_cases
from research.walk_scenarios import unique_spans
from research.walking import WALK


FRI = date(2026, 11, 6)
MON = FRI - timedelta(days=4)
THU, SAT = FRI - timedelta(days=1), FRI + timedelta(days=1)
SEATED = "wall-first-seated-v2"
QUAD, CALF = "股四头肌", "小腿 · 弓步压墙"


def original_week(plan, spec):
    """不沿用周三样例的午餐后散步。先按原目录、课序与日型核原四练。"""
    days = week_cases(plan, spec)["original"]["days"]
    week = {MON + timedelta(days=i): key for i, key in enumerate(days) if key}
    require(week.get(THU) == "C" and week.get(SAT) == "D" and FRI not in week, "原四练变化")
    return week


def gaps_around_meals(text, times, spans=()):
    """周四到周六的原时段间隔和实走片段分列。最晚已核片段也不能证明已走完。"""
    train, end = bounds(one(line for line in text.splitlines() if "在家训练（热身" in line))
    low_start, low_end = times["recovery"]
    noon, night = times["noon"], times["evening"]
    walking = [s for s in unique_spans(spans) if s.day == FRI and s.kind != "等候"
               and s.activity in ("lunch", "walk", "mindful")]
    last = max((s.end for s in walking), default=None)
    return dict(
        # 时间表对照，绝非休息要求。周五恢复窗尚未被选用。
        clockMinutes=dict(thursdayToLunch=1440 - end + noon,
                          lunchToDinnerWalk=night - noon - times["lunchDuration"],
                          dinnerWalkToWindow=low_start - night - times["dinnerWalk"],
                          windowToSaturday=1440 - low_end + train),
        latestObservedWalkEndToWindowSeconds=None if last is None else low_start * 60 - last,
        observedOverlap=any(s.start < low_end * 60 and low_start * 60 < s.end for s in walking) if walking else None,
        actualRecoveryMinutes=None)


def seven_windows(plan, spec, spans=(), fragments=(), *, retained=(), safety_dates=()):
    """仅在同一类证据内汇总。保持可能是经过的一部分，两类台账绝不相加。"""
    week = original_week(plan, spec)
    parts = original_parts(spec)
    # 原做法的两项只按 v2 一遍的假设比较。异姿势不换算成同项，也不折抵原整理。
    reference = {name: seconds for _, name, side, seconds in parts["rest"]
                 if name in (QUAD, CALF) and side == "第一侧"}
    require(reference == {QUAD: 30, CALF: 30}, "原扶墙项目对照需重核")
    active = unique_spans(spans)
    fragments = tuple(fragments)
    retained = tuple(retained)
    by_id = {s.key: s.activity for s in retained}
    require(len(by_id) == len(retained) and all(s.day == FRI and s.key.strip() for s in retained),
            "周五原件待核")
    for s in active:
        if s.activity == "D单车" and MON <= s.day < MON + timedelta(days=7):
            require(week.get(s.day) == "D", "单车原课日不符")
        if s.original in by_id:
            require(s.day == FRI and s.activity == by_id[s.original], "周五原次错日或换项")
        if s.day == FRI and s.activity in by_id.values():
            require(by_id.get(s.original) == s.activity, "同日同项另号待核")
    holds = fragments_by_day(parts, fragments)
    for f in fragments:
        if f.key in by_id:
            require(f.day == FRI and f.source == "rest" and by_id[f.key] == "stretch", "原活动不是这次整理")
        if f.source != "rest" and MON <= f.day < MON + timedelta(days=7):
            require(week.get(f.day) == f.source, "原主课日不符，另核实际安排")
    alerts = set(safety_dates)
    require(all(type(day) is date for day in alerts), "停止信息的原日期待核")
    result = []
    for offset in range(-6, 1):
        start = FRI + timedelta(days=offset)
        days = [start + timedelta(days=i) for i in range(7)]
        included = {d.isoformat(): week[d] for d in days if d in week}
        active_seconds = Counter()
        waiting = Counter()
        for s in active:
            if s.day in days:
                bucket = waiting if s.kind == "等候" else active_seconds
                bucket[s.activity] += s.seconds
        # 两项原做法在原四练整理中每侧的表列量。每课一份的示例，拆课实做另核。
        original = Counter()
        for key in included.values():
            for _, name, side, seconds in parts[key]:
                if name in (QUAD, CALF) and side == "第一侧":
                    original[name] += seconds
        result.append(dict(
            start=start.isoformat(), end=days[-1].isoformat(), main=included, retainedFriday=dict(by_id),
            outsideWeek=[d.isoformat() for d in days if not MON <= d < MON + timedelta(days=7)],
            thursdayInWindow=THU in days, saturdayInWindow=SAT in days,
            originalReferenceSecondsPerSide={k: original[k] for k in (QUAD, CALF)},
            seatedReferenceSecondsPerSide={k: original[k] + reference[k] for k in (QUAD, CALF)},
            knownActiveSeconds=dict(active_seconds), waitingSeconds=dict(waiting),
            knownHoldFragments={d.isoformat(): holds[d] for d in days if d in holds},
            safetyDatesInWindow=[d.isoformat() for d in days if d in alerts],
            totalLoad=None))
    return dict(windows=result, safetyReviewDates=sorted(d.isoformat() for d in alerts))


def adjacent_cases(spec):
    """原规则是否列出与旧案中的实际组合是两个问题。两个三日样例彼此独立。"""
    pairs = spec["schedule"]["adjacent"]
    return {candidate: dict(
        days=["C", candidate, "D"],
        listedDirections=[[a, b] in pairs for a, b in (("C", candidate), (candidate, "D"))],
        unresolved=["周四实做和支撑", "周五两次原散步及新增活动", "次日单车与循环", "完整三日与跨周实际负荷"],
        combinedLoad=None) for candidate in (SEATED, WALK)}
