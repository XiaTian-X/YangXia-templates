"""居家起始第 2 周的恢复日、习惯和同项暴露。只读模板，实际操作另由配套程序核验。"""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from itertools import combinations, product
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "research"))
import build
import plans
import readiness
from stretch_relax import CHAPTERS, DIST, PRODUCT, WEDNESDAY, Fragment, original_parts, positions, windows


def combinations_from_schedule(ids, exclusive):
    """只比较日型白名单和互斥关系，不判时段、本人状态或执行资格。"""
    return {frozenset(group) for n in range(len(ids) + 1) for group in combinations(ids, n)
            if all(len(set(group).intersection(choices)) <= 1 for choices in exclusive)}


class StretchRelax(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (DIST / (PRODUCT + ".md")).read_text(encoding="utf-8")
        cls.rules = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))
        cls.plan = json.loads((DIST / "data/plans.json").read_text(encoding="utf-8"))["products"][PRODUCT]
        cls.spec = cls.rules["readiness"]["byProduct"][PRODUCT]
        cls.schedule = cls.spec["schedule"]
        cls.guides = cls.spec["stretches"]
        cls.options = {r["id"]: r for r in cls.spec["relax"]}

    def section(self, title):
        return plans.find_section(self.text, title)[1].replace("**", "")

    def test_original_readiness_matches_the_published_product(self):
        self.assertIn(build.DISCLAIMER, self.text)
        self.assertEqual((self.plan["code"], self.plan["phase"]), ("a18·home", "起始"))
        # 使用真实模板解析器在内存里还原，避免只测常量或拷贝排课逻辑。
        rebuilt = readiness.data({PRODUCT: self.plan}, lambda name: {PRODUCT: self.text}[name])
        self.assertEqual(rebuilt["byProduct"][PRODUCT], self.spec)
        self.assertEqual(rebuilt["counts"], self.rules["readiness"]["counts"])

    def test_no_fifth_lesson_or_separate_chapter_assignment(self):
        self.assertEqual(self.plan["segments"]["标准"]["days"], list("ABCD"))
        self.assertEqual(self.schedule["standard"], [1, 2, 4, 6])
        self.assertEqual(self.schedule["adjacent"], [["A", "B"]])
        self.assertEqual({r["day"] for r in self.plan["rows"] if 2 in r["weeks"] and "标准" in r["segments"]},
                         set("ABCD"))
        self.assertEqual(set(self.guides), {"A", "B", "C", "D", "rest"})
        self.assertEqual([x["id"] for x in self.spec["relax"] if x["id"] == "stretch"], ["stretch"])
        self.assertEqual(self.options["stretch"]["label"], "全身拉伸")
        self.assertIn("20:00–20:20 | 主动恢复", self.section("非训练日"))
        self.assertIn("非训练日＝完成主动恢复（拉伸 / 正念散步 / 慢骑）", self.section("每日 7 项核心习惯"))

    def test_original_day_types_and_evening_choices(self):
        s = self.schedule
        rest = {key: self.options[key]["seconds"] for key in s["recoveries"]}
        training = {o["id"]: o["seconds"] for o in s["trainingOptions"]}
        self.assertEqual(len(s["recoveries"]), len(rest))
        self.assertEqual(len(s["trainingOptions"]), len(training))
        self.assertEqual(rest, {"lunch": 900, "walk": 1200, "mindful": 1200, "stretch": 720, "ride": 1200})
        self.assertEqual(training, {"lunch": 900, "walk": 900, "mindful": 900})
        self.assertCountEqual(s["onTrainingDays"], training)
        self.assertEqual(s["exclusiveGroups"], [["walk", "mindful"], ["stretch", "ride"]])
        for options, evening, size in ((rest, (None, "stretch", "ride"), 18), (training, (None,), 6)):
            expected = {frozenset(x for x in row if x) for row in
                        product((None, "lunch"), (None, "walk", "mindful"), evening)}
            actual = combinations_from_schedule(options, s["exclusiveGroups"])
            self.assertEqual(actual, expected)
            self.assertEqual(len(actual), size)
            self.assertFalse(any({"stretch", "ride"} <= c or {"walk", "mindful"} <= c for c in actual))
        groups = combinations_from_schedule(rest, s["exclusiveGroups"])
        self.assertEqual(sum("stretch" in c for c in groups), 6)
        self.assertEqual(sum({"lunch", "stretch"} <= c for c in groups), 3)

    def test_calendar_never_grants_an_answer_or_a_preview(self):
        q = {x["id"]: x for x in self.spec["questions"]}
        self.assertEqual(q["sleep"]["relax"], ["walk30"])
        self.assertEqual(q["alcohol"]["relax"], ["stroll"])
        self.assertEqual(q["late"]["relax"], ["walk", "stretch"])
        self.assertIn("breathe", q["tired"]["relax"])
        self.assertTrue({"walk30", "stroll", "breathe", "journal", "scan", "morning"}.isdisjoint(
            self.schedule["recoveries"] + self.schedule["onTrainingDays"]))
        for reason in ("pain", "dizzy", "chest", "calf", "illChest"):
            self.assertEqual(q[reason]["outcome"], "今天不练")
            self.assertFalse(q[reason].get("relax"))
        self.assertIs(self.spec["recoveryRule"]["firstHalf"], True)

    def test_habits_use_days_and_remain_distinct_from_recovery_count(self):
        chapter = self.section("每日 7 项核心习惯")
        self.assertIn("至少完成晚餐后那一次", chapter)
        self.assertIn("5 项：加上 ⑤ 冥想、⑦ 动了", chapter)
        self.assertIn("散步和冥想一次做完", self.section("三个非冥想的放松手段"))
        week = self.section("第 2 周｜主题")
        self.assertIn("睡前 8 分钟 + 晨间 3 分钟", week)
        self.assertIn("标准段本周考核 5 项，做到 4 项算达标", week)
        self.assertIn("至少 4 天做到午餐、晚餐后两次散步", week)
        self.assertEqual(week.count("___/5　散步 ☐　冥想 ☐"), 7)
        habits = [(h["habit"], h["per"], h["days"]) for h in self.rules["habits"]
                  if self.plan["code"] in h["products"] and "标准" in h["segments"] and 2 in h["weeks"]]
        self.assertCountEqual(habits, [("散步", "week", 5), ("冥想", "week", 5)])
        for key in ("rest", "activity"):
            self.assertEqual(self.rules["readiness"]["counts"][key], dict(
                training=False, advance=False, increase=False, breaksGap=False, rotation=False, mastery=False))

    def test_ride_is_not_a_second_recovery_or_a_cardio_credit(self):
        self.assertIn("零到低阻力", self.options["ride"]["text"])
        self.assertIn("它不算 4 次训练之一", self.section("每周 4 练怎么排"))
        self.assertIn("只有下雨、加班时的零阻力慢骑可以临时顶替", self.section("餐后散步"))
        self.assertIn("有氧，其中已含 5 分钟热身，不再重复", self.schedule["manualBefore"]["D"])
        ride, = [r for r in self.plan["rows"] if 2 in r["weeks"] and r["day"] == "D" and r.get("cardio")]
        self.assertFalse(ride["export"]["ok"])
        self.assertIn("稳态 20 分钟", self.section("第 2 周｜主题"))

    def test_recovery_does_not_change_the_four_lesson_day_definition(self):
        original = self.section("非训练日")
        self.assertIn("18:30 | 晚餐", original)
        self.assertNotIn("加餐", original)
        self.assertIn("训练日（四节主课）", self.section("热量账"))
        self.assertIn("非训练日晚餐 19:00 前吃完", self.section("负面清单"))
        self.assertIn("标准段 4 次，减量段 3 次", self.section("第 2 周｜主题"))

    def test_neighboring_support_is_not_zero_or_extra_static_holds(self):
        for key in "BC":
            warm = {r["name"]: r["text"] for r in self.spec["warmups"][key]["steps"]}
            self.assertIn("左手撑地", warm["世界最伟大的拉伸"])
            self.assertIn("弓步", warm["世界最伟大的拉伸"])
            self.assertTrue({"猫牛式", "空蹲", "臀桥", "前后摆腿"} <= warm.keys())
        for key, name, contact in (("B", "手腕", "跪姿，手掌贴地"), ("C", "胸椎旋转 · 穿针", "四足跪姿")):
            rows = {r["name"]: r for r in self.guides[key]["steps"]}
            self.assertIn(contact, rows[name]["text"])
        parts = original_parts(self.spec)
        self.assertFalse(any(r[0] == "腿臀" for key in "BC" for r in parts[key]))
        self.assertEqual(sum(r[3] for r in parts["C"] if r[0] == "背部等"), 120)

    def test_original_rest_order_side_timing_and_shared_end(self):
        rest = self.guides["rest"]
        rows = rest["steps"]
        base = self.guides["A"]["steps"][:-1] + self.guides["C"]["steps"][:-1]
        self.assertEqual([(r["name"], r["text"], r["perSide"]) for r in rows[:-1]],
                         [(r["name"], r["text"], r["perSide"]) for r in base])
        self.assertEqual([r["perSide"] for r in rows], [True] * 5 + [False, True, True, False, False])
        self.assertEqual([r["seconds"] for r in rows], [30] * 9 + [240])
        self.assertEqual([r["name"] for r in rows[-2:]], ["婴儿式", "猫牛式和婴儿式"])
        self.assertIn("两项合计 4 分钟，自行换项", rows[-1]["text"])
        self.assertTrue(all("停住 30 秒" in r["breathing"] for r in rows[:-1]))
        self.assertTrue(all(not r.get("inhaleSeconds") and not r.get("exhaleSeconds") for r in rows))
        parts = original_parts(self.spec)["rest"]
        self.assertEqual([r[0] for r in parts], ["腿臀"] * 10 + ["背部等"] * 6 + ["共用段"])
        self.assertEqual(sum(r[3] for r in parts), self.options["stretch"]["seconds"])
        for phrase in ("不弹震", "不憋气", "跪着膝盖还是疼", "婴儿式跳过", "站姿弓步"):
            self.assertIn(phrase, "".join(rest["notes"]))

    def test_after_lesson_is_per_original_part_without_rest_day_shared_end(self):
        split = self.rules["training"]["byProduct"][self.plan["code"]]["split"]
        self.assertEqual(split["eachPart"], ["warmup", "course", "stretch"])
        self.assertEqual(split["count"], "sameDayOnce")
        self.assertFalse(split["acrossDays"])
        for key in "ABCD":
            rows = self.guides[key]["steps"]
            self.assertEqual({r["seconds"] for r in rows[:-1]}, {20})
            self.assertEqual((rows[-1]["name"], rows[-1]["seconds"]), ("收尾深呼吸", 50))
            self.assertNotIn("猫牛式和婴儿式", [r["name"] for r in rows])
        self.assertEqual([row[2] for row in positions(self.guides["A"]["steps"])], [20] * 10 + [50])
        self.assertNotIn("收尾深呼吸", [r["name"] for r in self.guides["rest"]["steps"]])

    def test_rebuilt_product_rejects_missing_shared_end_or_modified_side_dose(self):
        for phrase, wrong in (("再加 4 分钟的猫牛式和婴儿式", "再给每项 4 分钟"),
                              ("各做一遍，每个 30 秒", "各做一遍，每个 20 秒")):
            self.assertIn(phrase, self.text)
            changed = self.text.replace(phrase, wrong)
            with self.subTest(phrase=phrase), self.assertRaises(build.BuildError):
                readiness.data({PRODUCT: self.plan}, lambda _: changed)

    def test_wednesday_only_counts_original_time_once_per_window(self):
        comparison = windows(self.plan, self.spec)
        self.assertEqual(len(comparison), 7)
        self.assertEqual([w["start"] for w in comparison],
                         ["2026-10-29", "2026-10-30", "2026-10-31", "2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"])
        self.assertEqual(comparison[-1]["end"], "2026-11-10")
        self.assertEqual([len(w["outsideWeek"]) for w in comparison], [4, 3, 2, 1, 0, 1, 2])
        self.assertEqual([w["original"]["腿臀"] for w in comparison], [500, 500, 500, 620, 620, 420, 420])
        self.assertEqual([w["original"]["背部等"] for w in comparison], [180, 300, 300, 320, 320, 320, 320])
        for w in comparison:
            self.assertEqual(w["original"], w["chaptered"])
            self.assertEqual([w["original"][k] - w["lunchOnly"][k] for k in CHAPTERS], [300, 180, 240])
            self.assertEqual(sum(w["original"].values()) - sum(w["separateFive"].values()), 420)
            self.assertEqual(sum(w["duplicateFive"].values()) - sum(w["original"].values()), 300)
            self.assertEqual(w["observedOnly"], {})
            self.assertIsNone(w["actualTotal"])
            self.assertIsNone(w["elapsed"])
            self.assertFalse(w["publishable"])

    def test_same_title_changed_form_or_wrong_week_is_not_the_same_reference(self):
        spec = deepcopy(self.spec)
        spec["stretches"]["A"]["steps"][2]["text"] = "椅坐版本"
        with self.assertRaisesRegex(ValueError, "同名异动作"):
            windows(self.plan, spec)
        spec = deepcopy(self.spec)
        spec["schedule"]["standard"][-1] = 7
        with self.assertRaisesRegex(ValueError, "原周"):
            windows(self.plan, spec)

    def test_split_parts_late_retry_and_partial_remain_on_their_own_dates(self):
        # 前周六拆课按部分分别核。只核实了 D 的股四头肌第一侧，不推断另一侧。
        prior = Fragment("previous", WEDNESDAY - timedelta(days=4), "D", ((3, 20),))
        current = Fragment("current", WEDNESDAY, "rest", ((1, 12),))
        monday = Fragment("next", WEDNESDAY + timedelta(days=5), "A", ())
        study = windows(self.plan, self.spec, [current, prior, replace(prior, part=2), current, prior, monday])
        self.assertEqual([len(w["observedOnly"].get("2026-10-31", ())) for w in study], [2, 2, 2, 0, 0, 0, 0])
        for w in study:
            observed = w["observedOnly"]
            self.assertNotIn("2026-11-09", observed)
            self.assertEqual(observed["2026-11-04"], [("腿臀", "股四头肌", "第一侧", 12)])
            if "2026-10-31" in observed:
                self.assertEqual(observed["2026-10-31"], [("腿臀", "股四头肌", "第一侧", 20)] * 2)
            self.assertIsNone(w["actualTotal"])
        self.assertEqual(study[4]["chaptered"], windows(self.plan, self.spec)[4]["original"])

    def test_two_child_pose_occurrences_and_a_lesson_close_stay_distinct(self):
        rest = Fragment("one", WEDNESDAY, "rest", ((16, 30), (17, 75)))
        after = Fragment("after", WEDNESDAY - timedelta(days=2), "A", ((11, 50),))
        w = windows(self.plan, self.spec, [rest, after])[4]
        self.assertEqual(w["observedOnly"], {"2026-11-04": [
            ("背部等", "婴儿式", "不分侧", 30), ("共用段", "猫牛式和婴儿式", "不分侧", 75)]})
        self.assertIsNone(w["actualTotal"])

    def test_no_chapter_as_second_record_or_substitution_by_playback(self):
        row = Fragment("one", WEDNESDAY, "rest", ((1, 30),))
        invalid = [replace(row, part=2), replace(row, day=WEDNESDAY + timedelta(days=1)),
                   replace(row, source="A"), replace(row, observed=((1, 20),)),
                   replace(row, observed=((1, 30), (1, 30))), replace(row, observed=((18, 1),)),
                   replace(row, observed=((1, True),)), replace(row, observed=((1, 0),))]
        invalid += [replace(row, key="other", source=s) for s in
                    ("lunch", "mindful", "ride", "breathe", "preview", "wall-first-seated-v2")]
        for other in invalid:
            with self.subTest(row=other), self.assertRaises(ValueError):
                windows(self.plan, self.spec, [row, other])
