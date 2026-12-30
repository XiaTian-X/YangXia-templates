#!/usr/bin/env python3
"""校验 dist/ 成品。先构建（python3 tpl.py build），再运行本脚本；python3 tpl.py all 会依次执行。

错误（任一出现即返回非零）：
  1. 示意图：引用的图要存在、是合法 SVG、图里文字不含红线词；每张生成的图都要被某份成品引用
  2. 红线词（按年龄段，扣除否定语境白名单）
  3. 必须出现的内容缺失
  4. 每日达标线不是"当周项数 × 2/3 向上取整"
  5. 训练达标线不满足：周达标 × 4 ≤ 成功线 ≤ 每周次数 × 4
  6. 勾选框写法不规范；残留 {{ }}
  7. 补剂剂量、已知误传
警告：
  8. 源文件里硬写了官方参数的取值原文，没用 {{ID}}
  9. 链接格式
动作库的兼容检查（和上一发布版比对、计量一致、新动作的条目和名字）在 tools/compat.py。
"""
import copy
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True   # 不在 tools/ 下留 __pycache__

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import (ROOT, SRC, DIST, audience_dir, load_params,  # noqa: E402
                   load_products, strip_generated, DISCLAIMER)

import redlines  # noqa: E402

# 禁用词、否定语境白名单、必备内容都在 content/params/红线词.md（一行一条），这里只读取
RULES = redlines.load()
BANNED = RULES["banned"]
WHITELIST = RULES["whitelist"]
REQUIRED_ALL = RULES["required_all"]
REQUIRED = RULES["required"]

ERR, WARN, INFO = [], [], []
USED_FIGS = set()


def err(name, msg):
    ERR.append(f"[错误] {name}：{msg}")


def warn(name, msg):
    WARN.append(f"[警告] {name}：{msg}")


def check_redlines(name, age, text):
    banned = BANNED.get(age)
    if not banned:
        return
    body = strip_generated(text)          # 依据页不扫（官方参数原文）
    for phrase in WHITELIST.get(age, []):
        body = body.replace(phrase, "")
    for i, line in enumerate(body.split("\n"), 1):
        for w in banned:
            if w in line:
                err(name, f"红线词「{w}」第 {i} 行：{line.strip()[:70]}")


def check_figures(name, age, text):
    """示意图：文件要存在；图里的文字同样不许出现本年龄段的红线词。"""
    banned = BANNED.get(age, [])
    seen = set()
    for m in re.finditer(r"!\[[^\]]*\]\((img/[a-z0-9-]+\.svg)\)", text):
        rel = m.group(1)
        if rel in seen:
            continue
        seen.add(rel)
        f = DIST / rel
        if not f.exists():
            err(name, f"示意图不存在：{rel}")
            continue
        svg = f.read_text(encoding="utf-8")
        try:
            root = ET.fromstring(svg)
        except ET.ParseError as e:
            err(name, f"示意图 {rel} 不是合法的 SVG：{e}")
            continue
        words = " ".join("".join(node.itertext()) for node in root.iter()
                         if node.tag.rsplit("}", 1)[-1] == "text")
        for w in banned:
            if w in words:
                err(name, f"示意图 {rel} 里有红线词「{w}」")
    USED_FIGS.update(seen)
    return len(seen)


def check_required(name, age, text):
    body = strip_generated(text)          # 封面、依据页是构建自动生成的，必备内容要在正文里
    # 独立打印的交接卡和贴墙卡也在正文中。只查胸部急症的等待条件，保留其他就医门槛。
    if age in ("a06", "a13", "a65"):
        if re.search(r"胸(?:口疼|痛|闷|口发紧)[^。\n|｜]*几分钟", body):
            err(name, "胸部急症不能先等几分钟再呼救")
        if age == "a65" and any(t in body for t in ("只在家慢慢走走或者休息", "只散步或休息")):
            err(name, "长者停练信号不能一概改为散步")
    for w in REQUIRED_ALL + REQUIRED.get(age, []):
        if w == "未经专业审核":
            if w not in text:
                err(name, f"缺少必须出现的内容「{w}」")
        elif w not in body:
            err(name, f"正文缺少必须出现的内容「{w}」")


PASS_RE = re.compile(r"第\s*(\d)\s*周(?:起)?\s*(\d)/(\d)")
PASS_RE2 = re.compile(r"考核\s*(\d)\s*项，做到\s*(\d)\s*项")
PASS_RE3 = re.compile(r"第\s*(\d)\s*周(?:起)?\s*(\d)\s*项（做到\s*(\d)\s*项")


def check_pass_lines(name, text):
    for m in PASS_RE.finditer(text):
        a, b = int(m.group(2)), int(m.group(3))
        if a != math.ceil(b * 2 / 3):
            err(name, f"每日达标线「{m.group(0)}」应为 {math.ceil(b * 2 / 3)}/{b}")
    for m in PASS_RE3.finditer(text):
        b, a = int(m.group(2)), int(m.group(3))
        if a != math.ceil(b * 2 / 3):
            err(name, f"每日达标线「{m.group(0)}」应为做到 {math.ceil(b * 2 / 3)} 项")
    for m in PASS_RE2.finditer(text):
        b, a = int(m.group(1)), int(m.group(2))
        if a != math.ceil(b * 2 / 3):
            err(name, f"每日达标线「{m.group(0)}」应为做到 {math.ceil(b * 2 / 3)} 项")


def check_train_params(params):
    for pid, r in params.items():
        if not pid.startswith("TRAIN_"):
            continue
        v = r["取值"]
        nums = [int(x) for x in re.findall(r"\d+", v)]
        if pid == "TRAIN_A06":
            per_week, week_pass, success = 7, nums[1], nums[3]
        else:
            per_week, week_pass, success = nums[0], nums[1], nums[3]
        if not (week_pass * 4 <= success <= per_week * 4):
            err("参数表", f"{pid} 不满足 周达标×4 ≤ 成功线 ≤ 每周次数×4：{v}")


def check_format(name, text):
    for i, line in enumerate(text.split("\n"), 1):
        s = line.lstrip()
        if re.match(r"[-*+] \[", s) and not s.startswith("- [ ] "):
            err(name, f"勾选框写法不规范，第 {i} 行：{s[:40]}")
    if "{{" in text or "}}" in text:
        err(name, "残留 {{ }} 标记")
    if re.search(r"\d+\s*(IU|国际单位)", text):
        err(name, "出现补剂剂量")
    if "少量饮酒有益" in text and "不是 WHO 立场" not in text:
        err(name, "出现误传：少量饮酒有益")
    # 引用的章号要存在（稳定期成品复用起始期的章节，起始期才有的章不能留着引用）
    heads = set(re.findall(r"^## ([〇一二三四五六七八九十]+)(?:之[一二三四五六七八九十]+)?、", text, re.M))
    if heads:
        for ref in sorted(set(re.findall(r"第([〇一二三四五六七八九十]+)章", text)) - heads):
            err(name, f"引用了「第{ref}章」，这份成品没有这一章")
    for m in re.finditer(r"\]\(([^)]*)\)", text):
        if re.match(r"img/[a-z0-9-]+\.svg$", m.group(1)):
            continue                      # 示意图，由 check_figures 检查
        if not re.match(r"https?://\S+$", m.group(1)):
            warn(name, f"链接格式可疑：{m.group(1)[:60]}")
    for m in re.finditer(r"(?<![<(])https?://[^\s|<>]*[）。，；]", text):
        warn(name, f"裸链接紧跟全角标点，GitHub 上会点不开（应写成 <链接>）：{m.group(0)[:60]}")


RECIPES = SRC / "recipes"
PARAMS_DIR = SRC / "params"


def check_hardcoded(params):
    values = {pid: r["取值"] for pid, r in params.items()
              if r.get("类型") == "官方" and len(r["取值"]) >= 8}
    for p in SRC.rglob("*.md"):
        if PARAMS_DIR in p.parents or RECIPES in p.parents:
            continue
        t = p.read_text(encoding="utf-8")
        for pid, v in values.items():
            if v in t:
                warn(str(p.relative_to(ROOT)), f"硬写了官方参数 {pid} 的取值，应改为 {{{{{pid}}}}}")
    # 菜谱手册正文是手写的官方数字；它末尾"依据版本"表的取值列用 {{ID}}，其余列手写——
    # 构建后的表里，每个出现的 ID 都要带着参数表的取值（防止有人把 {{ID}} 改回手写后忘了同步）
    for p in RECIPES.glob("*.md"):
        out = DIST / p.name
        if not out.exists():
            continue                      # check_recipes 会报错
        t = out.read_text(encoding="utf-8")
        for pid, r in params.items():
            if r.get("类型") == "官方" and pid in t and r["取值"] not in t:
                warn(p.name, f"依据表里的 {pid} 和参数表的取值不一致，请同步")


def check_recipes():
    for p in RECIPES.glob("*.md"):
        t = p.read_text(encoding="utf-8")
        if re.search(r"\d+\s*(IU|国际单位)", t):
            err(p.name, "出现补剂剂量")
        intro = t.partition("\n\n")[2].split("\n\n", 1)[0]
        if DISCLAIMER not in intro or "不能替代注册营养师的判断" not in intro:
            err(p.name, "手册开头须保留完整的未审核声明和注册营养师提示")
        out = DIST / p.name
        if not out.exists():
            err(p.name, "dist 里没有这份文档，请先构建")
        elif "{{" in out.read_text(encoding="utf-8"):
            err(p.name, "dist 里的文档残留 {{ }} 标记")


