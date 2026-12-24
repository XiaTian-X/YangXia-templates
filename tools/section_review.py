"""按最终章节及其依赖匹配书面审核范围。不给无记录的内容背书。"""
from datetime import date
import hashlib
import json
import re

import equipment
from build import BuildError, CONTENT, DIST, digest, md_tables, product_digest, without_release_stamps

PATH = CONTENT / "rules" / "章节审核.md"
HEAD = "成品 章节 摘要 资质类别 核验 书面范围 日期 处理".split()
ROLES = {"运动医学医师", "康复医学医师", "受过运动处方培训的医务人员", "体能教练", "注册营养师"}


def records(path=None):
    path = path or PATH
    tables = md_tables(path)
    table_lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    if (len(tables) != 1 or tables[0][0] != HEAD or
            any(line.count("|") != len(HEAD) + 1 or not line.endswith("|") for line in table_lines)):
        raise BuildError("章节审核：只能使用规定的匿名字段")
    out = {}
    for r in tables[0][1]:
        key = (r["成品"], r["章节"], r["摘要"])
        try:
            d = date.fromisoformat(r["日期"])
        except ValueError as e:
            raise BuildError("章节审核：日期格式不对") from e
        if (set(r) != set(HEAD) or not all(key) or not re.fullmatch(r"[0-9a-f]{64}", key[2]) or key in out
                or r["资质类别"] not in ROLES or r["核验"] not in ("是", "否")
                or r["书面范围"] not in ("本章", "未确认") or r["处理"] not in ("已核对定稿", "待处理", "撤回")
                or d > date.today() or d.isoformat() != r["日期"]):
            raise BuildError("章节审核：记录重复或字段不合要求")
        out[key] = (dict(qualification=r["资质类别"], date=r["日期"])
                    if (r["核验"], r["书面范围"], r["处理"]) == ("是", "本章", "已核对定稿") else None)
    return out


