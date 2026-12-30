"""周五下肢辨认的离线反例。虚构时间仅作边界输入，没有真人观察。"""
from copy import deepcopy
from itertools import product
import unittest

from research import friday_lower_body as study


class FridaySource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plan, cls.spec = study.source()
        cls.report = study.report()

    def test_no_slot_or_approval_claim(self):
        self.assertEqual(self.report["exampleDate"], "2026-11-06")
        self.assertEqual(self.report["originalRestSeconds"], 720)
        self.assertEqual(set(self.report["unresolved"]), {"组合", "转位与实耗", "前后负荷"})
        for key in ("actualDurationMs", "independentExit", "actualLoad"):
            self.assertIsNone(self.report[key])
        self.assertIs(self.report["archived"], True)
        self.assertIs(self.report["reviewOnly"], True)
        self.assertIs(self.report["publishable"], False)
        self.assertIn("未经专业审核，不是医学建议，不能替代医生的判断", self.report["notice"])

    def test_archived_five_cannot_replace_friday_recovery(self):
        for change in (None, {"id": study.ROUTE}, {"isoDay": 3}, {"relaxId": "ride"}, {"seconds": 300}):
            with self.subTest(change=change):
                spec = deepcopy(self.spec)
                if change is None:
                    del spec["schedule"]["fridayRecovery"]
                else:
                    spec["schedule"]["fridayRecovery"].update(change)
                with self.assertRaisesRegex(ValueError, "周五全身拉伸"):
                    study.check_neighbors(self.text, self.plan, spec)
        for clause in ("周五恢复选修 · 全身拉伸", "不计主课"):
            with self.subTest(clause=clause), self.assertRaisesRegex(ValueError, "周五全身拉伸"):
                study.check_neighbors(self.text.replace(clause, ""), self.plan, self.spec)

    def test_source_drift_invalidates_comparison(self):
        for change in ("day", "pair", "combined", "bike", "ytw", "squat", "warm", "hip", "exclusive"):
            plan, spec = deepcopy(self.plan), deepcopy(self.spec)
            if change == "day":
                spec["schedule"]["standard"][2] = 5
            elif change == "pair":
                spec["schedule"]["adjacent"].append(["C", study.ROUTE])
            elif change == "combined":
                del plan["lessonCatalog"]["B+C"]
            elif change == "exclusive":
                spec["schedule"]["exclusiveGroups"].clear()
            elif change == "warm":
                spec["warmups"]["D"]["steps"][0]["seconds"] = 300
            elif change == "hip":
                spec["warmups"]["C"]["steps"][-1]["text"] = "略"
            else:
                for row in plan["rows"]:
                    if row["day"] == "D" and change == "bike" and row.get("cardio"):
                        row["export"]["ok"] = True
                    if row["day"] == "C" and change == "ytw" and row["moves"] == ["ytw"]:
                        row["trim"]["kind"] = "skip"
                    if row["day"] == "D" and change == "squat" and row["moves"] == ["squat"]:
                        row["sets"] = 2
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.check_neighbors(self.text, plan, spec)
        for clause in ("第二天不觉得累", "不等保存、登录或同步", "只做低强度"):
            with self.assertRaises(ValueError):
                study.check_neighbors(self.text.replace(clause, ""), self.plan, self.spec)

    def test_reference_dose_is_not_whole_course(self):
        rows = self.report["doseComparison"]
        for name, amounts in {"teaching": (10, 300, 480, 600, 120),
                              "repeatFigureFour": (12, 360, 480, 660, 60),
                              "repeatAll": (20, 600, 660, 900, -180)}.items():
            self.assertEqual(tuple(rows[name][k] for k in ("holdCount", "holdSeconds",
                "standingSubtotalSeconds", "subtotalSeconds", "marginVsOriginalSeconds")), amounts)

    def test_only_the_quadriceps_same_form_reappears_on_saturday(self):
        rows = self.report["neighborHolds"]
        self.assertEqual(tuple(rows), study.MOVES)
        self.assertEqual([r["D"] for r in rows.values()], [
            "同做法", "无对应静态项", "同部位异姿势", "无对应静态项", "同部位异姿势"])
        self.assertTrue(all(r["C"] == "无对应静态项" for r in rows.values()))
        overlap = self.report["sameFormSeconds"]
        for candidate, expected in (("原全身拉伸", (180, 180, 210, 360)),
                                    ("原地面五项", (0, 0, 180, 180)),
                                    (study.ROUTE, (0, 0, 60, 60))):
            self.assertEqual(tuple(overlap[candidate][k] for k in
                                   ("wedUnion", "fridayLeft", "fridayRight", "fridayUnion")), expected)
        for scope, index, field, value in (("rest", -1, "seconds", 120), ("rest", 0, "perSide", False),
                                           ("D", 0, "text", "换站姿"), ("C", -1, "seconds", 0)):
            broken = deepcopy(self.spec)
            broken["stretches"][scope]["steps"][index][field] = value
            with self.assertRaises(ValueError):
                study.neighboring_holds(broken)

    def test_support_and_actual_day_must_each_be_settled(self):
        yes = dict.fromkeys(study.SUPPORTS, True)
        normal = dict(route=study.ROUTE, restricted=False, result="照常")
        self.assertEqual(study.paper_entry(yes, **normal), "仅条件对照")
        for key in yes:
            for bad in (False, None, 1, "是"):
                self.assertEqual(study.paper_entry({**yes, key: bad}, **normal), "退回原安排")
            self.assertEqual(study.paper_entry({k: v for k, v in yes.items() if k != key}, **normal), "退回原安排")
        self.assertEqual(study.paper_entry(yes, **normal, alternative=True), "退回原安排")
        for q in self.spec["questions"]:
            state = study.paper_entry(yes, **{**normal, "result": q["outcome"]})
            self.assertEqual(state, "停止优先" if q["outcome"] in ("今天不练", "生病停练") else "退回原安排")
        self.assertEqual(study.paper_entry({}, route="旧", restricted=True, result="照常"), "停止优先")