def check_orphan_figures(used):
    """每张生成的图都要被某份成品引用；没人用的图要么插进正文，要么删掉定义。"""
    for f in sorted((DIST / "img").glob("*.svg")):
        if f"img/{f.name}" not in used:
            err(f"img/{f.name}", "这张图没有被任何成品引用")


def check_redline_cases():
    """红线词.md 里的校验样例：判断和预期不一致，说明规则或样例写错了。"""
    for c in redlines.failed_cases(RULES):
        err("红线词.md", f"校验样例不符：{c['age']}·{c['scope']}「{c['text']}」应该{'拦下' if c['blocked'] else '通过'}")


def _read_product(name):
    return (DIST / f"{name}.md").read_text(encoding="utf-8")


def check_exercises():
    """动作索引：每个动作在登记的成品里都找得到；8 份训练成品里的每个动作都登记了；图号和短名合规。"""
    import exercises
    index, problems = exercises.with_usage(exercises.load(), load_products(), _read_product)
    for where, msg in problems:
        err(where, msg)
    for e in index:
        if not (DIST / "img" / f"{e['figure']}.svg").exists():
            err("动作索引.md", f"{e['id']} 的图号 {e['figure']} 没有对应的示意图")
        if not 0 < len(e["short"]) <= 24:
            err("动作索引.md", f"{e['id']} 的短名要 1–24 个字")
        for u in e["used_in"]:
            if not u["breathing"]:
                err(u["product"], f"动作「{u['title']}」没摘到呼吸节奏（第 {u['line']} 行）")


def check_plans():
    """训练单、规则：和成品正文逐项比对、原句逐字核对（tools/plans.py）。"""
    import plans
    for where, msg in plans.check_all(load_products(), _read_product):
        err(where, msg)


def check_move_library(*, require_baseline=False):
    """动作库兼容（tools/compat.py）：计量一致总是查；和上一发布版比对要有基线。"""
    import compat
    try:
        cur_m, cur_p = compat.current()
    except (OSError, ValueError) as e:
        err("动作库", f"读不了 dist 的 manifest 或训练单：{e}")
        return
    for where, msg in compat.check_units(cur_m, cur_p):
        err(where, msg)
    try:
        base = compat.baseline()
    except (OSError, ValueError) as e:
        err("动作库", f"无法读取上一发布版基线：{e}")
        return
    if base is None:
        if require_baseline or os.environ.get(compat.REQUIRE_ENV):
            err("动作库", "缺少上一发布版基线，请核对模板仓的正式标签、清单和训练单")
        else:
            INFO.append("[信息] 动作库：缺少正式版基线，跳过和上一发布版的比对")
        return
    tag, base_m, base_p = base
    for where, msg in compat.run_with(base_m, base_p, cur_m, cur_p, _read_product):
        err(where, f"{msg}（基线 {tag}）")
    INFO.append(f"[信息] 动作库：已和 {tag} 比对")


def check_move_library_cases():
    """自检：故意改坏，动作库兼容检查一定要报出来。"""
    import compat
    try:
        base_m, base_p = compat.current()
    except (OSError, ValueError):
        return
    bw = "18-39岁-纯徒手版"

    def ex(m, eid):
        return next(e for e in m["exercises"] if e["id"] == eid)

    def drop(eid):
        def f(bm, bp, m, p):
            bm["exercises"] = [e for e in bm["exercises"] if e["id"] != eid]
        return f

    def del_id(bm, bp, m, p):
        m["exercises"] = [e for e in m["exercises"] if e["id"] != "plank"]

    def set_field(eid, k, v):
        def f(bm, bp, m, p):
            ex(m, eid)[k] = v
        return f

    def insert_level(bm, bp, m, p):
        lad = p["products"][bw]["ladders"]["pushup"]
        lad.insert(1, {**lad[1], "name": "新插入的一级"})
        for i, lv in enumerate(lad, 1):
            lv["level"] = i

    def move_start(bm, bp, m, p):
        lad = p["products"][bw]["ladders"]["pushup"]
        cur = next(lv for lv in lad if lv["start"])
        cur["start"] = False
        next(lv for lv in lad if lv is not cur)["start"] = True

    def drop_level(bm, bp, m, p):
        p["products"][bw]["ladders"]["pushup"].pop()

    def drop_ladder(bm, bp, m, p):
        del p["products"][bw]["ladders"]["pushup"]

    def long_level(bm, bp, m, p):
        lad = p["products"][bw]["ladders"]["pushup"]
        lad.append({**lad[-1], "level": lad[-1]["level"] + 1, "name": "很长很长很长很长很长很长很长很长很长很长的一级", "start": False})

    cases = [
        ("删已发布的动作", del_id, "不能删"),
        ("改短名", set_field("plank", "short", "平板"), "短名不能改"),
        ("改计量", set_field("plank", "mode", "reps"), "计次 / 计时不能改"),
        ("改每侧", set_field("plank", "per_side", True), "每侧不能改"),
        ("改图号", set_field("plank", "figure", "squat"), "图号不能改"),
        ("中间插级", insert_level, "只能在末尾加级"),
        ("改起始级", move_start, "起始级不能改"),
        ("删一级", drop_level, "不能删"),
        ("删阶梯", drop_ladder, "不能删"),
        ("新动作条目没写全", drop("wall-sit"), "没写全"),
        ("新动作前两字相同", drop("a65-02-heel-raise"), "前 2 个字相同"),
        ("新增的级名太长", long_level, "丢掉级名"),
    ]
    for label, change, want in cases:
        bm, bp, m, p = copy.deepcopy(base_m), copy.deepcopy(base_p), copy.deepcopy(base_m), copy.deepcopy(base_p)
        change(bm, bp, m, p)
        msgs = [x for _, x in compat.run_with(bm, bp, m, p, _read_product)]
        if not any(want in x for x in msgs):
            err("动作库自检", f"「{label}」应该报「{want}」，实际：{msgs[:2]}")
    # 写全的新动作不能误报
    bm, m = copy.deepcopy(base_m), copy.deepcopy(base_m)
    bm["exercises"] = [e for e in bm["exercises"] if e["id"] != "pushup"]
    if any("没写全" in x for _, x in compat.check_new_entries({"pushup"}, m, _read_product)):
        err("动作库自检", "写全的动作不应该报没写全")
    # 新动作短名超宽
    bm, m = copy.deepcopy(base_m), copy.deepcopy(base_m)
    bm["exercises"] = [e for e in bm["exercises"] if e["id"] != "plank"]
    ex(m, "plank")["short"] = "特别特别特别特别长的名字"
    if not any("压窄" in x for _, x in compat.check_new_names({"plank"}, base_p, m, base_p)):
        err("动作库自检", "新动作短名超宽应该报错")
    # 计量：计时动作放进计次的选择行
    m, p = copy.deepcopy(base_m), copy.deepcopy(base_p)
    ex(m, "door-row")["mode"] = "timed"
    if not any("混了计次和计时" in x for _, x in compat.check_units(m, p)):
        err("动作库自检", "计时动作放进计次的选择行应该报错")
    m, p = copy.deepcopy(base_m), copy.deepcopy(base_p)
    ex(m, "door-row")["per_side"] = True
    if not any("分左右" in x for _, x in compat.check_units(m, p)):
        err("动作库自检", "同一行混了每侧和不分侧应该报错")


def check_figure_sources():
    """独立重画，防止正文、动图与旧 SVG 互相印证却遗漏图源变化。"""
    import make_figures
    figures, _ = make_figures.load()
    for fid, (_, fn) in figures.items():
        path = DIST / "img" / (fid + ".svg")
        if not path.is_file() or path.read_bytes() != make_figures.render(fid, fn).encode("utf-8"):
            err(path.name, "与示意图源不一致，请运行 python3 tpl.py all")


def check_fresh():
    """dist/ 是不是最新构建：在内存里重新构建一遍，比成品 .md、manifest.json、data/*.json。
    不一致说明改了 content/ 或 tools/ 没有重新构建（python3 tpl.py build）。"""
    check_figure_sources()
    from build import BuildError, expected_outputs
    try:
        want = expected_outputs()
    except BuildError as e:
        err("构建", f"在内存里重新构建失败：{e}")
        return
    for rel, text in want.items():
        f = DIST / rel
        if not f.exists():
            err(rel, "dist 里没有这个文件，请先构建（python3 tpl.py build）")
        elif f.read_text(encoding="utf-8") != text:
            err(rel, "和 content/ 重新构建的结果不一致：改了 content/ 或 tools/ 没有重新构建（python3 tpl.py build）")


