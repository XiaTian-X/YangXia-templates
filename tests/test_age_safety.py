"""按使用者能单独拿到的正文、打印页和当天提示核对分龄限制。"""
import json
from pathlib import Path
import unittest


DIST = Path(__file__).resolve().parents[1] / "dist"
CHILD = "6-12岁-户外与游戏版（家长版）"
SENIOR = "65岁以上-椅子辅助版"
TEEN = "13-17岁-纯徒手版"
STABLE = "（稳定期）"


def product(name):
    return (DIST / (name + ".md")).read_text(encoding="utf-8").replace("**", "")


def pages(text):
    checkin = text.split("、每周打卡", 1)[1].split("### 月度总结", 1)[0]
    for week in range(1, 5):
        yield week, checkin.split(f"### 第 {week} 周｜", 1)[1].split("### ", 1)[0]


class AgeSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))
        cls.specs = cls.rules["readiness"]["byProduct"]
        cls.plans = json.loads((DIST / "data/plans.json").read_text(encoding="utf-8"))["products"]

    def test_child_caregiver_calls_before_contacting_parent(self):
        self.assertNotIn(CHILD, self.specs)
        self.assertNotIn(CHILD, self.plans)
        text = product(CHILD)
        safety = text.split("## 给家长的安全须知", 1)[1].split("\n## ", 1)[0]
        card = text.split("交接卡：给带孩子的老人", 1)[1].split("\n## ", 1)[0]
        self.assertIn("即使后来好了，也要带孩子去医院检查", safety)
        self.assertLess(safety.index("先打 120"), safety.index("其他非急症"))
        self.assertEqual(safety.count("停下后还要注意"), 1)
        for block in (safety, card):
            self.assertRegex(block, "胸口疼、喘不上气、晕倒.*先打 120.*再.*家长")
            self.assertIn("叫不醒", block)
            self.assertIn("抽搐", block)
        self.assertIn("不能为了凑时间继续玩", text.split("## 五、游戏清单")[1].split("\n## ")[0])
        self.assertIn("先打 120", text.split("### 8. 孩子生病了")[1].split("### ")[0])

    def test_each_printed_week_has_its_own_emergency_action(self):
        for base, trigger, guard in (
            (CHILD, "突发胸痛、呼吸困难或晕倒，先打 120", "马上喊大人"),
            (TEEN, "突发胸痛、胸闷或喘不上气，马上停下，打 120", "不等家长赶来"),
            (SENIOR, "突发胸痛、胸闷、胸口发紧或喘不上气，马上打 120", "先扶稳，确认有稳固的座位再坐下"),
        ):
            for suffix in ("",) if base == CHILD else ("", STABLE):
                name = base + suffix
                text = product(name)
                for week, page in pages(text):
                    with self.subTest(name=name, week=week):
                        self.assertIn(trigger, page)
                        self.assertIn(guard, page)
                        # 儿童是逐日勾选清单，其余两组使用表格。
                        self.assertLess(page.index(trigger), page.index("第 1 天" if base == CHILD else "\n|"))
                if suffix:
                    self.assertIn(trigger, text.split("## 稳定期说明")[1].split("\n## ")[0])

    def test_teen_recovery_and_chest_are_parallel_requirements(self):
        for name in (TEEN, TEEN + STABLE):
            text = product(name)
            flags = text.split("### 训练中出现这些情况")[1].split("### ")[0]
            self.assertLess(flags.index("打 120"), flags.index("其他非急症"))
            self.assertIn("身边没人就自己打，不等家长赶来", flags)
            self.assertIn("即使后来缓解了，也要告诉家长，去医院检查", flags)
            spec = self.specs[name]
            for block in (spec["recovery"], text.split("### 8. 感冒、发烧还练不练")[1].split("### ")[0]):
                self.assertLess(block.index("马上打 120"), block.index("再等 2 天"))
                self.assertIn("第一次只做一半的量", block)
            qs = {q["id"]: q for q in spec["questions"]}
            for key in ("chest", "illChest"):
                self.assertTrue(qs[key]["notice"].startswith("若现在突发胸痛、胸闷或喘不上气"))
                self.assertIn("同时喊身边的大人", qs[key]["notice"])
                self.assertEqual(qs[key]["symptom"], "chest")
            self.assertNotIn("symptom", qs["postIll"])
            self.assertEqual(spec["recoveryRule"], dict(kind="teen", waitDaysAfterEnergyAndAppetiteReturn=2, firstHalf=True))

    def test_senior_stop_never_offers_walking_with_emergency(self):
        for name in (SENIOR, SENIOR + STABLE):
            text = product(name)
            for title in ("## 安全须知", "### 练之前问自己", "### 训练单：每个动作", "## 附：贴墙卡"):
                with self.subTest(name=name, title=title):
                    section = text.split(title, 1)[1].split("\n## ", 1)[0]
                    if title.startswith("### "):
                        section = section.split("\n### ", 1)[0]
                    self.assertIn("突发胸痛、胸闷、胸口发紧或喘不上气，马上打 120", section)
                    self.assertNotRegex(section, r"胸[痛闷][^。\n]*几分钟")
            self.assertNotIn("只散步或休息", text)
            self.assertNotIn("只在家慢慢走走", text)
            spec = self.specs[name]
            qs = {q["id"]: q for q in spec["questions"]}
            for key in ("sleep", "tired"):
                self.assertNotRegex(qs[key]["notice"], "120|散步|走")
                self.assertFalse(qs[key].get("medical") or qs[key].get("symptom"))
                for chest in ("chest", "glucoseChest"):
                    # 核两种题序的提示素材。合并后的实际展示顺序由配套程序联验。
                    for order in ((key, chest), (chest, key)):
                        prompts = [qs[i]["notice"] for i in order]
                        self.assertNotRegex("".join(prompts), "慢走|走走|散步|几分钟")
                        self.assertTrue(any(t.startswith("若现在突发胸痛、胸闷、胸口发紧或喘不上气，马上打 120")
                                            for t in prompts))
            self.assertIn("不要等吃糖后再看", qs["glucoseChest"]["notice"])
            self.assertIn("先扶稳", qs["dizzy"]["notice"])
            self.assertEqual(spec["recoveryRule"], dict(kind="senior", doctor=True, restartWeek=1))

    def test_sugar_and_emergency_on_each_surface(self):
        signals = {"glucoseChest", "glucoseDizzy", "glucoseSymptoms", "glucoseSpeech"}
        for name in (SENIOR, SENIOR + STABLE):
            text = product(name)
            safety = text.split("### 吃这些药的", 1)[1].split("### ", 1)[0]
            card = text.split("## 附：贴墙卡", 1)[1]
            prompts = {q["id"]: q["notice"] for q in self.specs[name]["questions"] if q["id"] in signals}
            self.assertEqual(set(prompts), signals)
            for key, body in dict(prompts, safety=safety, card=card).items():
                with self.subTest(name=name, surface=key):
                    self.assertIn("意识不清或不能安全吞咽时", body)
                    self.assertIn("不要喂食、喂水", body)
                    self.assertIn("马上打 120", body.split("意识不清或不能安全吞咽时")[1])
                    self.assertIn("只有意识清醒、能安全吞咽时才可以吃糖", body)
                    self.assertNotIn("坐下、吃糖", body)
                    self.assertNotIn("坐下先吃糖", body)
            self.assertIn("突然说话不清，马上打 120", prompts["glucoseSpeech"])
            self.assertIn("嘴角歪、说话不清", card)
            for block in (card, text.split("### 4. 差点摔倒", 1)[1].split("### ", 1)[0]):
                self.assertIn("不要自己起来", block)
                self.assertIn("突然说话不清或一侧没力气，马上打 120", block)
                self.assertIn("能安全行动时再开门、开灯", block)

    def test_chair_placement_and_supervision(self):
        for name in (SENIOR, SENIOR + STABLE):
            text = product(name)
            sheet = text.split("### 训练单：每个动作每周做多少", 1)[1].split("### ", 1)[0]
            balance = text.split("### 平衡 4 个", 1)[1].split("#### 6.", 1)[0]
            for block in (sheet, balance):
                self.assertRegex(block, "6、7 号[^。]*确认[^。]*坐下")
                self.assertIn("8、9 号沿台面走，身后没有椅子，不要直接往后坐", block)
                self.assertIn("当天不再做平衡动作", block)
            for week, page in [(0, sheet), *pages(text)]:
                with self.subTest(name=name, page=week):
                    for phrase in ("医生明确同意独练", "已有相应训练基础", "今天状态稳定", "没有陪护要求",
                                   "否则要有人全程在旁，没人陪就先不练"):
                        self.assertIn(phrase, page)
                    if week:
                        self.assertIn("疼痛或胸闷", page)

    def test_stop_signals_take_priority_over_retry(self):
        for suffix in ("", STABLE):
            senior = product(SENIOR + suffix)
            teen = product(TEEN + suffix)
            self.assertIn("立刻停下，先扶稳，有稳固座位再坐下", senior)
            self.assertNotIn("立刻停下，先坐下", senior)
            elder_steps = senior.split("## 七、动作库", 1)[1].split("家人陪练站哪里", 1)[0]
            for phrase in ("关节尖锐的疼痛", "不再试动作", "10 号上下台阶时膝盖疼",
                           "先扶稳，确认有稳固的座位再坐下", "8、9 号沿台面走，身后没有椅子"):
                self.assertLess(elder_steps.index(phrase), elder_steps.index("缩小幅度再试"))
            teen_steps = teen.split("## 七、动作库", 1)[1].split("### A", 1)[0]
            for phrase in ("突然锐痛、有撕裂感", "不再试动作", "停掉的动作也不能重试"):
                self.assertLess(teen_steps.index(phrase), teen_steps.index("只试 3 次"))
            self.assertIn("不再试动作", teen.split("### 训练中出现这些情况", 1)[1].split("### ", 1)[0])

    def test_senior_distinct_fallbacks(self):
        stable = product(SENIOR + STABLE)
        sheet = stable.split("### 训练单：每个动作每周做多少", 1)[1].split("### ", 1)[0]
        self.assertNotIn("停在上一周的做法", stable)
        for section in [sheet, *dict(pages(stable)).values()]:
            self.assertIn("退回第 3 周那一列", section)
            self.assertIn("加项后才吃力，先退回加项前的做法", section)
            self.assertIn("9 号不做", section)
        start = product(SENIOR)
        self.assertIn("停在上一周的做法", start)
        self.assertIn("握得稳才换 1.5L", dict(pages(start))[4])

    def test_teen_growth_pain_is_not_ordinary_stiffness(self):
        for name in (TEEN, TEEN + STABLE):
            text = product(name)
            safety = text.split("### 长个子阶段要特别注意的几种疼", 1)[1].split("### ", 1)[0]
            sections = [safety]
            if name.endswith(STABLE):
                intro = text.split("### 不舒服、断了几天", 1)[1].split("### ", 1)[0]
                self.assertNotIn("降一级、多拉伸", intro)
                sections.append(intro)
            for section in sections:
                self.assertIn("停掉引起疼的动作，告诉家长", section)
                self.assertIn("先停跳跃组", section)
                self.assertRegex(section, r"一跪就疼[^。]*换不跪的做法，或略过这个动作")
                self.assertRegex(section, r"一侧腰疼总不好[^。]*停掉往后仰的动作，去医院")
            self.assertIn("一跪就疼，就换不跪的做法或者跳过", text)

    def test_teen_weekly_and_monthly_limits(self):
        for name in (TEEN, TEEN + STABLE):
            text = product(name)
            for w, page in pages(text):
                self.assertIn("撞头当天停练", page)
                self.assertIn("天热调整时", page)
                self.assertIn("本周有过疼痛、头晕或胸闷吗", page)
                if name == TEEN:
                    self.assertIn("标准段 ___/3，减量段 ___/2", page)
                    self.assertIn("减量段只勾 A 和合并日", page)
                    self.assertIn("只算一练", page)
                    if w > 1:
                        self.assertIn("减量段每天只数前 3 项，做到 2 项就达标", page)
                else:
                    self.assertNotIn("减量段", page)
            month = text.split("### 月度总结", 1)[1].split("## ", 1)[0]
            self.assertIn("重练周的不适也要算", month)
            if name == TEEN:
                self.assertIn("减量段 ___/8 次（≥6 次成功）", month)
                self.assertIn("降过目标的那一项，在恢复前按每周 ≥4 天填", month)
                self.assertIn("完成 ≥ 10 练，且这一轮没有疼痛、头晕或胸闷", text)
                self.assertIn("有过疼痛、头晕或胸闷就不升级、不加次数", dict(pages(text))[4])
            else:
                self.assertNotIn("减量段", month)

    def test_reduced_weeks_and_progression(self):
        text = product(SENIOR)
        schedule = self.specs[SENIOR]["schedule"]
        self.assertEqual(schedule["reduced"], [1, 4])
        plan = self.plans[SENIOR]
        up, = [r for r in self.rules["nextRound"] if plan["code"] in r["products"]
               and "减量" in r["segments"] and r["result"] == "回标准段"]
        threshold = up["when"][0]["min"]
        self.assertTrue(up["upward"])
        self.assertIn(f"减量段四周完成至少 {threshold} 练，且没有不适，下一段回标准段", text)
        self.assertIn(f"不到 {threshold} 练就再来一段减量段", text)
        self.assertIn("有过疼痛、头晕或胸闷", text.split("## 十三、下一轮的方向", 1)[1])
        self.assertIn("可以继续时也不加量，不进稳定期", text)
        self.assertIn("四周共 8 练", text)
        self.assertIn("标准段 ___/12 次（≥8 次成功）　减量段 ___/8 次（≥6 次成功）", text)
        self.assertIn("摔倒或差点摔倒后，即使没有其他不适、医生已同意继续，也按下面的降级办法走", text)
        self.assertIn("标准段看散步和放松，减量段只看散步", text)
        for w, page in pages(text):
            with self.subTest(week=w):
                strength = [r for r in plan["rows"] if "减量" in r["segments"] and w in r["weeks"] and r["order"] <= 5]
                self.assertEqual([(r["order"], r["sets"]) for r in strength], [(n, 1) for n in range(1, 6)])
                self.assertIn("标准段 ___/3，减量段 ___/2", page)
                self.assertIn("减量段　☐ 周一 ______　☐ 周四", page)
                self.assertNotIn("目标 3 次", page)
                if w > 1:
                    self.assertIn("减量段只数前 3 项，2/3 达标", page)
                for phrase in ("周一、周四各练一次", "力量每个动作 1 组，平衡按当周做", "每天只考核前 3 项", "放松照做、不考核"):
                    self.assertIn(phrase, page)
        stable = product(SENIOR + STABLE)
        self.assertNotIn("减量段只数前 3 项", stable)
        self.assertNotIn("选做 1 个（第 3 周起", stable)
        self.assertIn("仅限已按《稳定期说明》获医生同意并加了这一项的人", stable)
        for title in ("### 谁用这一份", "### 加一项"):
            self.assertIn("没有疼痛或胸闷", stable.split(title, 1)[1].split("### ", 1)[0])

    def test_teen_trial_is_not_a_universal_ten_rep_set(self):
        for name in (TEEN, TEEN + STABLE):
            prep = product(name).split("## 〇、", 1)[1].split("## ", 1)[0]
            self.assertNotIn("这 10 次算第 1 组", prep)
            self.assertIn("第 1 组按这个动作自己的次数做", prep)
            self.assertIn("左右都做完才算一组", prep)
            self.assertIn("派克静撑按时间做", prep)
            for move, start in (("squat", "徒手"), ("a13-pike-high", "高位")):
                ladder = self.plans[name]["ladders"][move]
                self.assertEqual([x["name"] for x in ladder if x["start"]], [start])
                self.assertIn("先从" + start, prep)
            if name.endswith(STABLE):
                self.assertIn("中断满四周", prep)
                self.assertIn("沿用上一轮的难度级和次数", prep)

    def test_teen_level_rules_on_weekly_sheets(self):
        for name in (TEEN, TEEN + STABLE):
            text = product(name)
            table = text.split("### 4 周递进", 1)[1].split("## ", 1)[0]
            weekly = dict(pages(text))
            if name == TEEN:
                self.assertIn("第 2 周还可以上下调一级", table)
                self.assertIn("找到起始难度级", weekly[1])
                self.assertNotIn("上一周期", weekly[4])
                continue
            for block in (table, weekly[1], weekly[2]):
                self.assertNotIn("上下调一级", block)
                self.assertNotIn("起始难度级", block)
                self.assertIn("沿用上一轮的难度级和次数", block)
                self.assertIn("每轮头两周只能往下降", block)
                self.assertRegex(block, "只有中断满四周[^。]*复筛[^。]*回来后的头两周重新找级")
            for block in (table, weekly[4]):
                self.assertIn("上一周期习惯未达标的，本周期第 1 轮不升级", block)
                self.assertIn("疼痛、头晕或胸闷", block)
                self.assertIn("暂停升级和加次数", block)
                self.assertIn("第七章升级条件", block)

    def test_teen_set_exceptions_on_weekly_sheets(self):
        for name in (TEEN, TEEN + STABLE):
            text = product(name)
            table = text.split("### 4 周递进", 1)[1].split("## ", 1)[0]
            rows = self.plans[name]["rows"]
            for week, page in pages(text):
                with self.subTest(name=name, week=week):
                    line = table.split(f"| 第 {week} 周 |", 1)[1].splitlines()[0]
                    if week == 1:
                        for block in (line, page):
                            self.assertIn("2 组", block)
                            self.assertIn("只练", block)
                        continue
                    exceptions = {(r["day"], r["moves"][0]) for r in rows
                                  if week in r["weeks"] and r["sets"] == 2}
                    expected = {("B", "wall-angel"), ("C", "ytw")}
                    if name == TEEN:
                        expected.add(("B+C", "ytw"))
                    self.assertEqual(exceptions, expected)
                    for block in (line, page):
                        self.assertIn("通常 3 组，B 日墙面天使、C 日俯卧 YTW 各 2 组", block)
                        if week == 4:
                            self.assertRegex(block, "选做窄距俯卧撑[^。]*2 组，替换平板肩点")
                        else:
                            self.assertNotIn("窄距俯卧撑", block)

    def test_child_weekly_reminders(self):
        text = product("6-12岁-户外与游戏版（家长版）")
        for week, page in pages(text):
            with self.subTest(week=week):
                self.assertIn("通常每周 5 天", page)
                self.assertIn("降到 16 天的那一条每周 4 天", page)
                self.assertNotIn("哪一条这周不到 5 天", page)
