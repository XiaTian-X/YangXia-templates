"""周五单门研究复演。只核原件和合成反例，不形成授课或训练资格。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
import unittest

from research.stretch_relax import Fragment
from research.walk_admission import source, timetable
from research.walk_scenarios import (
    Recall, TURNS, Span, goal_comparison, published, HOME, STABLE,
)
from research.walk_friday import (
    Slot, ORIGINAL, LUNCH, EVENING, inspect_original, activity_matrix, before_dinner, walking_review, report,
)
from research.walk_friday_load import (
    FRI, MON, THU, SAT, SEATED, WALK, QUAD, CALF, adjacent_cases, gaps_around_meals, seven_windows,
)


class Friday(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plan, cls.spec = source()
        cls.times = timetable(cls.text, cls.spec)


class OriginalActivities(Friday):
    def test_current_recovery_is_not_a_third_study_or_a_second_stretch(self):
        # 同一恢复活动在现行成品中有周五选修入口，不能再给旧案一个时段。
        policy = self.spec["schedule"]["fridayRecovery"]
        self.assertEqual(policy["relaxId"], "stretch")
        self.assertEqual((policy["week"], policy["isoDay"]), (2, FRI.isoweekday()))
        self.assertEqual(policy["seconds"], sum(s["seconds"] * (2 if s["perSide"] else 1)
                                              for s in self.spec["stretches"]["rest"]["steps"]))
        self.assertNotIn(policy["id"], self.spec["schedule"]["recoveries"])
        self.assertFalse(self.compare(choices=[policy["id"]])["firstChoiceForReview"])
        chosen = Slot("friday", policy["relaxId"], policy["start"], policy["end"])
        for candidate in (SEATED, WALK):
            result = self.compare(ORIGINAL + (chosen,), [candidate])
            self.assertFalse(result["firstChoiceForReview"])
            self.assertIn("保留已有恢复", result["reasons"])
            self.assertEqual(len(result["kept"]), 3)
            self.assertFalse(result["publishable"])

    def compare(self, slots=ORIGINAL, choices=(SEATED,), **facts):
        return inspect_original(self.spec, slots, choices, **{"restricted": False, **facts})

    def test_two_alternatives_same_original_no_new_assignment(self):
        for key in (SEATED, WALK):
            original = deepcopy(ORIGINAL)
            result = self.compare(original, [key])
            self.assertTrue(result["firstChoiceForReview"])
            self.assertFalse(result["publishable"])
            self.assertEqual(original, ORIGINAL)
            self.assertEqual([(s["key"], s["start"], s["end"]) for s in result["kept"]],
                             [("noon", "12:30", "12:45"), ("evening", "19:10", "19:30")])
        for choices in [[], [WALK, SEATED], [SEATED, WALK], [SEATED, SEATED], ["walk"],
                        ["wall-first-seated-v1"], ["stretch"]]:
            self.assertFalse(self.compare(choices=choices)["firstChoiceForReview"])

    def test_blank_unread_moved_already_chosen_or_other_facts_do_not_expand_scope(self):
        for rows in [(), None, (LUNCH,), (replace(LUNCH, key="换号"), EVENING),
                     (LUNCH, replace(EVENING, activity="mindful")),
                     (replace(LUNCH, start="12:40", end="12:55"), EVENING),
                     ORIGINAL + (Slot("额外", "breathe", "20:00", "20:05"),)]:
            result = self.compare(rows)
            self.assertFalse(result["firstChoiceForReview"])
            self.assertEqual(len(result["kept"]), len(rows or ()))
        for flag in [dict(draft=True), dict(blank=True), dict(restricted=True), dict(restricted=None)]:
            self.assertFalse(self.compare(**flag)["firstChoiceForReview"])
        self.assertIn("原件未取齐", self.compare(None)["reasons"])
        self.assertIn("保留明确留空", self.compare((), blank=True)["reasons"])
        self.assertIn("未列活动", self.compare(())["reasons"])
        self.assertFalse(inspect_original(self.spec, ORIGINAL, [WALK])["firstChoiceForReview"])

    def test_prior_choice_and_mutual_exclusion_cannot_be_overwritten(self):
        ride = Slot("骑", "ride", "20:00", "20:20")
        stretch = Slot("拉", "stretch", "20:20", "20:32")
        for item in (ride, stretch):
            for key in (SEATED, WALK):
                for status in ("已排未做", "已开始", "已完成", "已跳过", "待传"):
                    result = self.compare(ORIGINAL + (replace(item, status=status),), [key])
                    self.assertIn("保留已有恢复", result["reasons"])
                    self.assertFalse(result["firstChoiceForReview"])
                    self.assertEqual(result["kept"][-1]["status"], status)
        mindful = Slot("正念", "mindful", "19:30", "19:50")
        for extra in [(ride, stretch), (mindful,)]:
            self.assertIn("原活动互斥", self.compare(ORIGINAL + extra)["reasons"])

    def test_morning_not_inferred_from_evening_or_an_expired_slot(self):
        for status in ("已完成", "已跳过", "已开始", "部分", "待核"):
            evening = replace(EVENING, status=status, end="19:25")
            result = self.compare((replace(LUNCH, status="已完成"), evening))
            self.assertFalse(result["firstChoiceForReview"])
            self.assertNotIn("未开始项预留不足", result["reasons"])
        self.assertIn("未开始项预留不足", self.compare((LUNCH, replace(EVENING, end="19:25")))["reasons"])
        for row in (replace(LUNCH, day=THU), replace(LUNCH, key=EVENING.key), replace(LUNCH, key=" ")):
            with self.assertRaises(ValueError):
                self.compare((row, EVENING))

    def test_all_eighteen_preserved_combinations_compare_distinct_durations(self):
        cases = activity_matrix(self.spec)
        self.assertEqual(Counter(row["impact"] for row in cases), {"不变": 2, "仅缩短": 4, "失去选项": 12})
        totals = {tuple(row["activities"]): (row["originalSeconds"] // 60, row["hypotheticalWalkSeconds"] // 60)
                  for row in cases}
        self.assertEqual(len(totals), 18)
        self.assertEqual(totals["lunch",], (15, 30))
        for kind in ("walk", "mindful"):
            self.assertEqual(totals["lunch", kind], (35, 50))
            self.assertEqual(totals["lunch", kind, "stretch"], (47, 62))
            self.assertEqual(totals["lunch", kind, "ride"], (55, 70))
        self.assertFalse(any({"walk", "mindful"} <= set(k) or {"stretch", "ride"} <= set(k) for k in totals))


class CombinedLoad(Friday):
    def windows(self, *spans, **changes):
        return seven_windows(self.plan, self.spec, spans, retained=ORIGINAL, **changes)

    def test_adjacent_meal_intervals_are_not_recovery_or_permission(self):
        paper = gaps_around_meals(self.text, self.times)
        self.assertEqual(paper["clockMinutes"], dict(thursdayToLunch=1040, lunchToDinnerWalk=385,
                                                     dinnerWalkToWindow=30, windowToSaturday=1320))
        self.assertIsNone(paper["actualRecoveryMinutes"])
        self.assertIsNone(paper["observedOverlap"])
        self.assertIsNone(paper["latestObservedWalkEndToWindowSeconds"])
        # 只有表面上的半小时。晚间走到窗口边界与多走一秒，分开核实。
        walk = Span("evening", 1, FRI, "walk", 19*3600 + 10*60, 20*3600, "轻松")
        for delta in (-1, 0, 1):
            actual = replace(walk, end=walk.end + delta)
            result = gaps_around_meals(self.text, self.times, [actual, actual])
            self.assertEqual(result["observedOverlap"], delta > 0)
            self.assertEqual(result["latestObservedWalkEndToWindowSeconds"], -delta)
            self.assertIsNone(result["actualRecoveryMinutes"])

    def test_week_moves_and_same_title_different_posture_need_review(self):
        changed = deepcopy(self.spec)
        changed["stretches"]["D"]["steps"][1]["text"] = "同名改成另一种做法"
        with self.assertRaises(ValueError):
            seven_windows(self.plan, changed)
        changed = deepcopy(self.spec)
        changed["schedule"]["standard"][-1] = 7
        with self.assertRaises(ValueError):
            seven_windows(self.plan, changed)

    def test_two_triples_and_four_directions_are_independent(self):
        for key, case in adjacent_cases(self.spec).items():
            self.assertEqual(case["days"], ["C", key, "D"])
            self.assertEqual(case["listedDirections"], [False, False])
            self.assertIsNone(case["combinedLoad"])
        synthetic = deepcopy(self.spec)
        synthetic["schedule"]["adjacent"].append(["C", SEATED])
        changed = adjacent_cases(synthetic)
        self.assertEqual(changed[SEATED]["listedDirections"], [True, False])
        self.assertEqual(changed[WALK]["listedDirections"], [False, False])
        self.assertIsNone(changed[SEATED]["combinedLoad"])

    def test_friday_anchor_not_wednesday_or_calendar_week_only(self):
        windows = self.windows()["windows"]
        self.assertEqual([w["start"] for w in windows],
                         ["2026-10-31", "2026-11-01", "2026-11-02", "2026-11-03",
                          "2026-11-04", "2026-11-05", "2026-11-06"])
        self.assertEqual(windows[-1]["end"], "2026-11-12")
        self.assertEqual([len(w["outsideWeek"]) for w in windows], [2, 1, 0, 1, 2, 3, 4])
        self.assertEqual(["".join(w["main"].values()) for w in windows],
                         ["ABC", "ABCD", "ABCD", "BCD", "CD", "CD", "D"])
        self.assertEqual([w["thursdayInWindow"] and w["saturdayInWindow"] for w in windows],
                         [False] + [True] * 5 + [False])
        self.assertEqual([w["originalReferenceSecondsPerSide"][QUAD] for w in windows], [20, 40, 40, 20, 20, 20, 20])
        self.assertEqual([w["originalReferenceSecondsPerSide"][CALF] for w in windows], [20, 20, 20, 0, 0, 0, 0])
        self.assertEqual([w["seatedReferenceSecondsPerSide"][QUAD] for w in windows], [50, 70, 70, 50, 50, 50, 50])
        self.assertEqual([w["seatedReferenceSecondsPerSide"][CALF] for w in windows], [50, 50, 50, 30, 30, 30, 30])
        for w in windows:
            self.assertEqual(w["retainedFriday"], {"noon": "lunch", "evening": "walk"})
            self.assertEqual(w["knownActiveSeconds"], {})
            self.assertIsNone(w["totalLoad"])

    def test_known_fragments_retries_and_split_cooldowns_keep_dates_and_sides(self):
        noon = Span("noon", 1, FRI, "lunch", 45000, 45900, "轻松")
        evening = Span("evening", 1, FRI, "walk", 69000, 69600, "轻松")
        wait = replace(evening, part=2, start=69600, end=69660, kind="等候")
        prior, later = MON - timedelta(days=1), MON + timedelta(days=9)
        before = Span("前", 1, prior, "ride", 0, 40)
        after = Span("后", 1, later, "mindful", 0, 70)
        split = Fragment("周六原号", SAT, "D", ((3, 12),))
        result = self.windows(after, noon, evening, before, wait, noon, before,
                              fragments=[split, split, replace(split, part=2)], safety_dates=[prior, prior, later])
        windows = result["windows"]
        self.assertEqual(result["safetyReviewDates"], ["2026-11-01", "2026-11-11"])
        self.assertEqual([len(w["safetyDatesInWindow"]) for w in windows], [1, 1, 0, 0, 0, 1, 1])
        self.assertEqual([w["knownActiveSeconds"].get("ride") for w in windows], [40, 40] + [None]*5)
        self.assertEqual([w["knownActiveSeconds"].get("mindful") for w in windows], [None]*5 + [70, 70])
        self.assertEqual(windows[0]["knownHoldFragments"], {})
        for w in windows:
            self.assertEqual(w["knownActiveSeconds"]["walk"], 600)
            self.assertEqual(w["knownActiveSeconds"]["lunch"], 900)
            self.assertEqual(w["waitingSeconds"], {"walk": 60})
            self.assertIsNone(w["totalLoad"])
        for w in windows[1:]:
            self.assertEqual(w["knownHoldFragments"]["2026-11-07"], [("腿臀", QUAD, "第一侧", 12)] * 2)

    def test_wrong_day_identity_and_conflicting_parts_are_not_overwritten(self):
        noon = Span("noon", 1, FRI, "lunch", 45000, 45900)
        for bad in (replace(noon, day=THU), replace(noon, original="又一号"), replace(noon, activity="walk"),
                    replace(noon, end=45899), replace(noon, part=2)):
            with self.assertRaises(ValueError):
                self.windows(noon, bad)
        with self.assertRaises(ValueError):
            self.windows(fragments=[Fragment("错误周六", THU, "D", ((3, 1),))])
        with self.assertRaises(ValueError):
            self.windows(fragments=[Fragment("noon", FRI, "rest", ((1, 12),))])
        with self.assertRaises(ValueError):
            self.windows(Span("单车", 1, FRI, "D单车", 0, 100))


class WalkOnly(Friday):
    def test_before_dinner_longest_net_gap_not_sum_and_no_guessed_overhead(self):
        def gap(taken, window=("18:10", "18:30")):
            return before_dinner(self.times, ORIGINAL, window, taken)
        self.assertEqual(gap(None), dict(netMinutes=None, fitsReference=None, overlapsOriginal=None))
        self.assertIsNone(gap([], None)["fitsReference"])
        self.assertEqual(gap([("18:10", "18:14"), ("18:13", "18:15")]),
                         dict(netMinutes=15, fitsReference=True, overlapsOriginal=False))
        self.assertEqual(gap([("18:10", "18:16")]), dict(netMinutes=14, fitsReference=False, overlapsOriginal=False))
        self.assertEqual(gap([("18:18", "18:20")]), dict(netMinutes=10, fitsReference=False, overlapsOriginal=False))
        self.assertEqual(gap([], ("12:30", "12:45"))["netMinutes"], 0)
        for start, overlap in (("12:44", True), ("12:45", False)):
            self.assertEqual(gap([], (start, "13:00")),
                             dict(netMinutes=15, fitsReference=True, overlapsOriginal=overlap))
        for window in [("20:00", "20:20"), ("18:11", "18:10"), ("18:15", "18:31")]:
            with self.assertRaises(ValueError):
                gap([], window)

    def test_time_and_clock_progress_cannot_replace_three_distinguishable_points(self):
        full = Recall("三段走完", "全程连续", confirmed=True, evidence="相符", stopped_for_safety=False)
        marks = dict(zip(TURNS, (1, 2, 3)))  # 只比次序，绝非课程剂量
        def result(answer=full, **overrides):
            options = dict(safe_route=True, method_verified=True, marks=marks, left_or_waited=False,
                           first_step_at=0, ended_at=3)
            return walking_review(answer, **{**options, **overrides})
        self.assertEqual(result(), "本人自述已核对")
        self.assertEqual(result(ended_at=4), "本人自述已核对")
        self.assertEqual(result(ended_at=2), "待核")
        self.assertEqual(result(first_step_at=1), "待核")
        self.assertEqual(result(first_step_at=None), "待核")
        self.assertEqual(result(ended_at=None), "待核")
        self.assertEqual(result(replace(full, confirmed=False)), "待本人确认")
        for key in TURNS:
            for x in (None, True, 0):
                self.assertEqual(result(marks={**marks, key: x}), "待核")
            self.assertEqual(result(marks={k: v for k, v in marks.items() if k != key}), "待核")
        self.assertEqual(result(marks=dict(zip(TURNS, (1, 3, 3)))), "待核")
        self.assertEqual(result(marks=dict(zip(TURNS, (3, 2, 4)))), "待核")
        self.assertEqual(result(method_verified=False), "待核")
        self.assertEqual(result(safe_route=None), "待核")
        self.assertEqual(result(replace(full, sound_interrupted=True)), "本人自述已核对")
        self.assertEqual(result(left_or_waited=True), "待核")
        self.assertEqual(result(replace(full, confirmed=False, continuity="停走等候"), left_or_waited=True), "部分")
        self.assertEqual(result(replace(full, stopped_for_safety=True), marks=None), "停止优先")
        self.assertEqual(result(full.change_stage("未起步")), "待核")

    def test_only_stable_comparison_and_only_brisk_segment(self):
        _, rules = published()
        three = [Span("合成对照", i+1, FRI, "快走", i*300, (i+1)*300, kind)
                 for i, kind in enumerate(("准备", "中等强度", "收尾"))]
        def compare(product, allowed):
            return goal_comparison(rules, three, product=product, week_start=MON,
                                   effective_goal="减脂", extra_allowed=allowed)
        self.assertIsNone(compare(HOME, True))
        self.assertIsNone(compare(STABLE, None))
        self.assertEqual(compare(STABLE, True), [("2026-11-06", "合成对照", 2, 300, "该段短于下限")])

    def test_no_start_or_early_exit_cannot_ignore_conflicting_times(self):
        def check(stage, marks):
            answer = Recall(stage, evidence="相符", stopped_for_safety=False)
            return walking_review(answer, safe_route=True, method_verified=True, marks=marks, left_or_waited=None,
                                  first_step_at=None if stage == "未起步" else 0, ended_at=4)
        self.assertEqual(check("未起步", {}), "未实走")
        self.assertEqual(check("未起步", {TURNS[0]: 1}), "待核")
        self.assertEqual(check("准备段停下", {}), "部分")
        self.assertEqual(check("稳定段停下", {TURNS[0]: 1}), "部分")
        self.assertEqual(check("稳定段停下", {TURNS[1]: 1}), "待核")
        self.assertEqual(check("收尾未完", dict(zip(TURNS, (1, 2, 3)))), "待核")
        self.assertEqual(check("收尾未完", None), "待核")

    def test_explicit_no_start_conflicts_with_actual_steps_or_interruption(self):
        no_start = Recall("未起步", evidence="相符", stopped_for_safety=False)
        def check(answer=no_start, **changes):
            values = dict(safe_route=None, method_verified=None, marks={}, first_step_at=None,
                          ended_at=0, left_or_waited=None)
            return walking_review(answer, **{**values, **changes})
        self.assertEqual(check(), "未实走")
        self.assertEqual(check(left_or_waited=False), "未实走")
        self.assertEqual(check(replace(no_start, sound_interrupted=True)), "未实走")
        self.assertEqual(check(left_or_waited=True), "待核")
        self.assertEqual(check(first_step_at=0, ended_at=1), "待核")
        self.assertEqual(check(ended_at=None), "待核")
        self.assertEqual(check(replace(no_start, evidence="待核")), "待核")
        self.assertEqual(check(replace(no_start, stopped_for_safety=True), left_or_waited=True), "停止优先")

    def test_partial_needs_observed_time_after_the_last_stage_entry(self):
        # 时点均为合成先后关系。登记后等到最后才迈步也不能借等待证明实走。
        for i, stage in enumerate(("准备段停下", "稳定段停下", "收尾未完")):
            answer = Recall(stage, evidence="相符", stopped_for_safety=False)
            def check(end, **changes):
                values = dict(safe_route=True, method_verified=True, marks=dict(zip(TURNS[:i], (3, 4))),
                              first_step_at=2, ended_at=end, left_or_waited=None)
                return walking_review(answer, **{**values, **changes})
            with self.subTest(stage=stage):
                for end in (None, False, -1, i+1, i+2):
                    self.assertEqual(check(end), "待核")
                self.assertEqual(check(i+3, first_step_at=None), "待核")
                self.assertEqual(check(i+3), "部分")
                self.assertEqual(check(i+3, left_or_waited=True), "部分")

    def test_report_has_no_earned_time_no_training_result_and_no_publication(self):
        result = report()
        self.assertFalse(result["publishable"])
        self.assertIsNone(result["activeMinutes"])
        self.assertIsNone(result["totalLoad"])
        self.assertEqual(result["beforeDinner"], dict(netMinutes=None, fitsReference=None, overlapsOriginal=None))
        self.assertEqual([r["netMinutes"] for r in result["timeExamples"]], [15, 14])
        self.assertEqual(result["screenless"], "不开始，路线不明或不适用")
        self.assertNotIn("completed", result)
