"""逐份核对培训章、四项自查和发布参数。日期、暂停与推周由配套程序判断。"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import plans
import training


def read(path):
    return (ROOT / "dist" / path).read_text(encoding="utf-8")


class TrainingContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rules = json.loads(read("data/rules.json"))
        cls.training = rules["training"]
        cls.mastery = rules["assess"]["mastery"]
        cls.cues = rules["breathCue"]
        cls.products = json.loads(read("data/plans.json"))["products"]
        cls.chapters = {p["code"]: plans.find_section(read(name + ".md"), training.CHAPTER)[1].replace("**", "")
                        for name, p in cls.products.items() if p["phase"] == "起始"}

    def test_published_rules_match_source(self):
        data = training.data(build.load_products())
        self.assertEqual(data["training"], self.training)
        self.assertEqual(data["mastery"], self.mastery)
        self.assertEqual(data["breathCue"], self.cues)

    def test_only_initial_phase_has_training(self):
        self.assertEqual(self.training["order"], ["none", "firstInFamily", "seniorNewSegment", "unfinished", "choose"])
        self.assertCountEqual(self.training["products"], self.chapters.keys())
        for name, product in self.products.items():
            with self.subTest(name=name):
                if product["phase"] == "稳定":
                    self.assertNotIn("## " + training.CHAPTER, read(name + ".md"))
                    continue
                code = product["code"]
                who = plans.find_section(self.chapters[code], "培训期给谁")[1]
                self.assertIn("稳定期的每一周", who)
                self.assertIn("一段开始以后不补、不撤", who)
                spec = self.training["byProduct"][code]
                self.assertEqual(spec["decideAt"], "segmentStart")
                self.assertEqual(spec["week"], 1)
                if code == "a65·chair":
                    self.assertIn("起始期每新开一段，第 1 周都是培训期", who)
                    self.assertNotIn("chooseDefault", spec)
                else:
                    self.assertIn("第 1 周排的训练日都没有跟练课程的一段", who)
                    self.assertEqual(spec["chooseDefault"], "none")

    def test_four_required_items_match_printed_rows_in_order(self):
        self.assertEqual(self.mastery["feel"]["blocks"], "form")
        self.assertEqual(self.mastery["record"]["companion"], ["a65·chair"])
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                page = plans.find_section(chapter, "培训期的掌握评估")[1]
                spec = self.mastery["byProduct"][code]
                self.assertEqual(spec["when"], "week1Review")
                self.assertIn("第 1 周（再练的也一样）最后一天复盘时做", page)
                self.assertEqual(spec["line"], "allMust")
                self.assertIn('四项都是"是"才算掌握', page)
                items = [i for i in self.mastery["items"] if code in i["products"]]
                self.assertEqual([i["id"] for i in items], ["covered", "breath", "form", "force"])
                self.assertTrue(all(i["must"] is True for i in items))
                tables = plans.section_tables(page)
                self.assertEqual(len(tables), 1)
                header, rows = tables[0]
                self.assertEqual(header[0], "自查项")
                self.assertEqual([i["text"] for i in items], [row[0] for row in rows])
                self.assertEqual(spec["feel"], "做不到下限或后面几下变形")
                self.assertIn(f'这一周某个动作最后一次记的是"{spec["feel"]}"，第三项就答"否"', page)
                if code == "a65·chair":
                    self.assertIs(spec["companion"], True)
                    self.assertEqual(rows[0][0], "这一周练了 2 次以上")
                    self.assertIn("家人那天不在，就约这一周家人在的那天做", page)
                else:
                    self.assertNotIn("companion", spec)
                    self.assertIn("这一周排的跟练课程都练过", rows[0][0])
                    self.assertIn("只有文字时，逐个看完同一份讲解也算", rows[0][0])

    def test_split_counts_once_without_changing_coverage(self):
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                split = self.training["byProduct"][code]["split"]
                page = plans.find_section(chapter, "培训期的课太长怎么拆")[1]
                self.assertEqual(split["count"], "sameDayOnce")
                self.assertIs(split["acrossDays"], False)
                self.assertIn("当天只做了一部分也算这一次，剩下的不挪到别的日子", page)
                self.assertIs(split["breathingEachPart"], True)
                self.assertEqual(split["half"], "halveFirst")
                self.assertIn("先减半再看要不要拆", page)

    def test_symptoms_take_priority_over_mastery_and_repeat_limit(self):
        self.assertEqual(self.mastery["next"], {"mastered": "week2", "notMastered": "repeatWeek1",
                                              "maxReached": "week2KeepTraining"})
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                spec = self.training["byProduct"][code]
                page = plans.find_section(chapter, "培训期的掌握评估")[1]
                self.assertEqual(spec["missingAssessment"], "notMastered")
                self.assertIn("这一周没做评估，也按没掌握算", page)
                self.assertIs(spec["symptomWeek"]["advance"], False)
                self.assertIs(spec["symptomWeek"]["countsAsRepeat"], True)
                self.assertIn("下周不往第 2 周走，掌握了、再练够了次数都一样；这一周算进再练的次数", page)
                if code == "a65·chair":
                    self.assertIn("摔倒、差点摔倒", page)
                repeat = plans.find_section(chapter, "培训期重复第 1 周")[1]
                self.assertEqual(spec["maxRepeats"], 2)
                self.assertIn("最多再练 2 遍（第 1 周最多练 3 遍）", repeat)
                self.assertEqual(spec["repeatWeek"], "week1")
                self.assertIn("再练的那一周全照第 1 周", repeat)
                self.assertIs(spec["countRepeats"], False)
                self.assertIn("第 1 周只算最后练的那一遍", repeat)

    def test_after_max_keeps_all_teaching_without_another_assessment(self):
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                spec = self.training["byProduct"][code]
                repeat = plans.find_section(chapter, "培训期重复第 1 周")[1]
                self.assertEqual(spec["afterMax"]["next"], 2)
                self.assertIn("照常进第 2 周（那一周有不适的，等没有不适的那一周再进）", repeat)
                self.assertEqual(spec["afterMax"]["keep"], ["breathing", "cue", "explain"])
                self.assertIs(spec["afterMax"]["assess"], False)
                self.assertIn('开头的呼吸练习、每一次都领"呼、吸"、每个动作第一组之前照样讲解，不再做掌握评估', repeat)
                self.assertIn(spec["refer"], repeat)

    def test_cue_defaults_and_floors_are_separate(self):
        for code in self.chapters:
            with self.subTest(code=code):
                cues = self.cues["byProduct"][code]
                self.assertEqual(cues["training"], {"breathLead": "all", "breathAfter": "pluck"})
                self.assertEqual(cues["after"], {"breathLead": 2, "breathAfter": "quiet"})
                self.assertEqual(cues["untrained"], {"breathLead": 2, "breathAfter": "pluck"})
                floors = [r for r in self.cues["floor"] if code in r["products"]]
                expected = [("mode", "item", "timed", "pluck")]
                if code == "a65·chair":
                    expected.append(("age", "course", "a65", "pluck"))
                elif code.startswith(("a18·", "a40·")):
                    expected.append(("condition", "course", "高血压", "pluck"))
                    self.assertEqual(next(r for r in floors if r["who"] == "condition")["when"], "notFalse")
                self.assertCountEqual([(r["who"], r["scope"], r[r["who"]], r["floor"]) for r in floors], expected)
