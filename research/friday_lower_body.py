"""仅在模板仓做周五旧案的纸面对照。python3 -B -m research.friday_lower_body

只读正式成品。下列核对点用于检验合成材料，不能交给播放器或转成训练单。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json

from research.stretch_relax import original_parts
from research.walk_admission import PRODUCT, require, source, timetable

FRIDAY = date(2026, 11, 6)
ROUTE = "wall-first-seated-v2"
NOTICE = "未经专业审核，不是医学建议，不能替代医生的判断"

# 只比较教学熟悉。准备见梅奥，保持见同名研究稿的逐项依据。
PREP_SECONDS = 5 * 60
HOLD_SECONDS = 30
MOVES = ("扶墙股四头肌", "扶墙小腿", "站姿髋屈肌", "椅坐四字", "椅坐腘绳肌")
QUAD, CALF, HIP, FIGURE, HAM = MOVES
ORIGINAL = {QUAD: "股四头肌", CALF: "小腿 · 弓步压墙"}
# 同部位、不同做法。不得借原动作的支撑、保持或退出证明。
CHANGED = {HIP: "髋屈肌 · 跪姿弓步", FIGURE: "臀肌 · 仰卧 4 字", HAM: "腘绳肌"}
CHAIR = ("通道可用", "椅不动", "椅后双脚独立站稳", "松手", "绕到椅前", "小步转向", "确认腿后椅座",
         "双脚站稳", "可控落座", "双脚放平", "坐稳")
TRANSFERS = (
    ("站稳", "改双手扶墙"),
    ("独立站稳", "离墙", "到椅后站稳", "扶稳椅背"),
    CHAIR,
    ("已解腿放脚坐稳", "椅不动", "调整到椅面靠前", "重新坐稳"),
)
SUPPORTS = frozenset((
    "本人原周和当次原题均已核清", "既有限制已核且适用", "墙稳且地面防滑", "可换手和独立站稳",
    "无轮无扶手稳椅", "椅背可扶", "绕行和伸腿净空", "能独立松手转向落座",
    "双脚能踩实", "左右均能解腿收脚", "可独立离座", "站坐均能求助",
))


def paper_entry(supports, *, route, result, restricted, alternative=False):
    """核对本次材料能否用于讨论。只接收合成条件，不记录或返回健康答案。"""
    if restricted is True or result in ("今天不练", "生病停练"):
        return "停止优先"
    if (route != ROUTE or result != "照常" or restricted is not False or alternative is not False
            or not isinstance(supports, dict) or supports.keys() != SUPPORTS
            or not all(value is True for value in supports.values())):
        return "退回原安排"
    return "仅条件对照"


def dose_comparisons():
    """原稿三个情形分别验算。重复情形仅用于排除错误推断。"""
    result = {}
    for name, counts in (("teaching", (1, 1, 1, 1, 1)),
                         ("repeatFigureFour", (1, 1, 1, 2, 1)),
                         ("repeatAll", (2, 2, 2, 2, 2))):
        holds = [2 * n * HOLD_SECONDS for n in counts]
        result[name] = dict(holdCount=2 * sum(counts), holdSeconds=sum(holds),
                            standingSubtotalSeconds=PREP_SECONDS + sum(holds[:3]),
                            subtotalSeconds=PREP_SECONDS + sum(holds))
    return result


@dataclass(frozen=True)
class Check:
    """一个核对位置及按发生次序排列的事实。不是界面操作次数。"""
    name: str
    facts: tuple[str, ...]


def side_checks(move, side):
    require(side in ("左", "右") and move in MOVES, "未知动作或侧别")
    other = "左" if side == "右" else "右"
    # 对照的左右始终表示受拉侧。回正不等于收脚，落座不等于坐稳。
    start, back = {
        QUAD: ((other + "手扶墙", side + "手握" + side + "踝", "膝靠拢"),
               ("扶墙手仍支撑", "松踝", "放脚", "双脚站稳")),
        CALF: (("双手扶墙", side + "脚在后", "后脚跟贴地"),
               ("回正", "收回后脚", "双脚站稳")),
        HIP: (("一手扶椅背", "另一手扶髋", side + "脚在后", "后脚尖略向内"),
              ("退回前后站姿", "扶稳收脚", "双脚站稳")),
        FIGURE: (("坐直", other + "脚踩稳", side + "踝搭" + other + "大腿",
                  "一手在搭起腿踝附近", "另一手在搭起腿膝附近", "未压膝"),
                 ("坐直", "解开搭腿", "双脚放平", "坐稳")),
        HAM: (("椅面靠前坐稳", side + "腿伸出", "脚跟着地", other + "脚踩稳",
               "双手轻扶" + other + "大腿", "不压伸直膝"),
              ("坐直", "收回伸出的脚", "双脚放平", "坐稳")),
    }[move]
    return Check(move + side, (*start, "保持", *back))


def checkpoints(first_sides, *, partial=False):
    """每项可独立选起始侧，保留四次衔接及坐稳收尾。"""
    require(isinstance(first_sides, str) and len(first_sides) <= len(MOVES)
            and (partial or len(first_sides) == len(MOVES)), "须逐项分辨两侧")
    steps = [Check("准备", ("单独轻松走动", "已暖身"))]
    for i, (move, first) in enumerate(zip(MOVES, first_sides)):
        steps.append(side_checks(move, first))
        steps.append(side_checks(move, "左" if first == "右" else "右"))
        if i < len(TRANSFERS):
            steps.append(Check(f"衔接{i + 1}", TRANSFERS[i]))
    if len(first_sides) == len(MOVES):
        steps.append(Check("收尾", ("末侧已收脚", "双脚放平", "坐稳", "自然呼吸", "核对不适")))
    return tuple(steps)


def review_exit(steps, *, first_sides, route, scenario, end, confirmed, stop):
    """对照已发生的事实，不补缺项。提前结束可停在任一项或衔接内部。"""
    if stop is True or end in ("不适", "失稳", "急症"):
        return "停止优先"
    if (stop is not False or route != ROUTE or scenario != "teaching" or type(confirmed) is not bool
            or not isinstance(steps, (tuple, list)) or not isinstance(first_sides, str)
            or len(first_sides) > len(MOVES) or set(first_sides) - {"左", "右"}):
        return "待核"
    if not steps:
        return "未实做" if end == "明确未做" and not confirmed else "待核"
    expected = checkpoints(first_sides, partial=True)
    if len(steps) > len(expected):
        return "待核"
    missed = set()
    for i, (step, ref) in enumerate(zip(steps, expected)):
        # 更正时明确漏做过一侧但后续有实做，可留事实。不能补填无证据的回位或绕行。
        if (isinstance(step, Check) and step.name == ref.name and "保持" in ref.facts
                and step.facts == ("明确未做",)):
            if step.name[:-1] in missed:
                return "待核"
            missed.add(step.name[:-1])
            continue
        if (not isinstance(step, Check) or step.name != ref.name or not step.facts
                or not isinstance(step.facts, tuple) or step.facts != ref.facts[:len(step.facts)]):
            return "待核"
        if step != ref and (i != len(steps) - 1 or end != "提前结束"):
            return "待核"
    if missed:
        return "仅保留部分" if end in ("更正为部分", "提前结束") and not confirmed else "待核"
    complete = steps[-1].name == "收尾" and steps[-1] == expected[-1]
    if end == "提前结束" and not confirmed:
        return "待核" if complete else "仅保留部分"
    if end == "正常结束" and confirmed and complete:
        return "结构齐全，未核用量"
    return "待核"


def timing_fields(first_sides):
    """不给换项、回位、收尾编秒数。保持时间来自本次对照，绝不发给计时器。"""
    fields = {}
    first_entered = set()
    for item in checkpoints(first_sides):
        if item.name == "准备":
            fields[item.name] = PREP_SECONDS * 1000
        elif item.name == "衔接3":
            fields.update(dict.fromkeys(("椅后回稳", "绕行定位", "可控落座")))
        elif item.name == "收尾" or item.name.startswith("衔接"):
            fields[item.name] = None
        else:
            fields[item.name + "进入"] = None
            fields[item.name + "保持"] = HOLD_SECONDS * 1000
            fields[item.name + "回位"] = None
            # 换侧可能与第一侧回位相接，不能暗当免费。两侧间只计一次。
            move = item.name[:-1]
            if move not in first_entered:
                first_entered.add(move)
                fields[move + ("换侧换扶墙手" if move == QUAD else "换侧")] = None
    return fields


def time_comparison(spans, *, reference_ms, first_sides):
    """独立的合成时间线，从课内零点起。只收已分离的主动占时，段间空白留未知。

    同段显示不另加。重听和等待不得盖住保持。缺证能排除超线，不能确认放得下。
    """
    require(type(reference_ms) is int and reference_ms > 0, "比较时长无效")
    expected = timing_fields(first_sides)
    order = {key: i for i, key in enumerate(expected)}
    previous = -1
    known = set()
    last = total = 0
    closed = False
    for label, start, end in spans:
        require(not closed, "结束后不能再追加片段")
        require(type(start) is int and type(end) is int and last <= start < end, "区间重叠、倒置或无效")
        closed = label in ("收尾", "提前结束")
        if label not in ("复习", "重听", "等待", "提前结束"):
            require(label in expected and order[label] > previous, "项目未知、错序或重复")
            require(expected[label] in (None, end - start), "准备或保持与教学对照不符")
            known.add(label)
            previous = order[label]
        total += end - start
        last = end
    complete = known == expected.keys() and total == last
    return dict(coveredMs=total, elapsedMs=last if complete else None,
                exceeds=True if last > reference_ms else False if complete else None)


def check_neighbors(text, plan, spec):
    """仅比较发布物的第 2 周原表。单车、文字项、热身不可因未导出而消失。"""
    schedule = spec["schedule"]
    # 现行周五只复用非训练日整轮。原课目录不变也不能据此把五项写入恢复选修。
    require(schedule.get("fridayRecovery") == dict(id="full-stretch", week=2, isoDay=FRIDAY.isoweekday(),
                                                   start="20:00", end="20:20", relaxId="stretch", seconds=720)
            and "周五恢复选修 · 全身拉伸" in text and "不计主课" in text,
            "请重核周五全身拉伸与归档独立五项的区别")
    require(plan["code"] == "a18·home" and plan["phase"] == "起始"
            and plan["segments"]["标准"]["days"] == list("ABCD")
            and set(plan["lessonCatalog"]) == {"A", "B", "C", "D", "B+C"}
            and schedule["standard"] == [1, 2, 4, 6] and schedule["adjacent"] == [["A", "B"]],
            "原课或相邻规则变化")
    require("| 第 2 周 | 3 组 | 正常速度 | 稳态 20 分钟 |" in text
            and "含前 5 分钟低阻力热身，之后中等阻力" in text
            and "骑完能说完整句子、第二天不觉得累，才上间歇" in text, "稳态骑或自查变化")
    c, d = ([row for row in plan["rows"] if "标准" in row["segments"] and 2 in row["weeks"]
             and row["day"] == key] for key in ("C", "D"))
    require([row["moves"][0] for row in c] ==
            ["table-row", "sa-db-row", "rear-fly", "ytw", "superman", "db-curl"]
            and c[0]["moves"] == ["table-row", "（门框划船）"]
            and [row["trim"]["kind"] for row in c] == ["choose", *["keep"] * 4, "skip"]
            and c[3]["export"]["ok"] is False, "背部与手臂原项变化")
    require(len(d) == 6 and d[0]["moves"] == ["（动感单车）"] and d[0]["export"]["ok"] is False
            and d[0].get("cardio") and [row["moves"] for row in d[1:]] ==
            [["squat"], ["pushup"], ["sa-db-row"], ["glute-bridge"], ["plank"]]
            and [(row["reps"]["min"], row["reps"]["max"], row["reps"]["unit"]) for row in d[1:]] ==
            [(n, n, "reps") for n in (15, 10, 12, 20)] + [(30, 30, "seconds")]
            and all(row["block"] == "circuit" and row["sets"] == 3 and row["trim"]["kind"] == "keep"
                    for row in d[1:]), "全身循环原项变化")
    warm = {s["name"]: s["text"] for s in spec["warmups"]["C"]["steps"]}
    require({"髋绕环", "空蹲", "臀桥", "前后摆腿", "世界最伟大的拉伸"} <= warm.keys()
            and "拉开髋部" in warm["世界最伟大的拉伸"] and "拉大腿后侧" in warm["世界最伟大的拉伸"]
            and "单车" in warm["升温"] and "徒手 YTW" in spec["warmups"]["C"]["notes"][0]
            and [(s["name"], s["seconds"]) for s in spec["warmups"]["D"]["steps"]] == [("关节绕环", 60)]
            and "已含 5 分钟热身" in schedule["manualBefore"]["D"], "邻日热身不能省略或重复")
    require("突发胸痛、胸闷、胸口压迫感或呼吸困难，在中国大陆立即拨打 120" in text
            and "不等保存、登录或同步" in text, "安全提示须重核")
    return timetable(text, spec)


def neighboring_holds(spec):
    """按单侧目标分清同姿势、换姿势和无此静态项。跨周窗口另由组合研究计算。"""
    parts = original_parts(spec)
    rest = parts["rest"]
    require([row[1] for row in rest[:10:2]] == [ORIGINAL[QUAD], CHANGED[HAM], CHANGED[FIGURE],
            CHANGED[HIP], ORIGINAL[CALF]] and len(rest) == 17 and rest[-1][-1] == 240
            and all(row[-1] == HOLD_SECONDS for row in rest[:-1])
            and [row[2] for row in rest[:10]] == ["第一侧", "另一侧"] * 5
            and all(row[0] == "腿臀" for row in rest[:10]), "原整轮的结构或用量变化")
    require(all(parts[key][-1][1:] == ("收尾深呼吸", "不分侧", 50)
                and all(step[-1] == 20 for step in parts[key][:-1]) for key in ("C", "D")),
            "随课整理或收尾变化")
    require(all("墙" in spec["stretches"]["rest"]["steps"][i]["text"] for i in (0, 4)),
            "扶墙支撑变化")
    result = {}
    for move in MOVES:
        original = (ORIGINAL | CHANGED)[move]
        row = {}
        for key in ("C", "D"):
            slots = [s for _, name, _, s in parts[key] if name == original]
            require(not slots or slots == [20, 20], "分侧保持依据不一致")
            row[key] = ("同做法" if move in ORIGINAL else "同部位异姿势") if slots else "无对应静态项"
        result[move] = row
    # 以候选一侧为单位做并集。如背阔肌在周四和周六都出现，候选只算一次。
    adjacent = {day: {(name, side) for chapter, name, side, _ in parts[day] if chapter}
                for day in ("B", "C", "D")}

    def compare(rows):
        def total(days):
            pairs = set().union(*(adjacent[day] for day in days))
            return sum(seconds for _, name, side, seconds in rows if (name, side) in pairs)
        return dict(wedUnion=total("BC"), fridayLeft=total("C"),
                    fridayRight=total("D"), fridayUnion=total("CD"))

    same_form = [row for row in rest[:10] if row[1] in ORIGINAL.values()]
    return result, {"原全身拉伸": compare(rest[:-1]), "原地面五项": compare(rest[:10]),
                    ROUTE: compare(same_form)}


def report():
    text, plan, spec = source()
    schedule = check_neighbors(text, plan, spec)
    comparisons = dose_comparisons()
    holds, matches = neighboring_holds(spec)
    rest_seconds = next(row["seconds"] for row in spec["relax"] if row["id"] == "stretch")
    for case in comparisons.values():
        case["marginVsOriginalSeconds"] = rest_seconds - case["subtotalSeconds"]
    require(schedule["recovery"] == (20 * 60, 20 * 60 + 20), "恢复时段已变")
    return dict(
        archived=True, reviewOnly=True, notice=NOTICE, product=PRODUCT, route=ROUTE, exampleDate=FRIDAY.isoformat(),
        doseComparison=comparisons, neighborHolds=holds, sameFormSeconds=matches,
        originalRestSeconds=rest_seconds,
        unresolved={
            "组合": "有同五类清单，未核本顺序、器具与教学用量的联合适用性",
            "转位与实耗": "无同版同椅完整转位、两侧独立退出、正常和中止实耗",
            "前后负荷": "缺周四到周五、周五到周六及三天合用与实际跨周资料",
        },
        actualDurationMs=None, independentExit=None, actualLoad=None, publishable=False)


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
