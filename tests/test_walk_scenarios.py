"""仅使用成品和合成事实。执行成功不证明本人理解、实走或获准增加有氧。"""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import unittest

from research.walk_scenarios import (
    DIST, EARLY, HOME, MON, STABLE, TURNS, WED, Recall, Span, compare_windows,
    goal_comparison, neighbors, published, route_note, unique_spans,
)


class OriginalContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.rules = published()
        cls.spec = cls.rules["readiness"]["byProduct"][HOME]
        cls.home = (DIST / (HOME + ".md")).read_text(encoding="utf-8").replace("**", "")
        cls.stable = (DIST / (STABLE + ".md")).read_text(encoding="utf-8").replace("**", "")
        cls.cards = (Path(__file__).resolve().parents[1] / "research/walk_scenarios.md").read_text(encoding="utf-8")

    def test_sitting_reader_can_see_safety_before_revealing_answers(self):
        intro, *questions = self.cards.split("<details>")
        self.assertEqual(len(questions), 6)
        self.assertIn("未经专业审核，不是医学建议，不能替代医生的判断", intro)
        self.assertIn("无需起身", intro)
        for phrase in ("突发胸痛、胸闷、胸口压迫感或呼吸困难", "立即拨打 120", "不等保存、登录或同步"):
            self.assertIn(phrase, self.home)
            self.assertIn(phrase, intro)
        for card, phrase in zip(questions, ("同一顿饭选一种", "立即呼救", "不能还原", "直接结束",
                                            "等候不算实走", "清除草稿")):
            self.assertIn(phrase, card.split("</summary>")[1].split("</details>")[0])
        self.assertEqual(self.cards.count("</details>"), len(questions))

    def test_lunch_dinner_and_mindfulness_do_not_become_extra_cardio(self):
        schedule = self.spec["schedule"]
        relax = {o["id"]: o for o in self.spec["relax"]}
        training = {o["id"]: o["seconds"] for o in schedule["trainingOptions"]}
        self.assertEqual(training, {"lunch": 900, "walk": 900, "mindful": 900})
        self.assertEqual({k: relax[k]["seconds"] for k in schedule["recoveries"]},
                         {"lunch": 900, "walk": 1200, "mindful": 1200, "stretch": 720, "ride": 1200})
        self.assertEqual(schedule["exclusiveGroups"], [["walk", "mindful"], ["stretch", "ride"]])
        self.assertIn("能正常说话、不喘", self.home)
        self.assertIn("散步和冥想一次做完", self.home)
        self.assertIn("至少完成晚餐后那一次", self.home)
        self.assertIn("至少 4 天做到午餐、晚餐后两次散步", self.home)
        self.assertIn("非训练日＝完成主动恢复（拉伸 / 正念散步 / 慢骑）", self.home)
        habits = [(x["habit"], x["per"], x["days"]) for x in self.rules["habits"]
                  if "a18·home" in x["products"] and "标准" in x["segments"] and 2 in x["weeks"]]
        self.assertCountEqual(habits, [("散步", "week", 5), ("冥想", "week", 5)])
        for key in ("activity", "rest"):
            self.assertFalse(any(self.rules["readiness"]["counts"][key].values()))

    def test_original_conditions_and_two_different_rides(self):
        self.assertIn("20:00–20:20 | 主动恢复", self.home)
        self.assertIn("只有下雨、加班时的零阻力慢骑可以临时顶替", self.home)
        self.assertIn("有阻力的训练骑行不能代替散步", self.home)
        self.assertIn("第 2 周的稳态骑 20 分钟，骑完能说完整句子、第二天不觉得累", self.home)
        self.assertIn("其中已含 5 分钟热身", self.spec["schedule"]["manualBefore"]["D"])
        cardio, = [r for r in self.plan["rows"] if r.get("cardio") and 2 in r["weeks"]]
        self.assertEqual(cardio["day"], "D")
        self.assertFalse(cardio["export"]["ok"])
        q = {r["id"]: r for r in self.spec["questions"]}
        self.assertEqual(q["sleep"]["relax"], ["walk30"])
        self.assertEqual(q["alcohol"]["relax"], ["stroll"])
        for key in ("pain", "dizzy", "chest", "calf", "illChest"):
            self.assertEqual(q[key]["outcome"], "今天不练")
            self.assertNotIn("relax", q[key])

    def test_stable_goal_has_its_own_applicability_and_week(self):
        self.assertNotIn("多出来的分钟用动感单车", self.home)
        for phrase in ("选的目标从第 2 轮才开始做", "没有同意的那几周不算进升档",
                       "训练里原有的有氧算进去", "多出来的分钟用动感单车稳态（第七章的做法）或者快走",
                       "每周至少留 1 天不做有氧", "这一周的有氧大约做了多少分钟"):
            self.assertIn(phrase, self.stable)
        params = {p["name"]: p["number"] for p in self.rules["goals"]["params"] if "a18·home" in p["products"]}
        self.assertEqual(params["有氧每段最少分钟"], 10)
        self.assertEqual(params["有氧每周最少天数"], 5)
        self.assertIn("每段不少于 10 分钟", self.stable)
        self.assertIn("分在每周至少 5 天", self.stable)

    def test_adjacent_days_include_leg_work_and_unapproved_pairs(self):
        for key in "BC":
            warm = {s["name"] for s in self.spec["warmups"][key]["steps"]}
            self.assertLessEqual({"空蹲", "臀桥", "前后摆腿", "世界最伟大的拉伸"}, warm)
        self.assertEqual(self.spec["schedule"]["adjacent"], [["A", "B"]])
        cases = neighbors(self.plan, self.rules)
        self.assertEqual(cases["2026-11-04"]["retained"], "lunch")
        self.assertEqual([row["adjacent"] for row in cases.values()],
                         [["B", "假设步行", "C"], ["C", "假设步行", "D"], ["D", "假设步行", "未核"]])
        self.assertTrue(all(row["compatible"] is None for row in cases.values()))
        changed = deepcopy(self.rules)
        changed["readiness"]["byProduct"][HOME]["schedule"]["standard"][-1] = 7
        with self.assertRaisesRegex(ValueError, "重核"):
            compare_windows(self.plan, changed)


