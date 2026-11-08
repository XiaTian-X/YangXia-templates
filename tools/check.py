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
"""
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True   # 不在 tools/ 下留 __pycache__

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import (ROOT, SRC, DIST, audience_dir, load_params,  # noqa: E402
                   load_products, strip_generated)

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
            ET.fromstring(svg)
        except ET.ParseError as e:
            err(name, f"示意图 {rel} 不是合法的 SVG：{e}")
        words = " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", svg))
        for w in banned:
            if w in words:
                err(name, f"示意图 {rel} 里有红线词「{w}」")
    USED_FIGS.update(seen)
    return len(seen)


def check_required(name, age, text):
    body = strip_generated(text)          # 封面、依据页是构建自动生成的，必备内容要在正文里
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


def check_fresh():
    """dist/ 是不是最新构建：在内存里重新构建一遍，比成品 .md、manifest.json、data/*.json。
    不一致说明改了 content/ 或 tools/ 没有重新构建（python3 tpl.py build）。"""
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
        ("18-39岁-纯徒手版", "改了取舍表", ("| **A · 下肢 + 臀** | 全做（6 个动作 + 核心） | 不做提踵 |", "| **A · 下肢 + 臀** | 全做（6 个动作 + 核心） | 全做 |"), None),
        ("40-64岁-居家版", "改了条件变体的原句", ("靠墙静蹲每组不超过 30–45 秒", "靠墙静蹲每组不超过 30–60 秒"), None),
        ("18-39岁-健身房版", "改了动作库写的次数", ("正常步伐走 30–40 秒", "正常步伐走 30–50 秒"), None),
        ("13-17岁-纯徒手版", "改了难度阶梯", ("坐椅深蹲 → 徒手", "坐椅深蹲 → 半蹲 → 徒手"), None),
        ("65岁以上-椅子辅助版", "改了训练单的格子", ("| 1 组 | 2 组 | 2 组，放下**数 3 秒** |", "| 1 组 | 3 组 | 2 组，放下**数 3 秒** |"), None),
        ("18-39岁-纯徒手版", "原句挪到了别的小节", None, "move"),
        ("18-39岁-纯徒手版", "训练单的组数改了", None, "row"),
        ("18-39岁-纯徒手版", "正文新加了一句处方，训练单没跟上（漏转）",
         ("### C · 上肢拉 + 背（正式训练 38 分钟）", "### C · 上肢拉 + 背（正式训练 38 分钟）\n\n第 2 周起超人式做 4 组。"), None),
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
    from build import expected_outputs
    want = expected_outputs()
    if not want:
        err("check.py", "自检：重新构建没有产出")


def check_intake():
    """入口问卷：每个年龄段的筛查项都能从对应成品里摘出来。"""
    import intake
    names = {p["文件名"] for p in load_products()}
    data = intake.with_screening_items(intake.load(load_params()), _read_product)
    for s in data["screening"]:
        if s["product"] not in names:
            err("入口问卷.md", f"{s['age']} 的筛查摘自不存在的成品「{s['product']}」")
        elif len(s["items"]) < 3:
            err("入口问卷.md", f"{s['age']}：在「{s['product']}」的「{s['heading']}」下只摘到 {len(s['items'])} 项，标题是不是改了？")


def main():
    params = load_params()
    known = {f"{x['文件名']}.md" for x in load_products()} | {p.name for p in RECIPES.glob("*.md")}
    for f in DIST.glob("*.md"):
        if f.name not in known:
            err(f.name, "dist 里有不在 content/products.md 的旧成品，请删除")
    check_redline_cases()
    check_exercises()
    check_plans()
    check_plan_cases()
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
