"""用成品当天作息核对外部步行示例。只作隔离比较，不生成课、处方或个人记录。"""
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build


PRODUCT = "18-39岁-居家版"
DAY = date(2026, 11, 4)
# 得州农工大学推广项目首行。外部步行计划周次不跟随养夏。
REFERENCE = (5, 5, 5)
SOURCE = "https://howdyhealth.tamu.edu/wp-content/uploads/2023/07/12-week-walking-plan-for-beginners.pdf"
WALK = "步行对照"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def one(rows):
    result, = rows
    return result


def source(dist=ROOT / "dist"):
    manifest = json.loads((dist / "manifest.json").read_bytes())
    item = one(x for x in manifest["products"] if x["name"] == PRODUCT)
    require((item["age"], item["venue"], item["phase"], item["file"]) ==
            ("a18", "home", "起始", PRODUCT + ".md"), "非指定成品")
    text = (dist / item["file"]).read_text(encoding="utf-8")
    require(build.product_digest(text) == item["contentSha256"], "成品与清单不符")

    def data(name):
        entry = one(x for x in manifest["data"] if x["file"] == name)
        raw = (dist / name).read_text(encoding="utf-8")
        require(build.data_digest(raw) == entry["contentSha256"], "机器数据与清单不符")
        return json.loads(raw)

    plan = data("data/plans.json")["products"][PRODUCT]
    rules = data("data/rules.json")
    return text.replace("**", ""), plan, rules["readiness"]["byProduct"][PRODUCT]


def minute(clock):
    require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock), "需同一日的时分")
    h, m = map(int, clock.split(":"))
    return 60 * h + m


