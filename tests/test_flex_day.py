"""仅核周三的活动组合、用餐口径和相邻内容。全用合成安排，不发布。"""
from copy import deepcopy
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
import re
import unittest

from research.electives import flex_day as fd


class FlexDay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plan, cls.spec = fd.sources()
        cls.day = fd.original_day(cls.text, cls.spec)
        cls.load = fd.exposure(cls.plan, cls.spec)
        cls.lunch = fd.Activity("午", "lunch", "12:40", "12:55")
        cls.walk = fd.Activity("晚", "walk", "19:10", "19:30")
        cls.mindful = replace(cls.walk, key="念", kind="mindful")
        cls.stretch = fd.Activity("拉", "stretch", "20:00", "20:12")
        cls.ride = fd.Activity("骑", "ride", "20:00", "20:20")

    def check(self, *rows, swap=False, window=fd.EVENING):
        before = [asdict(row) for row in rows]
        result = fd.day_case(self.day, self.load, rows, compare_replacement=swap, proposed_window=window)
        self.assertEqual(result["kept"], before)
        self.assertEqual([asdict(row) for row in rows], before)
        self.assertFalse(result["publishable"])
        return result

    def test_all_original_combinations_and_no_new_credit(self):
        count = matches = first = 0
        for lunch, walk, recovery in product((None, self.lunch), (None, self.walk, self.mindful),
                                              (None, self.stretch, self.ride)):
            rows = [row for row in (lunch, walk, recovery) if row]
            result = self.check(*rows)
            self.assertEqual(result["dayMatches"], bool(lunch and not recovery))
            self.assertEqual(result["firstChoiceForReview"], rows == [self.lunch])
            inherited = result["originalDay"]
            self.assertEqual(inherited["meals"], "非训练日")
            self.assertFalse(inherited["addTrainingSnack"])
            self.assertFalse(inherited["lunchIsPreparation"])
            self.assertEqual(inherited["automaticHabits"], [])
            self.assertEqual(inherited["movedByOriginal"], ["stretch", "mindful", "ride"])
            count += 1
            matches += result["dayMatches"]
            first += result["firstChoiceForReview"]
        self.assertEqual((count, matches, first), (18, 3, 1))

    def test_lunch_before_at_and_after_window(self):
        for start, end, fits in (("12:40", "12:55", True), ("19:45", "20:00", True),
                                 ("19:46", "20:01", False), ("20:00", "20:15", False),
                                 ("20:20", "20:35", False), ("20:30", "20:45", False)):
            with self.subTest(start=start):
                result = self.check(replace(self.lunch, start=start, end=end))
                self.assertEqual(result["dayMatches"], fits)
                self.assertEqual(result["firstChoiceForReview"], (start, end) == ("12:40", "12:55"))

    def test_both_evening_walks_check_order_and_touching_boundaries(self):
        for row in (self.walk, self.mindful):
            for start, end, fits in (("12:55", "13:15", True), ("19:40", "20:00", True),
                                     ("19:41", "20:01", False), ("20:20", "20:40", False),
                                     ("21:00", "21:20", False), ("11:00", "11:20", False)):
                with self.subTest(kind=row.kind, start=start):
                    result = self.check(replace(row, start=start, end=end), self.lunch)
                    self.assertEqual(result["dayMatches"], fits)
                    self.assertFalse(result["firstChoiceForReview"])
            with self.assertRaisesRegex(ValueError, "重叠"):
                self.check(self.lunch, replace(row, start="12:54", end="13:14"))
            with self.assertRaisesRegex(ValueError, "预留不足"):
                self.check(self.lunch, replace(row, start="19:45", end="20:00"))

    def test_day_preconditions_are_not_training_permissions(self):
        for state in ("进行中", "待核", "待传", "未实练", "跳过", "部分", "部分待核", "完成"):
            case = self.check(replace(self.lunch, state=state))
            self.assertTrue(case["dayMatches"])
            self.assertFalse(case["firstChoiceForReview"])
        done = self.check(replace(self.lunch, state="完成"))
        self.assertFalse(done["firstChoiceForReview"])
        for start, end in (("12:30", "12:45"), ("12:40", "13:00"), ("19:45", "20:00")):
            case = self.check(replace(self.lunch, start=start, end=end))
            self.assertTrue(case["dayMatches"])
            self.assertFalse(case["firstChoiceForReview"])
        self.assertEqual(done["additionalPreparationSeconds"], 300)
        self.assertFalse(self.check(replace(self.lunch, state="草稿"))["dayMatches"])
        draft = replace(self.walk, start="20:00", end="20:20", state="草稿")
        result = self.check(self.lunch, draft)
        self.assertTrue(result["dayMatches"])
        self.assertFalse(result["firstChoiceForReview"])

    def test_existing_groups_unchanged_and_no_swap_by_moving_a_slot(self):
        for left, right in ((self.walk, self.mindful), (self.stretch, self.ride)):
            with self.assertRaisesRegex(ValueError, "互斥"):
                self.check(self.lunch, left, replace(right, start="17:00", end="17:20"))
        for booked in (self.stretch, self.ride):
            result = self.check(self.lunch, replace(booked, start="17:00", end="17:20"))
            self.assertFalse(result["dayMatches"])
            self.assertFalse(result["firstChoiceForReview"])
        for item in ("walk30", "stroll", "breathe", "flexibility"):
            with self.assertRaisesRegex(ValueError, "不适用"):
                self.check(self.lunch, replace(self.ride, kind=item))

    def test_original_lunch_has_no_prep_credit_and_late_facts_stay_visible(self):
        done = replace(self.lunch, state="完成")
        for row in (self.lunch, done):
            info = fd.lunch_comparison(self.lunch, row, row, other_activity=False)
            self.assertEqual(info["comparison"], "仅原组合相符")
            self.assertEqual(info["preparationCredit"], 0)
            self.assertIsNone(info["actualWalkSeconds"])
            self.assertFalse(info["publishable"])
        late = fd.lunch_comparison(self.lunch, self.lunch, done, other_activity=False)
        self.assertIn("保留事实待核", late["comparison"])
        self.assertEqual(late["atOpen"]["state"], "已排")
        self.assertEqual(late["atClose"]["state"], "完成")
        self.assertFalse(late["automaticallyCompleted"])
        for row in (replace(done, key="重发"), replace(done, start="12:35"), replace(done, state="进行中"),
                    replace(done, state="部分待核"), replace(done, state="跳过"), replace(done, state="待传")):
            self.assertEqual(fd.lunch_comparison(self.lunch, row, row, other_activity=False)["comparison"],
                             "超出原组合")
        for extra in (True, None):
            self.assertEqual(fd.lunch_comparison(self.lunch, done, done, other_activity=extra)["comparison"],
                             "超出原组合")

    def test_original_id_and_time_validation(self):
        single = self.check(self.lunch)
        self.assertEqual(fd.day_case(self.day, self.load, [self.lunch, self.lunch],
                                     proposed_window=fd.EVENING), single)
        with self.assertRaisesRegex(ValueError, "同号"):
            self.check(self.lunch, replace(self.lunch, state="完成"))
        with self.assertRaisesRegex(ValueError, "重复"):
            self.check(self.lunch, replace(self.lunch, key="第二项"))
        for start, end in (("23:55", "00:10"), ("12:40", "12:54"), ("12:60", "13:30")):
            with self.assertRaises(ValueError):
                self.check(replace(self.lunch, start=start, end=end))

    def test_zero_only_for_the_same_planned_holds(self):
        first = self.check(self.lunch)
        self.assertEqual(first["hypotheticalSeconds"], dict(before=320, after=620, delta=300, omittedSeconds=0))
        ride = self.check(self.lunch, self.ride)
        self.assertEqual(ride["hypotheticalSeconds"], first["hypotheticalSeconds"])
        duplicate = self.check(self.lunch, self.stretch)
        self.assertEqual(duplicate["hypotheticalSeconds"], dict(before=620, after=920, delta=300, omittedSeconds=0))
        compared = self.check(self.lunch, replace(self.stretch, can_change=True), swap=True)
        self.assertEqual(compared["hypotheticalSeconds"], dict(before=620, after=620, delta=0, omittedSeconds=420))
        self.assertEqual(compared["additionalPreparationSeconds"], 300)
        self.assertFalse(compared["firstChoiceForReview"])

    def test_never_deduct_started_or_unknown_recovery(self):
        for row in (self.ride, self.walk, self.mindful, self.stretch):
            with self.assertRaises(ValueError):
                self.check(self.lunch, row, swap=True)
        for state in ("进行中", "部分", "待传", "完成", "未实练", "待核"):
            row = replace(self.stretch, state=state, can_change=True)
            self.assertIsNone(self.check(self.lunch, row)["hypotheticalSeconds"])
            with self.assertRaises(ValueError):
                self.check(self.lunch, row, swap=True)

    def test_manual_transitions_are_neither_zero_nor_a_prescribed_budget(self):
        report = fd.report()
        self.assertEqual(report["reserved"], ("20:00", "20:20"))
        self.assertEqual(report["knownSeconds"], 600)
        self.assertIn("不含十次进入约 20 秒，非整节课长", report["knownScope"])
        self.assertEqual(report["approximateEntrySeconds"], 20)
        self.assertEqual(report["approximateSubtotal"], 620)
        self.assertEqual(report["unallocated"], 580)
        self.assertIsNone(report["courseSeconds"])
        self.assertIsNone(report["manualSeconds"])
        self.assertIsNone(report["actualHoldSeconds"])
        self.assertTrue(report["reviewOnly"])
        self.assertFalse(report["publishable"])
        for window in (None, ("20:00", "20:10"), ("19:59", "20:19")):
            self.assertFalse(self.check(self.lunch, window=window)["firstChoiceForReview"])

    def test_exact_subtotal_also_leaves_no_manual_room(self):
        for seconds in (600, 619, 620):
            self.assertTrue(fd.no_manual_room(self.load, seconds))
        self.assertFalse(fd.no_manual_room(self.load, 621))
        self.assertIsNone(fd.report()["fitsWindow"])
        case = self.check(self.lunch, window=("20:00", "20:10"))
        self.assertTrue(any("手动" in issue for issue in case["dayIssues"]))
        self.assertFalse(case["firstChoiceForReview"])

    def test_ordered_pairs_three_days_and_four_days(self):
        x = fd.FLEX
        windows = fd.runs(self.load)
        self.assertEqual([w["sequence"] for w in windows],
                         [["B", x], [x, "C"], ["A", "B", x], ["B", x, "C"], ["A", "B", x, "C"]])
        self.assertEqual([w["withoutWednesdayStretch"] for w in windows], [0, 0, 200, 0, 200])
        self.assertEqual([w["fiveOnlyComparison"] for w in windows], [300, 300, 500, 300, 500])
        self.assertEqual([w["activationDays"] for w in windows[2:]], [["A", "B"], ["B", "C"], ["A", "B", "C"]])
        self.assertTrue(all(w["withOriginalStretch"] == w["fiveOnlyComparison"] for w in windows))
        for name in fd.LOWER:
            baseline = sum(self.load[day]["perSide"].get(name, 0) for day in "ABCD")
            self.assertEqual(baseline, 40 if name in (fd.LOWER[0], fd.LOWER[1], fd.LOWER[3]) else 20)
            self.assertEqual(self.load["rest"]["perSide"][name], 30)

    def test_upper_body_days_are_never_assumed_to_have_zero_load(self):
        for key in ("B", "C"):
            self.assertEqual(self.load[key]["lowerSeconds"], 0)
            for move in fd.ACTIVATION:
                spec = deepcopy(self.spec)
                steps = spec["warmups"][key]["steps"]
                steps[:] = [s for s in steps if s["name"] != move]
                with self.assertRaisesRegex(ValueError, "动态激活"):
                    fd.exposure(self.plan, spec)
            plan = deepcopy(self.plan)
            target = fd.MARKERS[key][0]
            plan["rows"] = [r for r in plan["rows"] if target not in r["moves"] or r["day"] != key]
            with self.assertRaisesRegex(ValueError, "主练"):
                fd.exposure(plan, self.spec)

    def test_source_changes_require_new_review(self):
        for phrase in ("训练日（四节主课）", "非训练日晚餐 19:00 前吃完", "正念散步 / 慢骑",
                       "至少完成晚餐后那一次", "至少 4 天做到午餐、晚餐后两次散步", "加餐（训练日必备）"):
            with self.assertRaisesRegex(ValueError, "依据变化"):
                fd.original_day(self.text.replace("**", "").replace(phrase, "变更"), self.spec)
        spec = deepcopy(self.spec)
        spec["schedule"]["exclusiveGroups"] = []
        with self.assertRaises(ValueError):
            fd.original_day(self.text, spec)
        spec = deepcopy(self.spec)
        spec["stretches"]["rest"]["steps"][0]["seconds"] = 20
        with self.assertRaises(ValueError):
            fd.exposure(self.plan, spec)
        spec = deepcopy(self.spec)
        row = spec["stretches"]["rest"]["steps"][0]
        row["breathing"] = row["breathing"].replace("约 2 秒", "待定")
        with self.assertRaisesRegex(ValueError, "进入"):
            fd.exposure(self.plan, spec)

    def test_candidate_records_the_same_scope_and_limits(self):
        md = Path(fd.__file__).with_name("flex-day.md").read_text(encoding="utf-8")
        self.assertTrue(md.startswith(fd.build.DISCLAIMER))
        for required in ("独立选修", "不补四练", "不能抵晚间", "420 秒", "原恢复", "不催完成",
                         "A → B → 周三", "B → 周三 → C", "A → B → 周三 → C", "急症", "原项"):
            self.assertIn(required, md)
        references = dict(re.findall(r"^\[([a-z]+)\]: (\S+)$", md, re.M))
        self.assertEqual(set(re.findall(r"\]\[([a-z]+)\]", md)), set(references))
        headings = {re.sub(r"[^\w -]", "", title).lower().replace(" ", "-")
                    for title in re.findall(r"^#{1,6} (.+)$", self.text, re.M)}
        for ref in references.values():
            if ref.startswith("https://"):
                self.assertEqual(ref, "https://www.rushu.rush.edu/sites/default/files/2025-09/reboot-4-move-muscles.pdf#page=15")
            else:
                file, _, anchor = ref.partition("#")
                self.assertTrue((Path(fd.__file__).parent / file).is_file())
                if anchor:
                    self.assertIn(anchor, headings)

    def test_seated_prose_preserves_order_and_distinguishes_contact_from_force(self):
        draft = Path(fd.__file__).with_name("flex-day.md").read_text(encoding="utf-8")
        section = draft.split("| 单项顺序 |", 1)[1].split("\n\n", 1)[0]
        self.assertEqual([row.split("|")[1].strip() for row in section.splitlines()[2:]],
                         ["站姿股四头肌", "站姿小腿", "站姿髋屈肌", "椅坐 4 字", "椅坐腘绳肌"])
        for phrase in ("默认不做提踵", "弯举默认省去", "小腿只算一次", "不能推算受力",
                       "不凭坐稳写成已离椅", "不为保持候选次序强撑"):
            self.assertIn(phrase, draft)

    def test_chair_changes_three_moves_and_cannot_inherit_three_doses(self):
        routes = fd.route_comparison(self.text, self.spec)
        original, chair = routes["original"], routes["chairStudy"]
        self.assertEqual((original["majorChanges"], original["floorDown"], original["floorUp"]), (4, 1, 1))
        self.assertEqual((chair["majorChanges"], chair["floorDown"], chair["floorUp"]), (2, 0, 0))
        self.assertEqual(chair["changed"], ["椅坐腘绳肌", "椅坐臀肌", "站姿髋屈肌"])
        self.assertEqual(set(original["names"]) & set(chair["names"]), {fd.LOWER[0], fd.LOWER[-1]})
        self.assertEqual((original["matchingReferenceSeconds"], chair["matchingReferenceSeconds"]), (300, 120))
        for route in (original, chair):
            self.assertIsNone(route["courseSeconds"])
            self.assertFalse(route["publishable"])
        self.assertFalse(set(chair["changed"]) & set(routes["returns"]))

    def test_all_five_exits_guard_against_same_dose_wrong_movement(self):
        for index, step in enumerate(self.spec["stretches"]["rest"]["steps"][:5]):
            with self.subTest(step=step["name"]):
                spec = deepcopy(self.spec)
                steps = spec["stretches"]["rest"]["steps"]
                steps[index]["breathing"] = steps[(index + 1) % 5]["breathing"]
                with self.assertRaisesRegex(ValueError, "退出改变"):
                    fd.route_comparison(self.text, spec)

    def test_grouped_seated_is_a_third_route_with_one_sit_and_no_return_to_standing(self):
        routes = fd.route_comparison(self.text, self.spec)
        original, same, grouped = (routes[k] for k in ("original", "chairStudy", "groupedSeated"))
        self.assertEqual(grouped["names"], ("股四头肌", "站姿髋屈肌", "小腿 · 弓步压墙", "椅坐4字", "椅坐腘绳肌"))
        self.assertEqual(grouped["poses"], ("站立", "站立", "站立", "椅坐", "椅坐"))
        for route, transitions, sits, rises in ((original, 4, 0, 0), (same, 2, 1, 1), (grouped, 1, 1, 0)):
            self.assertEqual((route["majorChanges"], route["chairDown"], route["chairUp"]),
                             (transitions, sits, rises))
            self.assertEqual(route["movementBoundaries"], 4)
        self.assertEqual((grouped["floorDown"], grouped["floorUp"]), (0, 0))
        self.assertFalse(grouped["requiresStandToFinish"])
        self.assertEqual(grouped["finalPose"], "椅坐")
        self.assertEqual(grouped["matchingReferenceSeconds"], 120)
        self.assertEqual(grouped["standingComparison"], 180)
        self.assertEqual(grouped["seatedComparison"], 120)
        self.assertEqual(grouped["firstSeatedAfterKnown"], 480)
        self.assertEqual(grouped["conditionalSubtotal"], 600)
        self.assertEqual(len(grouped["changed"]), 3)
        self.assertTrue(all(p["source"] and p["comparisonPerSide"] == 30 for p in grouped["items"]))
        self.assertIsNone(grouped["entrySeconds"])
        self.assertIsNone(grouped["fitsWindow"])
        self.assertIsNone(grouped["courseSeconds"])
        self.assertFalse(grouped["publishable"])

    def test_same_wall_changes_hand_use_and_same_chair_still_requires_moving_around(self):
        grouped = fd.route_comparison(self.text, self.spec)["groupedSeated"]
        base, other = (grouped["supportComparison"][key] for key in ("baseline", "calfBeforeHip"))
        self.assertEqual(base["names"], grouped["names"])
        self.assertEqual(other["names"], (fd.LOWER[0], fd.LOWER[4], "站姿髋屈肌", *fd.GROUPED[3:]))
        self.assertEqual(base["surfaces"], ("墙", "椅背", "墙", "椅座", "椅座"))
        self.assertEqual(other["surfaces"], ("墙", "墙", "椅背", "椅座", "椅座"))
        self.assertEqual((base["equipmentChanges"], other["equipmentChanges"]), (3, 1))
        self.assertEqual((base["surfaceChanges"], other["surfaceChanges"]), (3, 2))
        self.assertTrue(other["wallHandChange"] and other["backToSeat"])
        self.assertFalse(base["wallHandChange"] or base["backToSeat"])
        for row in (base, other):
            self.assertEqual(row["majorChanges"], 1)
            self.assertIsNone(row["actualHandChanges"])
            self.assertFalse(row["publishable"])
        self.assertIn("TAMUT", grouped["items"][1]["source"])
        for clause in ("站立扶墙，手抓同侧脚踝", "双手扶墙"):
            with self.assertRaisesRegex(ValueError, "支撑依据变化"):
                fd.route_comparison(self.text.replace(clause, "缺支撑"), self.spec)

    def test_flat_feet_do_not_prove_the_extended_foot_came_back(self):
        facts = dict(route=fd.SEATED_ID, fourth_released=True, last_side=True, torso_back=True, feet_flat=True,
                     seated_stable=True, symptoms_checked=True, situation="正常")
        self.assertEqual(fd.review_seated_exit(**facts)["exit"], "待核")
        for fourth, foot, expected in ((True, False, "保留已做部分，未核完整收尾"),
                                       (False, True, "保留已做部分，未核完整收尾"),
                                       (True, None, "待核"), (None, True, "待核"), (True, 1, "待核")):
            with self.subTest(fourth=fourth, foot=foot):
                result = fd.review_seated_exit(**{**facts, "fourth_released": fourth, "foot_returned": foot})
                self.assertEqual(result["exit"], expected)
                self.assertIsNone(result["stoodUp"])
                self.assertFalse(result["automaticallyCompleted"])
        self.assertEqual(fd.review_seated_exit(**{**facts, "situation": "急症"})["exit"], "先求助")

    def test_not_standing_does_not_block_seated_exit_or_imply_standing(self):
        facts = dict(route=fd.SEATED_ID, fourth_released=True, last_side=True, torso_back=True, foot_returned=True,
                     feet_flat=True, seated_stable=True, symptoms_checked=True, situation="正常")
        result = fd.review_seated_exit(**facts)
        self.assertEqual(result, dict(exit="收尾已核，整节另核", finalPose="椅坐",
                                      stoodUp=None, automaticallyCompleted=False))
        for key in ("fourth_released", "last_side", "torso_back", "foot_returned", "feet_flat",
                    "seated_stable", "symptoms_checked"):
            for value in (False, None):
                actual = fd.review_seated_exit(**{**facts, key: value})
                self.assertNotEqual(actual["exit"], result["exit"])
                self.assertIsNone(actual["stoodUp"])
        for key in ("stoodUp", "timeExpired", "voiceEnded"):
            with self.assertRaises(TypeError):
                fd.review_seated_exit(**facts, **{key: True})
        for stop in ("提前结束", "急症", "不适", "失去支撑"):
            actual = fd.review_seated_exit(**{**facts, "situation": stop})
            self.assertNotEqual(actual["exit"], result["exit"])
            self.assertFalse(actual["automaticallyCompleted"])
            self.assertIsNone(actual["stoodUp"])

    def test_transition_guard_and_neighbouring_support_not_optional(self):
        for clause in ("先侧身坐起来，停两三口气再站起来", "跪着膝盖还是疼，就换站姿版",
                       "双手撑椅面边缘", "下面的手肘在肩正下方", "一手一膝撑在沙发或床沿上"):
            with self.subTest(clause=clause), self.assertRaisesRegex(ValueError, "依据变化"):
                fd.route_comparison(self.text.replace("**", "").replace(clause, "缺依据"), self.spec)

    def test_two_saturdays_are_distinct_and_unobserved_days_are_not_zero(self):
        neighbors = fd.surrounding_days(self.text, self.plan, self.load)
        days = neighbors["referenceDays"]
        self.assertEqual([r["date"] for r in days], ["2026-10-31"] + [f"2026-11-0{i}" for i in range(1, 8)])
        self.assertEqual([r["main"] for r in days], ["D", None, "A", "B", None, "C", None, "D"])
        self.assertEqual([(r["week"], r["steadyMinutes"]) for r in days if r["main"] == "D"], [(1, 15), (2, 20)])
        self.assertEqual([r["mainHoldPerStretchBlock"] for r in days], [120, None, 200, 0, None, 0, None, 120])
        self.assertEqual(neighbors["currentMainHoldReference"], 320)
        self.assertIsNone(neighbors["differentDates"])
        self.assertIsNone(neighbors["actualTotalSeconds"])
        self.assertTrue(all(r["actualStretchBlocks"] is None and r["actualSeconds"] is None for r in days))
        plan = deepcopy(self.plan)
        row = next(r for r in plan["rows"] if r["day"] == "D" and 1 in r["weeks"] and r.get("cardio"))
        row["weeks"].remove(1)
        with self.assertRaisesRegex(ValueError, "周六"):
            fd.surrounding_days(self.text, plan, self.load)

    def test_cross_week_move_or_missing_day_does_not_keep_reference_by_count(self):
        def diff(rows):
            return fd.surrounding_days(self.text, self.plan, self.load, observed=rows)["differentDates"]
        days = fd.surrounding_days(self.text, self.plan, self.load)["referenceDays"]
        reference = [(r["date"], r["main"]) for r in days]
        self.assertEqual(diff(reversed(reference)), [])
        for i, j in ((0, 1), (3, 4), (5, 6), (6, 7)):
            moved = dict(reference)
            a, b = reference[i][0], reference[j][0]
            moved[a], moved[b] = moved[b], moved[a]
            self.assertEqual(diff(moved.items()), [a, b])
        self.assertEqual(diff(reference[:1] + reference[2:]), ["2026-11-01"])
        with self.assertRaisesRegex(ValueError, "重复"):
            diff(reference + [reference[-1]])

    def test_week_two_omissions_choices_and_manual_work_are_separate(self):
        self.assertEqual(self.load["A"]["skippedByDefault"], ["calf-raise"])
        self.assertNotIn("calf-raise", self.load["A"]["mainExamples"])
        self.assertEqual(self.load["C"]["skippedByDefault"], ["db-curl"])
        self.assertEqual(self.load["C"]["alternatives"], [["table-row", "（门框划船）"]])
        self.assertIn("ytw", self.load["C"]["mainExamples"])
        for key in ("calf-raise", "db-curl", "table-row", "ytw"):
            plan = deepcopy(self.plan)
            for row in plan["rows"]:
                if key in row["moves"] and 2 in row["weeks"] and row["day"] in ("A", "C"):
                    if key == "ytw":
                        row["export"]["ok"] = True
                    else:
                        row["trim"]["kind"] = "keep"
            with self.subTest(key=key), self.assertRaises(ValueError):
                fd.exposure(plan, self.spec)

    def test_upper_body_work_includes_lunge_wrist_and_floor_support(self):
        for section, day, name in (("warmups", "B", "世界最伟大的拉伸"), ("warmups", "C", "世界最伟大的拉伸"),
                                   ("stretches", "B", "手腕"), ("stretches", "C", "胸椎旋转 · 穿针")):
            spec = deepcopy(self.spec)
            next(e for e in spec[section][day]["steps"] if e["name"] == name)["text"] = "变更"
            with self.subTest(day=day, name=name), self.assertRaises(ValueError):
                fd.exposure(self.plan, spec)

    def test_single_leg_and_split_stance_share_the_same_wall_seconds(self):
        pilot = fd.report()["seatedPilot"]
        self.assertEqual(pilot["order"], (fd.LOWER[0], fd.LOWER[4], "站姿髋屈肌", "椅坐4字", "椅坐腘绳肌"))
        self.assertEqual(pilot["changes"], dict(equipmentChanges=1, surfaceChanges=2, supportChanges=3,
                                                majorChanges=1, actualHandChanges=None))
        holds = pilot["holdComparison"]
        self.assertEqual(holds, dict(singleLeg=60, wall=120, splitStance=120, chairBack=60, wallAndSplit=60,
                                     standing=180, seated=120, unchanged=120, changed=180))
        self.assertEqual(holds["standing"], holds["wall"] + holds["splitStance"] - holds["wallAndSplit"])
        self.assertEqual(pilot["beforeSeatComparison"], 480)
        self.assertEqual(pilot["subtotal"], 600)
        self.assertFalse(pilot["publishable"])
        for key in ("entrySeconds", "continuousUprightSeconds", "firstSeatSeconds", "actualHandLoad",
                    "courseSeconds", "fitsWindow", "stoodUp"):
            self.assertIsNone(pilot[key])
        route = fd.route_comparison(self.text, self.spec)["groupedSeated"]
        route["items"][2]["comparisonPerSide"] *= 2
        with self.assertRaisesRegex(ValueError, "单项参照"):
            fd.seated_pilot(route)

    def test_route_hand_position_and_history_must_agree(self):
        report = fd.report()
        self.assertEqual(report["historicalRoute"], dict(route="wall-first-seated-v1",
                                                        handPosition="双手放大腿", historyOnly=True))
        self.assertEqual(report["seatedPilot"]["route"], "wall-first-seated-v2")
        self.assertEqual(report["seatedPilot"]["handPosition"], "搭起腿一手在踝附近，另一手在膝附近，不向下压膝")
        for change in (dict(route=fd.OLD_SEATED_ID), dict(handPosition="双手放大腿"),
                       dict(route=None), dict(handPosition="一手用力按膝")):
            grouped = deepcopy(report["routes"]["groupedSeated"])
            grouped["supportComparison"]["calfBeforeHip"].update(change)
            with self.assertRaisesRegex(ValueError, "版本与手位"):
                fd.seated_pilot(grouped)
            with self.assertRaisesRegex(ValueError, "跨版本"):
                fd.dose_windows(self.load, {**report["seatedPilot"], **change})
        for route in (fd.OLD_SEATED_ID, "floor", None):
            with self.assertRaisesRegex(ValueError, "测时"):
                fd.seated_clock("2026-11-04T20:00:00+08:00", route=route)
            facts = dict(route=route, fourth_released=True, last_side=True, torso_back=True,
                         foot_returned=True, feet_flat=True, seated_stable=True, symptoms_checked=True)
            self.assertEqual(fd.review_seated_exit(**facts, situation="正常")["exit"], "待核")
            self.assertEqual(fd.review_seated_exit(**facts, situation="急症")["exit"], "先求助")

    def test_dose_scenarios_are_not_three_sessions_or_equivalent_support(self):
        report = fd.report()
        studies = report["doseComparisons"]
        self.assertEqual(set(studies), {"single", "figureTwice", "allTwice"})
        for key, seconds, first, total, checks, wall, split, overlap in (
                ("single", [30] * 5, 480, 600, 10, 120, 120, 60),
                ("figureTwice", [30, 30, 30, 60, 30], 480, 660, 12, 120, 120, 60),
                ("allTwice", [60] * 5, 660, 900, 20, 240, 240, 120)):
            study = studies[key]
            self.assertEqual(list(study["secondsPerSide"].values()), seconds)
            self.assertEqual(study["holdsBothSides"], 2 * sum(seconds))
            self.assertEqual(study["distinctCandidateDays"], 1)
            self.assertEqual(study["releaseChecks"], checks)
            self.assertEqual((study["beforeSeatComparison"], study["subtotal"]), (first, total))
            self.assertEqual(study["roomBeforeOtherSteps"], 1200 - total)
            times = study["holdComparison"]
            self.assertEqual([times[k] for k in ("wall", "splitStance", "wallAndSplit")], [wall, split, overlap])
            self.assertEqual(times["standing"], wall + split - overlap)
            self.assertEqual(times["standing"] + times["seated"], study["holdsBothSides"])
            self.assertIsNone(study["courseSeconds"])
            self.assertIsNone(study["fitsWindow"])
            self.assertIsNone(study["actualHandLoad"])
            self.assertFalse(study["publishable"])
        with self.assertRaisesRegex(ValueError, "未核对"):
            fd.seated_pilot(report["routes"]["groupedSeated"], "custom")
        self.assertEqual(report["approximateSubtotal"], 620)
        self.assertEqual(report["examples"]["lunchOnly"]["hypotheticalSeconds"]["delta"], 300)

    def test_external_study_is_not_a_timer_or_a_confirmed_prescription(self):
        draft = Path(fd.__file__).with_name("flex-day.md").read_text(encoding="utf-8")
        for cue in (fd.SEATED_ID, fd.OLD_SEATED_ID, fd.HAND_POSITION, "每周至少两天", "不能代替椅坐四字",
                    "实验设定的 500 秒", "20 秒间隔均不移用", "JS%26CR8-48.pdf#page=24",
                    "https://hw.qld.gov.au/physical-activity/seated-figure-4-stretch/"):
            self.assertIn(cue, draft)
        for case in fd.report()["doseComparisons"].values():
            self.assertEqual(case["subtotal"], fd.PREPARATION + case["holdsBothSides"])
            for key in ("firstSeatSeconds", "continuousUprightSeconds", "entrySeconds", "courseSeconds", "stoodUp"):
                self.assertIsNone(case[key])
            self.assertNotIn("restSeconds", case)
        grouped = fd.route_comparison(self.text, self.spec)["groupedSeated"]
        grouped["items"][3]["source"] = "同名旧动作"
        with self.assertRaisesRegex(ValueError, "来源改变"):
            fd.seated_pilot(grouped)

    def test_seven_windows_compare_each_side_with_original_forms_only(self):
        studies = fd.report()["doseComparisons"]
        for name, study in studies.items():
            windows = study["windows"]
            self.assertEqual(len(windows), 7)
            self.assertEqual([len(w["outsideWeek"]) for w in windows], [4, 3, 2, 1, 0, 1, 2])
            self.assertEqual((windows[0]["start"], windows[-1]["end"]), ("2026-10-29", "2026-11-10"))
            for i, window in enumerate(windows):
                self.assertIsNone(window["actualTotal"])
                self.assertEqual(len(window["unverified"]), 7)
                self.assertIn(fd.SAMPLE_DATE, window["unverified"])
                quad, calf, hip, figure, ham = window["items"]
                q, c = [50, 50, 50, 70, 70, 50, 50][i], [50, 50, 50, 50, 50, 30, 30][i]
                extra = 30 if name == "allTwice" else 0
                self.assertEqual((quad["secondsPerSide"], calf["secondsPerSide"]), (q + extra, c + extra))
                self.assertEqual(quad["daysInComparison"], [2, 2, 2, 3, 3, 2, 2][i])
                self.assertEqual(calf["daysInComparison"], [2, 2, 2, 2, 2, 1, 1][i])
                for changed in (hip, figure, ham):
                    self.assertFalse(changed["matchesOriginal"])
                    self.assertEqual(changed["daysInComparison"], 1)
                    self.assertEqual(changed["perSideByDate"], {fd.SAMPLE_DATE: study["secondsPerSide"][changed["name"]]})
                for item in window["items"]:
                    self.assertTrue(all(item[k] is None for k in ("actualLeft", "actualRight", "actualDays")))
                    self.assertFalse(set(item["perSideByDate"]) & set(window["outsideWeek"]))
        bad = deepcopy(studies["single"])
        bad["secondsPerSide"]["椅坐腘绳肌"] += 40
        with self.assertRaisesRegex(ValueError, "单侧"):
            fd.dose_windows(self.load, bad)

    def test_seat_clock_merges_concurrent_contacts_without_charging_for_later_standing(self):
        # 合成时间只验证相交、嵌套、相接和空档，均非动作时限。
        def t(mm):
            return f"2026-11-04T20:{mm:02d}:00+08:00"
        both = ("扶墙", t(6), t(7))
        spans = [both, ("分腿", t(6), t(9)), ("扶椅背", t(8), t(9)), both,
                 ("单脚", t(5), t(6)), ("扶墙", t(5), t(6))]
        args = dict(route=fd.SEATED_ID, started=t(0), first_contact=t(10), first_stable=t(11), finished=t(21), contacts=spans)
        result = fd.seated_clock(**args)
        self.assertEqual(result["observedHandContactSeconds"], 180)
        self.assertEqual(result["observedSupportSeconds"], 240)
        self.assertEqual(result["timing"]["wallSeconds"], 1260)
        self.assertEqual(result["timing"]["overrunSeconds"], 60)
        self.assertEqual((result["firstSeatSeconds"], result["settleSeconds"]), (600, 60))
        self.assertIsNone(result["actualHandLoad"])
        self.assertIsNone(result["stoodUp"])
        self.assertFalse(result["automaticallyCompleted"])
        self.assertIsNone(result["continuousUprightSeconds"])
        self.assertIsNone(fd.seated_clock(**args, upright_unbroken=False)["continuousUprightSeconds"])
        self.assertEqual(fd.seated_clock(**args, upright_unbroken=True)["continuousUprightSeconds"], 600)
        with self.assertRaises(TypeError):
            fd.seated_clock(**args, departed=t(25))

    def test_missing_or_inverted_seat_events_never_infer_a_duration(self):
        def at(minute):
            return f"2026-11-04T12:{minute:02d}:00Z"
        sample = fd.seated_clock(at(0), route=fd.SEATED_ID, first_stable=at(10))
        self.assertIsNone(sample["timing"]["wallSeconds"])
        for key in ("observedHandContactSeconds", "observedSupportSeconds", "settleSeconds", "firstSeatSeconds"):
            self.assertIsNone(sample[key])
        for extra in (dict(finished=at(9)), dict(upright_unbroken=1), dict(independent_transfer=1),
                      dict(independent_departure="是"),
                      dict(contacts=[("扶墙", at(9), at(11))]), dict(contacts=[("午间散步", at(1), at(3))])):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                fd.seated_clock(at(0), route=fd.SEATED_ID, first_contact=at(10), **extra)

    def test_first_contact_must_precede_stable_seat_even_across_timezones(self):
        args = dict(route=fd.SEATED_ID, started="2026-11-04T12:00:00Z",
                    first_contact="2026-11-04T20:10:00+08:00", finished="2026-11-04T12:19:00Z")
        for stamp in ("2026-11-04T12:10:00Z", "2026-11-04T20:10:00+08:00",
                      "2026-11-04T12:09:59.999Z", None):
            with self.subTest(stamp=stamp):
                result = fd.seated_clock(**args, first_stable=stamp, independent_transfer=True,
                                         independent_departure=True)
                self.assertFalse(result["seatOrderKnown"])
                self.assertIsNone(result["settleSeconds"])
                self.assertIsNone(result["independent"])
                self.assertEqual(result["timing"]["wallSeconds"], 1140)
                self.assertFalse(result["automaticallyCompleted"])
        positive = fd.seated_clock(**args, first_stable="2026-11-04T12:10:00.001Z")
        self.assertTrue(positive["seatOrderKnown"])
        self.assertAlmostEqual(positive["settleSeconds"], .001)
        self.assertIsNone(positive["independent"])

    def test_known_inability_is_preserved_without_a_verified_seat_clock(self):
        for stable in (None, "2026-11-04T12:09:59Z", "2026-11-04T12:10:00Z", "2026-11-04T12:11:00Z"):
            for transfer, departure in product((False, True, None), repeat=2):
                result = fd.seated_clock("2026-11-04T12:00:00Z", route=fd.SEATED_ID,
                                         first_contact="2026-11-04T12:10:00Z", first_stable=stable,
                                         independent_transfer=transfer, independent_departure=departure)
                if transfer is False:
                    self.assertIs(result["independentTransfer"], False)
                self.assertIs(result["independentDeparture"], departure)
                if transfer is False or departure is False:
                    self.assertIs(result["independent"], False)
                elif transfer and departure and stable == "2026-11-04T12:11:00Z":
                    self.assertIs(result["independent"], True)
                else:
                    self.assertIsNone(result["independent"])
                self.assertIsNone(result["stoodUp"])

    def test_elapsed_does_not_decide_finish_and_late_start_is_not_long_duration(self):
        examples = fd.timing_examples()
        late = examples["lateStart"]
        self.assertEqual(late["timing"], dict(wallSeconds=960, insideReservation=False,
                                              fitsDuration=True, overrunSeconds=60))
        full = examples["overrun"]
        self.assertEqual(full["timing"], dict(wallSeconds=1260, insideReservation=False,
                                              fitsDuration=False, overrunSeconds=60))
        self.assertEqual(late["exit"], full["exit"])
        self.assertEqual(full["exit"], "收尾已核，整节另核")
        self.assertTrue(examples["partial"]["timing"]["insideReservation"])
        self.assertIn("未核完整", examples["partial"]["exit"])
        self.assertEqual(examples["notSettled"]["exit"], "待核")
        self.assertTrue(all(v is None for v in examples["notSettled"]["timing"].values()))

    def test_instant_limits_and_timezone(self):
        at = "2026-11-04T12:00:00Z"
        exact = fd.review_window(at, "2026-11-04T20:20:00+08:00")
        self.assertEqual(exact, dict(wallSeconds=1200, insideReservation=True,
                                     fitsDuration=True, overrunSeconds=0))
        just_over = fd.review_window(at, "2026-11-04T12:20:00.001Z")
        self.assertFalse(just_over["insideReservation"])
        self.assertAlmostEqual(just_over["overrunSeconds"], .001)
        early = fd.review_window("2026-11-04T19:59:00+08:00", "2026-11-04T12:15:00Z")
        self.assertFalse(early["insideReservation"])
        self.assertTrue(early["fitsDuration"])
        self.assertEqual(early["overrunSeconds"], 0)
        for start, end in [(at, at), (at, "2026-11-04T11:59:00Z"), ("2026-11-04T20:00", None),
                           ("2026-11-04T17:00Z", None), (at, "2026-11-04T20:15")]:
            with self.assertRaises(ValueError):
                fd.review_window(start, end)

    def test_only_physical_interval_not_media_upload_or_confirmation(self):
        at = "2026-11-04T20:00:00+08:00"
        for extra in ("playback", "upload", "confirmation", "holdSeconds"):
            with self.assertRaises(TypeError):
                fd.review_window(at, None, **{extra: at})
        facts = dict(last_side=True, returned=True, stable=True, symptoms_checked=True, situation="正常")
        with self.assertRaises(TypeError):
            fd.review_exit(**facts, timed_out=True)
        for key in ("last_side", "returned", "stable", "symptoms_checked"):
            self.assertEqual(fd.review_exit(**{**facts, key: None}), "待核")
            self.assertNotEqual(fd.review_exit(**{**facts, key: False}), "收尾已核，整节另核")
        for reason, expected in [("急症", "先求助"), ("不适", "先停止"), ("失去支撑", "先停止")]:
            self.assertIn(expected, fd.review_exit(**{**facts, "situation": reason, "stable": None}))

    def test_external_examples_stay_out_of_prescription(self):
        draft = Path(fd.__file__).with_name("flex-day.md").read_text(encoding="utf-8")
        self.assertIn("原路线只下地一次、回站一次", draft)
        self.assertIn("三项合计 360 秒", draft)
        self.assertIn("原恢复对应的三项共 180 秒", draft)
        self.assertIn("坐稳结束", draft)
        self.assertIn("首次坐下前已有 480 秒", draft)
        self.assertIn("匹兹堡教材印刷第 16 页", draft)
        self.assertIn("不设 20:20 截断", draft)
        self.assertIn("单独决定完整性", draft)
        for table in re.findall(r"(?m)(?:^\|.*\|\n)+", draft):
            self.assertEqual(len({line.count("|") for line in table.splitlines()}), 1)
