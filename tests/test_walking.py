"""稳态步行研究用回归。只读现有发布物，在内存中改变假设，不发课。"""
from copy import deepcopy
from itertools import permutations, product
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from research import walking
from research.walk_scenarios import EARLY, TURNS, Recall, route_note

ROOT = Path(__file__).resolve().parents[1]

DIST = ROOT / "dist"
DRAFT = ROOT / "research" / "walking.md"


class WalkingBasis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plan, cls.rules = walking.read_basis(DIST)
        cls.days = cls.plan["segments"]["标准"]["days"]
        cls.spec = cls.rules["readiness"]["byProduct"][walking.PRODUCT]
        cls.schedule = cls.spec["schedule"]
        cls.adjacent = cls.schedule["adjacent"]

    def test_source_mismatch_stops_analysis(self):
        # 模拟三份输入各自被改过，既不写入 dist，也不重签清单。
        read = Path.read_text
        for name in (walking.PRODUCT + ".md", "data/plans.json", "data/rules.json"):
            def changed(path, **kw):
                value = read(path, **kw)
                if path == DIST / name:
                    if path.suffix == ".md":
                        return value + "新内容"
                    return json.dumps(dict(json.loads(value), unexpected=True))
                return value

            with self.subTest(file=name), patch.object(Path, "read_text", changed):
                with self.assertRaisesRegex(ValueError, "摘要不符"):
                    walking.read_basis(DIST)

    def test_scope_is_narrower_than_week_number(self):
        context = dict(product=walking.PRODUCT, segment="标准", week=2, self_managed=True,
                       mastered=True, released=True, normal_day=True)
        self.assertTrue(walking.in_scope(**context))
        for key, other in dict(product=["18-39岁-居家版（稳定期）", "18-39岁-纯徒手版", "40-64岁-居家版"],
                               segment=["减量"], week=[1, 3, "2", None],
                               self_managed=[False, None], mastered=[False, None],
                               released=[False, None], normal_day=[False, None]).items():
            for value in other:
                with self.subTest(key=key, value=value):
                    self.assertFalse(walking.in_scope(**{**context, key: value}))
        # 保留培训提示也可到第 2 周，不能删除上面的掌握条件。
        training = self.rules["training"]["byProduct"][self.plan["code"]]
        self.assertEqual(training["afterMax"]["next"], 2)
        self.assertTrue(training["afterMax"]["keep"])
        self.assertEqual(training["missingAssessment"], "notMastered")
        self.assertFalse(training["symptomWeek"]["advance"])

    def test_duplicate_key_or_wrong_product_stops_analysis(self):
        read = Path.read_text
        for message in ("重复字段", "清单成品范围不符"):
            def altered(path, **kw):
                value = read(path, **kw)
                if path != DIST / "manifest.json":
                    return value
                if message == "重复字段":
                    return value.replace("{", '{"products": [],', 1)
                data = json.loads(value)
                next(p for p in data["products"] if p["name"] == walking.PRODUCT)["phase"] = "稳定"
                return json.dumps(data)

            with self.subTest(message=message), patch.object(Path, "read_text", altered):
                with self.assertRaisesRegex(ValueError, message):
                    walking.read_basis(DIST)

    def test_whole_week_and_control(self):
        self.assertEqual(self.days, ["A", "B", "C", "D"])
        self.assertEqual(self.schedule["standard"], [1, 2, 4, 6])
        self.assertEqual(self.adjacent, [["A", "B"]])
        self.assertIn("只有“腿臀训练”后接“胸肩与核心”可以连着两天练", self.text)
        self.assertEqual(walking.count_weeks(self.days, self.adjacent, False), (35, 5))
        self.assertEqual(walking.count_weeks(self.days, self.adjacent, True), (105, 0))

    def test_wednesday_and_cross_week_are_directional(self):
        w = walking.WALK
        week = list(zip(self.schedule["standard"], self.days))
        self.assertEqual(walking.gaps(week, self.adjacent), [])
        wed = sorted(week + [(3, w)])
        self.assertEqual(walking.gaps(wed, self.adjacent), [("B", w), (w, "C")])
        self.assertEqual(walking.gaps([(1, "B"), (2, "A")], self.adjacent), [("B", "A")])
        self.assertEqual(walking.gaps(sorted(week + [(5, w)]), self.adjacent), [("C", w), (w, "D")])
        self.assertEqual(walking.gaps(week + [(7, w), (8, "A")], self.adjacent), [("D", w), (w, "A")])
        with self.assertRaises(ValueError):
            walking.gaps(week + [(6, w)], self.adjacent)

    def test_ordered_weeks_are_a_subset_of_the_wider_counterexample(self):
        # 独立按五节课各自占用的日期枚举，核对保序子集和全部换序，二者不能相加。
        ordered = []
        all_counts = []
        for dates in permutations(range(1, 8), 5):
            week = sorted(zip(dates, [*self.days, walking.WALK]))
            misses = len(walking.gaps(week, self.adjacent))
            all_counts.append(misses)
            if list(dates[:4]) == sorted(dates[:4]):
                ordered.append(misses)
        self.assertEqual((len(ordered), ordered.count(0)), walking.count_weeks(self.days, self.adjacent, True))
        self.assertEqual((len(all_counts), min(all_counts)), (2520, 1))

    def test_exclusive_options_and_wrong_day_type(self):
        before = deepcopy(self.spec)
        cases = dict(walking.option_changes(self.spec))
        self.assertEqual(len(cases), 18)
        self.assertEqual({keys for keys, change in cases.items() if not change}, {(), ("lunch",)})
        self.assertEqual(sum(bool(changes) for changes in cases.values()), 16)
        for keys in cases:
            self.assertFalse({"walk", "mindful"} <= set(keys))
            self.assertFalse({"stretch", "ride"} <= set(keys))
            self.assertFalse({"walk30", "stroll", "breathe"} & set(keys))
        for key in ("walk", "mindful"):
            self.assertEqual(cases[(key,)], {key: (1200, 900)})
        self.assertEqual(cases[("stretch",)], {"stretch": (720, None)})
        self.assertEqual(cases[("ride",)], {"ride": (1200, None)})
        self.assertEqual(next(item["seconds"] for item in self.spec["relax"] if item["id"] == "lunch"), 900)
        self.assertEqual(before, self.spec)

    def test_incomplete_or_duplicated_activity_source(self):
        for duplicate in (False, True):
            spec = deepcopy(self.spec)
            lunch = next(row for row in spec["relax"] if row["id"] == "lunch")
            if duplicate:
                spec["relax"].append(lunch)
            else:
                spec["relax"].remove(lunch)
            with self.assertRaisesRegex(ValueError, "缺项或重复"):
                list(walking.option_changes(spec))

    def test_original_credits_and_cycle_are_separate(self):
        self.assertIn("至少完成晚餐后那一次", self.text)
        self.assertIn("至少 4 天做到午餐、晚餐后两次散步", self.text)
        self.assertIn("散步和冥想一次做完", self.text)
        self.assertNotIn(walking.WALK, self.text)
        self.assertFalse(any(self.rules["readiness"]["counts"]["activity"].values()))
        bike = [r for r in self.rules["cardio"] if self.plan["code"] in r["products"]]
        self.assertEqual([r["mode"] for r in bike if 2 in r["weeks"]], ["稳态"])
        interval = next(r for r in bike if r["mode"] == "间歇")
        self.assertEqual(interval["when"], "selfCheckPassed")
        self.assertIn("骑完能说完整句子、第二天不觉得累，才上间歇",
                      [q["text"] for q in interval["quotes"]])
        self.assertIn("稳态 **20 分钟**（含前 5 分钟低阻力热身，之后中等阻力）", self.text)

    def test_review_text_and_evidence_are_separate(self):
        draft = DRAFT.read_text(encoding="utf-8")
        script, evidence = draft.split("## 隔离核定")
        self.assertTrue(script.startswith("未经专业审核，不是医学建议，不能替代医生的判断"))
        phases = re.findall(r"^### (准备段|稳定段|收尾段) ·", script, re.M)
        self.assertEqual(phases, ["准备段", "稳定段", "收尾段"])
        for term in ("不等保存", "立即停止", "120", "不要自行走去医院", "胸痛缓解也要到医院就诊",
                     "首版途中无声、无振动", "有一处拿不准", "说话开始费劲", "不用绕回来补走"):
            self.assertIn(term, script)
        # 外部样表的数字不可变成走前口令。
        self.assertNotRegex(script, r"[0-9一二三四五六七八九十]+\s*(分钟|秒|公里|米|步/分)")
        self.assertIn("共同首行", evidence)
        self.assertIn("样表", evidence)
        for link in re.findall(r"\]\((\.\./[^)#]+)", draft):
            self.assertTrue((DRAFT.parent / link).is_file(), link)


