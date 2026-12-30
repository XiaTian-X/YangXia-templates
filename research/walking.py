"""旧案复核。只读既有成品，比较不同周排法，不接收档案或改动课表。"""
from itertools import combinations
import json

from research.walk_admission import PRODUCT, ROOT, build
from research.walk_scenarios import route_note

WALK = "稳态步行"  # 仅用于纸面枚举，不创建可排课的标识。


def _one(rows, file):
    matches = [row for row in rows if row["file"] == file]
    if len(matches) != 1:
        raise ValueError(f"{file} 缺少唯一的清单条目")
    return matches[0]


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("核查材料含重复字段")
    return obj


def read_basis(dist):
    """复用构建器的摘要口径。只分析本次指定成品，材料错配则不作结论。"""
    manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"), object_pairs_hook=_unique)
    entry = _one(manifest["products"], PRODUCT + ".md")
    if (entry["name"], entry["age"], entry["venue"], entry["phase"]) != (PRODUCT, "a18", "home", "起始"):
        raise ValueError("清单成品范围不符")

    def read(file, entries, digest):
        item = _one(manifest[entries], file)
        text = (dist / file).read_text(encoding="utf-8")
        if item["contentSha256"] != digest(text):
            raise ValueError(f"{file} 与清单摘要不符")
        return text

    def data(file):
        obj = json.loads(read(file, "data", build.data_digest), object_pairs_hook=_unique)
        if obj["version"] != manifest["version"] or obj["format"] != _one(manifest["data"], file)["format"]:
            raise ValueError(f"{file} 与清单版本或格式不符")
        return obj

    text = read(PRODUCT + ".md", "products", build.product_digest)
    plan = data("data/plans.json")["products"][PRODUCT]
    rules = data("data/rules.json")
    readiness = rules["readiness"]["byProduct"][PRODUCT]
    if (plan["code"], plan["phase"], plan["age"], plan["venue"]) != (
            "a18·home", "起始", "a18", "home") or (
            readiness["age"], readiness["venue"]) != (plan["age"], plan["venue"]):
        raise ValueError("成品、训练单与当天规则的范围不符")
    return text, plan, rules


def gaps(week, adjacent):
    """week 为按时间排列的 (相对日, 课) 序列。保留方向，也可传入跨周相邻日。"""
    missing = []
    for (i, a), (j, b) in zip(week, week[1:]):
        if i >= j:
            raise ValueError("正式课日期必须严格递增")
        if j == i + 1 and [a, b] not in adjacent:
            missing.append((a, b))
    return missing


def count_weeks(days, adjacent, with_walk):
    """枚举一个七日窗口。放宽到可任意挪动日期，仍保留主课顺序。"""
    trials = passed = 0
    for dates in combinations(range(1, 8), len(days) + int(with_walk)):
        for slot in range(len(days) + 1 if with_walk else 1):
            labels = list(days)
            if with_walk:
                labels.insert(slot, WALK)
            trials += 1
            if not gaps(list(zip(dates, labels)), adjacent):
                passed += 1
    return trials, passed


def option_changes(spec):
    """用真实选项和互斥组检查误套主课日的影响，不据此批准任意组合。"""
    schedule = spec["schedule"]
    options = schedule["recoveries"]
    rows = [item for item in spec["relax"] if item["id"] in options]
    ordinary = {item["id"]: item["seconds"] for item in rows}
    training = {item["id"]: item["seconds"] for item in schedule["trainingOptions"]}
    if (len(ordinary) != len(options) or len(ordinary) != len(rows)
            or len(training) != len(schedule["trainingOptions"])):
        raise ValueError("活动清单缺项或重复")
    for size in range(len(options) + 1):
        for group in combinations(options, size):
            if any(len(set(group).intersection(pair)) > 1 for pair in schedule["exclusiveGroups"]):
                continue
            changes = {key: (ordinary[key], training.get(key))
                       for key in group if ordinary[key] != training.get(key)}
            yield group, changes


def in_scope(*, product, segment, week, self_managed, mastered, released, normal_day):
    """只圈出纸面研究对象。既有资格与当天限制由原规则判断，未知不放行。"""
    return (product == PRODUCT and segment == "标准" and type(week) is int and week == 2
            and all(value is True for value in (self_managed, mastered, released, normal_day)))


def main():
    _, plan, rules = read_basis(ROOT / "dist")
    days = plan["segments"]["标准"]["days"]
    spec = rules["readiness"]["byProduct"][PRODUCT]
    schedule = spec["schedule"]
    dates, adjacent = schedule["standard"], schedule["adjacent"]
    if len(days) != len(dates) or days != ["A", "B", "C", "D"] or dates != [1, 2, 4, 6]:
        raise ValueError("基础周表已变，须重新核候选")
    print(build.DISCLAIMER)
    print(f"{PRODUCT} · 起始标准段第 2 周 · 稳态步行旧案，不发课。周五恢复选修仍为原全身拉伸。")
    for add in (False, True):
        total, passed = count_weeks(days, adjacent, add)
        print("四主课加步行" if add else "四主课对照", f"仅周内相邻通过 {passed}/{total}")
    for day in (3, 5, 7):
        week = sorted(list(zip(dates, days)) + [(day, WALK)])
        reasons = ["→".join(pair) for pair in gaps(week, adjacent)]
        print("周" + "一二三四五六日"[day - 1], "、".join(reasons) or "周内无缺项，跨周仍须核对")
    options = list(option_changes(spec))
    affected = sum(bool(changes) for _, changes in options)
    print(f"原活动仅按互斥组筛选，误套主课日会改变 {affected}/{len(options)} 种组合")
    for group, changes in options:
        if len(group) == 1:
            key, = group
            if key in changes:
                before, after = changes[key]
                print(key, f"{before} 秒 →", "选项消失" if after is None else f"{after} 秒")
    print("无屏转段反例", route_note(True, False, {}))
    print("步行用量、无屏转段和整周共存尚未核定，保留原安排。")


if __name__ == "__main__":
    main()