def sha(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def split_sections(text):
    """封面是生成结果，不进摘要。正文开头和依据页也分别纳入。"""
    body = re.sub(r"<!-- cover:start -->.*?<!-- cover:end -->", "", without_release_stamps(text), flags=re.S)
    chunks = re.split(r"(?m)(?=^## )", body.replace("<!-- basis:start -->", ""))
    sections = {}
    for i, chunk in enumerate(chunks):
        title = chunk.splitlines()[0][3:] if i else "开头说明"
        if not title or title in sections:
            raise BuildError(f"章节审核：二级标题为空或重复「{title}」")
        sections[title] = chunk.strip()
    return sections


def family_only(value, code):
    """同一规则表里只纳入这个家族。共用条目中的其他适用对象不改变本家族的审核范围。"""
    def applies(v):
        return (not isinstance(v, dict) or
                (("products" not in v or code in v["products"]) and v.get("family", code) == code))

    if isinstance(value, list):
        return [family_only(v, code) for v in value if applies(v)]
    if isinstance(value, dict):
        return {k: (family_only(v.get(code), code) if k == "byProduct" else family_only(v, code))
                for k, v in value.items() if k != "products" and applies(v)}
    return value


def dependencies(product, chapters, intake, plans, rules, clips):
    """按消费规则的章节归属。图随引用章节，派生规则还随它引用的正文。"""
    name, age = product["文件名"], product["年龄段"]
    plan = plans.get(name)
    code = f"{age}·{product['场地']}"
    screening = [s for s in intake["screening"] if s["age"] == age]
    stages = [s for s in intake["stages"] if s.get("age") == age]
    deps = {t: {} for t in chapters}
    day = rules["readiness"]
    spec = day["byProduct"].get(name, {})
    common_day = {k: v for k, v in day.items() if k != "byProduct"}
    # 原有计数表整体参与摘要。后来增加的现场替代只绑定实际提供它的成品，
    # 以免其他成品的章节仅因多出一个无关计数键而失效。
    local = {v["id"] for v in spec.get("variants", [])}
    common_day["counts"] = {k: v for k, v in day["counts"].items() if (k not in equipment.SITE_SWAPS or k in local)
                            and (k != "hot" or age == "a13")}
    fields = ("conditions", "progress", "slowdown", "assess", "nextRound", "habits", "stable",
              "cardio", "derivedConditions", "goals", "motion", "training", "breathCue")
    selected = {k: family_only(rules[k], code) for k in fields}
    moves = set()
    if plan:
        moves.update(m for row in plan["rows"] for m in row["moves"])
        moves.update(lv["exercise"] for levels in plan["ladders"].values() for lv in levels if lv["usable"])
        moves.update(v["move"] for v in spec["variants"] if "move" in v)
        moves.update(v["to"] for v in spec["variants"] if v.get("kind") == "swap")
    selected["motion"]["skip"] = [m for m in selected["motion"]["skip"] if m in moves]
    figures = {k: sha(v) for k, v in clips.items() if moves.intersection(v["exercises"])}
    for title, body in chapters.items():
        d = deps[title]

        def attach(*keys):
            d.update({k: selected[k] for k in keys})

        # 只把正文实际指向的主课纳入本章。整份训练单的使用方仍绑定完整目录。
        if plan and plan.get("lessonCatalog"):
            linked = {k: v for k, v in plan["lessonCatalog"].items() if v["title"] in body}
            if linked:
                d["lessonCatalog"] = linked
        if "安全须知" in title:
            if plan:
                d["limits"] = day["limits"]
            d.update(screening=screening, excluded=intake["not_covered"] if age in ("a18", "a40") else [],
                     gates=[q for q in spec.get("questions", []) if q.get("symptom") or q.get("recovery") or q.get("medical")])
            attach("conditions", "derivedConditions")
        if "作息" in title and stages:
            d.update(stages=stages, bedtime=intake["bedtime"])
        if "一次性准备" in title or "跌倒风险" in title:
            attach("assess")
            if age == "a65":
                d["fallRisk"] = rules["fallRisk"]
        if any(s in title for s in ("习惯", "每天三件事", "打卡", "记录表", "下一轮", "稳定期说明")):
            attach("habits", "nextRound", "assess")
            if plan:
                d["counting"] = common_day
        if "稳定期说明" in title or "下一轮" in title or "目标：" in title:
            attach("stable", "goals", "cardio", "progress")
        if plan and "培训期" in title:
            attach("training", "breathCue", "assess")
            d["cues"] = plan["cues"]
        if any(sequence["source"] == title for sequence in spec.get("stretches", {}).values()):
            d["stretches"] = spec["stretches"]
            d["warmups"] = spec["warmups"]
            d["guidePolicy"] = spec["schedule"]
        if plan and any(s in title for s in ("作息", "餐后散步", "培训期", "下一轮", "习惯")):
            d["guidePolicy"] = spec["schedule"]
        if plan and "下一轮" in title:
            d["segments"] = plan["segments"]
        if plan and any(s in title for s in ("训练框架", "动作库", "稳定期说明", "每周打卡")):
            attach("conditions", "derivedConditions", "cardio", "progress", "slowdown", "stable")
            d.update(plan=plan, day=spec, policy=common_day)
        if plan and "动作库" in title:
            attach("motion", "breathCue")
            d["motions"] = figures
            d["lookup"] = [dict({k: v for k, v in m.items() if k not in ("products", "locations")},
                                locations=[v for v in m.get("locations", []) if v["product"] == name])
                           for m in rules["externalMoves"] if name in m["products"]]
        for category in ("questions", "variants", "relax"):
            matches = [item for item in spec.get(category, []) if any(q in body for q in item["evidence"])]
            if matches:
                d[category] = matches
        if any(q in body for q in spec.get("evidence", [])):
            d["schedule"] = {k: spec[k] for k in ("moveDay", "moveRule", "recovery", "recoveryRule", "school", "existingFallCheck") if k in spec}
    return deps


def sections(product, text, intake, plans, rules, clips, approvals, image_dir=None):
    name = product["文件名"]
    chapters = split_sections(text)
    deps = dependencies(product, chapters, intake, plans, rules, clips)
    result = []
    for title, body in chapters.items():
        images = {}
        for fn in sorted(set(re.findall(r"\(img/([a-z0-9-]+\.svg)\)", body))):
            try:
                images[fn] = hashlib.sha256(((image_dir or DIST / "img") / fn).read_bytes()).hexdigest()
            except OSError as e:
                raise BuildError(f"章节审核：缺图 {fn}") from e
        scope = {k: product[k] for k in ("年龄段", "场地", "适用人群", "场地说明")}
        dep_hash = sha(dict(scope=scope, images=images, rules=deps[title]))
        h = sha(dict(product=name, title=title, body=body, dependencies=dep_hash))
        item = dict(title=title, contentSha256=h, dependenciesSha256=dep_hash)
        match = approvals.get((name, title, h))
        if match:
            item["review"] = match
        result.append(item)
    return result


def cover(text, original, items):
    """只描述有证据的章节，保留整份声明。失效后自然回到无审核的构建结果。"""
    notes = [f"《{s['title']}》经{s['review']['qualification']}核对（{s['review']['date']}）"
             for s in items if s.get("review")]
    if "未经专业审核" not in original:
        raise BuildError("章节审核：整份计划必须保留未审核说明")
    if not notes:
        return text, original
    review = "仅以下章节有有效审核记录。" + "。".join(notes) + "。整份计划未经专业审核"
    marker = "> **审核状态**：⚠️ " + original + "｜"
    if text.count(marker) != 1:
        raise BuildError("章节审核：封面审核状态行不符")
    text = text.replace(marker, "> **审核状态**：⚠️ " + review + "｜")
    text = re.sub(r"(?m)^(> \*\*版本记录\*\* .*?｜本份内容 )[0-9a-f]{16}$",
                  lambda m: m.group(1) + product_digest(text)[:16], text)
    return text, review
