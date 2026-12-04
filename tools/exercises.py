"""动作索引：content/动作索引.md 是一张轻量对照表（ID、名称、别名、短名、方式、每侧、图号）。

处方原文、呼吸节奏不在索引里重复写：构建时从每份成品的动作库里按标题摘出来，写进
dist/manifest.json 的 exercises[].used_in，保证和使用者看到的成品一字不差。
养夏课程核心库用它核对：课程里的动作在不在索引里、适不适用这份成品、节奏秒数在不在呼吸节奏原文里。
"""
import re

from build import CONTENT, BuildError, md_tables

PATH = CONTENT / "动作索引.md"

# 动作标题的几种写法（成品正文里）
TITLES = [
    re.compile(r"^\*\*(?:[A-D]?\d+)\.\s*(?P<name>[^*]+?)\*\*\s*(?:—\s*(?P<rx>.*))?$"),   # **1. 名称** — 处方 / **A1. 名称**
    re.compile(r"^\*\*选项\s*[A-Z]\s*·\s*(?P<name>[^*]+?)\*\*"),                        # **选项 A · 名称（…）**
    re.compile(r"^\*\*第\s*\d\s*级\s*·\s*(?P<name>[^*]+?)(?:的做法)?\*\*"),            # **第 1 级 · 名称（的做法）**
    re.compile(r"^#### \d+\.\s*(?P<name>.+?)\s*$"),                                     # #### 1. 名称（65 岁以上）
    re.compile(r"^-\s*\*\*(?P<name>[^*：]+?)\*\*\s*(?P<rx>(?:每侧\s*)?\d[^：]*?)："),           # - **平板支撑** 3 组 × 30–60 秒：…
    re.compile(r"^\d+\.\s+(?P<name>[^×*]+?)\s*×\s*(?P<rx>(?:每侧\s*)?\d.*)$"),              # 1. 徒手深蹲 × 15（循环清单）
    re.compile(r"^\*\*(?:核心：)?(?P<name>[^*：·]+?)\*\*\s*—\s*(?P<rx>(?:每侧\s*)?\d.*)$"),       # **平板支撑（…）** — 3 组 × 20–40 秒（13–17 岁核心）
    re.compile(r"^\*\*器械替代 · (?P<name>[^*]+)\*\*$"),
]
HEADING = re.compile(r"^#{2,4} ")
FIG = re.compile(r"\(img/([a-z0-9-]+)\.svg\)")
BREATH = re.compile(r"^(?:[->]\s*)?\*\*呼吸节奏\*\*[^：]*：\s*(?P<text>.+)$")
COUNT = re.compile(r"^-\s*\*\*次数\*\*：\s*(?P<text>.+)$")
PAREN = re.compile(r"[（(][^（）()]*[）)]\s*$")


def base_name(name):
    """去掉末尾的括号说明：'臀桥（练臀、大腿后侧）' → '臀桥'。"""
    name = name.strip()
    while PAREN.search(name):
        name = PAREN.sub("", name).strip()
    return name


def parse_moves(text):
    """从一份成品正文里找出所有动作条目：[{title, name, rx, figure, breathing, line}]。"""
    lines = text.split("\n")
    starts = []
    for i, line in enumerate(lines):
        s = line.strip()
        for kind, pat in enumerate(TITLES):
            m = pat.match(s)
            if m:
                note = s[m.end():].strip() if kind in SUB_KINDS else ""
                starts.append((i, m.group("name").strip(), (m.groupdict().get("rx") or "").strip(), kind, note, s))
                break
    out = []
    for k, (i, title, rx, kind, note, head) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        fig, breath = "", ""
        for j in range(i + 1, end):
            s = lines[j].strip()
            if HEADING.match(s):
                break
            if not fig:
                m = FIG.search(s)
                if m:
                    fig = m.group(1)
            if not breath:
                m = BREATH.match(s)
                if m:
                    breath = m.group("text").strip()
            if not rx:
                m = COUNT.match(s)
                if m:
                    rx = m.group("text").strip()
        out.append({"title": title, "name": base_name(title), "rx": rx, "figure": fig,
                    "breathing": breath, "line": i + 1, "kind": kind, "level": level_of(head),
                    **gate(title + " " + note)})
    return out


SUB_KINDS = {1, 2}   # "选项 A · 名称""第 1 级 · 名称"：属于上面那个分组标题
LEVEL = re.compile(r"第\s*(\d)\s*级\s*·")
FROM_WEEK = re.compile(r"第\s*(\d)\s*周(?:开始|起)")


def level_of(head):
    m = LEVEL.search(head)
    return int(m.group(1)) if m else 0


def gate(text):
    """标题和标题后的说明里写的"从第 N 周开始做""下一轮才用""再下一轮才用"：课程检查按它拒绝提前导出。"""
    out = {}
    m = FROM_WEEK.search(text)
    if m:
        out["from_week"] = int(m.group(1))
    if "再下一轮" in text:
        out["from_round"] = 3
    elif "下一轮" in text:
        out["from_round"] = 2
    return out


