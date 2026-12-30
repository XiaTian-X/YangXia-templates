"""核对居家原恢复导览可读取的依据。本人换项、记录和回执由消费端另验。"""
import copy
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import section_review
import stretches
import week_guides


HOME = "18-39岁-居家版"
# 名称、保持位置数、吸气回位。这里不指定先做哪侧，不分配换姿时间。
LEGS = [
    ("股四头肌", 2, "松手放下脚"),
    ("腘绳肌", 2, "坐直"),
    ("臀肌 · 仰卧 4 字", 2, "松开"),
    ("髋屈肌 · 跪姿弓步", 2, "髋退回来"),
    ("小腿 · 弓步压墙", 2, "身体回正"),
]
BACK = [
    ("背阔肌", 1, "站回来"),
    ("二头 · 墙面", 2, "转回来"),
    ("胸椎旋转 · 穿针", 2, "手收回来"),
    ("婴儿式", 1, "慢慢坐起"),
]


def read(name):
    return (ROOT / "dist" / name).read_text(encoding="utf-8")


class HomeStretch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = read(HOME + ".md")
        cls.text = cls.book.replace("**", "")
        cls.plan = json.loads(read("data/plans.json"))["products"][HOME]
        rules = json.loads(read("data/rules.json"))
        cls.ready = rules["readiness"]
        cls.spec = cls.ready["byProduct"][HOME]
        cls.guides = cls.spec["stretches"]
        cls.split = rules["training"]["byProduct"][cls.plan["code"]]["split"]

    def test_one_existing_activity_on_the_standard_week_two_rest_day(self):
        plan, schedule = self.plan, self.spec["schedule"]
        self.assertEqual((plan["code"], plan["phase"]), ("a18·home", "起始"))
        rebuilt = copy.deepcopy(self.spec)
        week_guides.add(rebuilt, plan, self.book)
        self.assertEqual(schedule, rebuilt["schedule"])
        self.assertEqual(schedule["standard"], [1, 2, 4, 6])
        self.assertEqual(plan["segments"]["标准"]["days"], list("ABCD"))
        week = {r["day"] for r in plan["rows"] if "标准" in r["segments"] and 2 in r["weeks"]}
        self.assertEqual(week, set("ABCD"))
        self.assertEqual(set(plan["lessonCatalog"]), {"A", "B", "C", "D", "B+C"})
        self.assertEqual(schedule["adjacent"], [["A", "B"]])
        self.assertEqual(set(schedule["recoveries"]), {"stretch", "lunch", "walk", "mindful", "ride"})
        self.assertEqual(schedule["exclusiveGroups"], [["walk", "mindful"], ["stretch", "ride"]])
        self.assertNotIn("stretch", schedule["onTrainingDays"])
        self.assertNotIn("stretch", [row["id"] for row in schedule["trainingOptions"]])
        stretch, = [opt for opt in self.spec["relax"] if opt["id"] == "stretch"]
        self.assertEqual((stretch["label"], stretch["seconds"]), ("全身拉伸", 720))
        self.assertIn("| 20:00–20:20 | 主动恢复：全身拉伸一轮（12 分钟，见第六章）", self.text)
        self.assertIn("非训练日＝完成主动恢复（拉伸 / 正念散步 / 慢骑）", self.text)
        for key in ("rest", "activity"):
            self.assertEqual(self.ready["counts"][key], dict(training=False, advance=False, increase=False,
                                                            breaksGap=False, rotation=False, mastery=False))

    def test_friday_elective_is_an_alias_of_one_rest_activity_in_one_product(self):
        specs = self.ready["byProduct"]
        self.assertEqual([name for name, s in specs.items() if "fridayRecovery" in s["schedule"]], [HOME])
        for name in specs:
            self.assertEqual(read(name + ".md").count("周五恢复选修"), int(name == HOME))
        schedule = self.spec["schedule"]
        friday = schedule["fridayRecovery"]
        self.assertEqual(friday, dict(id="full-stretch", week=2, isoDay=5, start="20:00", end="20:20",
                                      relaxId="stretch", seconds=720))
        self.assertNotIn(friday["isoDay"], schedule["standard"])
        self.assertNotIn(friday["id"], [opt["id"] for opt in self.spec["relax"]])
        self.assertNotIn(friday["id"], self.ready["counts"])
        steps = self.guides["rest"]["steps"]
        self.assertEqual(friday["seconds"], sum(s["seconds"] * (2 if s["perSide"] else 1) for s in steps))

    def test_friday_changes_schedule_review_without_changing_safety_notice(self):
        product = next(p for p in build.load_products() if p["文件名"] == HOME)
        rules = json.loads(read("data/rules.json"))
        manifest = json.loads(read("manifest.json"))
        clips = json.loads(read("data/motions.json"))["clips"]

        # 同一份正文仅拿掉新字段。作息、拉伸、习惯和打卡的审核范围要变，安全须知不变。
        def digests():
            sections = section_review.sections(product, self.book, manifest["intake"], {HOME: self.plan},
                                               rules, clips, {})
            return {s["title"]: s["contentSha256"] for s in sections}

        current = digests()
        del rules["readiness"]["byProduct"][HOME]["schedule"]["fridayRecovery"]
        original = digests()
        for prefix in ("一、每日作息", "四、每日", "六、热身与拉伸", "十、每周打卡"):
            title, = [t for t in current if t.startswith(prefix)]
            self.assertNotEqual(current[title], original[title])
        safety, = [t for t in current if "安全须知" in t]
        self.assertEqual(current[safety], original[safety])

    def test_friday_requires_the_original_scope_and_window(self):
        row, = [line for line in self.text.splitlines() if line.startswith("| 20:00–20:20 | 主动恢复")]
        extra = row.replace("20:00–20:20", "20:20–20:40")
        for before, after in [
            ("标准段第 2 周的周五", "所有周五"), ("已通过培训期的掌握评估", "保留培训期提示"),
            ("标准段第 2 周的周五", "标准段第 3 周的周五"), ("你自己管理计划", "由他人代管"),
            ("周复盘也已允许进入第 2 周", "未做周复盘"), ("也可以不选", "必须选择"),
            ("当天没有主课", "当天已练完主课"), ("还没选恢复活动", "已选慢骑"),
            ("20:00–20:20", "20:00–20:12"), ("不计主课", "计入主课"),
            ("只记一次", "再记一次"), ("只做低强度", "可以加速"),
            ("只做低强度", "不只做低强度"), ("或单车零到低阻力", "再加单车零到低阻力"),
            (row, row + "\n" + extra), (row, "| 20:00–20:20 |\n" + extra),
            ("周五恢复选修", "周五恢复选修或周五恢复选修"), ("允许拉伸再做", "不核对也能做"),
            ("不和慢骑叠加", "和慢骑一起做"), ("已有安排不替换", "替换已选内容"),
        ]:
            self.assertIn(before, self.text)
            with self.subTest(before=before), self.assertRaisesRegex(build.BuildError, "周五恢复选修"):
                week_guides.weekly(self.text.replace(before, after), self.spec, self.plan)

    def test_friday_rejects_different_product_or_dose(self):
        for change in ("other_product", "lost_side", "split_finish", "extra_time"):
            spec = copy.deepcopy(self.spec)
            steps = spec["stretches"]["rest"]["steps"]
            if change == "other_product":
                spec["age"] = "a40"
            elif change == "lost_side":
                steps[0]["perSide"] = False
            elif change == "split_finish":
                steps[-1]["seconds"] = 120
                steps.append(steps[-1].copy())
            else:
                next(x for x in spec["relax"] if x["id"] == "stretch")["seconds"] = 1200
            with self.subTest(change=change), self.assertRaisesRegex(build.BuildError, "周五恢复选修"):
                week_guides.weekly(self.text, spec, self.plan)

    def test_rest_figure_sheets_match_the_original_exercises(self):
        # 只核原合图内的动作和方向。猫牛式只取第一个动作，不能借用整张热身表。
        for sheet, names, cue in [
            ("st-home-a", [name for name, _, _ in LEGS], "仰卧，右脚踝搭在左膝上成 4 字"),
            ("st-home-c", [name for name, _, _ in BACK], "右手从左手和身体之间穿过去，右肩着地"),
            ("wu-mobility", ["猫牛式", "髋绕环", "前后摆腿"], "呼气：弓背、低头"),
        ]:
            with self.subTest(sheet=sheet):
                self.assertIn(f"(img/{sheet}.svg)", self.book)
                root = ET.fromstring(read(f"img/{sheet}.svg"))
                labels = ["".join(el.itertext()) for el in root.findall(".//{*}text")]
                self.assertEqual([s for s in labels if s in names], names)
                self.assertIn(cue, labels)

    def test_guide_positions_follow_the_original_tables_and_releases(self):
        rebuilt = stretches.data(self.book, "a18", "home", self.plan["lessonCatalog"])
        self.assertEqual(self.guides, rebuilt)
        steps = self.guides["rest"]["steps"]
        self.assertEqual(len(steps), 10)
        positions = []
        for row, (name, count, end) in zip(steps, LEGS + BACK):
            with self.subTest(move=name):
                self.assertEqual(row["name"], name)
                self.assertIs(row["perSide"], count == 2)
                enter, hold, release = (part.strip() for part in row["breathing"].split("→"))
                self.assertTrue(enter.startswith("呼气，") and enter.endswith("（约 2 秒）"))
                cue = "让背再沉一点" if name == "婴儿式" else "再放松一点"
                self.assertEqual(hold, "停住 30 秒：慢慢深呼吸，呼气时" + cue)
                self.assertEqual(release, "吸气，" + end)
                positions.extend([row["seconds"]] * (2 if row["perSide"] else 1))
        self.assertEqual([s["name"] for s in steps if "sideLabel" in s], [LEGS[2][0], BACK[2][0]])
        for i in (2, 7):
            self.assertEqual(steps[i]["sideLabel"], "先照文字做，再把左右对调。")
        self.assertIn("右脚踝搭在左膝上成 4 字，双手抱住左大腿后侧", steps[2]["text"])
        self.assertIn("右手从左手和身体之间穿过去，右肩着地", steps[7]["text"])
        self.assertEqual(positions + [steps[-1]["seconds"]], [30] * 10 + [30] * 6 + [240])

    def test_child_pose_is_also_in_one_shared_manual_block(self):
        guide = self.guides["rest"]
        child, shared = guide["steps"][-2:]
        self.assertEqual((child["name"], child["seconds"]), ("婴儿式", 30))
        self.assertEqual((shared["name"], shared["seconds"]), ("猫牛式和婴儿式", 240))
        self.assertIs(shared["perSide"], False)
        self.assertEqual(set(shared), {"name", "seconds", "text", "breathing", "perSide"})
        self.assertIn("婴儿式的姿势照上一项。两项合计 4 分钟，自行换项。", shared["text"])
        self.assertIn("吸气塌腰抬头、呼气弓背低头，各约 2 秒", shared["breathing"])
        self.assertIn("各做一遍，每个 30 秒（需要分左右的两边各做一次）", guide["notes"][0])
        self.assertNotIn("练完 10 分钟内做", "".join(guide["notes"]))
        self.assertNotIn("rest", self.spec["warmups"])

    def test_reading_the_chapters_does_not_relax_safety_limits(self):
        for day in ("rest", "A"):
            notes = "".join(self.guides[day]["notes"])
            for cue in ("有明显拉扯感但不疼", "全程不弹震、不憋气", "膝盖下面垫一块折起来的垫子",
                        "髋屈肌改成站姿弓步", "猫牛式和穿针改成双手扶长凳或桌沿、站着弯腰做",
                        "婴儿式跳过，换成背阔肌拉伸"):
                self.assertIn(cue, notes)
        self.assertIn("做完趴着、躺着的动作，先侧身坐起来，停两三口气再站起来", self.text)
        by_id = {q["id"]: q for q in self.spec["questions"]}
        for key in ("calf", "pain", "dizzy", "chest", "illChest", "postIll", "overtime"):
            self.assertEqual(by_id[key]["outcome"], "今天不练")
        self.assertIn("不拉疼的部位", by_id["pain"]["notice"])
        self.assertIn("立即拨打 120", by_id["chest"]["notice"])
        self.assertEqual({k for k, q in by_id.items() if "stretch" in q.get("relax", [])},
                         {"late", "tired", "reluctant"})
        self.assertEqual(by_id["sleep"]["relax"], ["walk30"])
        self.assertEqual(by_id["alcohol"]["relax"], ["stroll"])

    def test_leg_lesson_uses_its_own_cooldown_in_each_actual_part(self):
        # 已掌握的普通第 2 周不凭此假设拆分。仅在实际分课时，每部分各带原整理。
        self.assertEqual(self.split["scope"], "training")
        self.assertEqual(self.split["eachPart"], ["warmup", "course", "stretch"])
        self.assertEqual(self.split["count"], "sameDayOnce")
        self.assertIs(self.split["acrossDays"], False)
        self.assertIn("每一部分都照常热身、跟课程（开头都有呼吸练习）、拉伸", self.text)
        self.assertIn("当天只做了一部分也算这一次，剩下的不挪到别的日子", self.text)
        self.assertEqual(self.spec["schedule"]["guideVariants"], ["", "short"])
        self.assertNotIn("B+C", self.guides)
        guide = self.guides["A"]
        self.assertIn("练完 10 分钟内做", guide["notes"][0])
        *legs, end = guide["steps"]
        self.assertEqual([(s["name"], s["seconds"], s["perSide"]) for s in legs],
                         [(name, 20, True) for name, _, _ in LEGS])
        self.assertEqual((end["name"], end["inhaleSeconds"], end["exhaleSeconds"]), ("收尾深呼吸", 4, 6))
        self.assertEqual(end["seconds"], 50)
        self.assertIn("连做 5 次，约 50 秒", end["breathing"])

    def test_invalid_rewrites_are_rejected_by_the_template_parsers(self):
        # 两个分侧项目对换时 720 秒总数不变，仍不能换掉成品顺序。
        lines = self.book.splitlines()
        a, b = [next(i for i, line in enumerate(lines) if line.startswith("| **" + name + "** |"))
                for name in ("二头 · 墙面", "胸椎旋转 · 穿针")]
        lines[a], lines[b] = lines[b], lines[a]
        with self.assertRaisesRegex(build.BuildError, "表顺序"):
            stretches.data("\n".join(lines), "a18", "home")
        for before, after in (("各做一遍，每个 30 秒", "每侧只做 20 秒"),
                              ("再加 4 分钟的猫牛式和婴儿式", "猫牛式和婴儿式各做 2 分钟"),
                              ("连做 5 次，约 50 秒", "训练后不做收尾")):
            self.assertIn(before, self.book)
            with self.subTest(before=before), self.assertRaises(build.BuildError):
                stretches.data(self.book.replace(before, after), "a18", "home")

    def test_no_independent_recovery_when_only_a_lesson_table_remains(self):
        spec = copy.deepcopy(self.spec)
        del spec["stretches"]["rest"]
        with self.assertRaisesRegex(build.BuildError, "恢复项目缺失"):
            week_guides.weekly(self.text, spec, self.plan)
        altered = self.text.replace("主动恢复：全身拉伸一轮", "主动恢复：只做下肢五项")
        with self.assertRaisesRegex(build.BuildError, "非训练日独立拉伸和散步"):
            week_guides.weekly(altered, self.spec, self.plan)


if __name__ == "__main__":
    unittest.main()