class FridayExit(unittest.TestCase):
    sides = "右左右右左"

    def setUp(self):
        self.trace = study.checkpoints(self.sides)
        self.params = dict(first_sides=self.sides, route=study.ROUTE, scenario="teaching",
                           end="正常结束", confirmed=True, stop=False)

    def review(self, trace, **changes):
        return study.review_exit(trace, **{**self.params, **changes})

    def test_all_32_start_orders_and_no_foot_switch_inference(self):
        for order in product("左右", repeat=5):
            sides = "".join(order)
            steps = study.checkpoints(sides)
            self.assertEqual(self.review(steps, first_sides=sides), "结构齐全，未核用量")
            self.assertEqual(self.review(steps[:2] + (steps[1],) + steps[3:], first_sides=sides), "待核")
        for change in (dict(route="wall-first-seated-v1"), dict(scenario="repeatAll"),
                       dict(scenario="repeatFigureFour"), dict(first_sides="左"), dict(confirmed=1),
                       dict(stop=None), dict(confirmed=False), dict(end="提前结束")):
            self.assertEqual(self.review(self.trace, **change), "待核")

    def test_critical_sequence_facts_may_not_be_dropped_or_borrowed(self):
        self.assertEqual(self.trace[9].facts, study.CHAIR)
        self.assertIn("右踝搭左大腿", self.trace[10].facts)
        self.assertIn("未压膝", self.trace[11].facts)
        self.assertIn("双手轻扶右大腿", self.trace[13].facts)
        self.assertIn("收回伸出的脚", self.trace[14].facts)
        for i, step in enumerate(self.trace):
            prior, later = self.trace[:i], self.trace[i + 1:]
            self.assertEqual(self.review(prior + later), "待核")
            for j in range(len(step.facts)):
                missing = study.Check(step.name, step.facts[:j] + step.facts[j + 1:])
                self.assertEqual(self.review(prior + (missing,) + later), "待核", (step.name, j))
        for i, a, b in ((10, "右踝搭左大腿", "右踝搭左膝"), (11, "未压膝", "未确认"),
                        (10, "一手在搭起腿踝附近", "双手放大腿"), (9, "椅不动", "移动椅子"),
                        (14, "收回伸出的脚", "解开搭腿")):
            old = self.trace[i]
            changed = study.Check(old.name, tuple(b if x == a else x for x in old.facts))
            self.assertEqual(self.review(self.trace[:i] + (changed,) + self.trace[i + 1:]), "待核")

    def test_interrupt_at_each_chair_boundary_keeps_the_last_known_step(self):
        for i in range(1, len(study.CHAIR)):
            stopped = study.Check("衔接3", study.CHAIR[:i])
            before = self.trace[:9] + (stopped,)
            self.assertEqual(self.review(before, end="提前结束", confirmed=False), "仅保留部分")
            self.assertEqual(self.review(before + self.trace[10:], end="提前结束", confirmed=False), "待核")
            self.assertEqual(self.review(before, end="提前结束"), "待核")
            self.assertEqual(self.review(before, end="失稳", route="旧"), "停止优先")
        self.assertEqual(self.review([], end="明确未做", confirmed=False), "未实做")
        self.assertEqual(self.review([], end="提前结束", confirmed=False), "待核")
        self.assertEqual(self.review(None, stop=True), "停止优先")
        self.assertEqual(self.review([], end="急症", confirmed=None), "停止优先")

    def test_exit_does_not_require_future_side_choices(self):
        self.assertEqual(self.review([], end="明确未做", first_sides="", confirmed=False), "未实做")
        for number in range(5):
            sides = self.sides[:number]
            prefix = self.trace[:1 + 3 * number]
            self.assertEqual(self.review(prefix, end="提前结束", first_sides=sides, confirmed=False), "仅保留部分")
            self.assertEqual(self.review(prefix, first_sides=sides), "待核")
            self.assertEqual(self.review(self.trace, first_sides=sides), "待核")
        around = self.trace[:9] + (study.Check("衔接3", study.CHAIR[:5]),)
        self.assertEqual(self.review(around, first_sides=self.sides[:3], end="提前结束",
                                     confirmed=False), "仅保留部分")

    def test_completed_finish_cannot_be_an_early_exit(self):
        self.assertEqual(self.review(self.trace, end="提前结束", confirmed=False), "待核")
        self.assertEqual(self.review(self.trace[:-1], end="提前结束", confirmed=False), "仅保留部分")
        self.assertEqual(self.review(self.trace, end="提前结束", stop=True), "停止优先")

    def test_amendment_retains_later_evidence_without_filling_in_missed_side(self):
        missed = study.Check(self.trace[11].name, ("明确未做",))
        records = [*self.trace[:11], missed, *self.trace[12:]]
        before = deepcopy(records)
        self.assertEqual(self.review(records), "待核")
        self.assertEqual(self.review(records, end="更正为部分", confirmed=False), "仅保留部分")
        self.assertEqual(records, before)
        self.assertEqual(self.review(records, end="提前结束", confirmed=False), "仅保留部分")
        skipped = [*records]
        skipped[10] = study.Check(self.trace[10].name, ("明确未做",))
        self.assertEqual(self.review(skipped, end="更正为部分", confirmed=False), "待核")
        self.assertEqual(self.review(skipped, end="提前结束", confirmed=False), "待核")
        records[9] = study.Check("衔接3", ("明确未做",))
        self.assertEqual(self.review(records, end="更正为部分", confirmed=False), "待核")

    def timing(self, spans):
        return study.time_comparison(spans, reference_ms=720000, first_sides=self.sides)

    def test_timing_zero_unknown_and_repeat_are_not_free(self):
        # 整数毫秒只用于检验比较运算，不代表预留或实际速度。
        fields = study.timing_fields(self.sides)
        self.assertEqual([k for k, v in fields.items() if k.endswith("保持")], [
            step.name + "保持" for step in self.trace if "保持" in step.facts])
        self.assertEqual(sum(v for v in fields.values() if v is not None), 600000)
        spans = []
        start = 0
        for key, length in fields.items():
            end = start + (length if length is not None else 1)
            spans.append((key, start, end))
            start = end
        self.assertIsNone(self.timing(spans[:-1])["exceeds"])
        self.assertEqual(sum("换侧" in k for k in fields), 5)
        self.assertIn("扶墙股四头肌换侧换扶墙手", fields)
        for label in fields:
            if "换侧" not in label:
                continue
            # 其他段无缝衔接，仍然缺少这次换侧的占时。
            cut = next(a for k, a, b in spans if k == label)
            missing = [(k, a, b) if b <= cut else (k, a - 1, b - 1)
                       for k, a, b in spans if k != label]
            self.assertIsNone(self.timing(missing)["exceeds"])
        exact = [*spans[:-1], ("等待", start - 1, 719999), ("收尾", 719999, 720000)]
        self.assertFalse(self.timing(exact)["exceeds"])
        self.assertTrue(self.timing([*exact[:-1], ("重听", 719999, 720000), ("收尾", 720000, 720001)])["exceeds"])
        self.assertIsNone(self.timing(exact[:1] + exact[2:])["elapsedMs"])
        self.assertTrue(self.timing([("等待", 0, 720001)])["exceeds"])
        early = [*spans[:1], ("提前结束", 300000, 300100)]
        self.assertIsNone(self.timing(early)["elapsedMs"])
        for path in (early, exact):
            end = path[-1][-1]
            for label in ("重听", "等待", "提前结束", "收尾"):
                with self.assertRaises(ValueError):
                    self.timing([*path, (label, end, end + 1)])
        for bad in (spans + spans, [("准备", 0, 300001)], [("收尾", 0, True)],
                    [("准备", 0, 300000), ("重听", 250000, 360000)],
                    [("衔接2", 0, 1), ("衔接1", 1, 2)], [("绕椅", 0, 1)]):
            with self.assertRaises(ValueError):
                self.timing(bad)