def check_plan_cases():
    """自检：故意改坏正文、原句、训练单，核对一定要报出来；报不出来说明核对失效了。"""
    import copy
    import exercises
    import plans
    from build import BuildError
    prods = {p["文件名"]: p for p in load_products()}
    index, groups = exercises.load(), exercises.group_titles()
    codes = {exercises.product_code(p): p["文件名"] for p in prods.values()}
    try:
        conds = plans.load_conditions(codes)
        rows, lads, segs = plans.load(index, codes, conds)
        rules = plans.load_rules(codes, index)
        registry = plans.load_registry(codes)
    except BuildError:
        return   # check_plans 会报
    cases = [
        ("18-39岁-纯徒手版", "改了递进表的组数", ("| 第 2 周 | **3 组** |", "| 第 2 周 | **4 组** |"), None),
        ("18-39岁-纯徒手版", "改了取舍表", ("| **腿臀训练** | 全做（6 个动作 + 核心） | 不做提踵 |", "| **腿臀训练** | 全做（6 个动作 + 核心） | 全做 |"), None),
        ("40-64岁-居家版", "改了条件变体的原句", ("靠墙静蹲每组不超过 30–45 秒", "靠墙静蹲每组不超过 30–60 秒"), None),
        ("18-39岁-健身房版", "改了动作库写的次数", ("正常步伐走 30–40 秒", "正常步伐走 30–50 秒"), None),
        ("13-17岁-纯徒手版", "改了难度阶梯", ("坐椅深蹲 → 徒手", "坐椅深蹲 → 半蹲 → 徒手"), None),
        ("65岁以上-椅子辅助版", "改了训练单的格子", ("| 1 组 | 2 组 | 2 组，放下**数 3 秒** |", "| 1 组 | 3 组 | 2 组，放下**数 3 秒** |"), None),
        ("18-39岁-纯徒手版", "原句挪到了别的小节", None, "move"),
        ("18-39岁-纯徒手版", "训练单的组数改了", None, "row"),
        ("18-39岁-纯徒手版", "正文新加了一句处方，训练单没跟上（漏转）",
         ("### 背部与手臂\n\n力量 · 正式训练 38 分钟", "### 背部与手臂\n\n力量 · 正式训练 38 分钟\n\n第 2 周起超人式做 4 组。"), None),
        ("40-64岁-纯徒手版", "动作库新加一句安全限制（先别做）",
         ("### 腿臀训练\n\n力量 · 正式训练 38 分钟", "### 腿臀训练\n\n力量 · 正式训练 38 分钟\n\n有高血压的人先别做靠墙静蹲。"), None),
        ("18-39岁-纯徒手版", "疼了那一条里藏一句处方",
         ("- **疼了**：膝盖疼就蹲浅一点", "- **疼了**：第 2 周起深蹲做 5 组 × 25 次。膝盖疼就蹲浅一点"), None),
        ("18-39岁-纯徒手版", "每周打卡写的组数和递进表不一样",
         ("| 训练 | 常规动作 **3 组**，正常速度", "| 训练 | 常规动作 **4 组**，正常速度"), None),
        ("18-39岁-纯徒手版", "安全须知新加一句（不做）",
         ("### 训练中的红旗信号", "有高血压的不做靠墙静蹲，平板支撑每组 10 秒。\n\n### 训练中的红旗信号"), None),
        ("40-64岁-纯徒手版", "动作库新加一句安全限制（不要做）",
         ("### 腿臀训练\n\n力量 · 正式训练 38 分钟", "### 腿臀训练\n\n力量 · 正式训练 38 分钟\n\n骨量低的人不要做单腿硬拉。"), None),
        ("18-39岁-纯徒手版", "每周打卡第 3 周多写了一个组数",
         ("| 训练 | 常规动作 3 组，**下放放慢到 3 秒**", "| 训练 | 常规动作 3 组，**下放放慢到 3 秒**，深蹲做 5 组"), None),
        ("40-64岁-居家版", "40–64 岁额外负重的那句改了",
         ("**额外负重这一轮都不用**", "**额外负重这一轮可以用**"), None),
    ]
    for name, what, rep, kind in cases:
        p = prods[name]
        text = _read_product(name)
        rs = rows
        if rep:
            if rep[0] not in text:
                err("check.py", f"自检「{what}」找不到要改的原文，请更新自检")
                continue
            text = text.replace(rep[0], rep[1], 1)
        elif kind == "move":
            q = "派克俯卧撑整个不做"   # 原句在《动作库》里；挪到《常见问题与应急》
            text = text.replace(q, "", 1).replace("## 十三、常见问题与应急", "## 十三、常见问题与应急\n\n" + q, 1)
        elif kind == "row":
            rs = copy.deepcopy(rows)
            hit = next(r for r in rs if "a18·bw" in r["products"] and r["day"] == "A" and r["order"] == 1 and 2 in r["weeks"])
            hit["sets"] += 1
        got = plans.check_product(p, text, rs, lads, segs, conds, index, groups, rules, registry)
        if not got:
            err("check.py", f"训练单自检：{name}「{what}」没有被报出来，核对失效了")
    # 训练单里人工写的部分（条件变体、减量段、阶梯、规则参数、条件）：故意改坏，核对也要报出来
    def row(rs, fn, code, day, order, week, cond=None):
        for r in rs:
            if (fn == r["file"] and code in r["products"] and r["day"] == day and r["order"] == order and week in r["weeks"]
                    and (cond is None or (r["condition"] and (r["condition"]["name"], r["condition"]["value"]) == cond))):
                return r
        raise KeyError((fn, code, day, order, week, cond))
    lad = lambda ls, fn, lid, n: next(x for x in ls if x["file"] == fn and x["ladder"] == lid and x["level"] == n)
    rule = lambda rl, name, code: next(x for x in rl["progress"] if x["rule"] == name and code in x["products"])

    def m_wall(c):
        row(c["rows"], "adult.bw", "a18·bw", "A", 5, 2, ("高血压", True))["reps"] = {"min": 30, "max": 90, "unit": "seconds"}
    def m_curl(c):
        row(c["rows"], "adult.bw", "a18·bw", "C", 6, 2, ("高血压", True))["trim"] = {"kind": "keep"}
    def m_pack40(c):
        lv = lad(c["lads"], "adult.bw", "squat", 5)
        lv["products"].append("a40·bw")
        lv["later"].pop("a40·bw", None)
    def m_pike(c):
        r = row(c["rows"], "adult.bw", "a18·bw", "B", 2, 2, ("高血压", True))
        r.update(moves=["pike-pushup"], export={"ok": True}, levels=[1, 2, 3, 4])
    def m_plank(c):
        row(c["rows"], "adult.bw", "a18·bw", "A", 7, 2, ("高血压", True))["sets"] = 5
    def m_rest(c):
        row(c["rows"], "adult.bw", "a18·bw", "A", 5, 2, ("高血压", True))["rest"] = 30
    def m_parent(c):
        r = row(c["rows"], "teen", "a13·bw", "C", 1, 2, ("家长在旁边", False))
        r["moves"] = ["table-row", "door-row", "a13-bar-row", "（毛巾划船）"]
    def m_jump(c):
        r = row(c["rows"], "teen", "a13·bw", "A", 1, 2, ("没地方跳", True))
        r.update(moves=["a13-jump"], export={"ok": True}, reps={"min": 8, "max": 8, "unit": "reps"})
    def m_alone(c):
        row(c["rows"], "senior", "a65·chair", "A", 9, 3, ("家里没有别人", True))["trim"] = {"kind": "keep"}
    def m_early(c):
        row(c["rows"], "adult.bw", "a18·bw", "A", 1, 1)["levels"] = [1, 2, 3, 4, 5]
    def m_bss(c):
        lv = lad(c["lads"], "adult.bw", "split-squat", 3)
        lv["products"].append("a18·bw")
        lv["later"].pop("a18·bw", None)
    def m_start(c):
        lad(c["lads"], "adult.bw", "pushup", 1)["start"] = False
        lv = lad(c["lads"], "adult.bw", "pushup", 4)
        lv["start"] = True
        lv["quotes"] = []
    def m_reduced(c):
        row(c["rows"], "teen", "a13·bw", "B+C", 1, 2)["sets"] = 4
    def m_up40(c):
        rule(c["rules"], "升级周", "a40·bw")["value"] = {"min": 3, "max": 4}
    def m_find(c):
        rule(c["rules"], "找级周", "a18·bw")["value"] = {"min": 1, "max": 4}
    def m_slow(c):
        next(x for x in c["rules"]["slowdown"] if "a18·bw" in x["products"])["down"] = 5
    def m_default(c):
        c["conds"]["高血压"]["default"] = False
    def m_osteo_lv(c):
        row(c["rows"], "adult.home", "a40·home", "A", 4, 1, ("骨质疏松", True))["levels"] = [1, 2, 3]
    def m_osteo_none(c):
        row(c["rows"], "adult.bw", "a40·bw", "A", 4, 1, ("骨质疏松", True))["levels"] = None
    def m_db40(c):
        lv = lad(c["lads"], "adult.home", "glute-bridge", 3)
        lv["products"].append("a40·home")
        lv["later"].pop("a40·home", None)
    def m_from(c):
        row(c["rows"], "adult.bw", "a18·bw", "A", 1, 2)["reps_from"] = "week"
    data_cases = [
        ("18-39岁-纯徒手版", "高血压的静蹲改回 30–90 秒（和正文一样）", m_wall),
        ("18-39岁-纯徒手版", "高血压的毛巾弯举改成要做", m_curl),
        ("40-64岁-纯徒手版", "40–64 岁这一轮能用背包那一级", m_pack40),
        ("18-39岁-纯徒手版", "高血压改回做派克", m_pike),
        ("18-39岁-纯徒手版", "高血压的平板加到 5 组", m_plank),
        ("18-39岁-纯徒手版", "高血压的静蹲休息改短", m_rest),
        ("13-17岁-纯徒手版", "家长不在旁边也能选桌下划船", m_parent),
        ("13-17岁-纯徒手版", "没地方跳也导出跳跃组", m_jump),
        ("65岁以上-椅子辅助版", "家里没有别人也做 9 号", m_alone),
        ("18-39岁-纯徒手版", "第 1 周就能用背包那一级", m_early),
        ("18-39岁-纯徒手版", "下一轮才用的保加利亚分腿蹲这一轮能用", m_bss),
        ("18-39岁-纯徒手版", "起始级改成第 4 级、没写出处", m_start),
        ("13-17岁-纯徒手版", "减量段合并日的组数自己定", m_reduced),
        ("40-64岁-纯徒手版", "40–64 岁这一轮第 3–4 周能升级", m_up40),
        ("18-39岁-纯徒手版", "找级周改成第 1–4 周", m_find),
        ("18-39岁-纯徒手版", "下放放慢改成 5 秒", m_slow),
        ("18-39岁-纯徒手版", "高血压没确认时按没有", m_default),
        ("40-64岁-居家版", "骨质疏松的单腿硬拉放到拿哑铃那一级", m_osteo_lv),
        ("40-64岁-纯徒手版", "骨质疏松的单腿硬拉不限级", m_osteo_none),
        ("40-64岁-居家版", "40–64 岁这一轮能用臀桥压哑铃那一级", m_db40),
        ("18-39岁-纯徒手版", "深蹲的次数来源改成周表", m_from),
    ]
    for name, what, fn in data_cases:
        c = {"rows": copy.deepcopy(rows), "lads": copy.deepcopy(lads), "conds": copy.deepcopy(conds), "rules": copy.deepcopy(rules)}
        try:
            fn(c)
        except (KeyError, StopIteration):
            err("check.py", f"自检「{what}」找不到要改的行，请更新自检")
            continue
        try:
            plans._check_ladders(c["lads"])
            plans.check_condition_defs(c["conds"])
            got = plans.check_product(prods[name], _read_product(name), c["rows"], c["lads"], segs, c["conds"], index, groups, c["rules"], registry)
        except BuildError:
            got = ["报错"]
        if not got:
            err("check.py", f"训练单自检：{name}「{what}」没有被报出来，核对失效了")
    for reg in registry:
        reg["used"] = False
    from build import expected_outputs
    want = expected_outputs()
    if not want:
        err("check.py", "自检：重新构建没有产出")


