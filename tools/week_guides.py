"""按成品自己的第五、六章核对日历和练前步骤。附属环节不进入正式动作组。"""
import re

from build import BuildError
from stretches import tables
import lesson_catalog


def require(ok, message):
    if not ok:
        raise BuildError("排课与热身：" + message)


def chapter(text, title):
    pieces = text.split("\n## " + title + "\n")
    require(len(pieces) == 2, f"缺少唯一章节「{title}」")
    return pieces[1].split("\n## ", 1)[0]


def one(text, phrase):
    matches = [s.strip(" >").removeprefix("- ") for s in text.splitlines() if phrase in s]
    require(len(matches) == 1, f"需唯一原文「{phrase}」")
    return matches[0]


def step(name, text, breath, seconds=None):
    require(name and text and breath, f"步骤不完整「{name}」")
    # 左右交替的动态动作把次数和换边次序交给本人，不拆成两侧重复播放。
    value = dict(name=name, text=text, breathing=breath, perSide=False)
    if seconds is not None:
        value["seconds"] = seconds
    return value


def friday_recovery(rest, spec):
    """选修沿用同一项独立拉伸。本人资格、当天限制与时段占用由配套程序核对。"""
    window = "20:00–20:20"
    # 同时按时间和活动查，避免时间正确但恢复行另排、重复或把慢骑写成叠加。
    slots = [row for row in tables(rest) if row[0] == window or any("主动恢复" in cell for cell in row)]
    require(slots == [[window, "主动恢复：全身拉伸一轮（12 分钟，见第六章），或单车零到低阻力慢骑 20 分钟"
                       "（边看剧边骑）。只做低强度——这个时段骑得太猛会影响入睡"]], "周五恢复选修时段或互斥安排")
    scope = one(rest, "周五恢复选修")
    require(scope == "周五恢复选修 · 全身拉伸　仅限标准段第 2 周的周五。"
            "你自己管理计划，已通过培训期的掌握评估，周复盘也已允许进入第 2 周，"
            f"当天没有主课、还没选恢复活动，就可以选上表 {window} 的全身拉伸，也可以不选。"
            "午晚餐后散步照旧。已有安排不替换，不再加一轮，也不和慢骑叠加。",
            "周五恢复选修范围或互斥条件")
    require(one(rest, "完成后单列为恢复选修") ==
            "先核对当天状态，允许拉伸再做。按第六章非训练日的顺序做一轮，动作合计约 12 分钟，换姿势另留时间。"
            "完成后单列为恢复选修，“动了”只记一次，不计主课。", "周五恢复选修时长或计数")
    # 不能用二十分钟的空档倒算剂量，也不能把共用收尾拆成两项。
    steps = spec["stretches"]["rest"]["steps"]
    expected = [(30, True)] * 5 + [(30, False), (30, True), (30, True), (30, False), (240, False)]
    require([(s.get("seconds"), s["perSide"]) for s in steps] == expected
            and steps[-1]["name"] == "猫牛式和婴儿式", "周五恢复选修分侧或收尾")
    seconds = sum(s["seconds"] * (2 if s["perSide"] else 1) for s in steps)
    require([x.get("seconds") for x in spec["relax"] if x["id"] == "stretch"] == [seconds],
            "周五恢复选修与原全身拉伸时长不符")
    start, end = window.split("–")
    return dict(id="full-stretch", week=2, isoDay=5, start=start, end=end, relaxId="stretch", seconds=seconds)


