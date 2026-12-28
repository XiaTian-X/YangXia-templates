"""规则发布、旧题和逐章失效的独立反例。审核样例只写到临时目录。"""
import copy
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import equipment
import external_moves
import intake
import lesson_catalog
import exercises
import plans
import readiness
import redlines
import section_review as review
import stretches
import week_guides


def read(file):
    return (ROOT / "dist" / file).read_text(encoding="utf-8")


def product(name):
    return read(name + ".md")


M = json.loads(read("manifest.json"))
FORM = M["intake"]
PLANS = json.loads(read("data/plans.json"))["products"]
RULES = json.loads(read("data/rules.json"))
READY = RULES["readiness"]
SPECS = READY["byProduct"]
BW = "18-39岁-纯徒手版"
GYM = "40-64岁-健身房版"
TEEN = "13-17岁-纯徒手版"
OLDER = "65岁以上-椅子辅助版"


class LessonCatalog(unittest.TestCase):
    def test_scope_keys_and_each_printed_week(self):
        names = {"A": "腿臀训练", "B": "胸肩与核心", "C": "背部与手臂", "D": "全身循环", "B+C": "上肢推拉合练"}
        selected = {f"{age}岁-{venue}版{suffix}" for age in ("18-39", "40-64")
                    for venue in ("居家", "纯徒手") for suffix in ("", "（稳定期）")}
        self.assertEqual(selected, {name for name, p in PLANS.items() if "lessonCatalog" in p})
        for name in selected:
            with self.subTest(name=name):
                text, plan = product(name), PLANS[name]
                initial = plan["phase"] == "起始"
                days = {"标准": list("ABCD"), "减量": ["A", "B+C", "D"]} if initial else {"稳定": list("ABCD")}
                self.assertEqual(days, {k: v["days"] for k, v in plan["segments"].items()})
                self.assertEqual(plan["lessonCatalog"], {
                    k: dict(title=names[k], category="综合" if k == "D" else "力量", kind="主课")
                    for k in set().union(*days.values())})
                self.assertEqual(SPECS[name]["schedule"]["adjacent"], [["A", "B"]])
                self.assertNotIn("B+C", SPECS[name]["warmups"])
                self.assertNotIn("B+C", SPECS[name]["stretches"])
                self.assertNotRegex(text, r"[ABCD] 日|B\+C|^### [ABCD] ·")
                self.assertEqual("上肢推拉合练" in text, initial)
                pages = lesson_catalog.section(text, "## 十、每周打卡").split("### 第 ")[1:]
                self.assertEqual(len(pages), 4)
                for i, page in enumerate(pages, 1):
                    self.assertTrue(page.startswith(f"{i} 周｜"))
                    checklist = [line for line in page.splitlines() if line.startswith("- [ ] ") and "完成日" in line]
                    self.assertEqual([line[6:].split("（")[0].split("　")[0] for line in checklist],
                                     [names[k] for k in "ABCD"])
                    self.assertIn("骑车" if i > 2 and plan["venue"] == "home" else
                                  "单车" if plan["venue"] == "home" else "有氧", checklist[-1])
                    if initial:
                        self.assertIn("标准段 4 次，减量段 3 次", page)
                        self.assertIn("合为“上肢推拉合练”，只记一练", page)

    def test_printed_totals_and_exceptions_by_phase(self):
        for name, (_, venue, phase) in lesson_catalog.PRODUCTS.items():
            text = product(name)
            checkin = lesson_catalog.section(text, "## 十、每周打卡")
            weeks, monthly = checkin.split("### 月度总结")
            log = lesson_catalog.section(text, "## 十一、记录表").split("### 四周汇总")[1]
            for week, page in enumerate(weeks.split("### 第 ")[1:], 1):
                with self.subTest(name=name, week=week):
                    daily = page.split("**② 每日打卡")[1].split("**③ 本周专项任务")[0]
                    review = page.split("**④ 周复盘")[1]
                    self.assertIn("打卡达标 ___/7 天　｜　散步 ___/7 天　｜　冥想 ___/7 天", review)
                    if phase == "起始":
                        self.assertIn("三餐、散步、睡觉、冥想", daily)
                        self.assertIn("每天改填 ___/4，考核 4 项，做到 3 项算达标", daily)
                        self.assertIn("训练（只填适用段）　标准段 ___/4　减量段 ___/3", review)
                        self.assertNotIn("4 次训练都做", page)
                    else:
                        self.assertNotIn("减量段", page)
                        self.assertIn("训练 ___/4", review)
                    if week in (3, 4):
                        self.assertNotIn("所有动作下放", page)
                        self.assertIn("“全身循环”的循环部分照常速", page)
                        self.assertIn("符合下方条件才做间歇", page)
                        self.assertIn("本轮第 2 周稳态 20 分钟做完能说完整句子、第二天不觉得累", page)
                        self.assertIn("有高血压或 BMI 37.5 以上的还须先得到医生同意", page)
                        self.assertIn("条件不满足就继续稳态 20 分钟", page)
                    if week == 4:
                        activity = "单车" if venue == "home" else ""
                        self.assertIn(f"符合条件才把{activity}间歇加到 8 轮，否则继续稳态 20 分钟", page)
            with self.subTest(name=name):
                self.assertIn("___/16（**≥12 为达标**，≥14 加分）", monthly)
                self.assertIn("每日打卡达标天数（按当周口径） | ___/28", monthly)
                for habit in ("散步", "冥想"):
                    self.assertIn(f"{habit}达标周数（≥5 天） | ___/4", monthly)
                    self.assertIn(f"| {habit}天数 |" + " __/7 |" * 4, log)
                if phase == "起始":
                    self.assertIn("减量段 ___/12（按第十四章判断）", monthly)
                    self.assertIn("只填适用段的一行", log)
                    for segment, data in PLANS[name]["segments"].items():
                        self.assertIn(f"| {segment}段训练完成 |" + f" __/{len(data['days'])} |" * 4, log)
                else:
                    self.assertNotIn("减量段", monthly + log)
                    self.assertIn("| 训练完成 |" + " __/4 |" * 4, log)

    def test_wrong_product_phase_or_segment_is_rejected(self):
        for name in (GYM, TEEN, BW + "（稳定期）", "未登记成品"):
            with self.subTest(name=name), self.assertRaises(build.BuildError):
                lesson_catalog.for_plan(name, PLANS[BW])
        changed = copy.deepcopy(PLANS[BW])
        changed["segments"]["减量"]["days"].append("B")
        with self.assertRaises(build.BuildError):
            lesson_catalog.for_plan(BW, changed)
        stable = next(p for p in build.load_products() if p["文件名"] == BW + "（稳定期）")
        with self.assertRaises(build.BuildError):
            lesson_catalog.render("{{课名:B+C}}", stable)

    def test_missing_ambiguous_and_wrongly_scoped_titles(self):
        text = product(BW)
        for before, after in [
                ("### 腿臀训练", "### 腿臀训练加练"),
                ("### 背部与手臂", "### 背部与手臂\n\n### 背部与手臂"),
                ("## 七、动作库", "## 七、动作库（误）"),
                ("| **胸肩与核心** | 全做", "| **腿臀训练** | 全做")]:
            with self.subTest(change=before):
                self.assertIn(before, text)
                with self.assertRaises(build.BuildError):
                    plans.derive_adult(text.replace(before, after), exercises.load(), exercises.group_titles(), BW)
        for before, after in [("先有氧后循环", "先骑车后循环"), ("| 综合 |", "| 力量 |"),
                              ("| 胸肩与核心 | 肩绕环", "| 胸肩与核心加练 | 肩绕环")]:
            with self.subTest(change=before):
                self.assertIn(before, text)
                with self.assertRaises(build.BuildError):
                    week_guides.add(copy.deepcopy(SPECS[BW]), PLANS[BW], text.replace(before, after))
        for day in ("腿臀训练", "胸肩与核心", "背部与手臂", "全身循环"):
            bad = text.replace(f"#### {day}课后拉伸", "#### 课后拉伸")
            with self.subTest(day=day), self.assertRaises(build.BuildError):
                stretches.data(bad, "a18", "bw")

    def test_titles_do_not_change_nonpilot_figures(self):
        for name in (BW, "40-64岁-居家版"):
            for image in re.findall(r"\(img/([a-z0-9-]+\.svg)\)", product(name)):
                self.assertNotRegex(read("img/" + image), r"[ABCD] 日|A、B、C 日")
        self.assertIn("(img/st-a.svg)", product(GYM))
        self.assertIn("A 日拉伸", read("img/st-a.svg"))