def check_assess_cases():
    """评估规则自检：故意改坏一处，check() 必须报出来。"""
    import copy
    import exercises
    import assess
    from build import BuildError
    prods = load_products()
    codes = {exercises.product_code(p): p for p in prods}
    try:
        base = assess.load(codes)
    except BuildError as e:
        err("评估规则", str(e))
        return

    def nxt(a, code, seg, order):
        return next(r for r in a["next"] if code in r["products"] and seg in r["segments"] and r["order"] == order)

    def par(a, name, code):
        return next(r for r in a["params"] if r["name"] == name and code in r["products"])

    def m_gap(a):
        nxt(a, "a18·bw", "标准", 3)["when"][0]["max"] = 10
    def m_overlap(a):
        nxt(a, "a13·bw", "标准", 2)["when"][0]["min"] = 7
    def m_body(a):
        next(t for t in a["tests"] if t["id"] == "body")["products"].append("a13·bw")
    def m_bike(a):
        next(t for t in a["tests"] if t["id"] == "bike-test")["timing"].append("入门")
    def m_habit(a):
        r = next(r for r in a["next"] if "a65·chair" in r["products"] and r["extra"])
        r["when"][0]["habits"] = ["散步", "冥想"]
    def m_design(a):
        par(a, "长时间中断天数", "a18·bw")["note"] = "设计值 GAP_LONGER：随便定的"
    def m_number(a):
        par(a, "高血压静蹲上限", "a18·bw")["number"] = 60
    def m_quote(a):
        nxt(a, "a65·chair", "标准", 1)["quotes"][0]["text"] = "本轮摔倒过就先别练"
    def m_line(a):
        nxt(a, "a18·bw", "标准", 1)["when"][0]["min"] = 13
        nxt(a, "a18·bw", "标准", 2)["when"][0]["max"] = 12
    def m_t13(a):
        next(r for r in a["next"] if "a13·bw" in r["products"] and r["extra"])["targets"][0]["days"] = 2
    def m_t06(a):
        nxt(a, "a06·play", "标准", 3)["targets"][0]["days"] = 10
    def m_up(a):
        for r in a["next"]:
            if r["result"] == "添装备":
                r["upward"] = False
    def m_walk(a):
        t = next(r for r in a["next"] if "a65·chair" in r["products"] and r["extra"] and "标准" in r["segments"])["targets"][0]
        t.update(step=15, min=0)
    def m_hab(a):
        next(h for h in a["habits"] if h["habit"] == "散步" and "a65·chair" in h["products"])["days"] = 3
    def m_doc(a):
        nxt(a, "a65·chair", "标准", 1)["next"] = "标准"
    def m_red(a):
        nxt(a, "a18·bw", "减量", 1)["when"][0]["min"] = 6
        nxt(a, "a18·bw", "减量", 2)["when"][0]["max"] = 5
    def m_sick(a):
        nxt(a, "a06·play", "标准", 0)["when"][0]["value"] = 20
    def m_comp(a):
        a["params"] = [x for x in a["params"] if x["name"] != "测试要有人在旁"]
    def m_cap(a):
        a["params"] = [x for x in a["params"] if x["name"] != "高血压静蹲上限"]
    def m_weight(a):
        a["tests"].append({"id": "pushup-test", "products": ["a13·bw"], "timing": ["入门"], "fields": ["weight"], "judge": "只记录",
                           "quotes": [{"section": "开始前的一次性准备", "text": "开始前"}], "note": "", "where": "自检"})
    def m_noplain(a):
        a["next"] = [r for r in a["next"] if not ("a13·bw" in r["products"] and "标准" in r["segments"] and r["order"] == 2)]
        nxt(a, "a13·bw", "标准", 1)["when"][0]["min"] = 8
    def m_nodoc(a):
        a["next"] = [r for r in a["next"] if not ("a65·chair" in r["products"] and r["result"] == "先看医生")]
    def m_docorder(a):
        nxt(a, "a65·chair", "标准", 1)["order"] = 9
    def m_docseg(a):
        nxt(a, "a65·chair", "标准", 1)["segments"] = ["标准"]
    def m_nosick(a):
        a["next"] = [r for r in a["next"] if r["result"] != "不评重来"]
    def m_noextra(a):
        a["next"] = [r for r in a["next"] if not ("a65·chair" in r["products"] and r["extra"])]
    def m_red13(a):
        nxt(a, "a13·bw", "减量", 1)["when"][0]["min"] = 9
        nxt(a, "a13·bw", "减量", 2)["when"][0]["max"] = 8
    def m_exhab(a):
        next(r for r in a["next"] if "a13·bw" in r["products"] and r["extra"])["when"][0]["habits"] = ["动够60分钟"]
    def m_weeks(a):
        next(h for h in a["habits"] if h["habit"] == "放松")["weeks"] = [3, 4]
    def m_backup(a):
        for r in a["next"]:
            if r["result"] == "回标准段":
                r["upward"] = False
    def m_reddown(a):
        nxt(a, "a13·bw", "减量", 2)["upward"] = True
    def m_noseg(a):
        a["next"] = [r for r in a["next"] if not ("a13·bw" in r["products"] and "减量" in r["segments"] and not r["extra"])]
    cases = [
        ("成人训练 11 次没有对应的下一轮", m_gap),
        ("13–17 岁训练 7 次对上两条下一轮", m_overlap),
        ("13–17 岁也记身高体重", m_body),
        ("单车在入门评估里测", m_bike),
        ("65 岁以上的附加条用了没登记的打卡项", m_habit),
        ("中断天数写了没登记的设计值", m_design),
        ("高血压静蹲上限改成 60 秒", m_number),
        ("65 岁以上先看医生那一条的原句改掉", m_quote),
        ("13–17 岁减量段没有下一轮规则", m_noseg),
        ("成人 ≥14 改成 ≥13、12–13 改成 12–12", m_line),
        ("13–17 岁附加条降到每周 2 天", m_t13),
        ("6–12 岁降到 16 天改成 10 天", m_t06),
        ("添装备改成不往上", m_up),
        ("65 岁以上散步减 15 分钟、最少 0", m_walk),
        ("65 岁以上散步达标改成每周 3 天", m_hab),
        ("65 岁以上先看医生的下一段改成标准", m_doc),
        ("成人减量段回标准段线改成 ≥6", m_red),
        ("6–12 岁生病超过 7 天改成 20 天", m_sick),
        ("删掉测试要有人在旁", m_comp),
        ("删掉高血压静蹲上限", m_cap),
        ("13–17 岁测试记体重", m_weight),
        ("13–17 岁原样那一条去掉，只剩往上的", m_noplain),
        ("删掉 65 岁以上先看医生那一条", m_nodoc),
        ("65 岁以上先看医生那一条挪到最后", m_docorder),
        ("65 岁以上先看医生那一条不管减量段", m_docseg),
        ("删掉 6–12 岁不评重来那一条", m_nosick),
        ("删掉 65 岁以上的附加行", m_noextra),
        ("13–17 岁减量段回标准段改成 ≥9", m_red13),
        ("13–17 岁附加条只看动够 60 分钟", m_exhab),
        ("65 岁以上放松改成算第 3–4 周", m_weeks),
        ("回标准段改成不往上", m_backup),
        ("13–17 岁减量段没有不往上的减量那一条", m_reddown),
    ]
    for what, fn in cases:
        a = copy.deepcopy(base)
        try:
            fn(a)
        except StopIteration:
            err("check.py", f"评估自检「{what}」找不到要改的行，请更新自检")
            continue
        if not assess.check(prods, _read_product, a):
            err("check.py", f"评估规则自检：「{what}」没有被报出来，核对失效了")


