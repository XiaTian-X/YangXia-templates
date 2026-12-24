"""只读目录。候选、不收都没有可写入训练单的动作编号。"""
import json
import re

from build import BuildError, CONTENT, md_tables
import equipment
import redlines

PATH = CONTENT / "rules" / "库外动作.md"


def location(name, text, anchor):
    if not anchor or anchor not in text:
        raise BuildError(f"库外动作：{name} 找不到「{anchor}」")
    # 只显示所在章节。定位用的片段可能含不能在该年龄界面显示的词。
    pos = text.index(anchor)
    titles = re.findall(r"^## (.+)$", text[:pos], re.M)
    return titles[-1] if titles else "开头说明"


def step_location(plan):
    # 10 是动作库的编号。只有稳定期通过加项判定后才出现在当天单里。
    stable = plan["phase"] == "稳定"
    entry = ("稳定期只在获准加项后按文字做。医生须同意加这一项。只在一轮第 1 周加，每轮最多加一项。"
             "上一轮至少完成 10 练，没有摔倒、头晕、差点摔倒、疼痛或胸闷。"
             if stable else "起始期只查阅第七章选做说明，先问医生。")
    return dict(kind="addOn" if stable else "optional", requiresEachTime="每次都有家人在旁边",
                requirement=entry + "家里有人且每次都有家人在旁边才做。膝盖疼、没有扶手也不做。")


def rows_for(plan, key):
    """返回可查阅的日和位置。位置上的限制必须和位置一起展示。"""
    if key == "a65-10-step" and plan["age"] == "a65":
        return {("A", 10): step_location(plan)}
    if key == equipment.LOW:
        if plan["code"] not in equipment.ADULT_BAR:
            raise BuildError("库外动作：固定低杠反向划船只能用于成人纯徒手版")
        return {("C", 1): dict(requirement="只在标准段或稳定期“背部与手臂”的第 1 项由本人替换。逐次核对固定低杠、用途、承重、空间和当天条件。减量、半量或培训不用，不加量。")}
    for day, _, move, _, _ in equipment.SITE_SWAPS.values():
        if key != move:
            continue
        if plan["code"] not in equipment.GYM:
            raise BuildError("库外动作：器械替代只能用于成人健身房版")
        which = ("仅可调凳被占时换 B2，B1 仅供查阅。" if day == "B" else
                 "仅坐姿划船器械被占时换 C2，须固定矮凳，垫上做法仅供查阅。")
        when = ("稳定期只换当天原位。" if plan["phase"] == "稳定" else
                f"标准段按当天原位，减量段仅第 {'1、2、4' if day == 'B' else '1、3、4'} 周的 {day} 日。")
        return {(day, 2): dict(requirement=which + when + "逐次核对器材、承重和安全进出，重新从轻选重。"
                               "培训或保留提示、半量和其他调整时不用，不作加量依据。")}
    places = {}
    for row in plan["rows"]:
        pos = (row["day"], row["order"])
        for move in row["moves"]:
            if move == key:
                requirement = {
                    "a13-bar-row": "每次在场地与家长核对低杠条件，高杠不能代替。",
                    "dead-bug": "每侧次数按左右交替做，报数需要支持交替的版本。",
                    "shoulder-tap": "按原文左右交替，自行掌握碰肩停顿。",
                }.get(key)
                places[pos] = dict(requirement=requirement) if requirement else {}
                continue
            for lv in plan["ladders"].get(move, []):
                if lv["exercise"] != key:
                    continue
                later = lv["later"].get(plan["code"])
                ordinary = lv["usable"] and (not row["levels"] or lv["level"] in row["levels"])
                if not ordinary and not later:
                    continue
                place = dict(kind="level", ladder=move, level=lv["level"])
                limit = ""
                if later:
                    place["minRound"] = later
                    limit = f"按已累计的轮次，最早第 {later} 轮。"
                place["requirement"] = (f"仅在对应动作第 {lv['level']} 级使用。{limit}"
                                        "还要满足该周、条件和进阶要求，不能直接换。")
                places[pos] = place
    return dict(sorted(places.items()))


def data(plans, index, read_product):
    out = []
    for e in index:
        aliases = list(dict.fromkeys(x for x in e["aliases"] + [e["short"]] if x != e["name"]))
        if e["id"] == "a65-10-step":
            aliases.append("上下台阶")
        # 读取方只显示 reason 时也能看到本成品的限制，不串用其他年龄或阶段的门槛。
        groups = {}
        for n, p in plans.items():
            if p["code"] not in e["used"]:
                continue
            locations = [dict(product=n, day=d, order=o, **details)
                         for (d, o), details in rows_for(p, e["id"]).items()]
            if e["id"] == "a65-10-step":
                text = read_product(n)
                required = ["必须有家人在旁边才做", "家里没有别人就不做这个动作", "膝盖疼、没有扶手也不做"]
                if p["phase"] == "稳定":
                    required += ["每次都有家人在旁边", "只在一轮的第 1 周加", "上一轮完成 ≥ 10 次训练",
                                 "每一轮最多加一项", "医生同意哪几项，就只加那几项"]
                if not all(q in text for q in required):
                    raise BuildError(f"库外动作：{n} 10 号陪同或加项规则改变")
            notes = list(dict.fromkeys(x["requirement"] for x in locations if x.get("requirement")))
            reason = "".join(notes) or "按当天训练单、条件和级别核对，不能自行加进课。"
            products, places = groups.setdefault(reason, ([], []))
            products.append(n)
            places.extend(locations)
        for reason, (products, locations) in groups.items():
            out.append(dict(name=e["name"], aliases=aliases, status="已入库", products=products,
                            source="成品动作库", reason=reason, moveId=e["id"], locations=locations))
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
