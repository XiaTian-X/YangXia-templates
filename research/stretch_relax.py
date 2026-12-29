"""仅作负荷对照，不提供开练、排课或记账接口。

python3 -B research/stretch_relax.py
读取 18–39 岁居家起始标准段第 2 周的成品。合成周三保留午间散步，
比较原整轮、仅标章节、拆出腿臀与错误叠加。未确认的实际量保持未知。
"""
from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path


DIST = Path(__file__).resolve().parents[1] / "dist"
PRODUCT = "18-39岁-居家版"
WEDNESDAY = date(2026, 11, 4)
CHAPTERS = ("腿臀", "背部等", "共用段")


def positions(steps):
    """按原步骤展开第一侧、另一侧。先做哪条腿不由模板推定。"""
    return [(s["name"], side, s["seconds"]) for s in steps
            for side in (("第一侧", "另一侧") if s["perSide"] else ("不分侧",))]


def original_parts(spec):
    """以原表辨认同一做法。整理的收尾与全身拉伸末段不互认。"""
    guides = spec["stretches"]
    rest = guides["rest"]["steps"]
    if len(rest) != 10 or rest[-1]["name"] != "猫牛式和婴儿式":
        raise ValueError("原恢复组成变化，需要重新核对")
    chapters = (rest[:5], rest[5:9], rest[9:])
    index = {s["name"]: (label, s) for label, group in zip(CHAPTERS, chapters) for s in group}
    if len(index) != len(rest):
        raise ValueError("原项重复")
    parts = {}
    for key in ("A", "B", "C", "D", "rest"):
        steps = guides[key]["steps"]
        rows = []
        for step in steps:
            match = index.get(step["name"])
            if match and any(step[k] != match[1][k] for k in ("text", "perSide")):
                raise ValueError("同名异动作不能合算")
            label = match[0] if match else None
            rows.extend((label, *row) for row in positions([step]))
        parts[key] = rows
    return parts


@dataclass(frozen=True)
class Fragment:
    """合成的已核片段。编号指原安排，拆课另按原部分号区分。没有实做证据不填。"""
    key: str
    day: date
    source: str
    observed: tuple[tuple[int, int], ...]  # 原表展开后的序位（从 1 开始）、已核秒数
    part: int = 1


def fragments_by_day(parts, fragments):
    originals, seen, known = {}, {}, {}
    for f in fragments:
        if not f.key.strip() or f.source not in parts or type(f.day) is not date:
            raise ValueError("只核有原号、原日和原表的观察")
        if type(f.part) is not int or f.part < 1 or (f.source == "rest" and f.part != 1):
            raise ValueError("恢复章节不能拆为另一份记录")
        if originals.setdefault(f.key, (f.day, f.source)) != (f.day, f.source):
            raise ValueError("同号异日或来源不同")
        ref = (f.key, f.part)
        if ref in seen:
            if seen[ref] != f:
                raise ValueError("同号同部分证据冲突")
            continue
        seen[ref] = f
        rows = parts[f.source]
        used = set()
        for i, seconds in f.observed:
            if (type(i) is not int or not 1 <= i <= len(rows) or i in used or
                    type(seconds) is not int or seconds <= 0):
                raise ValueError("序位重复、越界或实做时长无效")
            used.add(i)
            chapter, name, side, _ = rows[i - 1]
            if chapter:
                known.setdefault(f.day, []).append((chapter, name, side, seconds))
    return known


def windows(plan, spec, fragments=()):
    """只汇总本周表列同项时间，另列确有证据的原日片段。重叠窗口不可相加。"""
    days = plan["segments"]["标准"]["days"]
    weekdays = spec["schedule"]["standard"]
    if days != list("ABCD") or weekdays != [1, 2, 4, 6]:
        raise ValueError("原周主课变化")
    parts = original_parts(spec)
    monday = WEDNESDAY - timedelta(days=2)
    week = {monday + timedelta(days=i - 1): parts[k] for i, k in zip(weekdays, days)}
    measured = fragments_by_day(parts, fragments)
    rest = parts["rest"]
    lower = [r for r in rest if r[0] == CHAPTERS[0]]

    def totals(rows):
        return {key: sum(r[3] for r in rows if r[0] == key) for key in CHAPTERS}

    result = []
    for advance in range(7):
        start = WEDNESDAY - timedelta(days=6 - advance)
        dates = [start + timedelta(days=i) for i in range(7)]
        base = [r for d in dates for r in week.get(d, ())]
        # 章节只划分同一份原件；另加五项才是再次发生。两项研究反例均不能排课。
        marked = [r for chapter in CHAPTERS for r in rest if r[0] == chapter]
        if marked != rest:
            raise ValueError("章节改变了原顺序")
        result.append(dict(
            start=start.isoformat(), end=dates[-1].isoformat(),
            outsideWeek=[d.isoformat() for d in dates if not 0 <= (d - monday).days < 7],
            lunchOnly=totals(base), original=totals(base + rest), chaptered=totals(base + marked),
            separateFive=totals(base + lower), duplicateFive=totals(base + rest + lower),
            observedOnly={d.isoformat(): measured[d] for d in dates if d in measured},
            actualTotal=None, elapsed=None, publishable=False))
    return result


if __name__ == "__main__":
    plan = json.loads((DIST / "data/plans.json").read_text(encoding="utf-8"))["products"][PRODUCT]
    spec = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))["readiness"]["byProduct"][PRODUCT]
    print(json.dumps(dict(
        notice="未经专业审核，不是医学建议，不能替代医生的判断。",
        scope="原周四节主课各一份整理，同名同做法的表列秒数。独立五项和错误叠加只作反例。",
        windows=windows(plan, spec)), ensure_ascii=False, indent=2))