def check_stable_cases():
    """稳定期规则自检：故意改坏一处，stable.check() 必须报出来。"""
    import copy
    import exercises
    import stable
    from build import BuildError
    prods = load_products()
    if not stable.stable_products(prods):
        return
    fams = {exercises.family_code(p): p["文件名"] for p in prods if not exercises.is_stable(p)}
    try:
        base = stable.load(fams)
    except BuildError as e:
        err("稳定期规则", str(e))
        return
    sname = stable.stable_products(prods)[0][0]["文件名"]

    def par(st, name):
        return next(x for x in st["params"] if x["name"] == name)

    def m_pass(st):
        par(st, "周期达标训练数")["number"] = 30
    def m_habit(st):
        par(st, "习惯达标周数")["number"] = 6
    def m_gap(st):
        par(st, "回起始期的中断天数")["number"] = 90
    def m_cycle(st):
        par(st, "周期周数")["number"] = 8
    def m_missing(st):
        st["params"] = [x for x in st["params"] if x["name"] != "找级窗口天数"]
    def m_order(st):
        st["next"][0]["order"], st["next"][3]["order"] = st["next"][3]["order"], st["next"][0]["order"]
    def m_quote(st):
        st["next"][0]["quotes"][0]["text"] = "12 周训练不到 30 次"
    def m_hyper(st):
        st["cardio"] = [c for c in st["cardio"] if c["when"] != "hypertensionNoDoctor"]
    def m_always(st):
        next(c for c in st["cardio"] if c["mode"] == "间歇")["when"] = "always"
    def m_derived(st):
        st["derived"] = []
    def m_gym_hyper(st):
        st["cardio"] = [c for c in st["cardio"] if not (c.get("phase") == "稳定" and c["when"] == "hypertensionNoDoctor" and "a18·gym" in c["products"])]
    def m_gym_base(st):
        next(x for x in st["params"] if x["name"] == "有基础每周力量天数")["products"].append("a18·gym")
    def m_gym_week(st):
        next(c for c in st["cardio"] if c.get("phase") == "稳定" and c["when"] == "always" and "a18·gym" in c["products"])["weeks"] = [1, 2, 3]
    def m_base_missing(st):
        st["params"] = [x for x in st["params"] if x["name"] != "有基础俯卧撑次数"]
    def m_direct(st):
        st["params"] = [x for x in st["params"] if not (x["name"] == "直接进入" and "a18·bw" in x["products"])]
    def m_teen_base(st):
        next(x for x in st["params"] if x["name"] == "有基础每周力量天数")["products"].append("a13·bw")
    def m_teen_next(st):
        st["next"] = [r for r in st["next"] if not ("a13·bw" in r["products"] and r["order"] == 3)]
    def m_teen_cardio(st):
        next(c for c in st["cardio"] if "a18·bw" in c["products"])["products"].append("a13·bw")
    def m_teen_find(st):
        st["params"] = [x for x in st["params"] if not (x["name"] == "找级窗口天数" and "a13·bw" in x["products"])]
    def m_a65_nofall(st):
        st["next"] = [r for r in st["next"] if not ("a65·chair" in r["products"] and r["order"] == 0)]
    def m_add_value(st):
        next(a for a in st["addOns"] if a["id"] == "sit12")["number"] = 14
    def m_add_group(st):
        next(a for a in st["addOns"] if a["id"] == "sit3sets").pop("group")
    def m_add_param(st):
        st["params"] = [x for x in st["params"] if x["name"] != "加项每轮最多"]
    def m_add_quote(st):
        next(a for a in st["addOns"] if a["id"] == "stance30")["quotes"][0]["text"] = "前后脚站每次站到 60 秒"
    def m_teen_fall(st):
        r = next(r for r in st["next"] if "a65·chair" in r["products"] and r["order"] == 0)
        st["next"].append({**r, "products": ["a13·bw"]})
    cases = [("65 岁以上下一周期少了摔倒或头晕那一行", m_a65_nofall), ("坐站起加到 14 次（原句是 12）", m_add_value),
             ("二选一只剩一项", m_add_group), ("删掉加项每轮最多", m_add_param), ("加项的原句改掉", m_add_quote),
             ("13–17 岁也有摔倒或头晕那一行", m_teen_fall),
             ("直接进入是、却漏登有基础俯卧撑次数", m_base_missing), ("成人徒手删掉直接进入", m_direct),
             ("13–17 岁登记了有基础的门槛", m_teen_base), ("13–17 岁下一周期少一行", m_teen_next),
             ("13–17 岁登记了有氧", m_teen_cardio), ("13–17 岁有阶梯却删掉找级窗口天数", m_teen_find),
             ("周期达标训练数改成 30", m_pass), ("习惯达标周数改成 6", m_habit), ("回起始期的中断天数改成 90", m_gap),
             ("周期周数改成 8", m_cycle), ("删掉找级窗口天数", m_missing), ("下一周期的顺序对调", m_order),
             ("下一周期的原句改掉", m_quote), ("删掉高血压没问过医生时做稳态", m_hyper), ("间歇不用自查就上", m_always),
             ("删掉组合条件的定义", m_derived), ("健身房稳定期删掉高血压没问过医生的有氧", m_gym_hyper),
             ("健身房登记了直接进入的门槛", m_gym_base), ("健身房稳定期第 4 周没有有氧", m_gym_week)]
    for what, fn in cases:
        st = copy.deepcopy(base)
        try:
            fn(st)
        except StopIteration:
            err("check.py", f"稳定期自检「{what}」找不到要改的行，请更新自检")
            continue
        if not stable.check(prods, _read_product, st):
            err("check.py", f"稳定期规则自检：「{what}」没有被报出来，核对失效了")
    # 稳定期成品少了起始期的一章、12 周表被手改，也要报
    def cut(n):
        t = _read_product(n)
        if n != sname:
            return t
        i = t.index("## 六、热身与拉伸")
        j = t.index("## 七、动作库")
        return t[:i] + t[j:]
    if not stable.check(prods, cut):
        err("check.py", "稳定期规则自检：「稳定期成品少了起始期的一章」没有被报出来，核对失效了")


def check_fallrisk_cases():
    """跌倒风险规则自检：故意改坏一处，fallrisk.check() 必须报出来。"""
    import copy
    import fallrisk
    from build import BuildError
    try:
        base = fallrisk.load()
    except BuildError as e:
        err("跌倒风险规则", str(e))
        return
    if base is None:
        return

    def g(st, gid):
        return next(x for x in st["gait"] if x["id"] == gid)
    def m_speed(st):
        g(st, "walk4m")["line"] = 0.7
    def m_loose(st):
        g(st, "tug")["margin"] = 16
    def m_drop(st):
        st["questions"] = [q for q in st["questions"] if q["id"] != "syncope"]
    def m_who(st):
        next(q for q in st["questions"] if q["id"] == "unsteady")["who"] = "老人或照护者"
    def m_quote(st):
        next(q for q in st["questions"] if q["id"] == "fell")["quotes"][0]["text"] = "在过去 6 个月内，你是否跌倒过？"
    def m_frail(st):
        next(p for p in st["params"] if p["name"] == "衰弱条数")["number"] = 2
    def m_nohome(st):
        st["noHomeGait"] = [n for n in st["noHomeGait"] if n["id"] != "fell"]
    cases = [("4 m 步速的官方线改成 0.7", m_speed), ("留余量的线比官方线松", m_loose), ("删掉一问", m_drop),
             ("只问本人的那一问改成照护者也能答", m_who), ("改了问法原句", m_quote), ("衰弱条数改成 2", m_frail),
             ("跌倒过的人也在家测步态", m_nohome)]
    for what, fn in cases:
        st = copy.deepcopy(base)
        try:
            fn(st)
        except StopIteration:
            err("check.py", f"跌倒风险自检「{what}」找不到要改的行，请更新自检")
            continue
        if not fallrisk.check(_read_product, st):
            err("check.py", f"跌倒风险规则自检：「{what}」没有被报出来，核对失效了")


def check_goals_cases():
    """目标规则自检：故意改坏一处，goals.check() 必须报出来。"""
    import copy
    import goals
    import plans
    from build import BuildError
    try:
        fams = plans.goal_families(load_products())
        base = goals.load(set(fams))
    except BuildError as e:
        err("目标规则", str(e))
        return
    if base is None:
        return

    def par(st, name):
        return next(x for x in st["params"] if x["name"] == name)
    def m_bmi(st):
        par(st, "超重 BMI")["number"] = 23
    def m_waist(st):
        par(st, "减脂腰围")["number"] = 85
    def m_drop(st):
        st["params"] = [x for x in st["params"] if x["name"] != "全天下限"]
    def m_step(st):
        next(x for x in st["steps"] if x["step"] == 4)["minutes"] = 300
    def m_order(st):
        next(x for x in st["steps"] if x["step"] == 3)["minutes"] = 120
    def m_quote(st):
        par(st, "减脂每天少")["quotes"][0]["text"] = "每天比保持少约 500 kcal"
    def m_gym(st):
        par(st, "健身房训练日有氧上限")["products"].append("a18·bw")
    def m_design(st):
        par(st, "有氧医生同意有效天数")["number"] = 400
    def m_value(st):
        par(st, "身体数据有效天数")["number"] = 60
    def m_value2(st):
        par(st, "掉太快称重次数")["number"] = 1
    cases = [("超重的 BMI 改成 23", m_bmi), ("减脂的腰围改成 85", m_waist), ("删掉全天下限", m_drop),
             ("第 4 档改成 300 分钟", m_step), ("台阶不往上走", m_order), ("改了每天少多少的原句", m_quote),
             ("健身房才有的参数写到徒手", m_gym), ("没有原句的数字不在设计值里", m_design), ("只改值不改原句", m_value), ("一句里有两个数，只改其中一个的值", m_value2)]
    for what, fn in cases:
        st = copy.deepcopy(base)
        try:
            fn(st)
        except StopIteration:
            err("check.py", f"目标规则自检「{what}」找不到要改的行，请更新自检")
            continue
        if not goals.check(fams, _read_product, st):
            err("check.py", f"目标规则自检：「{what}」没有被报出来，核对失效了")


