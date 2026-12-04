"""从本成品提取器械替代与固定低杠条件。仅核对可选版本，不改变常规训练行。"""

from build import BuildError


# 只收“器械被占”表中已有完整训练行、能逐周核对且不会重复当天其他动作的替代。
SWAPS = {
    "swap-smith": ("A", 1, "gym-smith-squat", 1, "gym-goblet-squat", "史密斯深蹲", "高脚杯深蹲"),
    "swap-leg": ("A", 3, "gym-leg-press", 1, "gym-goblet-squat", "腿举机", "高脚杯深蹲"),
    "swap-press": ("B", 3, "gym-seated-press", 3, "gym-standing-press", "坐姿哑铃肩推", "站姿哑铃推举"),
    "swap-row": ("C", 2, "gym-seated-row", 2, "gym-cs-row", "坐姿划船", "支撑划船"),
}
LOW = "low-bar-row"
TEEN = "a13-bar-row"
ADULT_BAR = ("a18·bw", "a40·bw")


def extra_moves(code):
    """只在器材替换中出现、仍要核对要领卡和动图的动作。"""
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
    return out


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
    parts = text.split("### 固定低杠怎么选\n", 1)
    need(len(parts) == 2 and LOW in p["cues"], "缺成人低杠条目或要领卡")
    part = parts[1].split("\n### ", 1)[0]
    scope = line(part, "只在纯徒手标准段或稳定期")
    need("减量段、病后或中断后的半量课、培训期、D 日循环都不用低杠" in scope, "低杠范围改变")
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
