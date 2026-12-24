"""仅从本成品第六章读拉伸。静态保持取下限，换侧和未分配时长的动作由本人控制。"""
import re

from build import BuildError
import lesson_catalog


def require(condition, message):
    if not condition:
        raise BuildError("拉伸：" + message)


def line(body, phrase):
    hits = [s for s in body.splitlines() if phrase in s]
    require(len(hits) == 1, f"需唯一原文「{phrase}」")
    return hits[0].strip("> ")


def tables(body):
    return [[c.strip() for c in s.strip("|").split("|")] for s in body.splitlines()
            if s.startswith("| ") and not s.startswith("| -")]


def daily_rows(part, heading, counts, header):
    """核对表归属的训练日，换标题或跨表挪行不能只靠动作总顺序蒙混过去。"""
    blocks = re.split("^" + heading + r"([ABC]) 日（.*$", part, flags=re.M)
    require(blocks[1::2] == list("ABC"), "A/B/C 日标题或顺序")
    result = []
    for day, section, count in zip("ABC", blocks[2::2], counts):
        rows = tables(section)
        require(len(rows) == count + 1 and rows[0][0] == header and all(len(r) == 4 for r in rows),
                day + " 日拉伸表行列")
        result.extend(rows[1:])
    return result


def hold(row, paired, seconds=20):
    name, action, where, breath = row
    require("停住 20–30 秒" in breath and action and where, f"核对{name}的保持时间和做法")
    if seconds == 30:
        # 非训练日另有时长，沿用进入、返回和呼吸做法，不能继续显示练后的区间。
        breath = breath.replace("停住 20–30 秒", "停住 30 秒")
    step = dict(name=name, text=action + "。感觉在" + where + "。", breathing=breath,
                perSide=paired, seconds=seconds)
    if paired and any(k in action for k in ("右", "左")):
        step["sideLabel"] = "先照文字做，再把左右对调。"
    return step


def senior(body, source):
    part = body.split("### 整理 5 分钟（拉伸时自然呼吸）", 1)[-1]
    rows = tables(part)
    require([r[1] for r in rows] == ["动作", "大腿后侧", "小腿", "胸口", "肩后侧", "数呼吸"], "椅子版整理顺序")
    steps = []
    for _, name, text, breath, duration in rows[1:]:
        count = name == "数呼吸"
        pair = name in ("大腿后侧", "小腿", "肩后侧")
        if count:
            require(duration == "1.5 分钟" and "4 秒" in breath and "6 秒" in breath, "数呼吸")
        else:
            require(duration.split("（")[0] == ("每侧 " if pair else "") + "20 秒"
                    and "停住 20 秒" in breath, name)
        steps.append(dict(name=name, text=text, breathing=breath, perSide=pair,
                          seconds=90 if count else 20, **(dict(inhaleSeconds=4, exhaleSeconds=6) if count else {})))
    return {"all": dict(source=source, notes=[line(part, "拉到有点紧就停"), line(part, "拉伸时怎么呼吸")], steps=steps)}


def teen(body, source):
    part = body.split("### 拉伸 4 分钟（练完当天的部位）", 1)[-1]
    notes = [line(part, "分左右的两边都做"), line(part, "拉伸时怎么呼吸"), line(part, "感觉跑到了别处")]
    rows = daily_rows(part, "", (4, 4, 4), "拉伸")
    names = "站姿股四头 坐姿大腿后侧 弓步拉髋前侧 扶墙拉小腿 门框拉胸 横臂拉肩后侧 举臂屈肘拉三头 婴儿式收尾 婴儿式 穿针式 靠墙拉二头 猫牛式收尾"
    require([r[0] for r in rows] == names.split(), "青少年 A/B/C 表顺序")
    require(rows[7][1] == "做法见 C 日" and rows[11][1] == "做法见热身", "青少年收尾引用")
    rows[7] = rows[8]
    steps = [hold(r, r[0] != "婴儿式") for r in rows[:-1]]
    # 仅引用热身做法。收尾表没写重复次数，不移用热身次数。
    cat = line(body, "| 猫牛式 |").strip("|").split("|")
    require(cat[3].strip() in rows[-1][3], "青少年猫牛式节奏")
    steps.append(dict(name=rows[-1][0], text=cat[2].strip(), breathing=rows[-1][3], perSide=False))
    return {d: dict(source=source, notes=notes, steps=steps[i:i+4]) for d, i in zip("ABC", (0, 4, 8))}