def food_guide_problems(rows, products, texts):
    """官方食养指南清单的问题：[(在哪, 什么问题)]。texts：成品名 → 成品正文（没构建的不在里面）。"""
    out = []
    ages_ok = {"a06", "a13", "a18", "a40", "a65", "fam"}
    for r in rows:
        where = f"食养指南.md「{r.get('名称', '')}」"
        if not re.fullmatch(r"`FG_[A-Z_]+`", r["ID"]):
            out.append((where, "ID 写成 `FG_…`"))
        if not re.fullmatch(r"国卫办食品函〔\d{4}〕\d+ 号", r["文号"]) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["发布日期"]):
            out.append((where, "文号写成 国卫办食品函〔2024〕53 号；发布日期写成 YYYY-MM-DD"))
        if not r["通知页"].startswith("https://www.nhc.gov.cn/"):
            out.append((where, "通知页要是 nhc.gov.cn 的通知页地址"))
        ages = [x.strip() for x in r["适用"].split("、") if x.strip()]
        if any(a not in ages_ok for a in ages):
            out.append((where, f"适用只能写 {'、'.join(sorted(ages_ok))}"))
        if r["名称"].startswith("成人") and "肥胖" in r["名称"] and any(a in ages for a in ("a65", "a06", "a13")):
            out.append((where, "65 岁以上不谈减重、6–17 岁不谈体重：成人肥胖的指南不列给这几个年龄段（全家餐饮可以，写明只给 18–64 岁）"))
        if r["名称"].startswith("儿童青少年") and any(a not in ("a06", "fam") for a in ages):
            out.append((where, "儿童青少年的指南是给家长、校医看的：只列给 6–12 岁家长版和全家餐饮（a06、fam），13–17 岁版是孩子本人读、不列（设计值 YOUTH_FOOD_GUIDE）"))
        if r["核实"].strip() != "✅":
            out.append((where, "核实要是 ✅（对着官网通知页和正文 PDF 核过）"))
        if not r["给谁看（原话）"].startswith("本指南"):
            out.append((where, "给谁看照原文\"本指南主要面向……\"那一段，逐字摘"))
    for prod in products:
        text = texts.get(prod["文件名"])
        if text is None:
            continue
        has = "## 附：官方食养指南" in text
        for r in rows:
            want = prod["年龄段"] in [x.strip() for x in r["适用"].split("、")] and has
            got = f"**《{r['名称']}》**" in text
            if want and (not got or r["给谁看（原话）"] not in text):
                out.append((prod["文件名"], f"附录里缺《{r['名称']}》或原话对不上，重新构建"))
            if got and not want:
                out.append((prod["文件名"], f"附录里不该有《{r['名称']}》（适用：{r['适用'] or '暂不列'}）"))
    return out


def check_food_guides():
    """官方食养指南清单（content/params/食养指南.md）：写法；65 岁以上、儿童青少年不列肥胖的；
    每份成品末尾的附录和清单一致（适用的都在、不适用的不在）。再故意改坏几处，必须报得出来。"""
    import copy
    from build import load_food_guides
    rows = load_food_guides()
    if not rows:
        return
    products = load_products()
    texts = {p["文件名"]: (DIST / f"{p['文件名']}.md").read_text(encoding="utf-8")
             for p in products if (DIST / f"{p['文件名']}.md").exists()}
    for where, msg in food_guide_problems(rows, products, texts):
        err(where, msg)

    def row(rs, rid):
        return next(r for r in rs if r["ID"] == f"`{rid}`")
    def m_senior(rs):
        row(rs, "FG_OBESITY")["适用"] += "、a65"
    def m_quote(rs):
        row(rs, "FG_HYPERTENSION")["给谁看（原话）"] += "（改）"
    def m_add(rs):
        row(rs, "FG_STUNTING")["适用"] = "a18"
    def m_drop(rs):
        row(rs, "FG_GOUT")["适用"] = ""
    def m_check(rs):
        row(rs, "FG_CKD")["核实"] = "☑️"
    def m_teen(rs):
        row(rs, "FG_CHILD_OBESITY")["适用"] += "、a13"
    def m_child_adult(rs):
        row(rs, "FG_STUNTING")["适用"] += "、a18"
    cases = [("肥胖的列给 65 岁以上", m_senior), ("改了给谁看的原话", m_quote), ("清单加了、成品里没有", m_add),
             ("清单去掉了、成品里还有", m_drop), ("没核实", m_check),
             ("儿童青少年的列给 13–17 岁", m_teen), ("儿童青少年的列给成人", m_child_adult)]
    for what, fn in cases:
        rs = copy.deepcopy(rows)
        try:
            fn(rs)
        except StopIteration:
            err("check.py", f"食养指南自检「{what}」找不到要改的行，请更新自检")
            continue
        if not food_guide_problems(rs, products, texts):
            err("check.py", f"食养指南自检：「{what}」没有被报出来，核对失效了")