def clock(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def bounds(line):
    return [minute(s.zfill(5)) for s in re.findall(r"\b[0-9]{1,2}:[0-9]{2}\b", line)]


def timetable(text, spec):
    """固定成品示例中的事件。只取原文明确给出的起点，不把相邻行之间自动标空。"""
    def line(body, word):
        return one(s for s in body.splitlines() if word in s)

    ordinary = text.split("\n### 非训练日\n")[1].split("\n### 三种作息变体")[0]
    # 只读时间表。表下的周五选修说明也会提到晚餐后散步，不能把说明当成另一顿晚餐。
    ordinary = "\n".join(row for row in ordinary.splitlines() if row.startswith("| "))
    work = text.split("\n### 训练日（以朝九晚六为例）\n")[1].split("\n### 非训练日")[0]
    wake, anchor = bounds(line(ordinary, "晨间呼吸锚定"))
    breakfast, = bounds(line(ordinary, "早餐"))
    lunch, noon = bounds(line(ordinary, "餐后散步 15 分钟"))
    dinner, = bounds(line(ordinary, "晚餐"))
    evening, = bounds(line(ordinary, "餐后散步 20–30 分钟"))
    low = line(ordinary, "主动恢复：全身拉伸一轮")
    require("只做低强度" in low and "零到低阻力" in low, "晚间恢复场景已变")
    low_start, low_end = bounds(low)
    screen_off, = bounds(line(ordinary, "放下手机"))
    require(wake < anchor < breakfast < lunch < noon < dinner < evening < low_start < low_end < screen_off,
            "原日程顺序已变")
    arrival, = bounds(line(work, "到家换衣服"))
    start, _ = bounds(line(work, "在家训练"))
    early = line(text, "早班（5:30 起床）").split("训练挪到 ", 1)[1]
    early_start, early_end, early_dinner = bounds(early.split("，散步", 1)[0])
    require(early_end <= early_dinner, "早班示例已调整")
    afternoon, _ = bounds(line(text, "下午到傍晚（约"))
    require("| 第 2 周 | 睡前 8 分钟 + 晨间 3 分钟 |" in text and "至少 4 天做到午餐、晚餐后两次散步" in text
            and "能正常说话、不喘，比逛街稍快" in text and "非训练日晚餐后可走 30 分钟" in text,
            "晨间、餐后活动或原日型变化")
    options = {x["id"]: x["seconds"] for x in spec["relax"] if x["id"] in spec["schedule"]["recoveries"]}
    require(options == dict(stretch=720, lunch=900, walk=1200, mindful=1200, ride=1200)
            and ["stretch", "ride"] in spec["schedule"]["exclusiveGroups"]
            and ["walk", "mindful"] in spec["schedule"]["exclusiveGroups"], "原活动或互斥变化")
    return dict(anchor=anchor, breakfast=breakfast, noon=noon, lunchDuration=options["lunch"] // 60,
                afternoon=afternoon, early=(early_start, early_end), arrival=arrival, training=start, dinner=dinner,
                evening=evening, dinnerWalk=options["walk"] // 60, recovery=(low_start, low_end),
                screenOff=screen_off)


def interval(start, end, *, occupied=(), overhead=None):
    """半开区间。外部示例只比钟面，不推定准备、进出、停稳和返回用时为零。"""
    require(type(start) is int and type(end) is int and 0 <= start < end <= 1440, "需同日连续区间")
    require(overhead is None or type(overhead) is int and overhead >= 0, "额外经过不能为负或猜测")
    occupied = list(occupied)
    for _, a, b in occupied:
        require(type(a) is int and type(b) is int and 0 <= a < b <= 1440, "原安排范围错误")
    overlap = [label for label, a, b in occupied if start < b and a < end]
    margin = end - start - sum(REFERENCE)
    return dict(start=clock(start), end=clock(end), span=end-start, margin=margin,
                overlaps=overlap, clockOnly=not overlap and margin >= 0,
                fitsWithOverhead=False if overlap or margin < 0 else None if overhead is None else overhead <= margin)


def compare_times(t):
    """训练日、早班仅作反例。晚间取同一原散步的不同时长，不安排两次。"""
    noon, evening = t["noon"], t["evening"]
    low_start, low_end = t["recovery"]
    held = [("午餐后散步", noon, noon + t["lunchDuration"]),
            ("晚餐后散步", evening, evening + t["dinnerWalk"]),
            ("低强度恢复窗口", low_start, low_end)]
    spans = [
        ("晨间锚定后至早餐", t["anchor"] + 3, t["breakfast"]),
        ("原午间整段", noon, noon + t["lunchDuration"]),
        ("下午一般建议至晚餐", t["afternoon"], t["dinner"]),
        ("借训练日到家点至晚餐", t["arrival"], t["dinner"]),
        ("借训练日开始点至晚餐", t["training"], t["dinner"]),
        ("早班训练时段对照", *t["early"]),
        ("原晚间散步", evening, evening + t["dinnerWalk"]),
        ("原晚间散步后至恢复", evening + t["dinnerWalk"], low_start),
        ("晚间原走满半小时再比", evening + 30, low_start),
        ("原恢复窗口", low_start, low_end),
        ("恢复窗口后至收屏", low_end, t["screenOff"]),
    ]
    result = {}
    for key, a, b in spans:
        row = interval(a, b, occupied=held)
        row["status"] = ("与原安排或低强度窗口重合" if row["overlaps"] else
                         "连三段样例也放不下" if row["margin"] < 0 else
                         "只够样例，无其他余量" if row["margin"] == 0 else "仅有钟面差额，非已核空档")
        result[key] = row
    return result


def week_cases(plan, spec):
    schedule = spec["schedule"]
    days = plan["segments"]["标准"]["days"]
    require(plan["code"] == "a18·home" and plan["phase"] == "起始" and days == list("ABCD") and
            schedule["standard"] == [1, 2, 4, 6] and schedule["adjacent"] == [["A", "B"]]
            and set(plan["lessonCatalog"]) == {"A", "B", "C", "D", "B+C"}, "主课或相邻规则变化")
    bike = one(r for r in plan["rows"] if "标准" in r["segments"] and 2 in r["weeks"]
               and r["day"] == "D" and r.get("cardio"))
    require(bike["moves"] == ["（动感单车）"] and bike["export"]["ok"] is False, "原单车条件变化")
    require(all({"前后摆腿", "空蹲", "臀桥"} <= {s["name"] for s in spec["warmups"][day]["steps"]}
                for day in ("B", "C")), "相邻主课热身变化")
    week = dict(zip(schedule["standard"], days))
    free = [i for i in range(1, 8) if i not in week]

    def study(extra):
        # 仅比较给定参考周，不挪动原课。周日之后实际安排未知。
        sequence = [week.get(i, WALK if i in extra else None) for i in range(1, 8)]
        pairs = [[a, b] for a, b in zip(sequence, sequence[1:]) if a and b]
        return dict(days=sequence, count=len(extra), gaps=[p for p in pairs if p not in schedule["adjacent"]],
                    nextMondayUnknown=7 in extra, briskReferenceMinutes=len(extra) * REFERENCE[1],
                    wholeReferenceMinutes=len(extra) * sum(REFERENCE))
    require(len(free) == 3 and all(b - a >= 2 for a, b in zip(free, free[1:])), "外部首周的隔日对照不再适用")
    return dict(original=study([]), wednesday=study([DAY.isoweekday()]), externalFirstWeek=study(free))


def report():
    text, plan, spec = source()
    t = timetable(text, spec)
    times = compare_times(t)
    weeks = week_cases(plan, spec)
    return dict(product=PRODUCT, purpose="第 2 周周三单次步行与外部样表比较", date=DAY.isoformat(),
                reference=SOURCE, exampleMinutes=REFERENCE, times=times, weekCases=weeks,
                firstWindowStart=(DAY - timedelta(days=6)).isoformat(),
                lastWindowEnd=(DAY + timedelta(days=6)).isoformat(),
                actualAvailableWindow=None, observedExit=None, actualLoad=None,
                unresolved=["仅一次的适用起点、频率和原周组合", "无屏转段及独立退出证据",
                            "当天可用连续时段和前后日实做负荷"],
                publishable=False, notice=build.DISCLAIMER)


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