class AdultActivityReview(unittest.TestCase):
    """只核对可供阅读的成品依据。读卡、试听、本人确认和同步均由配套程序另验。"""

    home = "18-39岁-居家版"

    def test_five_cards_identify_the_stretched_side_and_release(self):
        # 每张卡按动作名查。尤其是仰卧 4 字，抱住的是左腿，被拉的是右臀。
        cues = {
            "股四头肌": ("站立扶墙", "手抓同侧脚踝", "大腿前侧", "松手放下脚"),
            "腘绳肌": ("坐地，一腿伸直一腿屈膝", "从髋部折叠前倾", "大腿后侧", "坐直"),
            "臀肌 · 仰卧 4 字": ("右脚踝搭在左膝上", "双手抱住左大腿后侧", "右侧臀部深处", "松开"),
            "髋屈肌 · 跪姿弓步": ("单膝跪地", "后侧臀部用力收紧", "后腿的大腿根前侧", "髋退回来"),
            "小腿 · 弓步压墙": ("双手扶墙", "一腿后撤伸直，脚跟压住地面", "后腿小腿肚", "身体回正"),
        }
        rest = SPECS[self.home]["stretches"]["rest"]
        source = stretches.data(product(self.home), "a18", "home")["rest"]
        self.assertEqual(rest, source)
        for name, (pose, side, area, release) in cues.items():
            with self.subTest(card=name):
                card, = [row for row in rest["steps"] if row["name"] == name]
                self.assertIs(card["perSide"], True)
                self.assertIn(pose, card["text"])
                self.assertIn(side, card["text"])
                self.assertIn("感觉在" + area, card["text"])
                self.assertEqual(card["breathing"].split("→")[-1].strip(), "吸气，" + release)
                if name == "臀肌 · 仰卧 4 字":
                    self.assertEqual(card["sideLabel"], "先照文字做，再把左右对调。")
        notes = "".join(rest["notes"])
        for text in ("两边各做一次", "有明显拉扯感但不疼", "不弹震、不憋气",
                     "跪着膝盖还是疼，就换站姿版", "髋屈肌改成站姿弓步"):
            self.assertIn(text, notes)

    def test_reading_five_examples_does_not_replace_the_full_recovery(self):
        # 课后和非训练日取自同一动作表，保持时间与收尾不同。按名称核对，不只比总秒数。
        seq = SPECS[self.home]["stretches"]
        steps = seq["rest"]["steps"]
        legs = seq["A"]["steps"][:-1]
        back = seq["C"]["steps"][:-1]
        self.assertEqual([s["name"] for s in legs + back], [s["name"] for s in steps[:-1]])
        for after, rest in zip(legs + back, steps[:-1]):
            with self.subTest(card=rest["name"]):
                self.assertEqual(rest["text"], after["text"])
                self.assertEqual(rest["perSide"], after["perSide"])
                self.assertEqual(rest["breathing"], after["breathing"].replace("停住 20–30 秒", "停住 30 秒"))
        end = steps[-1]
        self.assertEqual((end["name"], end["perSide"], end["seconds"]), ("猫牛式和婴儿式", False, 240))
        self.assertIn("两项合计 4 分钟，自行换项", end["text"])
        names = {s["name"] for s in legs}
        for key, expected in (("A", 200), ("B", 0), ("C", 0), ("D", 120), ("rest", 300)):
            with self.subTest(sequence=key):
                total = sum(s["seconds"] * (2 if s["perSide"] else 1)
                            for s in seq[key]["steps"] if s["name"] in names)
                self.assertEqual(total, expected)

    def test_week_two_morning_and_evening_match_the_printed_page(self):
        text = product(self.home).replace("**", "")
        relaxation = lesson_catalog.section(text, "## 三、冥想与精神放松")
        pages = lesson_catalog.section(text, "## 十、每周打卡").split("### 第 ")[1:]
        week2, = [p for p in pages if p.startswith("2 周｜")]
        week4, = [p for p in pages if p.startswith("4 周｜")]
        times = "睡前 8 分钟 + 晨间 3 分钟"
        self.assertIn(f"| 第 2 周 | {times} |", relaxation)
        self.assertIn(f"| 冥想 | {times} |", week2)
        self.assertIn("加上晨间 3 分钟呼吸，至少 5 天", week2)
        self.assertIn("至少 4 天做到午餐、晚餐后两次散步", week2)
        self.assertIn("睡前换成身体扫描 10 分钟", week4)
        self.assertIn("如果每次做完更紧张、更难入睡，就停掉", relaxation)
        self.assertIn("换成正念散步或睡前三行日记", relaxation)

    def test_breathing_is_conditional_and_late_return_keeps_the_rest_day_limits(self):
        for name, spec in SPECS.items():
            if spec["age"] not in ("a18", "a40"):
                continue
            with self.subTest(name=name):
                breath, = [o for o in spec["relax"] if o["id"] == "breathe"]
                self.assertEqual((breath["seconds"], breath["inhaleSeconds"], breath["exhaleSeconds"]),
                                 (300, 4, 6))
                self.assertIn("不屏息", breath["text"])
                self.assertNotIn("week3Seconds", breath)
                questions = {q["id"]: q for q in spec["questions"]}
                triggers = {k for k, q in questions.items() if "breathe" in q.get("relax", [])}
                if spec["venue"] == "gym":
                    self.assertEqual(triggers, {"tired", "reluctant", "time"})
                else:
                    self.assertEqual(triggers, {"tired", "reluctant"})
                    self.assertEqual(questions["late"]["outcome"], "按非训练日过")
                    self.assertCountEqual(questions["late"]["relax"], ["walk", "stretch"])

    def test_meal_slots_and_habit_days_have_distinct_meanings(self):
        for name, plan in PLANS.items():
            if "lessonCatalog" not in plan:
                continue
            with self.subTest(name=name):
                text = product(name).replace("**", "")
                habits = lesson_catalog.section(text, "## 四、每日 7 项核心习惯")
                relaxation = lesson_catalog.section(text, "## 三、冥想与精神放松")
                self.assertIn("餐后散步 | 至少完成晚餐后那一次", habits)
                self.assertIn("冥想 | 按当周的时长要求，睡前那次最重要", habits)
                self.assertIn("正念散步：晚餐后那次散步，不听播客、不看手机", relaxation)
                self.assertIn("散步和冥想一次做完", relaxation)
                home = plan["venue"] == "home"
                other = "慢骑" if home else "慢走"
                self.assertIn(f"训练日＝完成训练；非训练日＝完成主动恢复（拉伸 / 正念散步 / {other}）", habits)
                schedule = SPECS[name]["schedule"]
                groups = [{"walk", "mindful"}, {"stretch", "ride"}] if home else [{"walk", "mindful", "slow"}]
                self.assertCountEqual([set(g) for g in schedule["exclusiveGroups"]], groups)
                self.assertCountEqual(schedule["recoveries"], ["lunch", "walk", "mindful", "stretch",
                                                             "ride" if home else "slow"])
                self.assertCountEqual(schedule["onTrainingDays"], ["lunch", "walk", "mindful"])

    def test_activity_and_recovery_never_advance_training(self):
        for kind in ("activity", "rest"):
            for key in ("training", "advance", "increase", "breaksGap", "rotation", "mastery"):
                with self.subTest(kind=kind, key=key):
                    self.assertIs(READY["counts"][kind][key], False)

    def test_unapproved_lessons_rejected_in_catalog_and_training_rows(self):
        # 给旧目录直接附加任一新课，或只给训练单塞入未登记日，都应被现有生成器拒绝。
        for title in ("下肢灵活性", "稳态步行"):
            with self.subTest(title=title):
                tables = build.md_tables(lesson_catalog.PATH)
                tables[0][1].append({"训练日键": "E", "课名": title, "类别": "力量", "归属": "主课"})
                with patch.object(lesson_catalog, "md_tables", return_value=tables), self.assertRaisesRegex(
                        build.BuildError, "训练日键缺失、多余或课名重复"):
                    lesson_catalog.load()
        plan = copy.deepcopy(PLANS[self.home])
        plan["rows"][0]["day"] = "E"
        with self.assertRaises(build.BuildError):
            lesson_catalog.for_plan(self.home, plan)