class WalkingScenarios(unittest.TestCase):
    def test_no_unverified_route_or_missed_boundary(self):
        markers = dict.fromkeys(TURNS, True)
        for route, method in product((False, None, True), repeat=2):
            checked = route_note(safe_route=route, method_verified=method, recognizable=markers)
            self.assertEqual(checked == "仅合成转段可辨", route is True and method is True)
        for key, value in product(TURNS, (False, None, "是")):
            invalid = {**markers, key: value}
            self.assertEqual(route_note(safe_route=True, method_verified=True,
                                                  recognizable=invalid), "只看说明，不能可靠转段")
        self.assertEqual(route_note(safe_route=True, method_verified=True,
                                              recognizable={}), "只看说明，不能可靠转段")

    def test_same_landmarks_and_elapsed_time_do_not_identify_transitions(self):
        # 无量纲合成轨迹，两次路标与总时长相同，内部过点时刻不同。
        # 每项为里程标识、累计逻辑时刻。这里的刻度不是课程用量。
        first = (("起点", 0), ("甲", 4), ("乙", 8), ("终点", 12))
        second = (("起点", 0), ("甲", 5), ("乙", 8), ("终点", 12))

        def seen(trace):
            return [key for key, _ in trace], trace[-1][1] - trace[0][1]

        self.assertEqual(seen(first), seen(second))
        self.assertNotEqual(first[1:-1], second[1:-1])
        self.assertEqual(route_note(safe_route=True, method_verified=False,
                                              recognizable=dict.fromkeys(TURNS, True)),
                         "只看说明，不能可靠转段")

    def test_audio_cannot_supply_walk_facts(self):
        for field in ("audio_lost", "audio_ended", "elapsed", "steps"):
            with self.assertRaises(TypeError):
                Recall("记不清", **{field: True})
        # 与现行静止情境共用同一判定。缺确认字段和明确未确认分开。
        for confirmed, expected in ((True, "完整样例"), (False, "待本人确认"), (None, "待核")):
            reply = Recall("三段走完", "全程连续", confirmed, "相符", stopped_for_safety=False)
            self.assertEqual(reply.outcome(), expected)

    def test_revising_a_draft_does_not_rewrite_evidence(self):
        for old, stage in product(("全程连续", "不明", "停走等候"), EARLY):
            original = Recall("三段走完", old, True, "相符", stopped_for_safety=False)
            draft = original.change_stage(stage)
            self.assertEqual((original.continuity, original.confirmed, original.evidence), (old, True, "相符"))
            self.assertIsNone(draft.continuity)
            self.assertFalse(draft.confirmed)
            self.assertEqual(draft.outcome(), "待核")
            self.assertEqual(Recall(stage, old, False, "相符", stopped_for_safety=False).outcome(), "待核")
            self.assertEqual(draft.change_stage("三段走完").outcome(), "待核")
        revised = Recall("稳定段停下", evidence="冲突", stopped_for_safety=True).change_stage("未起步")
        self.assertEqual(revised.evidence, "冲突")
        self.assertEqual(revised.outcome(), "停止优先")

    def test_missing_or_conflicting_evidence_cannot_overrule_stops(self):
        choices = [(stage, None) for stage in EARLY] + [("三段走完", "离开步道"), ("三段走完", "全程连续")]
        for (stage, reason), evidence in product(choices, ("缺证", "冲突", "漏了转段", None)):
            for stopped, expected in ((True, "停止优先"), (None, "待核"), (False, "待核")):
                reply = Recall(stage, reason, evidence=evidence, stopped_for_safety=stopped)
                self.assertEqual(reply.outcome(), expected)
