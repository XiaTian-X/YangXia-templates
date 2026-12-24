"""从本成品提取器械替代与固定低杠条件。仅核对可选版本，不改变常规训练行。"""

from build import BuildError


# 只收“器械被占”表中已有完整训练行、能逐周核对且不会重复当天其他动作的替代。
SWAPS = {
    "swap-smith": ("A", 1, "gym-smith-squat", 1, "gym-goblet-squat", "史密斯深蹲", "高脚杯深蹲"),
    "swap-leg": ("A", 3, "gym-leg-press", 1, "gym-goblet-squat", "腿举机", "高脚杯深蹲"),
    "swap-press": ("B", 3, "gym-seated-press", 3, "gym-standing-press", "坐姿哑铃肩推", "站姿哑铃推举"),
    "swap-row": ("C", 2, "gym-seated-row", 2, "gym-cs-row", "坐姿划船", "支撑划船"),
}
# 这两项没有常规训练行。位置和剂量取被占项，动作、核对及节奏取各自条目。
GYM = ("a18·gym", "a40·gym")
SITE_SWAPS = {
    "swap-flat": ("B", "gym-incline-press", "gym-flat-press", "上斜哑铃卧推", "哑铃平板卧推"),
    "swap-cable": ("C", "gym-seated-row", "gym-low-cable-row", "坐姿划船", "龙门架低位划船"),
}
LOW = "low-bar-row"
TEEN = "a13-bar-row"
ADULT_BAR = ("a18·bw", "a40·bw")


def extra_moves(code):
    """只在器材替换中出现、仍要核对要领卡和动图的动作。"""
    if code in GYM:
        return {move for _, _, move, _, _ in SITE_SWAPS.values()}
    return {LOW} if code in ADULT_BAR else set()


def need(ok, why):
    if not ok:
        raise BuildError("器材适配：" + why)


def line(text, fragment):
    lines = [s for s in text.splitlines() if fragment in s]
    need(len(lines) == 1, f"需唯一原文「{fragment}」")
    return lines[0]


def plain(s):
    return s.replace("**", "").lstrip("> ").removeprefix("- ")


def gym_swaps(p, text):
    table = text.split("### 器械被占了怎么办\n", 1)
    need(len(table) == 2, "缺器械被占表")
    table = table[1].split("\n### ", 1)[0]
    out = []
    segment = "稳定" if p["phase"] == "稳定" else "标准"
    for key, (day, order, old, target, new, name, replacement) in SWAPS.items():
        quote = line(table, "| " + name + " |")
        options = quote.split("|")[2].strip().split(" / ")
        need(replacement in [x.split("（")[0] for x in options], f"{key} 替代没有原文")
        for w in range(1, 13 if segment == "稳定" else 5):
            rows = [r for r in p["rows"] if segment in r["segments"] and w in r["weeks"]]
            def find(d, i, move):
                hits = [r for r in rows if r["day"] == d and r["order"] == i]
                need(len(hits) == 1 and hits[0]["moves"] == [move], f"{key} 第 {w} 周位置不符")
                row = hits[0]
                need(not row["condition"] and row["export"]["ok"] and row.get("breathing")
                     and move in p["cues"] and row["trim"]["kind"] == "keep", f"{key} 第 {w} 周不适用")
                return row
            a, b = find(day, order, old), find("D", target, new)
            need(all(a.get(k) == b.get(k) for k in ("sets", "reps", "rest", "reps_from", "levels", "double")),
                 f"{key} 第 {w} 周处方不一致")
            need(not any(new in r["moves"] for r in rows if r["day"] == day), f"{key} 重复动作")
        out.append({"id": key, "kind": "swap", "day": day, "order": order, "from": old, "to": new,
                    "toDay": "D", "toOrder": target, "label": name + "换" + replacement, "evidence": [quote]})
    out.extend(site_swaps(p, text, table))
    return out


