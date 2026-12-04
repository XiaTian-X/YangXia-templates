"""入口问卷：content/入口问卷.md → dist/manifest.json 的 intake。

问题、阶段和作息、筛查规则写在入口问卷.md 里；筛查项本身不重复写，
构建时从每份成品"先问医生"那一节原样摘出来（参数已替换），保证和成品一字不差。
"""
import re
from hashlib import sha256

from build import CONTENT, AUDIENCE, BuildError, md_tables, require_verified

PATH = CONTENT / "入口问卷.md"
KINDS = {"任一项": "any", "所有人": "all"}
PARAM_ID = re.compile(r"`([A-Z0-9_]+)`")


def _minutes(text, what):
    m = re.search(r"(\d+)\s*分钟", text)
    if not m:
        raise BuildError(f"入口问卷：{what} 读不出分钟数：{text}")
    return int(m.group(1))


def load(params):
    """返回 intake 字典（筛查项还没摘，见 with_screening_items）。"""
    questions, stages, screening, excluded = [], [], [], []
    for head, rows in md_tables(PATH):
        if head == ["序号", "问题", "选项", "用途"]:
            questions = [{"id": r["序号"], "question": r["问题"],
                          "options": [o.strip() for o in r["选项"].split("、") if o.strip()],
                          "purpose": r["用途"]} for r in rows]
        elif head == ["阶段", "年龄段", "目标睡眠（小时）", "官方最晚就寝"]:
            for r in rows:
                age = r["年龄段"]
                if age == "不覆盖":
                    stages.append({"stage": r["阶段"], "age": None})
                    continue
                if age not in AUDIENCE:
                    raise BuildError(f"入口问卷：阶段「{r['阶段']}」的年龄段「{age}」不认识")
                m = PARAM_ID.search(r["官方最晚就寝"])
                if not m or m.group(1) not in params:
                    raise BuildError(f"入口问卷：阶段「{r['阶段']}」的官方最晚就寝要写成已登记的参数 ID")
                pid = m.group(1)
                require_verified(pid, params[pid])
                stages.append({"stage": r["阶段"], "age": age, "sleep_hours": float(r["目标睡眠（小时）"]),
                               "official_bedtime": {"param": pid, "text": params[pid]["取值"]}})
        elif head == ["年龄段", "摘自成品", "小节标题", "类型", "规则原话"]:
            for r in rows:
                if r["类型"] not in KINDS:
                    raise BuildError(f"入口问卷：{r['年龄段']} 的类型只能是 任一项 / 所有人")
                screening.append({"age": r["年龄段"], "product": r["摘自成品"], "heading": r["小节标题"],
                                  "kind": KINDS[r["类型"]], "rule": r["规则原话"]})
        elif head == ["人群", "说法"]:
            excluded = [{"group": r["人群"], "advice": r["说法"]} for r in rows]
        else:
            raise BuildError(f"入口问卷.md 里有不认识的表格，表头：{head}")
    if not (questions and stages and screening):
        raise BuildError("入口问卷.md 缺少问题、阶段或筛查表")
    expected = {age: "all" if age == "a65" else "any" for age in ("a06", "a13", "a18", "a40", "a65", "fam")}
    if len(screening) != len(expected) or {s["age"]: s["kind"] for s in screening} != expected:
        raise BuildError("入口问卷：六类筛查各写一次，65 岁以上必须所有人先问医生，其余按任一项")
    return {
        "questions": questions,
        "bedtime": {"formula": "起床时间 − 目标睡眠 − 入睡缓冲",
                    "buffer_minutes": _minutes(params["SLEEP_BUFFER"]["取值"], "SLEEP_BUFFER")},
        "stages": stages,
        "screening": screening,
        "not_covered": excluded,
    }


def extract_items(text, heading):
    """成品正文里 `### {heading}` 下面的第一组顶层列表项（去掉加粗记号）。找不到返回 []。"""
    lines = text.split("\n")
    try:
        i = lines.index(f"### {heading}")
    except ValueError:
        return []
    items, started = [], False
    for line in lines[i + 1:]:
        if line.startswith("#"):
            break
        if line.startswith("- "):
            items.append(line[2:].replace("**", "").strip())
            started = True
        elif line.startswith("  ") and started:
            continue                        # 二级列表（如全家餐饮里过敏的注意事项）不算单独一项
        elif line.strip() and started:
            break
    return items


# 老档案按位置存答案。用发布过的原题顺序作断言，不能把改过的题当作已回答。
_ADULT_PREFIX = (8, "ef3142827b692d035bd6cade590be78e670f437ef1fbd91cd882f8fd88a2713c")
_LEGACY = {
    "a06": (9, "0ec0a959729b8abfbc48f283e52a9dcae5143b8fa241dfdfa64822ccd6737d69"),
    "a13": (9, "6a3cf237911212f359fdacc2c85005d419f21060578cd4d8c858716797173b04"),
    "a18": _ADULT_PREFIX, "a40": _ADULT_PREFIX,
}


def with_screening_items(intake, read_product):
    """给每个筛查条目填上从成品摘出来的 items。read_product(成品名) 返回成品全文。"""
    for stage in intake["stages"]:
        if stage.get("age") == "a65":
            note = "平时习惯 6 点以后才起床的，先选 06:00 这一行"
            text = read_product(next(s["product"] for s in intake["screening"] if s["age"] == "a65"))
            if note not in text or "| 06:00 | 22:40 |" not in text:
                raise BuildError("长者晚起过渡安排与成品不一致")
            stage["wakeTargetLimit"] = "06:00"
            stage["bedtimeNote"] = note + "，打卡目标为 06:00 起床、最晚 22:40 上床。起床前后 30 分钟内算做到，逐步过渡。"
        if stage.get("age") in ("a06", "a13"):
            note = "打卡用推算的时间，更早也算。实际安排取推算时间和建议最晚就寝时间中更早的那个。"
            if stage["age"] == "a13":
                note += ("住校按宿舍熄灯时间。学校作息有困难，先定一个比平时早 15–30 分钟、"
                         "真的能做到的时间打卡，做稳了先挪到建议范围内，再向推算时间靠。")
            stage["bedtimeNote"] = note
    for s in intake["screening"]:
        s["items"] = extract_items(read_product(s["product"]), s["heading"])
        if len(s["items"]) < 3 or len(set(s["items"])) != len(s["items"]):
            raise BuildError(f"入口问卷：{s['age']} 的筛查项缺失或重复")
        if s["age"] in _LEGACY:
            n, old = _LEGACY[s["age"]]
            actual = sha256("\n".join(s["items"][:n]).encode()).hexdigest()
            if len(s["items"]) <= n or actual != old:
                raise BuildError(f"入口问卷：{s['age']} 旧题或顺序改变，须先明确旧档案迁移规则")
            s["legacyCount"] = n
    return intake
