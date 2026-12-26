"""从原周复盘到稳定首周的发布物约定。日期、回执和个人结论交由配套程序核对。"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import plans

DIST = ROOT / "dist"
ADULT = [f"a{age}·{venue}" for age in (18, 40) for venue in ("home", "bw", "gym")]
PAIRS = [code for code in ADULT if not code.endswith("·gym")]


def applicable(rows, code):
    return [row for row in rows if code in row["products"]]


def section(name, title):
    text = (DIST / (name + ".md")).read_text(encoding="utf-8")
    return plans.find_section(text, title)[1].replace("**", "")


class WeeklyReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))
        products = json.loads((DIST / "data/plans.json").read_text(encoding="utf-8"))["products"]
        cls.names = {(p["code"], p["phase"]): name for name, p in products.items()}
        cls.products = products

    def test_habit_units_and_weeks(self):
        # 6–12 岁的周提醒天数不能替代四周成功线。长者降时长，仍按天数填。
        for code in ADULT + ["a13·bw", "a06·play", "a65·chair"]:
            for segment in (["标准"] if code == "a06·play" else ["标准", "减量"]):
                with self.subTest(code=code, segment=segment):
                    habits = [h for h in applicable(self.rules["habits"], code) if segment in h["segments"]]
                    changes = [r for r in applicable(self.rules["nextRound"], code)
                               if segment in r["segments"] and r["targets"]]
                    names = ["散步", "冥想"]
                    targets = []
                    if code == "a06·play":
                        names = ["动够60分钟", "按时上床", "视屏少于2小时"]
                        targets = [{"kind": "line", "days": 16}]
                    elif code == "a13·bw":
                        names = ["动够60分钟", "按时上床"]
                        targets = [{"kind": "weekDays", "days": 4}]
                    elif code == "a65·chair":
                        names = ["散步"]
                        targets = [{"kind": "minutesDown", "habit": "散步", "step": 5, "min": 5}]
                        if segment == "标准":
                            names.append("放松")
                            targets.append({"kind": "minutes", "habit": "放松", "value": 3})
                    self.assertCountEqual([h["habit"] for h in habits], names)
                    for h in habits:
                        self.assertEqual((h["per"], h["days"]),
                                         ("segment", 20) if code == "a06·play" else ("week", 5))
                        self.assertEqual(h["weeks"], [2, 3, 4] if h["habit"] == "放松" else [1, 2, 3, 4])
                    self.assertEqual([r["targets"] for r in changes], [targets] if targets else [])
                    if changes:
                        when = {"kind": "anyBelowLine"} if code == "a06·play" else {
                            "kind": "habitWeekMiss", "habits": names}
                        self.assertEqual(changes[0]["when"], [when])

    def test_sick_days_and_teen_restore_are_not_adult_thresholds(self):
        child = applicable(self.rules["nextRound"], "a06·play")
        first = min(child, key=lambda r: r["order"])
        self.assertEqual(first["when"], [{"kind": "sickOver", "value": 7}])
        self.assertEqual((first["result"], first["targets"]), ("不评重来", []))
        page = section("6-12岁-户外与游戏版（家长版）", "下一轮的方向")
        self.assertIn("16 × 没生病天数 ÷ 28，有小数就进一位，例如生病 3 天是 15 天", page)
        teen = section(self.names["a13·bw", "起始"], "下一轮的方向")
        self.assertIn("60 分钟和上床时间本身不放宽", teen)
        self.assertIn("做到了再改回每周 5 天", teen)
        params = self.rules["stable"]["params"]
        self.assertEqual([x["value"] for x in applicable(params, "a13·bw")
                          if x["name"] == "进稳定期要习惯达标"], ["是"])

    def test_minimum_and_independent_activity_are_distinct(self):
        counts = self.rules["readiness"]["counts"]
        for kind in ("minimum-push", "minimum-squat", "activity", "rest"):
            with self.subTest(kind=kind):
                actual = counts[kind]
                self.assertIs(actual["training"], kind.startswith("minimum-"))
                for key in ("advance", "increase", "mastery"):
                    self.assertIs(actual[key], False)
                for key in ("breaksGap", "rotation"):
                    self.assertIs(actual[key], kind.startswith("minimum-"))

    def test_second_week_self_check_and_later_protections(self):
        for code in PAIRS:
            with self.subTest(code=code):
                rows = applicable(self.rules["cardio"], code)
                self.assertCountEqual([(r["weeks"], r["when"], r["mode"]) for r in rows], [
                    ([1, 2], "always", "稳态"), ([3, 4], "selfCheckPassed", "间歇"),
                    ([3, 4], "selfCheckFailed", "稳态"), ([3, 4], "hypertensionNoDoctor", "稳态"),
                    ([3, 4], "severeObeseNoDoctor", "稳态")])
                failed, = [r for r in rows if r["when"] == "selfCheckFailed"]
                self.assertEqual(failed["duration"], "20 分钟")
                page = section(self.names[code, "稳定"], "稳定期说明")
                self.assertRegex(page, r"第 2 周.*能说完整句子、第二天不觉得累.*第 3–4 周继续稳态 20 分钟")

    def test_end_fields_match_the_fourth_week(self):
        assess = self.rules["assess"]
        for code in PAIRS:
            with self.subTest(code=code):
                rows = [t for t in applicable(assess["tests"], code) if "段末" in t["timing"]]
                expected = {"pushup-test": ["level", "value"], "body": ["height", "weight", "waist"]}
                page = section(self.names[code, "起始"], "第 4 周｜")
                if code.startswith("a40"):
                    self.assertRegex(page, r"重新测一次俯卧撑次数.*同一难度级.*还剩 1–2 次余力就停")
                    self.assertNotIn("俯卧撑最大次数", page)
                else:
                    self.assertRegex(page, r"重新测一次俯卧撑最大次数.*同一难度级.*正常节奏")
                if code.endswith("·home"):
                    expected["bike-test"] = ["mode", "value"]
                    bike, = [t for t in rows if t["id"] == "bike-test"]
                    self.assertEqual((bike["timing"], bike["judge"]), (["段末"], "只记录"))
                    self.assertIn("单车（稳态分钟 / 间歇轮数）", section(self.names[code, "起始"], "月度总结"))
                else:
                    expected["wallsit-test"] = ["value", "depth"]
                    limit, = [p["number"] for p in applicable(assess["params"], code) if p["name"] == "高血压静蹲上限"]
                    self.assertEqual(limit, 30)
                    self.assertIn(f"有高血压或没确认的，靠墙静蹲测试最多 {limit} 秒", page)
                    self.assertRegex(page, r"靠墙静蹲时间.*同一深度")
                self.assertCountEqual([(t["id"], t["fields"]) for t in rows], expected.items())

    def test_only_standard_upward_result_can_lead_to_stable(self):
        for code in PAIRS:
            with self.subTest(code=code):
                end = applicable(self.rules["nextRound"], code)
                actual = [(r["segments"], r["order"], r["when"], r["result"], r["upward"], r["next"])
                          for r in end if not r["extra"]]
                expected = [
                    ("标准", 1, 14, None, "添装备", True, "标准"),
                    ("标准", 2, 12, 13, "原样", False, "标准"),
                    ("标准", 3, 0, 11, "减量", False, "减量"),
                    ("减量", 1, 9, None, "回标准段", True, "标准"),
                    ("减量", 2, 0, 8, "减量", False, "减量"),
                ]
                self.assertCountEqual(actual, [
                    ([s], i, [{"kind": "trainings", "min": lo, "max": hi}], result, up, dest)
                    for s, i, lo, hi, result, up, dest in expected])
                keys = applicable(self.rules["stable"]["params"], code)
                self.assertEqual([p["value"] for p in keys if p["name"] == "进稳定期的结论"], ["添装备"])
                page = section(self.names[code, "起始"], "下一轮的方向")
                self.assertRegex(page, r"疼痛、头晕或胸闷.*不进稳定期、不升级.*原来是减量段就继续减量")
                for text in ("完成 ≥ 14 练", "完成 12–13 练", "完成 < 12 练", "不添装备也行"):
                    self.assertIn(text, page)

    def test_stable_first_week_preserves_each_day_and_its_alternatives(self):
        def first_week(product, segment, day):
            # 去掉分段与周次索引，逐项比较条件、退路、呼吸、用量和本周依据。
            return [({k: v for k, v in r.items() if k not in ("segments", "weeks", "evidence")},
                     r.get("evidence", {}).get("1"))
                    for r in product["rows"] if segment in r["segments"] and 1 in r["weeks"] and r["day"] == day]

        for code in PAIRS:
            src, dst = (self.names[code, phase] for phase in ("起始", "稳定"))
            initial, stable = self.products[src], self.products[dst]
            with self.subTest(code=code):
                self.assertEqual(initial["segments"]["减量"]["days"], ["A", "B+C", "D"])
                self.assertEqual(initial["segments"]["标准"]["days"], list("ABCD"))
                self.assertEqual(stable["segments"]["稳定"]["days"], list("ABCD"))
                self.assertEqual(stable["sourceWeeks"][0], 1)
                self.assertEqual(set(stable["lessonCatalog"]), set("ABCD"))
                for day in "ABCD":
                    self.assertEqual(stable["lessonCatalog"][day], initial["lessonCatalog"][day])
                    source = first_week(initial, "标准", day)
                    self.assertTrue(source, day)
                    self.assertEqual(first_week(stable, "稳定", day), source, day)
                page = section(dst, "稳定期说明")
                self.assertIn("接着用上一轮最后定下的难度级和次数", page)
                progress = {r["rule"]: r["value"] for r in applicable(self.rules["progress"], code)}
                if code.startswith("a40"):
                    self.assertEqual(progress["下一轮升级窗口"], {"min": 1, "max": 2})
                    self.assertEqual(progress["下一轮升级"], {"min": 1, "max": 1})
                    self.assertIn("每周最多升一个，同一个动作一轮只升一级", page)
                else:
                    self.assertEqual(progress["升级周"], {"min": 4, "max": 4})
                    self.assertIn("其他人第 1–2 周不往上调", page)