def check_stable_entry():
    """直接进稳定期的俯卧撑门槛：登记的级要是这份成品俯卧撑阶梯里的级，原句里写的是那一级的名字。"""
    try:
        plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))
        rules_data = json.loads((DIST / "data" / "rules.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for name, p in plans_data.get("products", {}).items():
        if p.get("phase") != "稳定":
            continue
        par = next((x for x in rules_data.get("stable", {}).get("params", []) if x["name"] == "有基础俯卧撑级" and p["code"] in x["products"]), None)
        if not par:
            continue
        lv = next((l for l in p.get("ladders", {}).get("pushup", []) if l["level"] == par.get("number")), None)
        if not lv:
            err(name, f"稳定期.md「有基础俯卧撑级」是 {par.get('number')}，这份成品的俯卧撑阶梯没有这一级")
        elif not any(lv["name"] in q["text"] for q in par.get("quotes", [])):
            err(name, f"稳定期.md「有基础俯卧撑级」第 {lv['level']} 级是「{lv['name']}」，原句里要写这一级的名字")


def check_motions():
    """动作示意动图：进跟练的动作都有片段，片段逐帧还原 SVG，规则表和训练单对得上。"""
    import exercises
    import motions
    import motion_coverage
    try:
        plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))
        rules_data = json.loads((DIST / "data" / "rules.json").read_text(encoding="utf-8"))
        data = json.loads((DIST / "data" / "motions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        err("data/motions.json", f"读不了：{e}（先构建：python3 tpl.py build）")
        return
    if data.get("format") != motions.FORMAT:
        err("data/motions.json", f"格式号要是 {motions.FORMAT}")
    for m in motions.check(plans_data, motions.load_rules(), data.get("clips", {}), exercises.load(), conditions=rules_data["conditions"]):
        err("动作示意", m)
    try:
        INFO.append("[信息] " + motion_coverage.summary(motion_coverage.audit(DIST)))
    except motion_coverage.CHECK_ERRORS as exc:
        err("图源覆盖", str(exc))


def check_motion_cases():
    """动作示意自检：故意改坏一处，motions.check 必须报出来。"""
    import exercises
    import motions
    try:
        plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))
        conditions = json.loads((DIST / "data" / "rules.json").read_text(encoding="utf-8"))["conditions"]
        base = json.loads((DIST / "data" / "motions.json").read_text(encoding="utf-8"))["clips"]
    except (OSError, ValueError):
        return
    index = exercises.load()
    rules = motions.load_rules()
    svg = {}

    def read(fig):
        return svg.setdefault(fig, motions._dist_svg(fig))

    def level(r, ladder, n):
        return next(x for x in r["levels"] if x["ladder"] == ladder and x["level"] == n)

    def poke_lottie(c, r, s):
        shape = next(g for g in c["squat"]["lottie"]["layers"][0]["shapes"] if g["it"][0]["ty"] == "sh" and g["it"][0]["ks"]["a"])
        shape["it"][0]["ks"]["k"][0]["s"][0]["v"][0][0] += 5

    def add_path(c, r, s):
        s["squat"] = read("squat").replace('<g fill="none" stroke-linecap="round"', '<path d="M0 0"/><g fill="none" stroke-linecap="round"', 1)

    def group_anim(c, r, s):
        s["squat"] = read("squat").replace('<g fill="none" stroke-linecap="round" stroke-linejoin="round">', '<g fill="none" stroke-linecap="round" stroke-linejoin="round"><animate attributeName="opacity" dur="4.00s" repeatCount="indefinite" values="1;0"/>', 1)

    cases = [
        ("进跟练的动作没有片段", lambda c, r, s: c.pop("squat")),
        ("片段不是给这个动作用的", lambda c, r, s: c["squat"].update(exercises=[])),
        ("Lottie 坐标和 SVG 不一致", poke_lottie),
        ("图里有不支持的元素", add_path),
        ("图里有整组动画", group_anim),
        ("发力段错位", lambda c, r, s: c["a65-04-wall-pushup"]["phases"]["up"].__setitem__(0, 38)),
        ("下放段指到不动的地方", lambda c, r, s: c["squat"]["phases"].__setitem__("down", [31, 3])),
        ("只有发力没有下放", lambda c, r, s: c["squat"]["phases"].pop("down")),
        ("计时动作没有撑住帧", lambda c, r, s: c["plank"].pop("hold")),
        ("级名对不上", lambda c, r, s: level(r, "squat", 1).update(name="坐椅深蹲")),
        ("级号错位", lambda c, r, s: level(r, "chair-dip", 1).update(level=2)),
        ("这一级不存在", lambda c, r, s: level(r, "chair-dip", 1).update(level=9)),
        ("片段不存在", lambda c, r, s: level(r, "squat", 1).update(clip="squat-x")),
        ("家族不存在", lambda c, r, s: level(r, "squat", 1).update(family="a99·bw")),
        ("有自己动作的级不用登记", lambda c, r, s: r["levels"].append({"family": "a18·bw", "ladder": "split-squat", "level": 3, "name": "保加利亚分腿蹲", "clip": "bss"})),
        ("条件变体在训练单里没有", lambda c, r, s: r["variants"][0].update(exercise="squat")),
        ("正文那一边不用登记", lambda c, r, s: r["variants"][0].update(value=False)),
        ("不显示的动作训练单里没有", lambda c, r, s: r["hide"].append({"family": "a18·bw", "exercise": "a65-04-wall-pushup"})),
        ("节拍段的动作不存在", lambda c, r, s: r["beats"].__setitem__("no-such", {"panel": 1, "up": [0, 1], "down": [1, 2]})),
        ("循环写给了按次动作", lambda c, r, s: r["loops"].append("squat")),
    ]
    if motions.check(plans_data, rules, base, index, read, conditions):
        return              # 本身有错时 check_motions 已经报了，自检没有意义
    for what, fn in cases:
        c, r, s = copy.deepcopy(base), copy.deepcopy(rules), {}
        fn(c, r, s)
        if not motions.check(plans_data, r, c, index, lambda f: s[f] if f in s else read(f), conditions):
            err("check.py", f"动作示意自检：「{what}」没有被报出来，核对失效了")
    # 分级小图（figures/levels.py）：侧面组外漏了跟着动的道具、侧面没有呼吸标签，都要报出来
    sys.path.insert(0, str(ROOT / "figures"))
    import levels
    demo_ok = levels.demo_svg()
    try:
        clip = motions.make_clip("demo#1", "reps", {"demo"}, rules, lambda f: demo_ok)
        if not clip.get("phases") or motions.verify_clip(clip, *motions.read_panel("demo#1", rules, lambda f: demo_ok)[:2]):
            err("check.py", "动作示意自检：正常的分级小图转不出来或核对不过")
    except motions.MotionError as e:
        err("check.py", f"动作示意自检：正常的分级小图转不出来（{e}）")
    for what, svg_text in (("跟着人动的道具漏在侧面组外", levels.demo_svg(prop_in_side=False)),
                           ("分级小图的侧面没有呼吸标签", levels.demo_svg(breath=False))):
        try:
            motions.make_clip("demo#1", "reps", {"demo"}, rules, lambda f, t=svg_text: t)
            err("check.py", f"动作示意自检：「{what}」没有被报出来")
        except motions.MotionError:
            pass
    # 按次动作对不上节拍、计时动作找不到撑住段：生成时就要报错
    no_label = re.sub(r"(吸气|呼气|自然呼吸|把气呼完)", "", read("squat"))
    for what, make in (("按次动作没有呼吸标签也没登记", lambda: motions.make_clip("squat", "reps", {"squat"}, rules, lambda f: no_label)),
                       ("连续动作没有登记循环", lambda: motions.make_clip("gym-farmer-walk", "timed", {"gym-farmer-walk"}, {**rules, "loops": []}, read))):
        try:
            make()
        except motions.MotionError:
            continue
        err("check.py", f"动作示意自检：「{what}」没有被报出来，核对失效了")


def check_training():
    """培训期（阶段 9）：规则、原句、呼吸练习、呼吸提示、掌握评估、要领卡（tools/training.py）。"""
    import training
    try:
        plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        err("data/plans.json", f"读不了：{e}（先构建：python3 tpl.py build）")
        return
    for where, msg in training.check(load_products(), _read_product, plans_data=plans_data):
        err(where, msg)


def check_training_cases():
    """培训期自检：故意改坏规则或成品正文的一处，training.check() 必须报出来。"""
    import training
    from build import BuildError
    try:
        base = training.load()
    except BuildError as e:
        err("培训期规则", str(e))
        return
    if base is None:
        return
    products = load_products()
    plans_data = json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8"))

    def row(st, table, **kw):
        return next(r for r in st[table] if all(r.get(k) == v for k, v in kw.items()))

    def param(st, name, fam=None):
        return next(r for r in st["params"] if r["name"] == name and (fam is None or fam in r["products"]))

    # 改规则表
    def r_after_all(st):
        row(st, "cue", when="after")["breathLead"] = "all"
    def r_training_quiet(st):
        row(st, "cue", when="training")["breathAfter"] = "quiet"
    def r_timed_silent(st):
        row(st, "speech", key="timedCountdown")["value"] = "displayOnly"
    def r_delayed_count(st):
        row(st, "speech", key="lead")["value"] = "breathFirstSamePhase"
    def r_only_short(st):
        row(st, "speech", key="countWhileLeading")["key"] = "noRoom"
    def r_no_hold(st):
        st["floor"] = [r for r in st["floor"] if r["who"] != "mode"]
    def r_htn_products(st):
        row(st, "floor", who="condition")["products"] = ["a18·bw"]
    def r_repeat_zero(st):
        param(st, "最多重复次数")["value"] = 0
    def r_split_quote(st):
        r = param(st, "课程最长分钟", "a18·bw")
        r["value"] = 45
    def r_drop_item(st):
        st["items"] = [i for i in st["items"] if i["id"] != "breath"]
    def r_extra_who(st):
        st["who"].append(dict(st["who"][0], id="everyone"))
    def r_hold_in_drill(st):
        st["breathing"][0]["text"] += "吸满以后屏息 2 秒。"
    def r_seconds(st):
        st["breathing"][0]["inhale"] = 3
    def r_count_repeats(st):
        param(st, "重复周算进段末统计")["value"] = True
    def r_optional_item(st):
        st["items"][0]["must"] = False
    def r_untrained_quiet(st):
        row(st, "cue", when="untrained")["breathAfter"] = "quiet"
    def r_who_twice(st):
        next(r for r in st["who"] if r["id"] == "unfinished")["products"].append("a65·chair")
    def r_symptom(st):
        st["params"] = [r for r in st["params"] if r["name"] != "有不适的那一周"]
    def r_result(st):
        next(r for r in st["who"] if r["id"] == "firstInFamily")["result"] = "choose"
    def r_no_seated(st):
        st["reminders"] = [r for r in st["reminders"] if r["id"] != "seated"]
    def r_seated_adult(st):
        row(st, "reminders", id="seated")["products"].append("a18·bw")
    def r_dizzy_missing(st):
        r = next(r for r in st["reminders"] if r["id"] == "dizzy" and "a13·bw" in r["products"])
        r["products"].remove("a13·bw")
    def r_dizzy_when(st):
        next(r for r in st["reminders"] if r["id"] == "dizzy")["when"] = ["explainEnd"]
    def r_reminder_hold(st):
        next(r for r in st["reminders"] if r["id"] == "dizzy" and "a65·chair" in r["products"])["text"] += "别憋气。"
    def r_reminder_words(st):
        row(st, "reminders", id="seated")["text"] = "坐在 B 椅上听讲解。"
    rule_cases = [("规则结论写错", r_result), ("没有培训期的改成安静", r_untrained_quiet), ("unfinished 也登记 65 岁以上", r_who_twice),
                  ("少了有不适的那一周", r_symptom),
                  ("培训期提示改成安静", r_training_quiet), ("计时冲突只显示秒数", r_timed_silent),
                  ("领呼时又延迟报数", r_delayed_count), ("只有短拍才不报数", r_only_short),
                  ("培训期之后改成全程", r_after_all), ("少了撑住类的下限", r_no_hold), ("高血压下限的成品写错", r_htn_products),
                  ("最多重复改成 0", r_repeat_zero), ("拆分上限不在原句里", r_split_quote), ("删一项必做项", r_drop_item),
                  ("规则 ID 多一个", r_extra_who), ("呼吸练习加屏息", r_hold_in_drill), ("吸气秒数和原文对不上", r_seconds),
                  ("重复周算进段末统计", r_count_repeats), ("自查项改成不是必做", r_optional_item),
                  ("65 岁以上少了坐着听讲解的提醒", r_no_seated), ("坐着听讲解的提醒也登记成人", r_seated_adult),
                  ("13–17 岁少了头晕的提醒", r_dizzy_missing), ("头晕的提醒不在呼吸练习里", r_dizzy_when),
                  ("提醒的原文写了憋气", r_reminder_hold), ("坐着听讲解的提醒少了扶椅子站起来", r_reminder_words)]
    texts = {}
    def cached(n):
        if n not in texts:
            texts[n] = _read_product(n)
        return texts[n]
    before = set(training.check(products, cached, st=copy.deepcopy(base), plans_data=plans_data))
    for what, fn in rule_cases:
        st = copy.deepcopy(base)
        try:
            fn(st)
        except StopIteration:
            err("check.py", f"培训期自检「{what}」找不到要改的行，请更新自检")
            continue
        if not set(training.check(products, cached, st=st, plans_data=plans_data)) - before:
            err("check.py", f"培训期自检：「{what}」没有被报出来，核对失效了")

    # 改训练单数据：65 岁以上一行的呼吸节奏写了"憋气"（讲解时上屏）
    pd = copy.deepcopy(plans_data)
    r0 = next(r for r in pd["products"]["65岁以上-椅子辅助版"]["rows"] if r["export"]["ok"] and r.get("breathing"))
    r0["breathing"] += "不憋气。"
    if not set(training.check(products, cached, st=copy.deepcopy(base), plans_data=pd)) - before:
        err("check.py", "培训期自检：「65 岁以上呼吸节奏写了憋气」没有被报出来，核对失效了")

    # 改 manifest：65 岁以上一个动作自己的呼吸节奏写了"憋气"（按器材选一个、换了动作 ID 的级用这一条）
    mf = json.loads((DIST / "manifest.json").read_text(encoding="utf-8"))
    u0 = next(u for e in mf["exercises"] for u in e["used_in"] if u["product"] == "65岁以上-椅子辅助版" and u.get("breathing"))
    u0["breathing"] += "不憋气。"
    if not set(training.check(products, cached, st=copy.deepcopy(base), plans_data=plans_data, manifest=mf)) - before:
        err("check.py", "培训期自检：「65 岁以上动作自己的呼吸节奏写了憋气」没有被报出来，核对失效了")

    # 改成品正文（只改要领卡、《培训期》一章）
    for what, name, old, new in TRAINING_TEXT_CASES:
        if old not in cached(name):
            err("check.py", f"培训期自检「{what}」在「{name}」里找不到要改的原文，请更新自检")
            continue
        changed = cached(name).replace(old, new, 1)
        rp = lambda n, name=name, changed=changed: changed if n == name else cached(n)
        got = set(training.check(products, rp, st=copy.deepcopy(base), plans_data=plans_data)) - before
        if not any(p[0] == name for p in got):
            err("check.py", f"培训期自检：「{what}」没有被报出来，核对失效了")