def site_weeks(p, day, old, new):
    """核对原位每个可练周。没有排到的减量日不能凭替代表补出来。"""
    stable = p["phase"] == "稳定"
    need(set(p["segments"]) == ({"稳定"} if stable else {"标准", "减量"}), "健身房段型改变")
    need(not any(new in r["moves"] for r in p["rows"]), "仅替代的动作进了常规训练行")
    weeks = {}
    for w in range(1, 13 if stable else 5):
        sets = 3 if stable or w > 1 else 2
        reps = 10 if stable or w >= 3 else 12
        for segment, spec in p["segments"].items():
            rows = [r for r in p["rows"] if segment in r["segments"] and w in r["weeks"]
                    and r["day"] == day and r["order"] == 2]
            if segment == "减量":
                scheduled = w in ((1, 2, 4) if day == "B" else (1, 3, 4))
                days = spec.get("daysByWeek", {}).get(str(w))
                need(days is not None and (day in days) == scheduled, f"第 {w} 周减量轮换改变")
                if not scheduled:
                    need(not rows, f"第 {w} 周减量没有 {day} 日")
                    continue
            need(len(rows) == 1, f"{segment}第 {w} 周缺唯一 {day}2")
            r = rows[0]
            need(r["moves"] == [old] and r["block"] == "sets" and not r["condition"] and not r["levels"]
                 and r["export"]["ok"] and r["trim"]["kind"] == "keep" and r.get("breathing")
                 and r["sets"] == sets and r["reps"] == dict(min=reps, max=12 if stable else reps, unit="reps")
                 and r["rest"] == 90 and r["reps_from"] == ("progress" if stable else "week")
                 and bool(r.get("double")) == stable, f"{segment}第 {w} 周 {day}2 原位或用量不符")
            weeks[str(w)] = dict(sets=r["sets"], reps=r["reps"]["min"], rest=r["rest"])
    return weeks


def site_checks(entry, flat, key):
    """逐句核对已确认的四问。只查关键词会漏掉否定、可选或放宽条件的改写。"""
    questions = entry.split("逐项确认")
    need(len(questions) == 2, f"{key} 缺现场核对")
    numbered = questions[1].strip().splitlines()
    occupied = "可调凳" if flat else "坐姿划船器械"
    support = "平凳稳定托住头、背、臀，双脚能踩实" if flat else "矮凳固定可靠，双脚有可靠支撑"
    setup = ("有合适的一对哑铃，两侧净空，能安全上铃、下铃，需要协助时有人在旁？" if flat else
             "滑轮调到最低，V 型把手装好，插销就位，能屈膝直背拿放、坐直不摇，配重能安全落稳？")
    effort = "不练到力竭，" if flat else ""
    need(numbered == [
        f"1. {occupied}确实被占，其余项目都能照做？",
        f"2. 器材额定承重和调节范围适合我及实际负荷，{support}？",
        "3. " + setup,
        f"4. 已重新从轻选重，能不憋气完成，{effort}没有不适？",
    ], f"{key} 现场问题或顺序改变")
    return [q[3:] for q in numbered]


