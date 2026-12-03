"""只读目录。候选、不收都没有可写入训练单的动作编号。"""
import json
import re

from build import BuildError, CONTENT, md_tables
import redlines

PATH = CONTENT / "rules" / "库外动作.md"


def location(name, text, anchor):
    if not anchor or anchor not in text:
        raise BuildError(f"库外动作：{name} 找不到「{anchor}」")
    # 只显示所在章节。定位用的片段可能含不能在该年龄界面显示的词。
    pos = text.index(anchor)
    titles = re.findall(r"^## (.+)$", text[:pos], re.M)
    return titles[-1] if titles else "开头说明"


def rows_for(plan, key):
    places = set()
    for row in plan["rows"]:
        for move in row["moves"]:
            levels = plan["ladders"].get(move, [])
            if move == key or any(lv["usable"] and lv["exercise"] == key and
                                  (not row["levels"] or lv["level"] in row["levels"]) for lv in levels):
                places.add((row["day"], row["order"]))
    return sorted(places)


def data(plans, index, read_product):
    out = []
    for e in index:
        products = [n for n, p in plans.items() if p["code"] in e["used"]]
        locations = [dict(product=n, day=d, order=o) for n in products for d, o in rows_for(plans[n], e["id"])]
        aliases = list(dict.fromkeys(x for x in e["aliases"] + [e["short"]] if x != e["name"]))
        out.append(dict(name=e["name"], aliases=aliases, status="已入库", products=products,
                        source="成品动作库", reason="按当天训练单、条件和级别核对，不能自行加进课。",
                        moveId=e["id"], locations=locations))
    tables = md_tables(PATH)
    if len(tables) != 1 or tables[0][0] != "家族 名称 别名 状态 原文定位 理由".split():
        raise BuildError("库外动作：缺少唯一的查询表")
    for row in tables[0][1]:
        codes = row["家族"].split()
        if not codes or not set(codes) <= {p["code"] for p in plans.values()} or row["状态"] not in ("候选", "不收"):
            raise BuildError(f"库外动作：家族或状态不对 {row}")
        by_heading = {}
        for n, p in plans.items():
            if p["code"] in codes:
                title = location(n, read_product(n), row["原文定位"])
                by_heading.setdefault(title, []).append(n)
        for title, products in by_heading.items():
            out.append(dict(name=row["名称"], aliases=row["别名"].split("、") if row["别名"] else [],
                            status=row["状态"], products=products, source=title, reason=row["理由"]))
    bans, seen = redlines.load(), set()
    for item in out:
        if not item["products"] or not item["name"] or not item["reason"]:
            raise BuildError(f"库外动作：缺范围、名称或理由 {item}")
        for n in item["products"]:
            bad = redlines.hits(bans, plans[n]["age"], json.dumps(item, ensure_ascii=False), False)
            if bad:
                raise BuildError(f"库外动作：{n} 上屏红线 {bad}")
            if (n, item["name"]) in seen:
                raise BuildError(f"库外动作：{n} 重复名称 {item['name']}")
            seen.add((n, item["name"]))
    return out