# 培训期自检改成品正文的几处：(说明, 成品, 原文, 改成)
TRAINING_TEXT_CASES = [
    ("删一个动作的要领卡", "18-39岁-纯徒手版", "| 超人式 | 趴着", "| 超人 | 趴着"),
    ("多一行不进跟练的卡", "18-39岁-纯徒手版", "| 超人式 | 趴着", "| 毛巾自阻划船 | 坐稳拉住毛巾 | 保持背挺直 | 身体晃动 | 夹紧肩胛骨 |\n| 超人式 | 趴着"),
    ("发力不是原话", "18-39岁-纯徒手版", "| 先夹紧屁股 |", "| 腰背用力往上抬 |"),
    ("要领卡太长", "18-39岁-纯徒手版", "| 撅屁股；塌腰 |", "| 撅屁股；塌腰；耸肩；手肘没在肩膀正下方；两只脚分得太开站不稳；头往下低去看地面；屁股往一边歪；撑的时候一直看手机分心；撑完一下子趴倒在地上 |"),
    ("少一行难度级的做法", "18-39岁-纯徒手版", "| 俯卧撑 | 跪姿俯卧撑 |", "| 俯卧撑 | 跪姿俯卧撑（改名） |"),
    ("起点级也写了一行做法", "18-39岁-纯徒手版", "| 俯卧撑 | 上斜俯卧撑 |", "| 俯卧撑 | 推墙俯卧撑 | 站立，双手撑墙，身体一条直线，胸口靠近墙再推回 |\n| 俯卧撑 | 上斜俯卧撑 |"),
    ("只改节奏的级也写了一行", "18-39岁-纯徒手版", "| 俯卧撑 | 脚抬高俯卧撑 |", "| 俯卧撑 | 下放 3 秒的标准俯卧撑 | 脚尖撑地，从头到脚跟一条直线，慢慢下放再推起 |\n| 俯卧撑 | 脚抬高俯卧撑 |"),
    ("做法写了节奏的秒数", "40-64岁-居家版", "把髋顶到肩到膝一条直线，再慢慢放下", "把髋顶到肩到膝一条直线，顶点停 2 秒，再慢慢放下"),
    ("《培训期》一章的原句改了", "13-17岁-纯徒手版", "最多再练 2 遍", "最多再练 3 遍"),
    ("要领卡加了原文没有的数字", "18-39岁-纯徒手版", "| 眼睛看地面；手和脚往两头伸长", "| 每次停 5 秒；眼睛看地面；手和脚往两头伸长"),
    ("65 岁以上的卡写了憋气", "65岁以上-椅子辅助版", "| 往后一屁股坐下；膝盖往里扣 |", "| 憋气；往后一屁股坐下 |"),
    ("13–17 岁的卡写了体重", "13-17岁-纯徒手版", "| 脚跟不离地、膝盖对着脚尖；", "| 体重压在脚跟、膝盖对着脚尖；"),
    ("呼吸练习原文改了次数", "40-64岁-居家版", "中间不停住，做 6 次。", "中间不停住，做 8 次。"),
    ("自查项原文改了", "65岁以上-椅子辅助版", "| 这一周练了 2 次以上 |", "| 这一周练过 |"),
    ("坐着听讲解的提醒原文改了", "65岁以上-椅子辅助版", "讲完扶好椅子再站起来。", "讲完再站起来。"),
    ("头晕的提醒原文改了", "18-39岁-健身房版", "觉得头晕、手麻，就停下来正常呼吸。", "觉得头晕，就歇一会儿。"),
    ("坐着听讲解的提醒写成呼吸练习的时候", "65岁以上-椅子辅助版", "- 每个动作讲解的开头：坐在 B 椅上听讲解", "- 呼吸练习的时候：坐在 B 椅上听讲解"),
    ("成人头晕的提醒写成讲解开头", "40-64岁-居家版", "- 呼吸练习的时候、每个动作讲解的最后：觉得头晕", "- 每个动作讲解的开头：觉得头晕"),
    ("删掉课程上的提醒小标题", "13-17岁-纯徒手版", "**课程上的提醒**：\n\n", ""),
    ("提醒的时机写成不认识的说法", "18-39岁-纯徒手版", "、每个动作讲解的最后：觉得头晕", "、每段讲完：觉得头晕"),
    ("起始期成品少了《培训期》一章", "18-39岁-健身房版", "## 培训期：第 1 周怎么练", "## 第 1 周怎么练"),
    ("稳定期成品出现《培训期》一章", "18-39岁-纯徒手版（稳定期）", "## 使用说明", "## 培训期：第 1 周怎么练\n\n## 使用说明"),
    ("稳定期的要领卡和起始期不一样", "13-17岁-纯徒手版（稳定期）", "| 膝盖往里扣；脚跟离地；蹲得太浅 |", "| 膝盖往里扣 |"),
]


def check_intake():
    """入口问卷：每个年龄段的筛查项都能从对应成品里摘出来。"""
    import intake
    from build import BuildError, stage_of
    products = load_products()
    try:
        data = intake.with_screening_items(intake.load(load_params()), _read_product)
    except (BuildError, OSError) as exc:
        err("入口问卷.md", str(exc))
        return
    for s in data["screening"]:
        candidates = [p["文件名"] for p in products if p["年龄段"] == s["age"] and stage_of(p) != "附册"]
        if s["product"] not in candidates:
            err("入口问卷.md", f"{s['age']} 的筛查来源不属于该年龄的成品")
        for name in candidates:
            if intake.extract_items(_read_product(name), s["heading"]) != s["items"]:
                err("入口问卷.md", f"{name} 筛查项与本年龄入口不一致，检查原句和顺序")


def main(*, require_baseline=False):
    params = load_params()
    known = {f"{x['文件名']}.md" for x in load_products()} | {p.name for p in RECIPES.glob("*.md")}
    for f in DIST.glob("*.md"):
        if f.name not in known:
            err(f.name, "dist 里有不在 content/products.md 的旧成品，请删除")
    check_redline_cases()
    check_exercises()
    check_plans()
    check_move_library(require_baseline=require_baseline)
    check_move_library_cases()
    check_plan_cases()
    check_assess_cases()
    check_stable_cases()
    check_stable_entry()
    check_fallrisk_cases()
    check_goals_cases()
    check_motions()
    check_motion_cases()
    check_training()
    check_training_cases()
    check_food_guides()
    check_fresh()
    check_intake()
    check_train_params(params)
    check_hardcoded(params)
    check_recipes()
    n = 0
    for prod in load_products():
        name, age = prod["文件名"], prod["年龄段"]
        path = DIST / f"{name}.md"
        if not path.exists():
            if (audience_dir(age) / "_layout.txt").exists():
                err(name, "成品不存在，请先构建（python3 tpl.py build）")
            continue
        n += 1
        text = path.read_text(encoding="utf-8")
        check_redlines(name, age, text)
        check_required(name, age, text)
        check_pass_lines(name, text)
        check_format(name, text)
        k = check_figures(name, age, text)
        if k:
            INFO.append(f"[信息] {name}：示意图 {k} 张")
    check_orphan_figures(USED_FIGS)
    for line in ERR + WARN + INFO:
        print(line)
    print(f"\n检查了 {n} 份成品：{len(ERR)} 个错误，{len(WARN)} 个警告")
    return 1 if ERR else 0


if __name__ == "__main__":
    sys.exit(main())