class Adaptation(unittest.TestCase):
    def test_senior_stand_and_companion(self):
        senior = next(x for x in FORM["screening"] if x["age"] == "a65")
        for name, p in PLANS.items():
            if p["age"] != "a65":
                continue
            self.assertIn(SPECS[name]["companionQuestion"], senior["items"])
            for row in p["rows"]:
                for week, text in row.get("balance", {}).items():
                    first = p["phase"] != "稳定" and int(week) <= 2
                    alone = row["condition"] and row["condition"]["value"]
                    count = 3 if first or (alone and row["order"] == 6) else 2
                    self.assertIn(f"{count} 次", text)
                    if alone and row["order"] == 8:
                        self.assertIn("两只手扶", text)
                        self.assertNotIn("一根手指", text)
            rows = [r for r in p["rows"] if "a65-01-sit-to-stand" in r["moves"]]
            self.assertTrue(rows)
            for r in rows:
                self.assertTrue(r["manualStand"])
                self.assertFalse(r["export"]["ok"])
                self.assertIn("站直后照常换一口气", r["breathing"])

    def test_source_week_and_explicit_cardio(self):
        for name, p in PLANS.items():
            if p["phase"] == "稳定":
                expected = [4] * 12 if p["venue"] in ("gym", "chair") else [1, 2, 3, 4] * 3
                self.assertEqual(p["sourceWeeks"], expected, name)
            if p["age"] in ("a18", "a40"):
                rows = [r for r in p["rows"] if r.get("cardio")]
                self.assertEqual({r["day"] for r in rows}, set("ABCD" if p["venue"] == "gym" else "D"), name)
                self.assertTrue(all(not r["export"]["ok"] and "间歇" not in r["export"]["reason"] for r in rows))
        stage = next(x for x in FORM["stages"] if x["age"] == "a65")
        self.assertEqual(stage["wakeTargetLimit"], "06:00")
        self.assertIn("22:40", stage["bedtimeNote"])

    def test_screening_appends_and_rejects_old_question_swap(self):
        for s in FORM["screening"]:
            before = dict(a06=9, a13=9, a18=8, a40=8).get(s["age"])
            self.assertEqual(s.get("legacyCount"), before)
            if before:
                self.assertEqual(len(s["items"]), 12)
        for stage in FORM["stages"]:
            if stage.get("age") in ("a06", "a13"):
                self.assertIn("更早", stage["bedtimeNote"])
                self.assertEqual("住校" in stage["bedtimeNote"], stage["age"] == "a13")
        old = intake.extract_items

        def changed(text, heading):
            items = old(text, heading)
            return items[1:2] + items[:1] + items[2:]

        with patch.object(intake, "extract_items", changed), self.assertRaisesRegex(build.BuildError, "旧题"):
            intake.with_screening_items(copy.deepcopy(FORM), product)

    def test_coverage_and_safety(self):
        self.assertEqual(set(SPECS), set(PLANS))
        self.assertEqual(len(SPECS), 16)
        for name, spec in SPECS.items():
            text = product(name)
            for x in [spec, *spec["questions"], *spec["variants"], *spec["relax"]]:
                self.assertTrue(x["evidence"] and all(q in text for q in x["evidence"]))
            qs = {q["id"]: q for q in spec["questions"]}
            for key, symptom in dict(calf="pain", pain="pain", dizzy="dizzy", chest="chest").items():
                self.assertEqual(qs[key]["symptom"], symptom)
                self.assertEqual(qs[key]["outcome"], "今天不练")
            self.assertEqual(qs["ill"]["outcome"], "生病停练")
            self.assertEqual(qs["ill"]["recovery"], spec["recoveryRule"]["kind"])
            self.assertNotIn("fall", qs)
            if spec["age"] == "a65":
                self.assertEqual(spec["moveRule"], "none")
                self.assertFalse(spec["relax"] or spec["variants"])
                self.assertEqual(spec["recoveryRule"], dict(kind="senior", doctor=True, restartWeek=1))
                self.assertNotIn("symptom", qs["sleep"])
                self.assertTrue({"sleep", "pressure", "glucose"} <= qs.keys())
            else:
                self.assertNotIn("symptom", qs["postIll"])
                self.assertTrue(spec["recoveryRule"]["firstHalf"])

    def test_stop_collects_independent_obligations(self):
        for spec in SPECS.values():
            q = {x["id"]: x for x in spec["questions"]}
            for key in ("calf", "chest", "painMedical", "dizzyMedical", "otherMedical"):
                self.assertIs(q[key]["medical"], True)
                self.assertEqual(q[key]["outcome"], "今天不练")
            self.assertNotIn("symptom", q["otherMedical"])
            if spec["age"] == "a65":
                self.assertEqual(q["ill"]["recovery"], "senior")
                self.assertTrue(q["ill"]["medical"])
                for key in ("glucose", "glucoseSymptoms", "glucoseDizzy", "glucoseChest", "glucoseSpeech"):
                    self.assertIn("胰岛素", q[key]["text"])
                    self.assertEqual(q[key]["outcome"], "今天不练")
                self.assertIn("还没吃饭", q["glucose"]["text"])
                self.assertNotIn("吃糖", q["glucose"]["notice"])
                for key in ("glucose", "glucoseSymptoms", "glucoseSpeech"):
                    self.assertNotIn("symptom", q[key])
                self.assertEqual(q["glucoseDizzy"]["symptom"], "dizzy")
                self.assertEqual(q["glucoseChest"]["symptom"], "chest")
                self.assertTrue(q["glucoseSpeech"]["medical"])
                self.assertIn("120", q["glucoseSpeech"]["notice"])
            else:
                expected = "teen" if spec["age"] == "a13" else "adult"
                for key in ("postIll", "illChest"):
                    self.assertTrue(q[key]["medical"])
                    self.assertEqual(q[key]["recovery"], expected)
                self.assertEqual(q["illChest"]["symptom"], "chest")
                if expected == "adult":
                    self.assertIn("咳嗽到胸口发闷", q["illChest"]["text"])
                self.assertNotIn("胸口发闷", q["ill"]["text"])

    def test_reject_delayed_or_unsupported_adult_emergency_notice(self):
        for key, column, bad in (
            ("chest", "提示", "胸痛、胸闷坐下休息几分钟仍不缓解，马上打 120。"),
            ("illChest", "提示", "完全停练，去看医生。"),
            ("illChest", "依据", "咳嗽到胸口发闷"),
            ("chest", "提示", "先等几分钟。{original}"),
            (None, "恢复", "病好再练。"),
        ):
            tables = build.md_tables(readiness.PATH)
            row = next(r for _, rows in tables for r in rows
                       if r["范围"] == "成人" and r.get("编号") == key and column in r)
            row[column] = bad.format(original=row[column])
            with self.subTest(key=key, column=column, bad=bad), self.assertRaisesRegex(build.BuildError, "急救"):
                readiness.product_spec(BW, PLANS[BW], product(BW), tables, build.load_params(), redlines.load())

    def test_reject_unsafe_teen_or_senior_emergency_instructions(self):
        for name, key, column, bad, reason in (
            (TEEN, "chest", "提示", "先等家长。{original}", "急救"),
            (TEEN, "illChest", "依据", "病好后一运动就胸闷、心慌", "依据"),
            (TEEN, None, "恢复", "先等 2 天。{original}", "恢复提示"),
            (OLDER, "chest", "提示", "坐下休息几分钟仍不缓解，马上打 120。", "急救"),
            (OLDER, "glucoseChest", "提示", "先吃糖。{original}", "急救"),
            (OLDER, "glucoseSpeech", "提示", "先等家人。{original}", "急救"),
            (OLDER, "glucoseSymptoms", "提示", "站着时先扶稳，确认有稳固的座位再坐下。可以吃糖。", "口服条件"),
            (OLDER, "dizzy", "提示", "马上坐下。", "落座"),
            (OLDER, "sleep", "提示", "今天不练，慢慢走走。", "走动"),
            (OLDER, "tired", "提示", "今天不练，只散步或休息。", "走动"),
        ):
            tables = build.md_tables(readiness.PATH)
            scope = "青少年" if name == TEEN else "老年"
            row, = (r for _, rows in tables for r in rows
                    if r["范围"] == scope and r.get("编号") == key and column in r)
            row[column] = bad.format(original=row[column])
            with self.subTest(name=name, key=key, column=column), self.assertRaisesRegex(build.BuildError, reason):
                readiness.product_spec(name, PLANS[name], product(name), tables, build.load_params(), redlines.load())

    def test_reject_delayed_rescue_in_body_and_wall_card(self):
        import check
        for name, age, heading, old in (
            ("6-12岁-户外与游戏版（家长版）", "a06", "## 给家长的安全须知", "胸口疼休息几分钟不缓解"),
            (TEEN, "a13", "## 安全须知", "胸痛、胸闷休息几分钟不缓解"),
            (OLDER, "a65", "## 安全须知", "胸口发紧，坐下休息几分钟仍不缓解"),
            (OLDER, "a65", "## 附：贴墙卡", "胸痛、胸闷或胸口发紧，坐下几分钟不缓解"),
        ):
            with self.subTest(name=name, heading=heading), patch.object(check, "ERR", []):
                text = product(name)
                check.check_required(name, age, text)
                self.assertFalse(check.ERR)
                check.check_required(name, age, text.replace(heading, heading + "\n\n" + old + "，马上打 120。\n", 1))
                self.assertTrue(any("胸部急症" in msg for msg in check.ERR))

    def test_reject_missing_parallel_obligation(self):
        for flags in ("chest adult", "adult medical", "chest medical", "chest teen medical", "chest adult medical pain"):
            tables = build.md_tables(readiness.PATH)
            row = next(r for r in tables[0][1] if r["范围"] == "成人" and r["编号"] == "illChest")
            row["标记"] = flags
            with self.subTest(flags=flags), self.assertRaises(build.BuildError):
                readiness.product_spec(BW, PLANS[BW], product(BW), tables, build.load_params(), redlines.load())

    def test_lookup_keeps_later_levels_and_step_limits(self):
        def find(name, key):
            selected = [m for m in RULES["externalMoves"] if m.get("moveId") == key and name in m["products"]]
            self.assertEqual(len(selected), 1)
            m = selected[0]
            loc = next(x for x in m["locations"] if x["product"] == name)
            self.assertIn(loc["requirement"], m["reason"])
            return m, loc

        for suffix in ("", "（稳定期）"):
            for age, earliest in (("18-39", 2), ("40-64", 3)):
                for venue in ("居家", "纯徒手"):
                    name = age + "岁-" + venue + "版" + suffix
                    _, bss = find(name, "bss")
                    self.assertEqual((bss["day"], bss["order"], bss["level"], bss["minRound"]), ("A", 2, 3, earliest))
                    _, stool = find(name, "split-squat-stool")
                    self.assertEqual(stool.get("minRound"), None if earliest == 2 else 2)
            step, loc = find(OLDER + suffix, "a65-10-step")
            self.assertIn("上下台阶", step["aliases"])
            self.assertEqual((loc["order"], loc["kind"]), (10, "addOn" if suffix else "optional"))
            self.assertIn(loc["requiresEachTime"], step["reason"])
            self.assertIn("膝盖疼、没有扶手也不做", step["reason"])
            if suffix:
                self.assertIn("医生须同意加这一项", loc["requirement"])
                self.assertIn("每轮最多加一项", loc["requirement"])

    def test_school_and_alternatives(self):
        teen = SPECS[TEEN]
        self.assertIn("不做 A 日", teen["school"]["beforeTest"])
        self.assertIn("不要连着两天", teen["school"]["highSchool"])
        self.assertEqual(teen["recoveryRule"]["waitDaysAfterEnergyAndAppetiteReturn"], 2)
        versions = {v["id"]: v for v in teen["variants"]}
        self.assertEqual(versions["pe"]["moves"], ["squat", "split-squat"])
        self.assertEqual(versions["short"]["take"], 3)
        self.assertEqual(versions["lower"]["setsLess"], 1)
        self.assertEqual(SPECS[BW]["recoveryRule"]["waitHoursAfterFever"], 48)
        self.assertEqual({v["id"] for v in SPECS[GYM]["variants"]},
                         {"swap-smith", "swap-leg", "swap-row", "swap-press", "swap-flat", "swap-cable"})
        self.assertIn("周末集中", SPECS[GYM]["moveDay"])
        self.assertNotIn("late", [q["id"] for q in SPECS[GYM]["questions"]])
        for name, spec in SPECS.items():
            for v in spec["variants"]:
                if v["id"] == "grip":
                    self.assertIn("纯徒手", name)
                    self.assertEqual((v["day"], v["order"], v["move"], v["reps"]), ("D", 3, "superman", 15))
                    self.assertEqual(v["breathing"], "呼气，抬起约 1 秒 → 吸气，放下约 1 秒。")
                    self.assertTrue(any(v["breathing"] in line for line in v["evidence"]))
        self.assertFalse(READY["counts"]["minimum-squat"]["advance"])
        self.assertTrue(READY["counts"]["short"]["advance"])
        for key in ("minimum-squat", "short"):
            self.assertTrue(READY["counts"][key]["training"])
            self.assertTrue(READY["counts"][key]["breaksGap"])
            self.assertFalse(READY["counts"][key]["increase"])
        self.assertFalse(any(READY["counts"]["activity"].values()))
        for r in PLANS[BW]["rows"]:
            if r["day"] != "B+C":
                continue
            easier = r["order"] == 3 and r["moves"] == ["pushup"]
            self.assertEqual(r["export"]["ok"], not easier and r["moves"] != ["ytw"])
            if easier:
                self.assertIn("多做 1 组俯卧撑", r["export"]["reason"])

    def test_reject_rule_damage(self):
        for name, mode in [(OLDER, "missing"), (OLDER, "redline"), (TEEN, "quote"), (TEEN, "wrong"), (TEEN, "dose"),
                           (TEEN, "timer"), (BW, "allow"), (BW, "grip")]:
            with self.subTest(mode=mode), self.assertRaises(build.BuildError):
                tables = build.md_tables(readiness.PATH)
                questions, variants, relax = [t[1] for t in tables[:3]]
                plan = copy.deepcopy(PLANS[name])
                if mode == "missing":
                    questions.remove(next(q for q in questions if q["编号"] == "pressure"))
                elif mode == "redline":
                    questions[0]["提示"] = "闭眼"
                elif mode == "quote":
                    questions[0]["依据"] = "这行不在成品里"
                elif mode == "wrong":
                    questions[0]["依据"] = "考试周练 2 次"
                elif mode == "dose":
                    variants[-1]["派生参数"] = '{"levelsDown":0,"setsLess":1}'
                elif mode == "timer":
                    relax[-1]["秒"] = "1"
                elif mode == "allow":
                    questions[0]["结论"] = "照常"
                else:
                    next(r for r in plan["rows"] if r["day"] == "D" and r["block"] == "circuit"
                         and r["order"] == 3)["breathing"] = "换成别的节奏"
                readiness.product_spec(name, plan, product(name), tables, build.load_params(), redlines.load())

    def test_lookup_rejects_wrong_product_or_status(self):
        import exercises
        for field, value in [("原文定位", "不存在的说明"), ("家族", "a65·chair"), ("状态", "已入库")]:
            with self.subTest(field=field):
                tables = build.md_tables(external_moves.PATH)
                tables[0][1][0][field] = value
                with patch.object(external_moves, "md_tables", return_value=tables), self.assertRaises(build.BuildError):
                    external_moves.data(PLANS, exercises.load(), product)

    def test_lookup_never_creates_a_prescription(self):
        moves = RULES["externalMoves"]
        self.assertFalse(any("hint" in m for m in moves))
        bar = next(m for m in moves if m["name"] == "高单杠")
        self.assertEqual(bar["status"], "候选")
        self.assertIn("引体向上", bar["aliases"])
        self.assertIn(BW, bar["products"])
        self.assertNotIn(TEEN, bar["products"])
        self.assertNotIn("moveId", bar)
        self.assertTrue(any(x["name"] == "鸟狗式" and x["status"] == "候选" for x in moves))
        self.assertTrue(any(x["status"] == "不收" and OLDER in x["products"] for x in moves))
        for x in moves:
            if x["status"] == "已入库":
                self.assertIn(x["moveId"], {m["id"] for m in M["exercises"]})
                for pos in x["locations"]:
                    self.assertIn((pos["day"], pos["order"]), external_moves.rows_for(PLANS[pos["product"]], x["moveId"]))


