#!/usr/bin/env python3
"""把 content/ 里的内容拼成 dist/ 里的成品。

用法：
    python3 tools/build.py                      构建全部成品
    python3 tools/build.py 18-39岁-健身房版 ...   只构建指定成品
    （日常用根目录的 python3 tpl.py all）

规则（详见 docs/架构说明.md）：
- 每份成品属于一个"读者"文件夹：content/adult（18–39、40–64 × 健身房 / 居家 / 徒手）、
  teen（13–17）、child（6–12 家长版）、senior（65 岁以上）、family（全家餐饮）
- 附册（"类型"列写 附册，场地写 book）：只用 content/<读者>-addenda/ 里的章节，不出训练单、动作库、打卡表
- 稳定期成品（products.md 的"类型"列写 稳定）：章节顺序和新写的章节在 content/<读者>-stable/，
  其余章节复用 content/<读者>/ 的同一份文件；版本块可以写 起始 / 稳定 区分两个阶段
- 章节顺序：content/<读者>/_layout.txt，每行一个章节名
- 章节文件：<章节>.<年龄段>.<场地>.md > <章节>.<年龄段>.md > <章节>.<场地>.md > <章节>.md，取第一个存在的
- 内容只有 <!-- remove --> 的文件表示"本成品不要这一节"
- 版本块：<!-- 版本：健身房、40-64·居家 --> …… <!-- /版本 -->，只有符合条件的成品保留中间的内容。
  条件词：健身房 / 居家 / 徒手（或 gym / home / bw）、18-39 / 40-64（或 a18 / a40），
  "年龄·场地"表示两者都要满足；用"、"分隔的多个条件是"或"
- {{ID}} / {{ID:短}} 替换成官方参数的"取值" / "短写"（content/params/官方参数.md）
- 引用不存在的参数、引用未明确核实的参数、引用设计值、版本块写错 → 构建失败
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import template_release

sys.dont_write_bytecode = True   # 不在 tools/ 下留 __pycache__

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SRC = CONTENT                     # 兼容旧名
DIST = ROOT / "dist"
REMOVE = "<!-- remove -->"
INCLUDE = re.compile(r"^\{\{> ([^}]+)\}\}$")
BLOCK_START = re.compile(r"^<!-- 版本：(.+?) -->$")
BLOCK_END = "<!-- /版本 -->"
AUDIENCE = {"a18": "adult", "a40": "adult", "a13": "teen", "a06": "child", "a65": "senior", "fam": "family"}
TOKEN = {"健身房": "gym", "居家": "home", "徒手": "bw", "gym": "gym", "home": "home", "bw": "bw", "附册": "附册",
         "18-39": "a18", "40-64": "a40", "a18": "a18", "a40": "a40", "起始": "起始", "稳定": "稳定"}
STAGES = ("起始", "稳定", "附册")
PLAN_TABLE = "<!-- 训练单：12 周 -->"      # 稳定期成品里由训练单生成的 12 周表
FOOD_GUIDES = "<!-- 食养指南 -->"          # 由 content/params/食养指南.md 按年龄段生成的官方清单
PARAM = re.compile(r"\{\{([A-Z0-9_]+)(:短)?\}\}")
URL = re.compile(r"(<https?://[^>]+>|\]\(https?://[^\s]+\))|https?://[^\s|<>；，。、]+")


def _release():
    """发布信息只取 CHANGELOG，未发布内容也要标清最近一次发布。"""
    records, pending = template_release.read(ROOT)
    version, stamp = records[0]
    return version, stamp, pending


VERSION, TODAY, PENDING = _release()


def release_version():
    return VERSION


def release_label():
    state = "未发布，最近发布" if PENDING else "已发布"
    return f"{state} {VERSION}（{TODAY}）"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def data_digest(text):
    """摘要跟着机器数据变化，单独变更发布号不改变摘要。"""
    obj = json.loads(text)
    obj.pop("version")
    return digest(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


STAMP = "> **版本记录** "


# 仅豁免封面和依据页中实际生成的整行。构建时尚未填入版本和摘要，只有 STAMP。
_STAMP_ROW = re.compile(re.escape(STAMP) +
                        r"(?:(?:已发布|未发布，最近发布) v[0-9.]+（[0-9]{4}-[0-9]{2}-[0-9]{2}）"
                        r"｜原编号 [^｜\n]+｜本份内容 [0-9a-f]{16})?\n")


def without_release_stamps(text):
    lines = text.splitlines(keepends=True)
    if len(lines) > 4 and lines[1] == "<!-- cover:start -->\n" and _STAMP_ROW.fullmatch(lines[4]):
        lines[4] = ""
    if "<!-- basis:start -->\n" in lines:
        index = lines.index("<!-- basis:start -->\n") + 6
        if index < len(lines) and lines[index-2] == "## 附：依据版本\n" and _STAMP_ROW.fullmatch(lines[index]):
            lines[index] = ""
    return "".join(lines)


def product_digest(text):
    return digest(without_release_stamps(text))


def autolink(cell):
    """裸 URL 包成 <...>：GitHub 等渲染器会把紧跟的全角"）"吞进链接，点开是 404。
    紧跟的全角标点留在链接外；URL 自身含成对（）时保留。"""
    def fix(m):
        if m.group(1):
            return m.group(1)
        u, tail = m.group(0), ""
        while u and u[-1] in "）。，；、" and (u[-1] != "）" or u.count("）") > u.count("（")):
            u, tail = u[:-1], u[-1] + tail
        return "<%s>%s" % (u, tail)
    return URL.sub(fix, cell)

AGE_LABEL = {"a06": "6–12 岁", "a13": "13–17 岁", "a18": "18–39 岁",
             "a40": "40–64 岁", "a65": "65 岁以上", "fam": "全家"}



# 所有生成的计划都要带的声明（目前没有专业人员审核，总方案第十一节第 6 条）
DISCLAIMER = "未经专业审核，不是医学建议，不能替代医生的判断。"
DECLARATION = f"本计划由养夏计划模板生成，{DISCLAIMER}"

class BuildError(Exception):
    pass


def require_verified(pid, row):
    marks = set(row.get("核实", "").split())
    if row.get("类型") != "官方" or not marks or not marks <= {"✅", "☑️"}:
        raise BuildError(f"官方参数 {pid} 未明确核实，禁止进入成品")


def read_lines(path):
    """约定：每行以换行结尾；空文件 = 零行"""
    text = path.read_text(encoding="utf-8")
    if not text:
        return []
    if not text.endswith("\n"):
        raise BuildError(f"{path} 末尾缺少换行")
    return text[:-1].split("\n")


def md_tables(path):
    """解析 md 文件里的所有表格，返回 [(表头, 行字典列表)]"""
    tables, cur = [], None
    for line in path.read_text(encoding="utf-8").split("\n"):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cur is None:
                cur = (cells, [])
            elif set("".join(cells)) <= set("-: "):
                continue
            else:
                cur[1].append(dict(zip(cur[0], cells)))
        else:
            if cur:
                tables.append(cur)
            cur = None
    if cur:
        tables.append(cur)
    return tables


def load_params():
    params = {}
    tables = []
    for name in ("官方参数.md", "设计值.md"):
        tables += md_tables(CONTENT / "params" / name)
    for head, rows in tables:
        if "ID" not in head:
            continue
        for r in rows:
            pid = r["ID"].strip("`")
            if not re.fullmatch(r"[A-Z0-9_]+", pid):
                raise BuildError(f"参数表里有不合法的 ID 行（多余的表头？）：{r}")
            if pid in params:
                raise BuildError(f"参数 {pid} 重复定义")
            params[pid] = r
    return params


def load_food_guides():
    """content/params/食养指南.md：国家卫健委发布的食养指南（名称、文号、发布日期、通知页、适用年龄段、给谁看的原话）。"""
    path = CONTENT / "params" / "食养指南.md"
    if not path.exists():
        return []
    rows = []
    for head, rs in md_tables(path):
        if "ID" in head and "给谁看（原话）" in head:
            rows.extend(rs)
    return rows


def food_guide_lines(age):
    """成品末尾《附：官方食养指南》的清单：只放官方原话，按"适用"里的年龄段。
    全家餐饮（fam）分两组：给家长看孩子的（适用里有 a06 的）、给家里成年人和老人的（其余；不给 65 岁以上的写明只给 18–64 岁）。"""
    def item(r, note=""):
        return [f"- **《{r['名称']}》**{note}（国家卫生健康委办公厅印发，{r['文号']}，{r['发布日期']} 发布）：<{r['通知页']}>",
                f"  - 给谁看（原文）：\"{r['给谁看（原话）']}\"", ""]
    rows = []
    for r in load_food_guides():
        ages = [x.strip() for x in r["适用"].split("、") if x.strip()]
        if age in ages:
            rows.append((r, ages))
    if not rows:
        raise BuildError(f"食养指南.md 里没有适用于 {age} 的指南")
    if age != "fam":
        return [line for r, _ in rows for line in item(r)]
    kids = [(r, a) for r, a in rows if "a06" in a]
    grown = [(r, a) for r, a in rows if "a06" not in a]
    out = [f"### 给家长：孩子吃饭（{len(kids)} 份）", ""]
    for r, _ in kids:
        out += item(r)
    out += [f"### 给家里的成年人、老人（{len(grown)} 份）", ""]
    for r, a in grown:
        out += item(r, "（只给 18–64 岁）" if "a18" in a and "a65" not in a else "")
    return out


def load_products():
    rows = []
    for head, rs in md_tables(CONTENT / "products.md"):
        if "文件名" in head:
            rows.extend(rs)
    return rows


def stage_of(product):
    """products.md 的"类型"列：起始（默认）/ 稳定 / 附册。"""
    st = (product.get("类型") or "起始").strip()
    if st not in STAGES:
        raise BuildError(f"成品「{product.get('文件名')}」的类型「{st}」不认识（可用：起始、稳定、附册）")
    return st


def audience_dir(age, stage="起始"):
    """章节顺序文件所在的文件夹：起始期 content/<读者>/，稳定期 content/<读者>-stable/，附册 content/<读者>-addenda/。"""
    return CONTENT / (AUDIENCE[age] + {"稳定": "-stable", "附册": "-addenda"}.get(stage, ""))


def pick(key, age, venue, stage="起始"):
    # 稳定期缺的章节用起始期的；附册只有《附：官方食养指南》这一章用成人那一份，别的缺了就报错
    folders = [audience_dir(age, stage)] + ([audience_dir(age)] if stage == "稳定" or (stage == "附册" and key == "foodguides") else [])
    for folder in folders:
        for name in (f"{key}.{age}.{venue}.md", f"{key}.{age}.md", f"{key}.{venue}.md", f"{key}.md"):
            p = folder / name
            if p.exists():
                return p
    return None


def block_match(cond, age, venue, where, stage="起始"):
    """版本块条件：用"、"分隔的任一项满足即可；"40-64·徒手""徒手·稳定"要每一项都满足。"""
    for alt in cond.split("、"):
        need = []
        for t in alt.split("·"):
            t = t.strip()
            if t not in TOKEN:
                raise BuildError(f"{where}：版本块里有不认识的条件「{t}」（可用：健身房、居家、徒手、18-39、40-64、起始、稳定）")
            need.append(TOKEN[t])
        if all(x in (age, venue, stage) for x in need):
            return True
    return False


def filter_blocks(lines, age, venue, where, stage="起始"):
    out, cond = [], None
    for i, ln in enumerate(lines, 1):
        m = BLOCK_START.match(ln)
        if m:
            if cond is not None:
                raise BuildError(f"{where} 第 {i} 行：版本块不能嵌套")
            cond = block_match(m.group(1), age, venue, f"{where} 第 {i} 行", stage)
            continue
        if ln != BLOCK_END and ("<!-- 版本" in ln or "<!-- /版本" in ln):
            raise BuildError(f"{where} 第 {i} 行：版本块标记写法不对（要单独占一行，前后不留空格）：{ln.strip()[:40]}")
        if ln == BLOCK_END:
            if cond is None:
                raise BuildError(f"{where} 第 {i} 行：多了一个 {BLOCK_END}")
            cond = None
            continue
        if cond is None or cond:
            out.append(ln)
    if cond is not None:
        raise BuildError(f"{where}：版本块没有结束（缺 {BLOCK_END}）")
    return out


class Builder:
    def __init__(self, product, params):
        self.p = product
        self.age, self.venue = product["年龄段"], product["场地"]
        self.stage = stage_of(product) if "文件名" in product else "起始"
        self.params = params
        self.used = []          # 引用过的参数（按首次出现顺序）
        self.sources = []       # 用到的源文件

    def expand(self, lines, where):
        for i, ln in enumerate(lines, 1):
            if INCLUDE.match(ln):
                raise BuildError(f"{where} 第 {i} 行：v2.0 起不再用 {{{{> 片段}}}}，请改成版本块")
        return filter_blocks(lines, self.age, self.venue, where, self.stage)

    def subst(self, text):
        def rep(m):
            pid, short = m.group(1), m.group(2)
            if pid not in self.params:
                raise BuildError(f"参数 {pid} 未定义")
            r = self.params[pid]
            if r.get("类型") != "官方":
                raise BuildError(f"{pid} 是设计值，不能用 {{{{}}}} 引用（设计值直接写在正文里）")
            require_verified(pid, r)
            if pid not in self.used:
                self.used.append(pid)
            return r["短写"] if short else r["取值"]
        return PARAM.sub(rep, text)

    def body(self):
        layout = audience_dir(self.age, self.stage) / "_layout.txt"
        if not layout.exists():
            raise BuildError(f"缺少章节顺序文件 {layout}")
        lines = []
        for key in read_lines(layout):
            key = key.strip()
            if not key:
                continue
            path = pick(key, self.age, self.venue, self.stage)
            if path is None:
                raise BuildError(f"找不到章节 {key}（{self.age}.{self.venue}）")
            self.sources.append(path)
            sec = read_lines(path)
            if sec == [REMOVE]:
                continue
            lines.extend(self.expand(sec, str(path.relative_to(ROOT))))
        if PLAN_TABLE in lines:
            if self.stage != "稳定":
                raise BuildError(f"{PLAN_TABLE} 只能用在稳定期成品里")
            import stable
            i = lines.index(PLAN_TABLE)
            lines[i:i + 1] = stable.plan_table(self.p)
        if FOOD_GUIDES in lines:
            i = lines.index(FOOD_GUIDES)
            lines[i:i + 1] = food_guide_lines(self.age)
        import lesson_catalog
        text = self.subst(lesson_catalog.render("\n".join(lines), self.p))
        if "{{" in text or "}}" in text:
            raise BuildError("成品中残留 {{ }} 标记")
        return text

    def cover(self):
        p = self.p
        review = p["审核"]
        warn = "未经专业审核" in review
        lines = ["<!-- cover:start -->", "",
                 f"> **本份适用**：{p['适用人群']}｜**场地**：{p['场地说明']}",
                 STAMP,
                 f"> **审核状态**：{'⚠️ ' if warn else ''}{review}｜其他年龄段和场地的版本见 `README.md`",
                 ">",
                 f"> **声明**：{DECLARATION}",
                 "", "<!-- cover:end -->"]
        return lines

    def design_examples(self):
        if self.age in ("a18", "a40"):
            return "训练组数、达标线、热量估算等"
        if self.age == "a06":
            return "每天三件事、达标线、目标睡眠时长等"
        if self.age == "fam":
            return "手估份量、一周菜单的安排次数、采购量、菜谱用量等"
        return "训练组数、达标线、目标睡眠时长等"

    def basis(self):
        def row(pid):
            r = self.params[pid]
            return f"| {r['取值']} | {autolink(r['依据'])} | {r['核实']} |"
        lines = ["", "<!-- basis:start -->", "", "---", "",
                 "## 附：依据版本", "",
                 STAMP,
                 f"> 本页由构建脚本根据 `content/params/官方参数.md` 自动生成。"
                 f"只列**官方**数字；模板自己定的数字（{self.design_examples()}）是设计值，理由登记在 `content/params/设计值.md`。",
                 ""]
        if self.used:
            lines += ["### 本文件正文引用的官方数字", "",
                      "| 内容 | 依据 | 核实 |", "|---|---|---|"]
            lines += [row(pid) for pid in self.used]
            lines.append("")
        related = [x.strip() for x in self.p["相关官方参数"].split("、") if x.strip()]
        related = [x for x in related if x not in self.used]
        for pid in related:
            if pid not in self.params:
                raise BuildError(f"成品清单引用了未定义参数 {pid}")
            require_verified(pid, self.params[pid])
        if related:
            lines += [f"### {AGE_LABEL[self.age]}的其他官方推荐（供参考）", "",
                      "| 内容 | 依据 | 核实 |", "|---|---|---|"]
            lines += [row(pid) for pid in related]
            lines.append("")
        lines += ["> 核实标记：✅ 已核对官方原文｜☑️ 官方网页无法访问，经官方附件、期刊原文或省级卫健委转载核对。"
                  "完整出处和链接见《官方健康指南调研（WHO × 国家卫健委）》。指南更新后的复核结果登记在 `CHANGELOG.md`。",
                  "", "<!-- basis:end -->", ""]
        return lines

    def build(self):
        text = self.body()
        if re.search(r"(?m)^" + re.escape(STAMP) + r"|<!-- (?:cover|basis):(?:start|end) -->", text):
            raise BuildError("正文不能使用生成区标记或版本记录行")
        first, _, rest = text.partition("\n")
        if not first.startswith("# "):
            raise BuildError("成品第一行必须是一级标题")
        out = first + "\n" + "\n".join(self.cover()) + "\n" + rest
        if not out.endswith("\n"):
            out += "\n"
        out += "\n".join(self.basis())
        stamp = f"{STAMP}{release_label()}｜原编号 {self.p['原编号']}｜本份内容 {product_digest(out)[:16]}"
        return out.replace(STAMP + "\n", stamp + "\n")


def strip_generated(text):
    """去掉封面和依据页，用于与原文比对"""
    text = re.sub(r"<!-- cover:start -->\n.*?<!-- cover:end -->\n", "", text, flags=re.S)
    return text.partition("\n<!-- basis:start -->")[0]


def build_docs(params):
    """content/recipes/ 下的手册：替换 {{参数}} 后原样放进 dist/（没有封面和自动依据页）。"""
    out = []
    b = Builder({"年龄段": "fam", "场地": "meal"}, params)
    for f in sorted((CONTENT / "recipes").glob("*.md")):
        text = b.subst(f.read_text(encoding="utf-8"))
        if "{{" in text or "}}" in text:
            raise BuildError(f"{f.name} 残留 {{{{ }}}} 标记")
        (DIST / f.name).write_text(text, encoding="utf-8")
        out.append(f.name)
    return out


DATA_FILES = [("data/plans.json", "yangxia.plans/1", "训练单：每份训练成品每周每天的动作、组数、次数区间、休息、条件、取舍、能不能导出；难度阶梯"),
              ("data/rules.json", "yangxia.rules/1", "规则参数：适用条件、个人进度规则、下放放慢"),
              ("data/motions.json", "yangxia.motions/1", "动作示意动图：进跟练的动作的 Lottie 动画和节拍段，给跟练编排器用")]


def write_manifest(products, params, built, docs, figs):
    """dist/manifest.json 和 dist/data/：机器可读的清单和处方数据，方便别的项目接入（不用解析 Markdown）。"""
    def read_product(name):
        return (DIST / f"{name}.md").read_text(encoding="utf-8")
    data = data_texts(products, read_product)
    texts = {p["文件名"]: read_product(p["文件名"]) for p, _ in built}
    manifest = manifest_text(products, params, built, docs, figs, texts, data)
    for name, text in texts.items():
        if text != read_product(name):
            (DIST / f"{name}.md").write_text(text, encoding="utf-8")
    (DIST / "manifest.json").write_text(manifest, encoding="utf-8")
    (DIST / "data").mkdir(exist_ok=True)
    for name, text in data.items():
        (DIST / "data" / name).write_text(text, encoding="utf-8")


def data_texts(products, read_product):
    import exercises
    import motions
    import plans
    out = plans.data_json(products, release_version(), read_product)
    clips = motions.build_clips(json.loads(out["plans.json"]), motions.load_rules(), exercises.load())
    out["motions.json"] = motions.text(clips, release_version())
    return out


def manifest_text(products, params, built, docs, figs, texts, payloads):
    """在 texts 内更新匹配到的章节审核声明，清单取更新后的封面和摘要。"""
    import intake
    import section_review
    read_product = texts.__getitem__
    form = intake.with_screening_items(intake.load(params), read_product)
    plans = json.loads(payloads["plans.json"])["products"]
    rules = json.loads(payloads["rules.json"])
    clips = json.loads(payloads["motions.json"])["clips"]
    approvals = section_review.records()
    use = {}
    items = []
    for p, used in built:
        name = p["文件名"]
        text = read_product(name)
        sections = section_review.sections(p, text, form, plans, rules, clips, approvals)
        text, review = section_review.cover(text, p["审核"], sections)
        texts[name] = text
        fids = list(dict.fromkeys(re.findall(r"\(img/([a-z0-9-]+)\.svg\)", text)))
        for fid in fids:
            use.setdefault(fid, []).append(p["文件名"])
        related = [x.strip() for x in p["相关官方参数"].split("、") if x.strip()]
        items.append({
            "file": f"{p['文件名']}.md", "name": p["文件名"], "audience": AUDIENCE[p["年龄段"]],
            "age": p["年龄段"], "venue": p["场地"], "phase": stage_of(p), "for": p["适用人群"], "venue_note": p["场地说明"],
            "version": VERSION, "legacyVersion": p["原编号"], "contentSha256": product_digest(text),
            "review": review, "sections": sections, "figures": fids,
            "params_used": used, "params_related": [x for x in related if x not in used],
        })
    import exercises
    import redlines

    moves, _ = exercises.with_usage(exercises.load(), products, read_product)   # 问题由 check.py 报
    data = {
        "format": "yangxia.manifest/1",
        "project": "养夏计划模板", "version": release_version(), "released": TODAY, "unreleased": PENDING,
        "products": items,
        "documents": [{"file": d} for d in docs],
        "figures": [{"id": fid, "title": figs[fid][0], "file": f"img/{fid}.svg", "used_by": use.get(fid, [])}
                    for fid in figs],
        "params": [{"id": pid, "meaning": r.get("含义", ""), "value": r["取值"], "short": r.get("短写", ""),
                    "applies_to": r.get("适用", ""), "source": r.get("依据", ""), "verified": r.get("核实", "")}
                   for pid, r in params.items() if r.get("类型") == "官方"],
        "intake": form,
        "exercises": [{"id": e["id"], "name": e["name"], "aliases": e["aliases"], "short": e["short"],
                       "mode": e["mode"], "per_side": e["per_side"], "figure": e["figure"],
                       "used": e["used"], "used_in": e["used_in"]} for e in moves],
        "redlines": redlines.load(),
        "data": [{"file": f, "format": fmt, "about": about, "contentSha256": data_digest(payloads[Path(f).name])} for f, fmt, about in DATA_FILES],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def expected_outputs():
    """在内存里重新构建一遍：{dist 里的相对路径: 应有的文本}。check.py 用它核对 dist/ 是不是最新的
    （SVG 由 check_figure_sources 单独重画比对，不含旧 PDF）。"""
    import make_figures
    params = load_params()
    products = load_products()
    out, built = {}, []
    for p in products:
        if not (audience_dir(p["年龄段"], stage_of(p)) / "_layout.txt").exists():
            continue
        b = Builder(p, params)
        out[f"{p['文件名']}.md"] = b.build()
        built.append((p, b.used))
    b = Builder({"年龄段": "fam", "场地": "meal"}, params)
    docs = []
    for f in sorted((CONTENT / "recipes").glob("*.md")):
        out[f.name] = b.subst(f.read_text(encoding="utf-8"))
        docs.append(f.name)
    figs, _ = make_figures.load()
    data = data_texts(products, lambda n: out[f"{n}.md"])
    texts = {p["文件名"]: out[p["文件名"] + ".md"] for p, _ in built}
    out["manifest.json"] = manifest_text(products, params, built, docs, figs, texts, data)
    out.update({name + ".md": text for name, text in texts.items()})
    for name, text in data.items():
        out[f"data/{name}"] = text
    return out


def main(argv):
    params = load_params()
    products = load_products()
    wanted = set(argv[1:])
    unknown = wanted - {p["文件名"] for p in products}
    if unknown:
        print(f"没有这些成品：{'、'.join(sorted(unknown))}（名字见 content/products.md）")
        return 1
    DIST.mkdir(exist_ok=True)
    import make_figures                     # 动作示意图 → dist/img/
    figs = make_figures.build_all(quiet=False)
    # 有审核记录时，单份预览也要依据完整规则核对范围，不能丢掉有效记录。
    import section_review
    reviewed = expected_outputs() if wanted and section_review.records() else {}
    ok, built = True, []
    for p in products:
        name = p["文件名"]
        if wanted and name not in wanted:
            continue
        try:
            b = Builder(p, params)
            out = reviewed[f"{name}.md"] if reviewed else b.build()
        except BuildError as e:
            print(f"失败  {name}：{e}")
            ok = False
            continue
        (DIST / f"{name}.md").write_text(out, encoding="utf-8")
        built.append((p, b.used))
        print(f"完成  {name}（{out.count(chr(10))} 行）")
    try:
        docs = build_docs(params)
        for d in docs:
            print(f"完成  {d}（手册）")
    except BuildError as e:
        print(f"失败  手册：{e}")
        return 1
    if ok and not wanted:
        try:
            write_manifest(products, params, built, docs, figs)
        except BuildError as e:
            print(f"失败  训练单、规则：{e}")
            return 1
        print("完成  manifest.json、data/plans.json、data/rules.json、data/motions.json")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