class ScenarioReview(unittest.TestCase):
    full = Recall("三段走完", "全程连续", True, "相符", stopped_for_safety=False)

    def test_three_turns_and_safe_route_are_separate(self):
        turns = dict.fromkeys(TURNS, True)
        self.assertEqual(route_note(True, True, turns), "仅合成转段可辨")
        self.assertIn("不开始", route_note(None, True, turns))
        self.assertIn("只看说明", route_note(True, False, turns))
        for key in TURNS:
            for value in (None, False, 1):
                self.assertIn("只看说明", route_note(True, True, {**turns, key: value}))
            self.assertIn("只看说明", route_note(True, True, {k: True for k in turns if k != key}))

    def test_audio_is_neither_continuity_nor_proof_of_a_turn(self):
        for audio in (True, False, None):
            trip = replace(self.full, sound_interrupted=audio)
            self.assertEqual(trip.outcome(), "完整样例")
            self.assertEqual(replace(trip, evidence="漏了换段").outcome(), "待核")
            self.assertEqual(replace(trip, confirmed=False).outcome(), "待本人确认")
            self.assertEqual(replace(trip, continuity=None).outcome(), "待核")
            for stopped in ("停走等候", "离开步道"):
                self.assertEqual(replace(trip, continuity=stopped, confirmed=False).outcome(), "部分")
                self.assertEqual(replace(trip, continuity=stopped).outcome(), "待核")

    def test_early_answer_does_not_keep_an_old_whole_trip_answer(self):
        for stage in EARLY:
            revised = self.full.change_stage(stage)
            self.assertIsNone(revised.continuity)
            self.assertFalse(revised.confirmed)
            self.assertEqual(revised.outcome(), "待核")
            verified = replace(revised, evidence="相符")
            self.assertEqual(verified.outcome(), "未实走" if stage == "未起步" else "部分")
            self.assertEqual(replace(verified, confirmed=True).outcome(), "待核")
            self.assertEqual(replace(verified, continuity="全程连续").outcome(), "待核")
            self.assertEqual(verified.change_stage("三段走完").outcome(), "待核")
        self.assertEqual(self.full.outcome(), "完整样例")

    def test_stop_and_uncertainty_survive_changes(self):
        original = replace(self.full, stopped_for_safety=True, evidence="冲突")
        revised = original.change_stage("稳定段停下")
        self.assertEqual(revised.evidence, "冲突")
        self.assertEqual(revised.outcome(), "停止优先")
        self.assertEqual(replace(self.full, stopped_for_safety=None).outcome(), "待核")
        self.assertEqual(replace(self.full, confirmed=1).outcome(), "待核")
        self.assertEqual(replace(self.full, stage="记不清").outcome(), "待核")


class ActualIntervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.rules = published()
        cls.lunch = Span("午", 1, WED, "lunch", 45600, 46500, "轻松")
        cls.short = Span("甲", 1, WED, "快走", 36000, 36300, "中等强度")
        cls.options = dict(product=STABLE, week_start=MON, effective_goal="减脂", extra_allowed=True)

    def compare(self, *spans, **overrides):
        return goal_comparison(self.rules, spans, **{**self.options, **overrides})

    def test_only_effective_and_permitted_goal_is_even_compared(self):
        for reason in (dict(product=HOME), dict(product="其他成品"), dict(effective_goal="保持"),
                       dict(effective_goal="增肌"), dict(effective_goal=None), dict(week_start=None),
                       dict(extra_allowed=None), dict(extra_allowed=False), dict(extra_allowed=1)):
            self.assertIsNone(self.compare(self.short, **reason))
        self.assertEqual(self.compare(self.lunch), [])

    def test_waiting_short_spans_and_total_time_do_not_prove_continuous_effort(self):
        s = self.short
        prep = replace(s, part=2, start=s.start - 300, end=s.start, kind="准备")
        wait = replace(s, part=3, start=s.end, end=s.end + 1, kind="等候")
        other = replace(s, part=4, start=wait.end, end=wait.end + s.seconds)
        close = replace(s, part=5, start=other.end, end=other.end + 300, kind="收尾")
        rows = [prep, s, wait, other, close]
        self.assertEqual([x[-1] for x in self.compare(*rows)], ["该段短于下限"] * 2)
        self.assertEqual(compare_windows(self.plan, self.rules, rows)[4]["observedSecondsOnly"], {"快走": 1200})
        self.assertEqual(self.compare(replace(s, end=s.start + 599))[0][-1], "该段短于下限")
        ten = replace(s, end=s.start + 600)
        self.assertEqual(self.compare(ten, ten)[0][-1], "仅该段达到时长下限")
        self.assertEqual(self.compare(replace(ten, kind="强度未核"))[0][-1], "强度待核")
        self.assertEqual(self.compare(replace(ten, kind="轻松"))[0][-1], "未达中等强度")

    def test_original_activities_never_become_an_extra_walk(self):
        for activity in ("lunch", "walk", "mindful", "stretch", "ride", "D单车"):
            self.assertEqual(self.compare(replace(self.short, end=37000, activity=activity)), [])
        for activity in ("试听", "计时", "呼吸", "计划", "回执"):
            with self.assertRaisesRegex(ValueError, "不能作证"):
                unique_spans([replace(self.short, activity=activity)])

    def test_d_includes_warmup_and_cannot_credit_a_second_ride(self):
        ride = Span("本周六", 1, MON + timedelta(days=5), "D单车", 66000, 67200)
        warmup = replace(ride, end=66300, kind="准备")
        steady = replace(ride, part=2, start=warmup.end, kind="中等强度")
        for records in ([ride, ride], [warmup, steady, steady]):
            window = compare_windows(self.plan, self.rules, records)[4]
            self.assertEqual(window["observedSecondsOnly"], {"D单车": 1200})
            self.assertEqual(self.compare(*records), [])
        for duplicate in (warmup, replace(warmup, original="另号", activity="ride")):
            with self.assertRaises(ValueError):
                compare_windows(self.plan, self.rules, [ride, duplicate])

    def test_receipts_do_not_duplicate_or_overwrite_contradictory_originals(self):
        s = self.lunch
        self.assertEqual(unique_spans([s, s]), [s])
        for other in (replace(s, end=s.end - 1), replace(s, day=s.day + timedelta(days=1)),
                      replace(s, activity="walk"), replace(s, original="另号"),
                      replace(s, part=2, start=s.end - 1, end=s.end + 10)):
            with self.assertRaises(ValueError):
                unique_spans([s, other])
        adjacent = replace(s, part=2, start=s.end, end=s.end + 1)
        self.assertEqual(unique_spans([adjacent, s]), [s, adjacent])

    def test_unverified_and_midnight_crossing_times_are_not_manufactured(self):
        for fields in (dict(original=" "), dict(day=None), dict(part=True), dict(start=True),
                       dict(start=-1), dict(end=self.lunch.start), dict(end=86401), dict(kind="已播放")):
            with self.assertRaises(ValueError):
                unique_spans([replace(self.lunch, **fields)])

    def test_late_prior_and_later_weeks_do_not_flow_into_the_current_settlement(self):
        earlier = replace(self.short, original="前", day=MON - timedelta(days=2))
        later = replace(self.short, original="后", day=MON + timedelta(days=7))
        current = replace(self.short, original="本", day=MON + timedelta(days=6))
        self.assertEqual([r[1] for r in self.compare(later, earlier, current, current)], ["本"])
        self.assertEqual([r[1] for r in self.compare(later, current, week_start=WED)], ["本", "后"])
        windows = compare_windows(self.plan, self.rules, [self.lunch, earlier, later, earlier, self.lunch])
        self.assertEqual([w["start"] for w in windows],
                         [(WED - timedelta(days=i)).isoformat() for i in range(6, -1, -1)])
        self.assertEqual(windows[-1]["end"], "2026-11-10")
        self.assertEqual([len(w["outsideWeek"]) for w in windows], [4, 3, 2, 1, 0, 1, 2])
        self.assertEqual([w["observedSecondsOnly"].get("快走") for w in windows],
                         [300, 300, 300, None, None, 300, 300])
        for w in windows:
            self.assertEqual(w["observedSecondsOnly"]["lunch"], 900)
            self.assertIsNone(w["totalLoad"])
        self.assertEqual(list(windows[4]["exampleSchedule"].values()), ["A", "B", "lunch", "C", "D"])
        self.assertEqual(compare_windows(self.plan, self.rules)[4]["observedSecondsOnly"], {})
