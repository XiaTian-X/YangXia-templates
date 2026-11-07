#!/usr/bin/env python3
"""校验 dist/ 成品。先构建（python3 guilv.py build），再运行本脚本；python3 guilv.py all 会依次执行。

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

MINOR_BANNED = ["kcal", "千卡", "大卡", "卡路里", "热量", "赤字", "减重", "减肥", "减脂",
                "节食", "断食", "称重", "体重", "上秤", "腰围", "BMI", "身材照", "力竭",
                "极限", "排名", "饮酒", "喝酒", "酒精", "啤酒", "咖啡", "代糖", "甜味剂",
                "低钠盐"]
SENIOR_BANNED = ["跳跃", "开合跳", "跳绳", "蹦", "闭眼", "屏息", "憋气", "力竭",
                 "减重", "减肥", "减脂", "赤字", "节食", "断食"]
# 全家版会给孩子分饭，不出现热量、节食类字眼
FAMILY_BANNED = ["kcal", "千卡", "大卡", "卡路里", "热量赤字", "赤字", "减肥", "减脂",
                 "节食", "断食", "力竭", "IU"]
BANNED = {"a06": MINOR_BANNED, "a13": MINOR_BANNED, "a65": SENIOR_BANNED,
          "fam": FAMILY_BANNED}

# 否定语境白名单：这些原句允许出现（逐字匹配，先从文本中剔除再扫描）
WHITELIST = {
    "a06": [
        "不称体重、不量腰围、不拍身材照",
        "不给孩子称体重、量腰围、拍身材照",
        "不要用减肥、节食来要求孩子",
        "不和别的孩子排名",
    ],
    "a13": [
        "每组留 2–3 次余力，不练到力竭",
        "不做力竭测试",
        "不称体重、不量腰围、不拍身材照",
        "不称体重、不量腰围、不拍身材照做对比",
        "不要节食、不要断食、不要为了减肥不吃饭",
        "不和别人排名",
        "体重、身材的变化交给时间",
        "关于体重的疑问，去问校医或医生",
    ],
    "a65": [
        "不做跳跃",
        "不闭眼",
        "不屏息、不憋气",
        "用力时呼气，不憋气",
        "不要为了减重少吃",
        "不追求减重",
    ],
}

REQUIRED_ALL = ["不能替代", "安全须知"]
REQUIRED = {
    "a06": ["家长", "未经专业审核", "先问医生", "过敏", "打 120", "生病"],
    "a13": ["告诉家长", "未经专业审核", "先问医生", "12356"],
    "a40": ["未经专业审核", "体检"],
    "fam": ["未经专业审核", "先问医生", "过敏", "先盛出"],
    "a65": ["先问医生", "扶", "未经专业审核", "跌倒", "摔倒了"],
}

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


def main():
    params = load_params()
    known = {f"{x['文件名']}.md" for x in load_products()} | {p.name for p in RECIPES.glob("*.md")}
    for f in DIST.glob("*.md"):
        if f.name not in known:
            err(f.name, "dist 里有不在 content/products.md 的旧成品，请删除")
    check_train_params(params)
    check_hardcoded(params)
    check_recipes()
    n = 0
    for prod in load_products():
        name, age = prod["文件名"], prod["年龄段"]
        path = DIST / f"{name}.md"
        if not path.exists():
            if (audience_dir(age) / "_layout.txt").exists():
                err(name, "成品不存在，请先构建（python3 guilv.py build）")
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
