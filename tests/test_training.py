"""逐份核对培训章、四项自查和发布参数。日期、暂停与推周由配套程序判断。"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import exercises
import plans
import section_review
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
                spec = self.training["byProduct"][code]
                split = spec["split"]
                page = plans.find_section(chapter, "培训期的课太长怎么拆")[1]
                minutes = {"a13·bw": 30, "a65·chair": 18}.get(code, 33 if code.endswith("·gym") else 38)
                self.assertEqual(split["maxMinutes"], minutes)
                self.assertIn(f"超过 {minutes} 分钟", page)
                drill = spec["breathing"]
                self.assertEqual([drill[k] for k in ("inhale", "exhale", "count", "seconds")], [4, 6, 6, 60])
                self.assertEqual([r["id"] for r in drill["reminders"]], ["dizzy"])
                expected = [("seated", "start")] if code == "a65·chair" else []
                self.assertEqual([(r["id"], r["at"]) for r in spec["explain"]["reminders"]], expected + [("dizzy", "end")])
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

    def test_rep_speech_contract_and_source_per_family(self):
        policy = self.cues["repSpeech"]
        self.assertEqual(policy["products"], list(self.cues["byProduct"]))
        self.assertCountEqual(policy["products"], self.chapters)
        self.assertEqual({k: v for k, v in policy.items() if k not in ("products", "quotes")}, {
            "modes": ["reps", "alternating"], "ordinary": "numbersOnly", "directionReps": 2,
            "lead": "breathOnly", "countWhileLeading": "displayOnly", "timedCountdown": "numberWithPluck",
        })
        self.assertEqual({q["section"] for q in policy["quotes"]}, {"培训期每次训练怎么练", "培训期之后的呼吸提示"})
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                for q in policy["quotes"]:
                    self.assertIn(q["text"], plans.find_section(chapter, q["section"])[1])
                during = plans.find_section(chapter, "培训期每次训练怎么练")[1]
                self.assertIn('呼吸提示每一次都领"呼、吸"', during)
                self.assertIn("培训期、重练和保留教学的课整组都领呼吸。按原节拍听“吸”或“呼”", during)
                self.assertIn("遇到很短的拍子或组末收尾，也可能用提示音提醒换气", during)
                self.assertIn("领读的每一次，整次都不念数字，也不说“最后三次”。有空拍也不补报", during)
                self.assertIn("次数照常显示，动作节拍和计组不变。准备、开始、组间的“本组完成”和休息提示照旧", during)
                self.assertIn("最后 5 秒的倒数要听得全", during)
                self.assertIn("倒数碰上换气，准时报出这一秒的数字，同时用提示音提醒吸气或呼气，不再念换气口令", during)
                for old in ("数字可能稍晚", "来不及分开念", "同一秒里分开念", "数字和口令照上面分开念"):
                    self.assertNotIn(old, chapter)
                ordinary = plans.find_section(chapter, "培训期之后的呼吸提示")[1]
                self.assertNotIn("跟练课程每组只领前 2 次", ordinary)
                self.assertIn("培训期、重练第 1 周和保留培训期提示的课，都照上面练。", ordinary)
                self.assertIn("拆成几部分也一样", ordinary)
                self.assertIn("如果没选过领读次数，默认逐次只念数字，最后三次也照数念", ordinary)
                self.assertIn("每组前 2 次用不同的提示音提醒吸气和呼气", ordinary)
                self.assertIn("领读结束后，从下一次起按实际次数报数", ordinary)
                self.assertIn("比如每组只领前 2 次，做到第 3 次才听到“三”。选了不领读，就从“一”开始报", ordinary)
                self.assertIn("只改报数时机，不会改领读次数", ordinary)
                if code == "a65·chair":
                    self.assertIn("整节课都有，关不掉。组间休息照旧说满", ordinary)
                    self.assertIn("站直后照常换一口气，不用赶拍子", ordinary)
                    self.assertNotIn("默认不再听到换气提示", ordinary)
                else:
                    self.assertIn("有过培训结论的人从每组第 3 次起默认不再听到换气提示", ordinary)
                    self.assertIn("还没经过培训期的人，按次动作从第 3 次起默认继续响换气提示音", ordinary)
                    self.assertIn("默认每组前 2 次换气有人声领读，之后保留换气提示音", ordinary)
                    self.assertIn("左右交替报数也一样", ordinary)
                    if code.startswith(("a18·", "a40·")):
                        self.assertIn("或者不确定有没有的：整节课领完以后都有提示音，组间休息照旧说满", ordinary)
                        self.assertIn("农夫行走" if code.endswith("gym") else "靠墙静蹲", ordinary)

    def test_bad_speech_rows_cannot_be_published(self):
        tables = build.md_tables(training.PATH)
        products = build.load_products()
        changes = [
            ("modes", "取值", "reps、alternating、timed"),
            ("modes", "成品", "a18·home"),
            ("ordinary", "取值", "combined"),
            ("directionReps", "取值", "0"),
            ("lead", "取值", "breathFirstSamePhase"),
            ("countWhileLeading", "报数规则", "noRoom"),
            ("countWhileLeading", "取值", "numberWithPluck"),
            ("countWhileLeading", "来源", "《培训期每次训练怎么练》「有空拍也不补报」"),
            ("timedCountdown", "取值", "displayOnly"),
            ("timedCountdown", "取值", "splitIfPossible"),
            ("timedCountdown", "来源", "《培训期每次训练怎么练》「最后 5 秒的倒数要听得全」"),
            ("lead", "来源", ""),
            ("ordinary", "删除", None),
            ("directionReps", "重复", None),
        ]
        for key, field, value in changes:
            broken = copy.deepcopy(tables)
            rows = next(rs for header, rs in broken if "报数规则" in header)
            row = next(r for r in rows if r["报数规则"] == key)
            if field == "删除":
                rows.remove(row)
            elif field == "重复":
                rows.append(row)
            else:
                row[field] = value
            with self.subTest(key=key, field=field), patch.object(training, "md_tables", return_value=broken):
                with self.assertRaisesRegex(build.BuildError, "报数和换气"):
                    training.data(products)

    def test_rep_speech_dependencies_follow_both_phases(self):
        rules = json.loads(read("data/rules.json"))
        form = json.loads(read("manifest.json"))["intake"]
        clips = json.loads(read("data/motions.json"))["clips"]
        catalog = {p["文件名"]: p for p in build.load_products()}
        speech = self.cues["repSpeech"]
        for phase in ("起始", "稳定"):
            self.assertCountEqual([p["code"] for p in self.products.values() if p["phase"] == phase], speech["products"])
        for name, entry in self.products.items():
            chapters = section_review.split_sections(read(name + ".md"))
            deps = section_review.dependencies(catalog[name], chapters, form, self.products, rules, clips)
            with self.subTest(name=name):
                attached = {title: d["breathCue"]["repSpeech"] for title, d in deps.items() if "breathCue" in d}
                self.assertEqual(set(attached), {title for title in chapters if "动作库" in title or title == training.CHAPTER})
                self.assertEqual(len(attached), 2 if entry["phase"] == "起始" else 1)
                for rule in attached.values():
                    self.assertEqual(rule, {k: v for k, v in speech.items() if k != "products"})

    def test_playback_explanations_do_not_hide_changed_numbers(self):
        registry = plans.load_registry({exercises.product_code(p) for p in build.load_products()})
        quotes = [q["text"] for q in self.cues["repSpeech"]["quotes"]]
        changes = (("最后 5 秒", "最后 6 秒"), ("前 2 次换气", "前 3 次换气"),
                   ("每组第 3 次", "每组第 4 次"), ("做到第 3 次", "做到第 2 次"))
        for code, chapter in self.chapters.items():
            with self.subTest(code=code):
                lines = [(section, sentence) for section, sentence, _ in plans.sentences(chapter)
                         if any(old in sentence for old, _ in changes)]
                self.assertEqual(len(lines), 2 if code == "a65·chair" else 4)
                for section, sentence in lines:
                    sample = f"## {training.CHAPTER}\n### {section}\n{sentence}"
                    self.assertEqual(plans.check_coverage(code, sample, quotes, registry, code), [])
                    for old, new in changes:
                        if old in sentence:
                            changed = sample.replace(old, new)
                            self.assertTrue(plans.check_coverage(code, changed, quotes, registry, code))

    def test_rep_speech_keeps_manual_and_alternating_items_distinct(self):
        for name, product in self.products.items():
            with self.subTest(name=name):
                # 都以“次”为单位，不能据此给手动项加自动口令。
                rows = product["rows"]
                manual = [r for r in rows if r.get("manualStand") or r.get("manualAlternate")]
                alternating = [r for r in rows if r.get("alternate")]
                self.assertEqual(bool(manual), product["venue"] in ("chair", "bw"))
                self.assertEqual(bool(alternating), product["age"] != "a65")
                for row in manual:
                    self.assertEqual(row["reps"]["unit"], "reps")
                    self.assertIs(row["export"]["ok"], False)
                    self.assertNotIn("alternate", row)
                for row in alternating:
                    self.assertEqual(row["alternate"]["first"], "leftLeg" if product["age"] == "a13" else "rightLeg")
                    self.assertEqual(row["export"]["reason"], "需交替报数")