def site_swaps(p, text, table):
    need(p["code"] in GYM and p["phase"] in ("起始", "稳定"), "器械替代成品不符")
    stable = p["phase"] == "稳定"
    heading = "### 可调凳或坐姿划船器械被占时"
    need(text.count(heading) == 1, "缺器械替代说明")
    part = text.split(heading)[1].split("\n### ", 1)[0]
    scope = line(part, "稳定期各周都只换当天原位" if stable else
                 "减量段只在第 1、2、4 周的 B 日或第 1、3、4 周的 C 日按原位替换，不补日")
    safety = line(part, "先过筛查和当天核对")
    load = line(part, "重新从轻试")
    need(all(k in part for k in ("一次只换一项", "B1 换平板卧推和垫上低位划船只供查阅，不开放跟练")),
         "缺器械替代范围")
    need(all(k in safety for k in ("培训期、保留培训提示时、半量、循环或已有其他调整时不用",
                                   "重新核对", "缺一项或不确定就不换", "先等或结束", "有不适立即停下")),
         "缺器械替代限制")
    need(all(k in load for k in ("不沿用原重量，不加量、不放慢、不在顶端停顿", "替代不能作为原动作进阶依据",
                                 "另有原动作普通全量完成记录", "满足原进阶条件", "实际训练周")), "缺选重或进阶限制")
    quantity = ("第 1–12 周 3 组 × 10 次" if stable else
                "第 1 周 2 组 × 12 次，第 2 周 3 组 × 12 次，第 3–4 周 3 组 × 10 次")
    for key, (day, old, new, name, replacement) in SITE_SWAPS.items():
        quote = line(table, "| " + name + " |")
        need(replacement in quote.split("|")[2].strip().split(" / "), f"{key} 替代没有原文")
        title = f"**器械替代 · {replacement}**"
        need(part.count(title) == 1 and new in p["cues"], f"{key} 缺唯一条目或要领卡")
        entry = part.split(title)[1].split("**器械替代 ·", 1)[0]
        need(f"](img/{new}.svg)" in entry, f"{key} 图不符")
        prescription = line(entry, "- **次数**：").removeprefix("- **次数**：")
        breathing = line(entry, "- **呼吸节奏**：").removeprefix("- **呼吸节奏**：")
        method = line(entry, "- **做法**：").removeprefix("- **做法**：")
        flat = day == "B"
        up, down = ("推起", "下放") if flat else ("拉", "送回")
        need(prescription == f"只换 {day}2。{quantity}，组间休息 90 秒。" and
             breathing == f"呼气，{up}约 1 秒 → 吸气，{down}约 2 秒，不憋气。", f"{key} 剂量或节奏改变")
        need(("抬膝让铃落回大腿，借势坐起" if flat else "等配重落稳再松手") in method, f"{key} 缺安全退出")
        checks = site_checks(entry, flat, key)
        yield {
            "id": key, "kind": "swap", "day": day, "order": 2, "from": old, "to": new,
            "label": name + "换" + replacement, "prescription": prescription, "breathing": breathing,
            "checks": checks, "byWeek": site_weeks(p, day, old, new),
            "evidence": [quote, scope, load, prescription, breathing, method, *checks],
        }


def teen_bar(p, text):
    section = text.split("**选项 C · 操场低单杠斜身引体**", 1)
    need(len(section) == 2, "缺青少年低杠条目")
    part = section[1]
    safety = [line(part, k) for k in ("每次到场先请家长一起核对", "高度在你腰到胸口之间", "下雨后单杠湿滑不做。")]
    method = line(part.split("**不用低杠时**", 1)[0], "**做法**")
    checks = [plain(q) for q in [*safety, method]]
    need(all(k in "".join(checks) for k in ("允许横向拉", "承重适合本人", "安全就位", "不能代替",
                                               "固定牢固", "塑胶或沙地", "确认不晃", "湿滑不做")), "低杠缺适配条件")
    towel = line(part, "**不用低杠时**")
    wall = line(part, "**C1 已改用毛巾时**")
    need("C5 毛巾划船 3 组，每组 6 次，每次对抗 10 秒、放松 5 秒，正常呼吸，组间休息 90 秒" in towel
         and "墙面天使，普通课为 3 组，每组 10 次，组间休息取 60 秒" in wall
         and all("不套用这里的组数" in x for x in (towel, wall)), "无杠备选与原文不符")
    for move, count, rest in (("a13-towel-row-seated", 6, 90), ("wall-angel", 10, 60)):
        originals = [r for r in p["rows"] if r["moves"] == [move]]
        need(originals and all(r["reps"] == dict(min=count, max=count, unit="reps") and
                               r["rest"] == rest for r in originals), "无杠备选与原动作次数或休息不符")
    rows = [r for r in p["rows"] if TEEN in r["moves"]]
    need(rows and TEEN in p["cues"] and all((r["day"], r["order"]) in (("B", 3), ("C", 1), ("B+C", 3))
         and "（毛巾划船）" in r["moves"] and r["export"]["ok"] for r in rows), "青少年低杠位置或备选不符")
    bar = dict(move=TEEN, kind="low", checks=checks, source="第七章 C 日第 1 项，选项 C")
    variant = dict(id="low-bar", kind="bar", move=TEEN, label="低单杠斜身引体",
                   evidence=safety + [method, towel, wall], fallback=plain(towel), fallbackC5=plain(wall))
    return bar, variant