def load():
    """读 content/动作索引.md：[{id, name, aliases, short, mode, per_side, figure, used}]。"""
    rows = []
    for head, rs in md_tables(PATH):
        if "ID" not in head:
            continue
        for r in rs:
            eid = r["ID"].strip("`")
            if not re.fullmatch(r"[a-z0-9-]+", eid):
                raise BuildError(f"动作索引.md：ID「{eid}」只能用小写字母、数字和 -")
            if r["方式"] not in ("次数", "计时"):
                raise BuildError(f"动作索引.md {eid}：方式只能是 次数 / 计时")
            if r["每侧"] not in ("是", "否"):
                raise BuildError(f"动作索引.md {eid}：每侧只能是 是 / 否")
            rows.append({
                "id": eid, "name": r["名称"],
                "aliases": [a.strip() for a in r.get("别名", "").split("、") if a.strip()],
                "short": r["短名"], "mode": "timed" if r["方式"] == "计时" else "reps",
                "per_side": r["每侧"] == "是", "figure": r["图号"].strip("`"),
                "used": [u.strip() for u in r["用在"].split("、") if u.strip()],
            })
    ids = [r["id"] for r in rows]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise BuildError(f"动作索引.md：ID 重复：{'、'.join(sorted(dup))}")
    return rows


def group_titles():
    """动作索引.md 第二张表：分组标题（下面是几个可选或分级动作，本身不是一个动作）。"""
    for head, rs in md_tables(PATH):
        if head[:1] == ["标题"]:
            return {r["标题"] for r in rs}
    return set()


def family_code(p):
    """成品家族的代码：'年龄段·场地'，如 a18·home。起始期和稳定期成品是一个家族，训练单、规则、动作索引都按它写。"""
    return f"{p['年龄段']}·{p['场地']}"


def is_stable(p):
    return (p.get("类型") or "起始").strip() == "稳定"


def product_code(p):
    """products.md 的一行 → 工具内部区分成品用的代码：起始期就是家族代码，稳定期加"·稳定"（只在模板工具里当键用）。"""
    return family_code(p) + ("·稳定" if is_stable(p) else "")


def with_usage(index, products, read_product):
    """给索引里每个动作填上 used_in：在每份成品里找到的标题、处方原文、呼吸节奏原文。
    同时返回问题列表 [(成品名, 说明)]，给 check.py 报错用。"""
    by_code = {product_code(p): p for p in products}   # 稳定期成品是 a18·bw·稳定，下面按家族代码核对"用在"
    names = {}
    for e in index:
        for n in [e["name"], *e["aliases"]]:
            names[n] = e
    groups = group_titles()
    problems = []
    for e in index:
        e["used_in"] = []
    trained = {code for e in index for code in e["used"]}
    todo = []
    for code in sorted(trained):
        if code not in by_code:
            problems.append(("动作索引.md", f"用在里写了不存在的成品「{code}」"))
            continue
        todo.append((code, by_code[code]))
        if code + "·稳定" in by_code:           # 同一家族的稳定期成品：动作和起始期一样，按家族代码核对
            todo.append((code, by_code[code + "·稳定"]))
    for code, p in todo:
        found = set()
        group = None   # 最近的分组标题（如"分腿蹲（分三级）— 每侧 3 组 × 10–12 次"）：下面的选项、分级没写处方和呼吸节奏时用它的
        for mv in parse_moves(read_product(p["文件名"])):
            if mv["name"] in groups:
                group = mv
                continue
            if mv["kind"] not in SUB_KINDS:
                group = None
            elif group and mv["level"] <= 1:
                # 只有选项和第 1 级继承分组的处方：第 2、3 级什么时候用、做多少，以成品的阶梯表为准
                mv["rx"] = mv["rx"] or group["rx"]
                mv["breathing"] = mv["breathing"] or group["breathing"]
            elif group:
                mv["breathing"] = mv["breathing"] or group["breathing"]
            e = names.get(mv["name"])
            if not e:
                problems.append((p["文件名"], f"动作「{mv['title']}」（第 {mv['line']} 行）没有登记在动作索引里"))
                continue
            if code not in e["used"]:
                problems.append((p["文件名"], f"动作「{mv['name']}」出现在这份成品里，但动作索引 {e['id']} 的用在没写 {code}"))
                continue
            found.add(e["id"])
            use = {"product": p["文件名"], "code": code, "title": mv["title"],
                   "prescription": mv["rx"], "breathing": mv["breathing"], "line": mv["line"]}
            use.update({k: mv[k] for k in ("from_week", "from_round") if k in mv})
            e["used_in"].append(use)
        for e in index:
            if code in e["used"] and e["id"] not in found:
                problems.append((p["文件名"], f"动作索引 {e['id']}（{e['name']}）写了用在 {code}，但成品里没找到"))
    return index, problems