def adult(body, source, venue, catalog):
    gym = venue == "gym"
    part = body.split("#### 五条规则", 1)[-1]
    paired = ["股四头肌", "腘绳肌", "臀肌 · 仰卧 4 字", "髋屈肌 · 跪姿弓步", "小腿 · 弓步压墙",
              "胸 · 门框拉伸", "后三角 · 横臂", "三头 · 举臂屈肘", "颈侧", "二头 · 墙面", "胸椎旋转 · 穿针"]
    if gym:
        rows = daily_rows(part, "#### ", (5, 4, 4), "动作")
        d = part.split("#### D 日", 1)[-1].split("#### ", 1)[0]
        reference = "上面 A 日 5 个 + C 日 4 个"
    else:
        after = lesson_catalog.section(body, "### 训练后：拉伸 6 分钟")
        headings = [f"#### {catalog[key]['title']}课后拉伸（{n} 个）" for key, n in zip("ABCD", (5, 4, 4, 4))]
        require(re.findall(r"^#### .*课后拉伸.*$", after, re.M) == headings, "成人课后拉伸标题或顺序")
        rows = []
        for heading, count in zip(headings, (5, 4, 4)):
            table = tables(lesson_catalog.section(after, heading))
            require(len(table) == count + 1 and table[0] == ["动作", "做法", "感觉在哪", "呼吸节奏"]
                    and all(len(r) == 4 for r in table), heading + "的拉伸表行列")
            rows.extend(table[1:])
        d = lesson_catalog.section(after, headings[-1])
        reference = f"上面的课后拉伸，“{catalog['A']['title']}”的 5 个和“{catalog['C']['title']}”的 4 个"
    names = paired[:8] + ["颈侧" if gym else "手腕", "背阔肌", *paired[9:], "婴儿式"]
    require([r[0] for r in rows] == names, "成人 A/B/C 表顺序")
    require("两边各做一次" in line(part, "每个动作保持 20–30 秒"), "成人分侧规则")
    selected = [s[2:].split("（")[0] for s in d.splitlines() if s.startswith("- ")]
    expected = ([4, 0, 1, 9] if gym else [3, 0, 1, 9] if venue == "home" else [4, 0, 3, 1])
    require(selected == [names[i] for i in expected], "成人 D 日引用")
    notes = [line(part, "强度到"), line(part, "不要弹震"), line(part, "全程不弹震"), line(part, "跪在地上的动作")]
    close = line(part, "拉伸最后，平躺或坐直")
    require("5 次深呼吸（4 秒吸 / 6 秒呼）" in close, "成人收尾")
    breath = line(part, "连做 5 次，约 50 秒").split("呼吸节奏：", 1)[-1]
    require("吸气 4 秒" in breath and "呼气 6 秒" in breath, "收尾深呼吸")
    end = dict(name="收尾深呼吸", text=close.split("。")[0] + "。", breathing=breath, perSide=False,
               seconds=50, inhaleSeconds=4, exhaleSeconds=6)
    schedules = {"A": rows[:5], "B": rows[5:9], "C": rows[9:], "D": [rows[i] for i in expected]}
    out = {}
    for day, schedule in schedules.items():
        reminders = [line(part, "练完 10 分钟内做"), *notes]
        if day == "B" and gym:
            reminders.append(line(part, "健身房里一般没有门框"))
        if day == "D" and "间歇日一定要做" in close:
            reminders.append("间歇日一定要做收尾深呼吸。")
        out[day] = dict(source=source, notes=reminders,
                        steps=[hold(r, r[0] in paired) for r in schedule] + [end])
    rest = line(lesson_catalog.section(part, "### 非训练日的主动恢复（12 分钟）"), reference)
    require("各做一遍，每个 30 秒" in rest and "再加 4 分钟的猫牛式和婴儿式" in rest, "成人非训练日")
    cat = line(body, "| 猫牛式 |").strip("|").split("|")
    require("呼吸和训练后拉伸一样" in rest and "不憋气。" in rest, "非训练日呼吸")
    context, breath = rest.split("呼吸和训练后拉伸一样：", 1)
    last = dict(name="猫牛式和婴儿式", text=cat[3].strip().rstrip("。") + "。婴儿式的姿势照上一项。两项合计 4 分钟，自行换项。",
                breathing=breath.split("不憋气。", 1)[0] + "不憋气。", perSide=False, seconds=240)
    out["rest"] = dict(source=source, notes=[context, *notes],
                       steps=[hold(r, r[0] in paired, 30) for r in schedules["A"] + schedules["C"]] + [last])
    return out


def data(text, age, venue, catalog=None):
    source = "六、热身与整理" if age == "a65" else "六、热身与拉伸"
    parts = text.split("\n## " + source + "\n")
    require(len(parts) == 2, f"找不到唯一的{source}")
    body = parts[1].split("\n## ", 1)[0].replace("**", "")
    if age == "a65":
        return senior(body, source)
    if age == "a13":
        return teen(body, source)
    return adult(body, source, venue, catalog or lesson_catalog.load())