def adult_bar(p, text):
    import lesson_catalog
    library = lesson_catalog.section(text, "## 七、动作库（做法 · 阶梯 · 常见错误）")
    part = lesson_catalog.section(library, "### 固定低杠怎么选")
    need(LOW in p["cues"], "缺成人低杠条目或要领卡")
    scope = line(part, "只在纯徒手标准段或稳定期")
    catalog = p["lessonCatalog"]
    need(f"只在纯徒手标准段或稳定期的“{catalog['C']['title']}”，用下面这项替换第 1 项" in scope and
         f"减量段、病后或中断后的半量课、培训期、“{catalog['D']['title']}”的循环部分都不用低杠" in scope,
         "低杠范围改变")
    safety = [line(part, k) for k in ("这里有固定低杠", "杠和支架固定牢靠", "高度和握距适合自己", "今天能按本计划做划船")]
    need(all(k in "".join(safety) for k in ("允许这样横向拉", "额定承重适合本人", "干燥", "防滑", "没有障碍", "安全就位", "坐稳再松手", "没有不适")), "成人低杠缺适配条件")
    dose = line(part, "**固定低杠反向划船**")
    breath = plain(line(part, "**呼吸节奏**")).split("：", 1)[1]
    need("8 次，组间休息 90 秒。每轮第 1 周 3 组，第 2–4 周 4 组" in dose and
         "屈膝、双脚踩地" in part and "不加次数、不垫高脚、不加背包" in part and
         "约 1 秒 → 顶点停约 1 秒，把气慢慢呼完 → 吸气，慢慢放回约 2 秒（第 3 周起放慢到 3 秒）" in breath,
         "成人低杠剂量、级别或节奏改变")
    segment = "稳定" if p["phase"] == "稳定" else "标准"
    weeks = {}
    for w in range(1, 13 if segment == "稳定" else 5):
        rows = [r for r in p["rows"] if segment in r["segments"] and w in r["weeks"] and r["day"] == "C" and r["order"] == 1]
        need(len(rows) == 1, f"第 {w} 周缺唯一 C1")
        r = rows[0]
        need(r["moves"] == ["table-row", "door-row"] and r["export"]["ok"] and
             r["sets"] == (3 if w % 4 == 1 else 4) and r["reps"]["min"] == 8 and
             r["reps"]["unit"] == "reps" and r["rest"] == 90 and
             "约 1 秒 → 拉到最近停约 1 秒，把气慢慢呼完 → 吸气，慢慢放回约 2 秒（第 3 周起放慢到 3 秒）" in r["breathing"],
             f"第 {w} 周成人低杠与 C1 不符")
        weeks[str(w)] = dict(sets=r["sets"], reps=r["reps"]["min"], rest=r["rest"])
    fallback = line(part, "没有可安全使用的支撑时")
    technique = [line(part, k) for k in ("**做法**", "**难度**", "**疼了怎么办**")]
    bar = dict(move=LOW, kind="low", checks=[plain(q) for q in [*safety, *technique]], source="第七章 固定低杠怎么选")
    variant = dict(id="low-bar", kind="bar", move=LOW, day="C", order=1, label="固定低杠反向划船",
                   evidence=[scope, dose, breath, fallback, *safety, *technique], prescription=dose, breathing=breath, byWeek=weeks,
                   fallback=plain(fallback))
    return bar, variant


def add(spec, p, body):
    if p["venue"] == "gym":
        spec["variants"].extend(gym_swaps(p, body))
    elif p["code"] in ADULT_BAR or p["code"] == "a13·bw":
        bar, variant = (teen_bar if p["age"] == "a13" else adult_bar)(p, body)
        spec["bars"] = [bar]
        spec["variants"].append(variant)