class Expansion(unittest.TestCase):
    def test_gym_reduced_rotation_only_publishes_three_days_per_week(self):
        for name, p in PLANS.items():
            if p["venue"] != "gym" or p["phase"] != "起始":
                continue
            segment = p["segments"]["减量"]
            self.assertEqual(segment["days"], list("ABCD"))
            self.assertEqual(segment["daysByWeek"], {str(i): list(days) for i, days in
                             enumerate(("ABC", "DAB", "CDA", "BCD"), 1)})
            for key, days in segment["daysByWeek"].items():
                def active(kind):
                    return [r for r in p["rows"] if kind in r["segments"] and int(key) in r["weeks"]]
                self.assertEqual({r["day"] for r in active("减量")}, set(days))
                def dose(rows):
                    return [{k: v for k, v in r.items() if k not in ("weeks", "segments", "evidence")} for r in rows]
                self.assertEqual(dose(active("减量")), dose([r for r in active("标准") if r["day"] in days]))
        wrong = copy.deepcopy(PLANS[GYM])
        wrong["segments"]["减量"]["quotes"] = []
        with self.assertRaisesRegex(build.BuildError, "逐周"):
            plans.gym_rotation(wrong)

    def test_combined_uses_correct_day_not_circuit_or_larger_quote(self):
        import exercises
        index = exercises.load()
        codes = {p["code"] for p in PLANS.values()}
        rows, _, _ = plans.load(index, codes, plans.load_conditions(codes))
        for code in ("a18·home", "a40·home", "a18·bw", "a40·bw"):
            self.assertEqual(plans.check_combined(code, rows, code), [])
            changed = copy.deepcopy(rows)
            first = next(r for r in changed if code in r["products"] and r["day"] == "B+C" and
                         r["order"] == 1 and 1 in r["weeks"])
            self.assertEqual(first["sets"], 2)
            first["sets"] = 3
            self.assertTrue(plans.check_combined(code, changed, code))

    def test_alternation_is_explicit_and_old_readers_stay_on_text(self):
        for p in PLANS.values():
            if p["age"] == "a65":
                continue
            for row in p["rows"]:
                if row["moves"] == ["dead-bug"]:
                    self.assertEqual(row["alternate"]["first"], "leftLeg" if p["age"] == "a13" else "rightLeg")
                    self.assertEqual(row["export"], dict(ok=False, reason="需交替报数"))
                    self.assertIn("dead-bug", p["cues"])
                elif row["moves"] == ["shoulder-tap"]:
                    self.assertTrue(row["manualAlternate"])
                    self.assertFalse(row["export"]["ok"])
                    self.assertIn("停顿未写秒数", row["export"]["reason"])
                    self.assertIn("levels", p["cues"]["shoulder-tap"])
        wrong = copy.deepcopy(PLANS[TEEN])
        next(r for r in wrong["rows"] if r.get("alternate"))["alternate"]["first"] = "rightLeg"
        with self.assertRaisesRegex(build.BuildError, "起侧"):
            plans.check_alternating(wrong)

    def test_weekly_schedule_and_independent_activities(self):
        for name, spec in SPECS.items():
            with self.subTest(product=name):
                s = spec["schedule"]
                teen, senior = spec["age"] == "a13", spec["age"] == "a65"
                self.assertEqual(s["standard"], [1, 3, 5] if senior else [2, 4, 6] if teen else [1, 2, 4, 6])
                self.assertEqual(s["fixed"], senior)
                self.assertEqual(s["reduced"], [1, 4] if senior and PLANS[name]["phase"] == "起始" else [])
                self.assertEqual(s["adjacent"], [] if senior or teen else [["A", "B"]])
                self.assertEqual(set(s["guideVariants"]), {""} if senior or spec["venue"] == "gym" else
                                 {"", "short", "pe", "lower", "hot"} if teen else {"", "short"})
                self.assertEqual([o["id"] for o in s["trainingOptions"]], s["onTrainingDays"])
                if teen or senior:
                    self.assertFalse(s["recoveries"] or s["onTrainingDays"] or s["exclusiveGroups"])
                    continue
                self.assertEqual(set(s["onTrainingDays"]), {"lunch", "walk", "mindful"})
                self.assertEqual(set(s["recoveries"]), {"lunch", "walk", "mindful", "stretch",
                                                         "ride" if spec["venue"] == "home" else "slow"})
                self.assertTrue(any({"walk", "mindful"} <= set(g) for g in s["exclusiveGroups"]))
                self.assertEqual(["stretch", "ride"] in s["exclusiveGroups"], spec["venue"] == "home")
                self.assertNotIn("lunch", {k for q in spec["questions"] for k in q.get("relax", [])})
                self.assertTrue(all(o["seconds"] == 900 and all(q in product(name) for q in o["evidence"])
                                    for o in s["trainingOptions"]))
                rest = {o["id"]: o.get("seconds") for o in spec["relax"]}
                self.assertEqual((rest["lunch"], rest["walk"], rest["mindful"]), (900, 1200, 1200))

    def test_warmup_sequences_and_manual_order(self):
        for name, spec in SPECS.items():
            with self.subTest(product=name):
                guides, s = spec["warmups"], spec["schedule"]
                self.assertEqual(set(guides), set(spec["stretches"]) - {"rest"})
                self.assertNotIn("B+C", guides)
                for g in guides.values():
                    self.assertIn("## " + g["source"], product(name))
                    self.assertTrue(g["steps"] and all(x["name"] and x["text"] and x["breathing"]
                                                       and not x["perSide"] for x in g["steps"]))
                if spec["age"] == "a65":
                    self.assertEqual([x["seconds"] for x in guides["all"]["steps"]], [60, 60, 60, 120, 60])
                    self.assertEqual(s["balanceMinutes"], 8)
                    self.assertIn("全程扶着", s["manualAfter"]["A"])
                    continue
                if spec["age"] == "a13":
                    self.assertEqual([x["seconds"] for x in guides["A"]["steps"][:3]], [60, 60, 60])
                    self.assertNotIn("seconds", guides["A"]["steps"][-1])
                    self.assertEqual(guides["A"]["steps"][-1]["name"], "落地练习")
                    self.assertIn("第 1 周", s["manualBefore"]["A"])
                    for d in "BC":
                        self.assertEqual(guides[d]["steps"][-1]["seconds"], 30)
                    continue
                gym = spec["venue"] == "gym"
                self.assertEqual((s["warmupMinutes"], s["morningMinutes"], s["winterMinutes"], s["cooldownMinutes"]),
                                 (7, 12, 9, 5) if gym else (6, 10, 8, 6))
                self.assertTrue(s["specificMoves"])
                for d in "ABC":
                    self.assertIn("冬天", " ".join(guides[d]["notes"]))
                    self.assertNotIn("见下方", str(guides[d]["steps"]))
                    if spec["venue"] == "home":
                        self.assertNotIn("开合跳", str(guides[d]["steps"]))
                    if spec["venue"] == "bw":
                        self.assertIn("开合跳的无跳版", guides[d]["steps"][0]["text"])
                    self.assertFalse(any("seconds" in x for x in guides[d]["steps"]))
                if gym:
                    self.assertEqual([x["name"] for x in guides["D"]["steps"]],
                                     ["升温", "肩绕环", "猫牛式", "空蹲", "世界最伟大的拉伸"])
                    self.assertEqual(set(s["manualAfter"]), set("ABCD"))
                    self.assertEqual("可以省略" in s["specific"], PLANS[name]["phase"] == "起始")
                else:
                    self.assertEqual([x["seconds"] for x in guides["D"]["steps"]], [60])
                    self.assertIn("已含 5 分钟热身", s["manualBefore"]["D"])

    def test_reject_changed_days_durations_and_context(self):
        for name, before, after in [
                (BW, "同一部位之间至少隔 1 天", "同一部位之间至少隔半天"),
                (BW, "餐后散步 15–20 分钟", "餐后散步 10 分钟"),
                (BW, "前面再做 1 分钟关节绕环", "前面再做 2 分钟关节绕环"),
                (GYM, "2 肩绕环、5 猫牛式", "2 肩绕环、4 躯干旋转"),
                (TEEN, "手腕准备 | 30 秒", "手腕准备 | 60 秒"),
                (OLDER, "周一、三、五上午各练一次", "周一、二、三上午各练一次"),
                (OLDER, "双手扶椅背", "单手扶椅背")]:
            with self.subTest(name=name, change=before):
                original = product(name)
                self.assertIn(before, original)
                with self.assertRaises(build.BuildError):
                    week_guides.add(copy.deepcopy(SPECS[name]), PLANS[name], original.replace(before, after))

    def test_gap_boundaries_are_inclusive(self):
        gap = next(x for x in RULES["assess"]["params"] if x["name"] == "长时间中断天数")
        self.assertEqual(gap["number"], 28)
        self.assertIn("满 28 天", gap["note"])
        for rule in RULES["stable"]["params"]:
            if rule["name"] == "回起始期的中断天数":
                days = 28 if "a65·chair" in rule["products"] else 56
                self.assertEqual(rule["number"], days)
                self.assertIn(f"满 {days} 天", rule["note"])

    def test_stretches_are_specific_to_age_day_and_context(self):
        for n, spec in SPECS.items():
            seq = spec["stretches"]
            self.assertTrue(all("## " + v["source"] in product(n) for v in seq.values()))
            if spec["age"] == "a65":
                self.assertEqual(set(seq), {"all"})
                self.assertEqual([(s["perSide"], s["seconds"]) for s in seq["all"]["steps"]],
                                 [(True, 20), (True, 20), (False, 20), (True, 20), (False, 90)])
                self.assertIn("扶 A 椅", seq["all"]["steps"][1]["text"])
            elif spec["age"] == "a13":
                self.assertEqual(set(seq), set("ABC"))
                self.assertEqual(seq["B"]["steps"][-1], seq["C"]["steps"][0])
                self.assertNotIn("seconds", seq["C"]["steps"][-1])
            else:
                self.assertEqual(set(seq), {"A", "B", "C", "D", "rest"})
                for d in "ABCD":
                    regular, end = seq[d]["steps"][:-1], seq[d]["steps"][-1]
                    self.assertEqual({s["seconds"] for s in regular}, {20})
                    self.assertEqual((end["seconds"], end["inhaleSeconds"], end["exhaleSeconds"]), (50, 4, 6))
                rest = seq["rest"]["steps"]
                self.assertEqual([s["seconds"] for s in rest], [30]*9 + [240])
                self.assertEqual(sum(s["seconds"] * (2 if s["perSide"] else 1) for s in rest), 720)
        with self.assertRaises(build.BuildError):
            stretches.data(product(OLDER).replace("每侧 20 秒（约 1 分钟）", "20 秒"), "a65", "chair")
        with self.assertRaisesRegex(build.BuildError, "日标题"):
            stretches.data(product(TEEN).replace("**B 日（上肢推）**", "**A 日（上肢推）**"), "a13", "bw")

    def test_printed_equipment_choices_follow_the_same_limits(self):
        for name, p in PLANS.items():
            text = product(name)
            with self.subTest(product=name):
                if p["age"] == "a13":
                    self.assertNotIn("有低单杠先用单杠", text)
                    self.assertNotIn("家长不在，就用选项 B、选项 C", text)
                    for phrase in ("**住校的**", "B、C 日每次", "找好做划船的地方"):
                        line, = [x for x in text.splitlines() if phrase in x]
                        self.assertIn("家长一起", line)
                        self.assertIn("核对", line)
                    for row in p["rows"]:
                        if "a13-bar-row" in row["moves"]:
                            self.assertTrue(any("普通课" in q["text"] and "毛巾" in q["text"]
                                                for q in row["quotes"]))
                elif p["venue"] == "bw":
                    self.assertIn("☐ 固定低杠（仅限允许替换的“背部与手臂”）　☐ 略过", text)
                    self.assertIn("低杠单列，不据此升级", text)
                elif p["venue"] == "home":
                    self.assertIn("未做记略过", text)
                    self.assertNotIn("慢慢把体重挂上去试一下", text)
                elif p["venue"] == "gym":
                    self.assertIn("不要把替换时的重量填给原动作", text)

    def test_reduced_printed_totals_match_schedule_and_end_rule(self):
        for name, p in PLANS.items():
            if p["age"] not in ("a13", "a18", "a40"):
                continue
            text = product(name)
            if p["phase"] == "稳定":
                self.assertNotIn("减量段填表前先改", text)
                continue
            segment = p["segments"]["减量"]
            weekly = {len(segment.get("daysByWeek", {}).get(str(w), segment["days"])) for w in range(1, 5)}
            count, = weekly
            self.assertIn(f"每周目标改成 {count} 练，四周共 {count * 4} 练", text)
            up, = [r for r in RULES["nextRound"] if p["code"] in r["products"]
                   and "减量" in r["segments"] and r["result"] == "回标准段"]
            self.assertIn(f"减量段四周完成至少 {up['when'][0]['min']} 练，且没有不适，下一段回标准段", text)

    def test_bar_is_local_to_product_and_never_in_the_regular_adult_row(self):
        for n, p in PLANS.items():
            s = SPECS[n]
            versions = [v for v in s["variants"] if v["id"] == "low-bar"]
            if p["venue"] != "bw":
                self.assertFalse(versions or s.get("bars"))
                continue
            variant, = versions
            bar, = s["bars"]
            self.assertEqual(bar["kind"], "low")
            self.assertIn("承重", "".join(bar["checks"]))
            self.assertIn("做法", "".join(bar["checks"]))
            self.assertEqual(bar["move"], variant["move"])
            self.assertIn(bar["move"], p["cues"])
            if p["age"] == "a13":
                self.assertIn("腰到胸口之间", "".join(bar["checks"]))
                self.assertIn("毛巾", variant["fallback"])
                self.assertIn("墙面天使", variant["fallbackC5"])
            else:
                self.assertEqual((variant["move"], variant["day"], variant["order"]), ("low-bar-row", "C", 1))
                self.assertFalse(any("low-bar-row" in r["moves"] for r in p["rows"]))
                for cue in ("屈膝、双脚踩地", "不加背包", "立即停下"):
                    self.assertIn(cue, "".join(bar["checks"]))
                self.assertIn("不补量", variant["fallback"])
                self.assertEqual(variant["byWeek"], {
                    str(w): dict(sets=3 if w % 4 == 1 else 4, reps=8, rest=90)
                    for w in range(1, 13 if p["phase"] == "稳定" else 5)})
        with self.assertRaises(build.BuildError):
            equipment.adult_bar(PLANS[BW], product(BW).replace("额定承重适合本人", "能挂住"))
        with self.assertRaises(build.BuildError):
            equipment.teen_bar(PLANS[TEEN], product(TEEN).replace("高度在你腰到胸口之间", "高杠也可"))
        with self.assertRaises(build.BuildError):
            equipment.teen_bar(PLANS[TEEN], product(TEEN).replace("不套用这里的组数", "沿用普通课组数"))
        changed = copy.deepcopy(PLANS[BW])
        next(r for r in changed["rows"] if r["day"] == "C" and r["order"] == 1)["rest"] = 45
        with self.assertRaisesRegex(build.BuildError, "与 C1 不符"):
            equipment.adult_bar(changed, product(BW))

    def test_site_swaps_are_exclusive_to_their_original_slots(self):
        expected = {
            "swap-flat": ("B", "gym-incline-press", "gym-flat-press", "平板哑铃卧推", "B1", [1, 2, 4]),
            "swap-cable": ("C", "gym-seated-row", "gym-low-cable-row", "低位绳索划船", "垫上", [1, 3, 4]),
        }
        gym = {n for n, p in PLANS.items() if p["venue"] == "gym"}
        self.assertEqual(len(gym), 4)
        clips = json.loads(read("data/motions.json"))["clips"]
        for key, (day, old, new, alias, excluded, reduced) in expected.items():
            self.assertEqual(READY["counts"][key], READY["counts"]["swap-row"])
            self.assertFalse(READY["counts"][key]["increase"])
            entry, = [e for e in M["exercises"] if e["id"] == new]
            self.assertEqual((entry["mode"], entry["per_side"], entry["figure"]), ("reps", False, new))
            self.assertEqual({e["product"] for e in entry["used_in"]}, gym)
            clip = clips[new]
            self.assertEqual((clip["exercises"], clip["dur"]), ([new], 3))
            self.assertEqual(set(clip["phases"]), {"up", "down"})
            self.assertEqual([clip["phases"][k][1] * 3 / clip["frames"] for k in ("up", "down")], [1, 2])
            matches = [m for m in RULES["externalMoves"] if alias in m["aliases"]]
            self.assertEqual({n for m in matches for n in m["products"]}, gym)
            for name, p in PLANS.items():
                with self.subTest(product=name, swap=key):
                    variants = [v for v in SPECS[name]["variants"] if v["id"] == key]
                    self.assertFalse(any(new in row["moves"] for row in p["rows"]))
                    if name not in gym:
                        self.assertFalse(variants)
                        self.assertNotIn(new, p["cues"])
                        continue
                    v, = variants
                    self.assertEqual((v["kind"], v["day"], v["order"], v["from"], v["to"]), ("swap", day, 2, old, new))
                    self.assertFalse({"toDay", "toOrder"} & v.keys())
                    self.assertIn(new, p["cues"])
                    self.assertEqual(len(set(v["checks"])), 4)
                    use, = [u for u in entry["used_in"] if u["product"] == name]
                    for field in ("prescription", "breathing"):
                        self.assertEqual(use[field], v[field])
                        self.assertIn(v[field], v["evidence"])
                    self.assertTrue(set(v["checks"]) <= set(v["evidence"]))
                    text = product(name)
                    self.assertTrue(all(q in text for q in v["evidence"]))
                    item, = [m for m in matches if name in m["products"]]
                    self.assertEqual((item["status"], item["moveId"]), ("已入库", new))
                    pos, = [x for x in item["locations"] if x["product"] == name]
                    self.assertEqual((pos["day"], pos["order"]), (day, 2))
                    self.assertIn(excluded, pos["requirement"])
                    self.assertIn("仅供查阅", pos["requirement"])
                    stable = p["phase"] == "稳定"
                    if not stable:
                        days = p["segments"]["减量"]["daysByWeek"]
                        self.assertEqual([int(w) for w, ds in days.items() if day in ds], reduced)
                    self.assertEqual(v["byWeek"], {
                        str(w): dict(sets=3 if stable or w > 1 else 2, reps=10 if stable or w >= 3 else 12, rest=90)
                        for w in range(1, 13 if stable else 5)})

    def test_site_swaps_reject_missing_checks_or_unmatched_original_rows(self):
        body = product(GYM)
        for a, b in [
                ("有合适的一对哑铃", "没有合适的一对哑铃"),
                ("平凳稳定托住头、背、臀", "有凳子"), ("需要协助时有人在旁？", "可以自己做？"),
                ("滑轮调到最低，V 型把手装好", "滑轮调好"), ("矮凳固定可靠", "有垫子"),
                ("插销就位", "插销未知"), ("已重新从轻选重", "沿用原重量"),
                ("不练到力竭，没有不适？", "没有不适？"), ("另有原动作普通全量完成记录", "有一次记录"),
                ("只换 C2。第 1 周 2 组", "只换 C2。第 1 周 3 组"),
                ("送回约 2 秒，不憋气。", "送回约 1 秒，不憋气。"),
                ("img/gym-flat-press.svg", "img/gym-incline-press.svg"),
                ("等配重落稳再松手", "松手")]:
            with self.subTest(change=a), self.assertRaises(build.BuildError):
                equipment.gym_swaps(PLANS[GYM], body.replace(a, b))
        p = copy.deepcopy(PLANS[GYM])
        p["segments"]["减量"]["daysByWeek"]["2"].append("C")
        with self.assertRaisesRegex(build.BuildError, "轮换"):
            equipment.gym_swaps(p, body)
        p = copy.deepcopy(PLANS[GYM])
        p["cues"].pop("gym-flat-press")
        with self.assertRaisesRegex(build.BuildError, "要领卡"):
            equipment.gym_swaps(p, body)
        for name, segment in ((GYM, "减量"), (GYM + "（稳定期）", "稳定")):
            p = copy.deepcopy(PLANS[name])
            row = next(r for r in p["rows"] if segment in r["segments"] and r["moves"] == ["gym-incline-press"])
            row["rest"] = 60
            with self.assertRaisesRegex(build.BuildError, "原位或用量"):
                equipment.gym_swaps(p, product(name))

    def test_swaps_require_explicit_permission_and_matching_doses(self):
        p = copy.deepcopy(PLANS[GYM])
        for n, spec in SPECS.items():
            swaps = [v for v in spec["variants"] if v.get("kind") == "swap"]
            self.assertEqual(len(swaps), 6 if spec["venue"] == "gym" else 0)
        with self.assertRaises(build.BuildError):
            equipment.gym_swaps(p, product(GYM).replace("| 腿举机 / 高脚杯深蹲 |", "| 腿举机 |"))
        next(r for r in p["rows"] if r["moves"] == ["gym-goblet-squat"])["rest"] -= 1
        with self.assertRaisesRegex(build.BuildError, "不一致"):
            equipment.gym_swaps(p, product(GYM))


class Chapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = next(x for x in build.load_products() if x["文件名"] == BW)
        cls.body = build.Builder(cls.p, build.load_params()).build()
        cls.clips = json.loads(read("data/motions.json"))["clips"]
        cls.chapters = next(x["sections"] for x in M["products"] if x["name"] == BW)

    def sections(self, **options):
        args = dict(product=self.p, text=self.body, intake=FORM, plans=PLANS, rules=RULES,
                    clips=self.clips, approvals={})
        args.update(options)
        return review.sections(**args)

    def test_catalog_expires_the_matching_product_review(self):
        changed = copy.deepcopy(PLANS)
        changed[GYM]["lessonCatalog"] = PLANS[BW]["lessonCatalog"]
        self.assertEqual(self.sections(), self.sections(plans=changed))
        changed[BW]["lessonCatalog"]["C"]["category"] = "错误"
        after = {s["title"]: s["contentSha256"] for s in self.sections(plans=changed)}
        for chapter in self.sections():
            if chapter["title"] in ("五、训练框架", "六、热身与拉伸", "十、每周打卡"):
                self.assertNotEqual(chapter["contentSha256"], after[chapter["title"]])
            if chapter["title"] == "附：依据版本":
                self.assertEqual(chapter["contentSha256"], after[chapter["title"]])

    def test_site_swap_review_tracks_playback_and_scopes_counting(self):
        gym = next(x for x in build.load_products() if x["文件名"] == GYM)
        options = dict(product=gym, text=build.Builder(gym, build.load_params()).build())

        def move_digest(**kw):
            return next(s["contentSha256"] for s in self.sections(**options, **kw) if "动作库" in s["title"])

        before = move_digest()
        clips = dict(self.clips)
        clips["gym-low-cable-row"] = dict(clips["gym-low-cable-row"], dur=4)
        self.assertNotEqual(before, move_digest(clips=clips))
        changed = copy.deepcopy(RULES)
        changed["readiness"]["counts"]["swap-flat"]["increase"] = True
        self.assertNotEqual(before, move_digest(rules=changed))
        self.assertEqual(self.sections(), self.sections(rules=changed))

    def test_guide_changes_expire_their_source_chapter(self):
        before = {c["title"]: c["contentSha256"] for c in self.sections()}
        for field in ("warmups", "schedule"):
            rules = copy.deepcopy(RULES)
            spec = rules["readiness"]["byProduct"][BW]
            if field == "warmups":
                spec[field]["D"]["steps"][0]["seconds"] += 1
            else:
                spec[field]["onTrainingDays"].append("stretch")
            after = {c["title"]: c["contentSha256"] for c in self.sections(rules=rules)}
            self.assertNotEqual(before["六、热身与拉伸"], after["六、热身与拉伸"])
            self.assertNotEqual(before["五、训练框架"], after["五、训练框架"])
            self.assertEqual({k: v for k, v in before.items() if "安全须知" in k},
                             {k: v for k, v in after.items() if "安全须知" in k})

    def test_stretch_rules_expire_the_source_chapter(self):
        rules = copy.deepcopy(RULES)
        series = rules["readiness"]["byProduct"][BW]["stretches"]["A"]
        series["steps"][0]["seconds"] += 1
        before = {c["title"]: c["contentSha256"] for c in self.sections()}
        after = {c["title"]: c["contentSha256"] for c in self.sections(rules=rules)}
        self.assertNotEqual(before[series["source"]], after[series["source"]])

    def test_no_approval_preserves_declaration_and_release_is_independent(self):
        sections = self.sections()
        plain, _ = review.cover(self.body, self.p["审核"], sections)
        self.assertEqual(plain, self.body)
        self.assertIn(build.DECLARATION, plain)
        self.assertEqual(sections, self.sections(text=self.body.replace(build.release_label(), "已发布 v2026.01.02（2026-01-02）")))
        self.assertEqual(sections, [{k: v for k, v in x.items() if k != "review"} for x in self.chapters])
        self.assertTrue(any(x["title"] == "附：依据版本" for x in sections))

    def test_matching_partial_review_then_body_change(self):
        first, second = self.sections()[1:3]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "核对.md")
            # 虚构审核仅进临时文件，绝不放进 content 或 dist。
            header = "| " + " | ".join(review.HEAD) + " |\n|" + "---|" * len(review.HEAD) + "\n"

            def row(s, verified="是", scope="本章", status="已核对定稿", role="运动医学医师"):
                return (f"| {BW} | {s['title']} | {s['contentSha256']} | {role} | {verified} | "
                        f"{scope} | 2000-01-01 | {status} |\n")

            path.write_text(header + row(first) + row(second), encoding="utf-8")
            approvals = review.records(path)
            with patch.object(review, "PATH", path):
                out = build.expected_outputs()
            manifest = json.loads(out["manifest.json"])
            entry = next(x for x in manifest["products"] if x["name"] == BW)
            self.assertIn(entry["review"], out[entry["file"]])
            self.assertIn(first["title"], entry["review"])
            self.assertEqual(entry["contentSha256"], build.product_digest(out[entry["file"]]))
            self.assertEqual(sum("review" in x for x in entry["sections"]), 2)
            self.assertTrue(all("review" not in x for p in manifest["products"] if p["name"] != BW
                                for x in p["sections"]))
            sections = self.sections(approvals=approvals)
            rendered, label = review.cover(self.body, self.p["审核"], sections)
            self.assertIn(first["title"], label)
            self.assertIn(second["title"], label)
            self.assertIn(build.product_digest(rendered)[:16], rendered)
            self.assertIn(build.DECLARATION, rendered)
            self.assertEqual(sections, self.sections(text=rendered, approvals=approvals))
            changed = self.body.replace("## " + first["title"] + "\n", "## " + first["title"] + "\n\n改动。\n")
            after = self.sections(text=changed, approvals=approvals)
            self.assertNotIn("review", after[1])
            self.assertIn("review", after[2])
            for args in (dict(verified="否"), dict(scope="未确认"), dict(status="待处理"), dict(status="撤回")):
                path.write_text(header + row(first, **args), encoding="utf-8")
                self.assertNotIn("review", self.sections(approvals=review.records(path))[1])
            for role in ("私人身份", "AI"):
                path.write_text(header + row(first, role=role), encoding="utf-8")
                with self.assertRaises(build.BuildError):
                    review.records(path)

    def test_figure_and_machine_rule_dependencies(self):
        text = "# 示例\n## 甲\n![图](img/test.svg)\n## 乙\n无图\n"
        with tempfile.TemporaryDirectory() as d:
            image = Path(d, "test.svg")
            image.write_text("<svg/>", encoding="utf-8")
            a = self.sections(text=text, image_dir=Path(d))
            image.write_text("<svg>改图</svg>", encoding="utf-8")
            b = self.sections(text=text, image_dir=Path(d))
            self.assertNotEqual(a[1], b[1])
            self.assertEqual(a[2], b[2])
        changed = copy.deepcopy(RULES)
        changed["readiness"]["byProduct"][TEEN]["questions"][0]["notice"] += "改"
        self.assertEqual(self.sections(), self.sections(rules=changed))
        changed["readiness"]["byProduct"][BW]["questions"][0]["notice"] += "改"
        a, b = self.sections(), self.sections(rules=changed)
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(a[-1], b[-1])