def weekly(body, spec, plan):
    frame = chapter(body, "五、训练框架")
    teen, senior = spec["age"] == "a13", spec["age"] == "a65"
    gym = spec["venue"] == "gym"
    initial = plan["phase"] == "起始"
    friday = initial and spec["age"] == "a18" and spec["venue"] == "home"
    require(body.count("周五恢复选修") == int(friday), "周五恢复选修需唯一且仅限 18–39 岁居家起始期")
    schedule = dict(source="五、训练框架", fixed=senior, standard=[], reduced=[], adjacent=[],
                    recoveries=[], guideVariants=[""], manualBefore={}, manualAfter={},
                    specificMoves=[], onTrainingDays=[], trainingOptions=[], exclusiveGroups=[], design="WEEK_GUIDE")
    warm, cool = 7 if gym else 6, 5 if gym or senior else 4 if teen else 6
    require(f"| 1. 热身 | {warm} 分钟 |" in frame and
            ("| 4. 整理 | 5 分钟 | 5 分钟 |" in frame if senior else
             f"| {5 if gym else 3 if teen else 4}. 拉伸 | {cool} 分钟 |" in frame), "每次热身和整理的预算")
    schedule.update(warmupMinutes=warm, cooldownMinutes=cool)
    if initial:
        require("每一部分都照常热身" in body and "只做一次" in body, "分课顺序")
    if senior:
        require("周一、三、五上午各练一次" in frame and "中间隔一天" in frame and
                "力量 5 个 → 平衡" in frame and "全程扶着" in frame and
                (not initial or "平衡动作只做一次，照成品原来的顺序排在力量后面，放在最后一部分" in body), "长者排期")
        require("| 3. 平衡 | 8 分钟 | 8 分钟 |" in frame, "平衡时长")
        schedule.update(standard=[1, 3, 5], balanceMinutes=8, manualAfter={
            "A": "力量后照当日安排做平衡，全程扶着。先核对陪护和降级条件，再做整理。"})
        if initial:
            require("每周 2 练（周一、周四）" in body, "长者减量日")
            schedule["reduced"] = [1, 4]
        return schedule

    standard = [2, 4, 6] if teen else [1, 2, 4, 6]
    rows = [r for r in tables(frame) if re.fullmatch(r"第 \d 练", r[0])]
    if teen or gym:
        require([(r[0], r[1].split(" · ")[0], r[-1]) for r in rows] ==
                [(f"第 {i} 练", d, "周" + "一二三四五六日"[w-1])
                 for i, (d, w) in enumerate(zip("ABCD", standard), 1)], "第几练、日型或建议日期不符")
    else:
        catalog = plan["lessonCatalog"]
        order = "（先骑车后循环）" if spec["venue"] == "home" else "（先有氧后循环）"
        expected = [[f"第 {i} 练", catalog[d]["title"] + (order if d == "D" else ""),
                     catalog[d]["category"], "约 40 分钟" if d == "D" else "50 分钟", "周" + "一二三四五六日"[w-1]]
                    for i, (d, w) in enumerate(zip("ABCD", standard), 1)]
        standard_table = tables(lesson_catalog.section(frame, "### 每周 4 练怎么排"))
        require(rows == expected and standard_table == [["训练日", "主课", "类别", "时长", "建议时间"], *expected],
                "每周四练的课名、类别、顺序或建议日期不符")
    schedule["standard"] = standard
    if teen:
        require("不要连着两天练" in frame and "先跳，再做深蹲、分腿蹲" in body and
                "第 1 周只练落地定住" in body and "当天体育课已经跳了很多" in body and
                (not initial or "跳跃组排在最前面，放第一部分开头" in body), "青少年间隔和跳跃次序")
        schedule.update(guideVariants=["", "short", "pe", "lower", "hot"], manualBefore={
            "A": "先按第七章核对跳跃组及省略条件。第 1 周只练落地定住，体育课已跳很多时省掉。"})
        return schedule

    require("这个排法只有周一、周二是连着的" in frame and "下肢 → 上肢推" in frame and
            "同一部位之间至少隔 1 天" in frame and "日子可以整体前后挪" in frame, "成人连日例外")
    schedule["adjacent"] = [["A", "B"]]
    # 当天题目只在特定情况开放的项目，不从 relax 反推为通用恢复。
    rest = body.split("\n### 非训练日\n")
    require(len(rest) == 2, "非训练日作息")
    rest = rest[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
    require("主动恢复：全身拉伸一轮" in rest and "餐后散步 20–30 分钟" in rest
            and "正念散步：晚餐后那次散步" in body, "非训练日独立拉伸和散步")
    recoveries = ["stretch", "lunch", "walk", "mindful"]
    if spec["venue"] == "home":
        require("单车零到低阻力慢骑 20 分钟" in rest and "正念散步 / 慢骑" in body, "慢骑适用性")
        recoveries.append("ride")
    else:
        require("正念散步 / 慢走" in body, "慢走适用性")
        recoveries.append("slow")
    require(set(recoveries) <= {x["id"] for x in spec["relax"]} and "rest" in spec["stretches"], "恢复项目缺失")
    schedule["recoveries"] = recoveries
    if friday:
        schedule["fridayRecovery"] = friday_recovery(rest, spec)

    training = body.split("\n### 训练日（以朝九晚六为例）\n")
    require(len(training) == 2 and "餐后散步 15–20 分钟（可以当作正念行走）" in training[1].split("\n### ")[0],
            "训练日晚餐后散步与正念行走")
    evidence = ["晚餐后 15–20 分钟", "休息 10–15 分钟再出门", "可以当作正念行走"]
    require(all(q in body for q in evidence), "训练日餐后散步适用条件")
    require("餐后散步 15 分钟" in training[1].split("\n### ")[0] and
            "午餐 / 餐后散步 15 分钟" in rest, "两种日程的午间散步")
    schedule["onTrainingDays"] = ["lunch", "walk", "mindful"]
    lunch = next(x for x in spec["relax"] if x["id"] == "lunch")
    schedule["trainingOptions"] = [lunch] + [
        dict(id=k, label=label, seconds=900, evidence=evidence, design="WEEK_GUIDE",
             text="晚餐后休息 10–15 分钟再出门。两种走法选一种，不看手机。" + cue)
        for k, label, cue in [("walk", "晚餐后散步", "能正常说话，不喘。"),
                              ("mindful", "晚餐后正念散步", "注意脚掌触地和呼吸。")]]
    schedule["exclusiveGroups"] = [["walk", "mindful", "slow"]] if "slow" in recoveries else [
        ["walk", "mindful"], ["stretch", "ride"]]
    if gym:
        require("| 4. 有氧 |" in frame and "| 5. 拉伸 |" in frame and
                (not initial or "每天最后的有氧放最后一部分" in body), "健身房有氧顺序")
        schedule["manualAfter"] = {d: "按本周核定安排做有氧，完成后再拉伸。" for d in "ABCD"}
        ids = ["gym-smith-squat", "gym-chest-press", "gym-lat-pulldown", "gym-goblet-squat"]
    else:
        library = lesson_catalog.section(body, "## 七、动作库（做法 · 阶梯 · 常见错误）")
        circuit = lesson_catalog.section(library, "### " + catalog["D"]["title"])
        require(f"间歇日不要紧接在“{catalog['A']['title']}”之后" in circuit, "居家、徒手有氧顺序")
        if initial:
            training = chapter(body, "培训期：第 1 周怎么练")
            split = lesson_catalog.section(training, "### 培训期的课太长怎么拆")
            require(f"“{catalog['D']['title']}”先做的有氧放第一部分开头" in split, "培训分课有氧顺序")
        schedule["manualBefore"] = {"D": "按本周核定安排先做有氧，其中已含 5 分钟热身，不再重复。"}
        schedule["guideVariants"].append("short")
        ids = ["squat", "split-squat", "pushup", "table-row"]
        if spec["venue"] == "bw":
            ids += ["pike-pushup", "door-row"]
    require(set(ids) <= {m for r in plan["rows"] for m in r["moves"]}, "专项动作缺失")
    schedule["specificMoves"] = ids
    return schedule


def senior(body, source):
    rows = tables(body)
    require([r[1] for r in rows] == ["动作", "坐姿原地踏步", "坐姿转肩", "坐姿伸膝", "扶椅原地踏步", "扶椅左右移重心"] and
            "热身 6 分钟（先坐后站）" in body and "双手扶椅背" in rows[4][2], "长者热身顺序、扶稳要求")
    steps = []
    for i, (order, name, text, breath, duration) in enumerate(rows[1:], 1):
        minutes = 2 if i == 4 else 1
        require(order == str(i) and duration == f"{minutes} 分钟", "长者热身时间")
        steps.append(step(name, text, breath, 60 * minutes))
    note = one(body, "热身时动作放慢")
    # 界面用肯定句，保留原文“用力时呼气”和能数出声的要求。
    require("用力时呼气，不憋气" in note, "长者热身呼吸")
    return {"all": dict(source=source, notes=["先坐后站。", note.replace("，不憋气", "")], steps=steps)}


def teen(body, source):
    rows = tables(body)
    require([r[0] for r in rows] == ["动作", "手臂大绕环", "弓步转体", "徒手深蹲（慢）", "猫牛式", "A 日：落地练习", "B、C 日：手腕准备"]
            and rows[-1][1] == "30 秒" and "动态激活 3 分钟" in body, "青少年热身项目和日期")
    breath = one(body, "呼吸节奏：").split("：", 1)[1]
    warm = one(body, "低冲击升温 3 分钟").split("：", 1)[1].split(" → ")
    names = ["原地快步踏步", "高抬膝踏步", "侧点步开合"]
    require(len(warm) == 3 and all(text.startswith(n + " 60 秒") for n, text in zip(names, warm)), "青少年低冲击升温")
    intro = [step(n, text, breath, 60) for n, text in zip(names, warm)]
    out = {}
    for d in "ABC":
        steps = intro.copy()
        for name, count, text, breath in [*rows[1:5], rows[5 if d == "A" else 6]]:
            steps.append(step(name.split("：")[-1], f"{count}。{text}", breath, 30 if count == "30 秒" else None))
        out[d] = dict(source=source, notes=["低冲击升温 3 分钟，动态激活 3 分钟。按顺序做。"], steps=steps)
    return out


def adult(body, source, spec, plan, knee_note):
    gym = spec["venue"] == "gym"
    steps = body.split("#### 第 ")
    require(len(steps) == 4 and steps[1].startswith("1 步 · 升温 3 分钟") and
            steps[2].startswith(f"2 步 · 动态激活 {4 if gym else 3} 分钟") and
            steps[3].startswith("3 步 · 专项热身"), "成人热身顺序")
    _, intro, activation, specific = steps
    start = one(intro, "微微出汗、呼吸略快")
    breathing = one(intro, "呼吸节奏：").split("：", 1)[1]
    seasonal = one(intro, "冬天延长")
    require(f"冬天延长到 5 分钟；早上练延长到 {8 if gym else 7} 分钟（热身总长 {12 if gym else 10} 分钟）" in seasonal,
            "晨练或冬天升温")
    spec["schedule"].update(morningMinutes=12 if gym else 10, winterMinutes=9 if gym else 8)
    if spec["venue"] == "home":
        alternative = one(intro, "没骑车的心情")
        # 18–39 岁的跳跃选项需要另外判断条件，通用热身只给明确的低冲击路线。
        if spec["age"] == "a40":
            start += "\n" + alternative
    if gym and spec["age"] == "a40":
        seasonal += one(intro, "升温做满 5 分钟")
    pacing = one(specific, "上面的次数是按动态激活的时长定的")
    require("从升温里挪出来" in pacing and "做不满次数就少做" in pacing, "激活时长")
    rows = tables(activation)
    expected = ["颈部侧屈", "肩绕环", "扩胸 + 交叉"]
    if gym:
        expected += ["躯干旋转", "猫牛式", "髋绕环", "前后摆腿", "侧向摆腿", "空蹲"]
    else:
        expected += ["猫牛式", "髋绕环", "前后摆腿", "空蹲", "臀桥"]
    expected.append("世界最伟大的拉伸")
    require([r[1] for r in rows] == ["动作", *expected] and
            [r[0] for r in rows[1:]] == [str(i) for i in range(1, len(rows))], "成人动态激活顺序")
    moves = [s for s in activation.splitlines() if re.match(r"^\d+\. ", s)]
    require(len(moves) == 5 and "换边" in moves[-1] and "见下方" in rows[-1][3], "热身动作引用")
    rows[-1][3] = "\n".join(moves)
    rows[-1][4] = one(activation, "呼吸节奏：第 1 步").split("：", 1)[1]
    focus = tables(specific)
    labels = (["A · 下肢", "B · 上肢推", "C · 上肢拉", "D · 全身"] if gym else
              [plan["lessonCatalog"][d]["title"] for d in "ABCD"])
    require([r[0] for r in focus] == ["训练日", *labels] and all(len(r) == 2 for r in focus),
            "成人各日热身重点")
    focus = {day: row[1] for day, row in zip("ABCD", focus[1:])}
    require("髋绕环" in focus["A"] and "肩绕环" in focus["B"] and "猫牛式" in focus["C"], "成人各日热身重点错位")
    before = one(specific, "的正式组之前")
    require("1 组 × 8 次" in before and "第 1 周" in before and "可以省略" in before and
            ("每天第一个动作" if gym else "低一级的难度") in before, "专项热身和首周条件")
    if gym and plan["phase"] == "稳定":
        before = before.split("第 1 周")[0]
    spec["schedule"]["specific"] = before + "\n" + one(specific, "这 1 组和正式组一样")
    if gym:
        require("升温延长到 5 分钟" in focus["D"] and
                "2 肩绕环、5 猫牛式、9 空蹲、10 世界最伟大的拉伸这 4 个" in focus["D"], "健身房 D 日动态激活")
    else:
        require("自带 5 分钟" in focus["D"] and "前面再做 1 分钟关节绕环" in focus["D"], "D 日有氧自带热身")
        for d, name in (("A", "侧向摆腿"), ("B", "空手肩外旋")):
            action = one(specific, "- " + name + "：")
            rows_after = specific.split(action + "\n")
            require(len(rows_after) == 2 and "呼吸节奏：" in rows_after[1].splitlines()[0], name + "呼吸")
            focus[d] += "\n" + action + "\n" + rows_after[1].splitlines()[0].strip(" -")
    out = {}
    for day, note in focus.items():
        if day == "D" and not gym:
            # 有氧段属于训练单，一次性手动项，不生成第二个热身段。
            out[day] = dict(source=source, notes=[note, seasonal],
                            steps=[step("关节绕环", "有氧前做一次。", "跟着动作自然呼吸，不憋气。", 60)])
            continue
        notes = [note, seasonal]
        if day != "D":
            notes.append(pacing)
        # 升温可能为重点动作让出时间，动态激活每项也仅写约数，不分配倒计时。
        rise = focus["D"] if day == "D" else "升温 3 分钟。"
        current = [step("升温", rise + "\n" + start, breathing)]
        for order, name, count, text, breath in rows[1:]:
            if day == "D" and order not in ("2", "5", "9", "10"):
                continue
            if name == "猫牛式":
                text += "。" + knee_note
            current.append(step(name, f"{count} 次。{text}", breath))
        out[day] = dict(source=source, notes=notes, steps=current)
    return out


def add(spec, plan, text):
    body = text.replace("**", "")
    spec["schedule"] = weekly(body, spec, plan)
    source = "六、热身与整理" if spec["age"] == "a65" else "六、热身与拉伸"
    section = chapter(body, source)
    if spec["age"] == "a65":
        guides = senior(section.split("### 整理 5 分钟")[0], source)
    elif spec["age"] == "a13":
        guides = teen(section.split("### 拉伸 4 分钟")[0], source)
    else:
        knee_note = "膝盖下面垫一块折起来的垫子。跪着膝盖还是疼，就换站姿版"
        alternative = "双手扶长凳或桌沿、站着弯腰做"
        note = one(section, "跪在地上的动作")
        require(knee_note in note and "猫牛式和穿针改成" + alternative in note, "猫牛式膝痛退路")
        guides = adult(section.split("### 训练后：拉伸")[0], source, spec, plan, knee_note + "，" + alternative + "。")
    require(set(guides) == set(spec["stretches"]) - {"rest"}, "练前与练后日型不符")
    require(set(spec["schedule"]["guideVariants"]) <= {"", *(v["id"] for v in spec["variants"])}, "不存在的版本")
    spec["warmups"] = guides
