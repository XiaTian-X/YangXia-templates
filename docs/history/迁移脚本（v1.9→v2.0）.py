"""一次性迁移：living（v1.9）→ guilv-life（v2.0 结构）。只搬内容、改结构，不改文字。
用法：python3 migrate.py <旧项目目录> <新项目目录>
"""
import re
import shutil
import sys
from pathlib import Path

OLD, NEW = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(OLD / "build"))
sys.dont_write_bytecode = True
import build as B  # noqa: E402

AUD = {"a18": "adult", "a40": "adult", "a13": "teen", "a06": "child", "a65": "senior", "fam": "family"}
VENUE_CN = {"gym": "健身房", "home": "居家", "bw": "徒手"}
AGE_CN = {"a18": "18-39", "a40": "40-64"}

products = B.load_products()
if NEW.exists():
    shutil.rmtree(NEW)
(NEW / "content").mkdir(parents=True)


def copy(src, dst):
    dst = NEW / dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OLD / src, dst)


# ---------- 1. 每个章节文件被哪些成品用到 ----------
users = {}          # 旧 section 文件路径 → [成品]
for p in products:
    for key in B.read_lines(B.SRC / "layouts" / f"{p['年龄段']}.txt"):
        key = key.strip()
        if not key:
            continue
        f = B.pick(B.SRC / "sections" / key, p["年龄段"], p["场地"])
        users.setdefault(f, []).append(p)


def tokens_for(S, P):
    """在成品集合 P 里，用最少的条件词表示子集 S。"""
    Sset = {(p["年龄段"], p["场地"]) for p in S}
    Pset = {(p["年龄段"], p["场地"]) for p in P}
    cands = []
    for v, cn in VENUE_CN.items():
        cands.append((cn, {x for x in Pset if x[1] == v}))
    for a, cn in AGE_CN.items():
        cands.append((cn, {x for x in Pset if x[0] == a}))
    for a, acn in AGE_CN.items():
        for v, vcn in VENUE_CN.items():
            cands.append((f"{acn}·{vcn}", {x for x in Pset if x == (a, v)}))
    left, out = set(Sset), []
    while left:
        best = max((c for c in cands if c[1] and c[1] <= Sset and c[1] & left),
                   key=lambda c: (len(c[1] & left), -len(c[0])), default=None)
        if best is None:
            raise SystemExit(f"无法表达条件：{Sset} / {Pset}")
        out.append(best[0])
        left -= best[1]
    return "、".join(out)


def inline(lines, P, where):
    """把 {{> 片段}} 换成版本块。按构造保证：每个成品读到的内容与原来展开的完全一样。"""
    out = []
    for ln in lines:
        m = B.INCLUDE.match(ln)
        if not m:
            out.append(ln)
            continue
        name = m.group(1).strip()
        groups = []          # [(内容行, [成品])]
        for p in P:
            path = B.pick(B.SRC / "snippets" / name, p["年龄段"], p["场地"])
            if path is None:
                raise SystemExit(f"{where}: 片段 {name} 对 {p['文件名']} 不存在")
            body = B.read_lines(path)
            if body == [B.REMOVE]:
                body = []
            if any(B.INCLUDE.match(x) for x in body):
                raise SystemExit(f"片段 {name} 里又有片段引用，未处理")
            for g in groups:
                if g[0] == body:
                    g[1].append(p)
                    break
            else:
                groups.append((body, [p]))
        if len(groups) == 1:
            out.extend(groups[0][0])
            continue
        for body, S in groups:
            if not body:
                continue
            out.append(f"<!-- 版本：{tokens_for(S, P)} -->")
            out.extend(body)
            out.append("<!-- /版本 -->")
    return out


stats = {"blocks": 0, "files": 0}
for f, P in users.items():
    key = f.parent.name
    aud = {AUD[p["年龄段"]] for p in P}
    assert len(aud) == 1, (f, aud)
    aud = aud.pop()
    variant = f.stem                     # _ / gym / a40 / a40.gym / a13 ...
    if aud == "adult":
        name = key + ("" if variant == "_" else "." + variant) + ".md"
    else:
        name = key + ".md"
    lines = B.read_lines(f)
    new = inline(lines, P, str(f))
    stats["blocks"] += sum(1 for x in new if x.startswith("<!-- 版本："))
    dst = NEW / "content" / aud / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(new) + ("\n" if new else ""), encoding="utf-8")
    stats["files"] += 1

unused = [f for f in (B.SRC / "sections").glob("*/*.md") if f not in users and B.read_lines(f) != [B.REMOVE]]
if unused:
    raise SystemExit(f"有章节文件没有被任何成品使用：{unused}")

# 章节顺序
done = set()
for p in products:
    aud = AUD[p["年龄段"]]
    lay = (B.SRC / "layouts" / f"{p['年龄段']}.txt").read_text(encoding="utf-8")
    dst = NEW / "content" / aud / "_layout.txt"
    if aud in done:
        assert dst.read_text(encoding="utf-8") == lay, f"{aud} 的章节顺序不一致"
        continue
    dst.write_text(lay, encoding="utf-8")
    done.add(aud)

# ---------- 2. 成品清单、参数表 ----------
copy("src/products.md", "content/products.md")
pt = (OLD / "params" / "参数表.md").read_text(encoding="utf-8")
head, sep, design = pt.partition("\n## 二、设计值")
assert sep
(NEW / "content" / "params").mkdir(parents=True)
(NEW / "content" / "params" / "官方参数.md").write_text(head.rstrip("\n").rstrip("-").rstrip() + "\n", encoding="utf-8")
(NEW / "content" / "params" / "设计值.md").write_text(
    "# 设计值\n\n> 模板自己定的数字（训练组数、达标线、目标睡眠时长等）及理由。只作登记，正文直接写，不用 `{{}}` 引用。"
    "官方数字见同目录 `官方参数.md`。\n\n## 二、设计值" + design, encoding="utf-8")

# ---------- 3. 菜谱、示意图、文档 ----------
copy("recipes/三餐菜谱手册.md", "content/recipes/三餐菜谱手册.md")
GROUPS = {"gym": "gym_ab", "gym2": "gym_cd", "lower": "lower", "upper": "upper_push", "upper2": "upper_pull",
          "teen": "teen", "warmup": "warmup_adult", "warmup13": "warmup_teen", "senior": "senior"}
for old, new in GROUPS.items():
    copy(f"build/figs/{old}.py", f"figures/groups/{new}.py")
copy("build/figures.py", "figures/figures.py")
copy("build/figures3d.py", "figures/figures3d.py")
for t in ["build.py", "check.py", "make_figures.py", "make_manual.py", "meal_calc.py"]:
    copy(f"build/{t}", f"tools/{t}")
copy("CHANGELOG.md", "CHANGELOG.md")
copy("README.md", "docs/history/README（v1.9）.md")
copy("全年龄段模板设计方案.md", "docs/history/设计方案（v0.2–v1.9）.md")
copy("官方健康指南调研（WHO × 国家卫健委）.md", "docs/官方健康指南调研（WHO × 国家卫健委）.md")
for f in (OLD / "archive").glob("*.md"):
    copy(f"archive/{f.name}", f"docs/history/原始三份计划/{f.name}")
copy(".gitignore", ".gitignore")
print(stats, "snippet dirs inlined:", len(list((B.SRC / "snippets").iterdir())))
