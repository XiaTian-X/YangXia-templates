"""静止阅读的合成反例。仅读发布物，无开练、记录导入、自动结算或排课入口。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
import json
from pathlib import Path


DIST = Path(__file__).resolve().parents[1] / "dist"
HOME = "18-39岁-居家版"
STABLE = HOME + "（稳定期）"
WED = date(2026, 11, 4)
MON = WED - timedelta(days=2)
TURNS = ("进入稳定段", "开始收尾", "结束")
EARLY = ("未起步", "准备段停下", "稳定段停下", "收尾未完")


def published():
    plan = json.loads((DIST / "data/plans.json").read_text(encoding="utf-8"))["products"][HOME]
    rules = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))
    return plan, rules


def route_note(safe_route, method_verified, recognizable):
    """能猜中路标或完整听过都不给转段依据。即使通过也只说明合成情境可辨。"""
    if safe_route is not True:
        return "不开始，路线不明或不适用"
    if (method_verified is not True or not isinstance(recognizable, dict)
            or not all(recognizable.get(key) is True for key in TURNS)):
        return "只看说明，不能可靠转段"
    return "仅合成转段可辨"


@dataclass(frozen=True)
class Recall:
    """保留所述阶段与断音事实。evidence 指原人、原日、原次、原文及所述阶段均已核对。"""
    stage: str
    continuity: str | None = None
    confirmed: bool = False  # 仅指本人确认完整走完
    evidence: str = "待核"
    sound_interrupted: bool | None = None
    stopped_for_safety: bool | None = None

    def change_stage(self, stage):
        if stage == self.stage:
            return self
        return replace(self, stage=stage, continuity=None, confirmed=False,
                       evidence="冲突" if self.evidence == "冲突" else "待核")

    def outcome(self):
        if self.stopped_for_safety is True:
            return "停止优先"
        if (self.stopped_for_safety is not False or self.evidence != "相符"
                or type(self.confirmed) is not bool):
            return "待核"
        if self.stage in EARLY:
            if self.confirmed or self.continuity is not None:
                return "待核"
            return "未实走" if self.stage == "未起步" else "部分"
        if self.stage != "三段走完":
            return "待核"
        if self.continuity in ("停走等候", "离开步道"):
            return "待核" if self.confirmed else "部分"
        if self.continuity != "全程连续":
            return "待核"
        return "完整样例" if self.confirmed else "待本人确认"


@dataclass(frozen=True)
class Span:
    """一人同一当地日内已核实的连续片段。起止为当日秒数，不收轨迹或补传时间。"""
    original: str
    part: int
    day: date
    activity: str
    start: int
    end: int
    kind: str = "强度未核"

    @property
    def seconds(self):
        return self.end - self.start


def unique_spans(spans):
    """模拟只接受有原始时段的证据。有冲突整批待核，不选一个版本覆盖另一个。"""
    seen, originals = {}, {}
    for s in spans:
        if (not isinstance(s.original, str) or not s.original.strip() or type(s.day) is not date
                or type(s.part) is not int or s.part < 1
                or type(s.start) is not int or type(s.end) is not int or not 0 <= s.start < s.end <= 86400):
            raise ValueError("原号、原日、段号或实际区间待核")
        if s.activity not in ("lunch", "walk", "mindful", "ride", "stretch", "D单车", "快走"):
            raise ValueError("仅对照原活动和实走，试听或计时不能作证")
        if s.kind not in ("准备", "收尾", "中等强度", "轻松", "强度未核", "等候"):
            raise ValueError("片段性质待核")
        if originals.setdefault(s.original, (s.day, s.activity)) != (s.day, s.activity):
            raise ValueError("同号异日或活动冲突")
        if seen.setdefault((s.original, s.part), s) != s:
            raise ValueError("同号同段事实冲突")
    ordered = sorted(seen.values(), key=lambda s: (s.day, s.start))
    for a, b in zip(ordered, ordered[1:]):
        if a.day == b.day and b.start < a.end:
            raise ValueError("实际时间重叠，不能重复算")
    return ordered


def example_schedule(plan, rules):
    """合成周三午间已排。其余时段未提供的信息不在此填补。"""
    days = plan["segments"]["标准"]["days"]
    schedule = rules["readiness"]["byProduct"][HOME]["schedule"]
    weekdays = schedule["standard"]
    if (plan["code"] != "a18·home" or plan["phase"] != "起始" or days != list("ABCD")
            or weekdays != [1, 2, 4, 6] or schedule["adjacent"] != [["A", "B"]]):
        raise ValueError("主课或相邻规则已变，重核样例")
    week = {MON + timedelta(days=i - 1): key for i, key in zip(weekdays, days)}
    week[WED] = "lunch"
    return week


def compare_windows(plan, rules, spans=()):
    """只比较原周已知安排、去重后的实际片段。窗口中的未知量留空。"""
    week = example_schedule(plan, rules)
    known = unique_spans(spans)
    result = []
    for offset in range(-6, 1):
        start = WED + timedelta(days=offset)
        dates = [start + timedelta(days=i) for i in range(7)]
        by_activity = {}
        for s in known:
            if s.day in dates and s.kind != "等候":
                by_activity[s.activity] = by_activity.get(s.activity, 0) + s.seconds
        result.append(dict(
            start=start.isoformat(), end=dates[-1].isoformat(),
            exampleSchedule={d.isoformat(): week[d] for d in dates if d in week},
            outsideWeek=[d.isoformat() for d in dates if not 0 <= (d - MON).days < 7],
            observedSecondsOnly=by_activity, totalLoad=None))
    return result


def neighbors(plan, rules):
    """以本周四主课为原件，另列插入假设。前后未知不补空日，也不移动原项。"""
    week = example_schedule(plan, rules)
    result = {}
    for day in (WED, WED + timedelta(days=2), WED + timedelta(days=4)):
        result[day.isoformat()] = dict(
            adjacent=[week[day - timedelta(days=1)], "假设步行", week.get(day + timedelta(days=1), "未核")],
            retained=week.get(day), compatible=None)
    return result


def goal_comparison(rules, spans, *, product, week_start, effective_goal, extra_allowed):
    """仅对照已判定的目标及当周条件。分开返回每段，不能替本人填周分钟或给出余额。"""
    if (product != STABLE or effective_goal != "减脂" or extra_allowed is not True
            or type(week_start) is not date):
        return None
    limit, = (p["number"] for p in rules["goals"]["params"]
              if "a18·home" in p["products"] and p["name"] == "有氧每段最少分钟")
    rows = []
    for s in unique_spans(spans):
        if not 0 <= (s.day - week_start).days < 7 or s.activity != "快走":
            continue
        if s.kind in ("准备", "收尾", "等候"):
            continue
        if s.kind == "强度未核":
            note = "强度待核"
        elif s.kind != "中等强度":
            note = "未达中等强度"
        else:
            note = "仅该段达到时长下限" if s.seconds >= limit * 60 else "该段短于下限"
        rows.append((s.day.isoformat(), s.original, s.part, s.seconds, note))
    return rows


if __name__ == "__main__":
    plan, rules = published()
    # 同一原件迟到和重复。只核已知片段，不把午间预留当作实走秒数。
    prior = Span("上周六", 1, MON - timedelta(days=2), "D单车", 18 * 3600 + 20 * 60, 18 * 3600 + 25 * 60, "准备")
    lunch = Span("本周三", 1, WED, "lunch", 12 * 3600 + 40 * 60, 12 * 3600 + 41 * 60)
    print(json.dumps(dict(
        notice="未经专业审核，不是医学建议，不能替代医生的判断。",
        scope="合成片段只测日期、去重和边界，秒数不作练习建议。窗口不相加，不改变原周。",
        reading=route_note(True, False, {}), publishable=False, neighbors=neighbors(plan, rules),
        windows=compare_windows(plan, rules, [lunch, prior, lunch]),
    ), ensure_ascii=False, indent=2))
