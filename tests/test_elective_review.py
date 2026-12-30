"""核对候选的原文、剂量对照与当前规则反例。与正式课表和档案隔离。"""
import copy
import hashlib
import json
from datetime import timedelta
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research.electives import review as r


class ElectiveReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.draft = r.HERE / "lower-body.md"
        cls.md = cls.draft.read_text(encoding="utf-8")
        cls.spec = r.sources(ROOT / "dist")[2]
        cls.report = r.review()

    def test_report_cannot_issue_a_course(self):
        result = subprocess.run([sys.executable, "-B", str(r.HERE / "review.py"), "--require-publishable"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.report)
        self.assertIs(self.report["archived"], True)
        self.assertEqual(self.report["notice"], r.build.DISCLAIMER)
        self.assertIs(self.report["reviewOnly"], True)
        self.assertIs(self.report["publishable"], False)
        self.assertIs(self.report["actualDoseVerified"], False)
        self.assertEqual(self.report["candidateSha256"], hashlib.sha256(self.draft.read_bytes()).hexdigest())
        self.assertEqual(set(self.report["baseFiles"]), {"manifest.json", r.PRODUCT + ".md",
                         "data/motions.json", "data/plans.json", "data/rules.json"})
        self.assertEqual([t["title"] for t in self.report["trials"]], ["下肢灵活性", "稳态步行"])
        for trial in self.report["trials"]:
            self.assertIs(trial["publishable"], False)
            self.assertTrue(trial["blockers"])

    def test_mismatched_original_or_invalid_key_is_rejected(self):
        with self.assertRaises(ValueError):
            r.unique([("A", 1), ("A", 1)])
        read = Path.read_bytes
        for name in ("manifest.json", r.PRODUCT + ".md", "rules.json", "plans.json", "motions.json"):
            def corrupt(path):
                data = read(path)
                if path.name != name:
                    return data
                if name == "manifest.json":
                    return data.replace(b'"contentSha256"', b'"contentSha256":"old","contentSha256"', 1)
                if name.endswith(".md"):
                    return data.replace("右侧臀部深处".encode(), "左侧臀部深处".encode())
                return b'{"extra":true,' + data[1:]

            with self.subTest(name=name), patch.object(Path, "read_bytes", corrupt), self.assertRaises(ValueError):
                r.review()

    def test_wrong_side_missing_exit_or_misleading_status(self):
        for before, after in [
                ("原案未采用", "原案已启用"),
                ("现行周五恢复选修沿用第六章全身拉伸整轮", "现行周五恢复选修采用三站两坐"),
                ("暂不排课", "可以排课"), ("右侧例 | 左侧例", "左侧例 | 右侧例"),
                ("抱左大腿后侧，拉右臀", "抱左大腿后侧，拉左臀"),
                ("左手抓左脚踝", "右手抓右脚踝"), ("右膝在后跪地", "左膝在后跪地"),
                ("| 髋退回来 |", "| 身体回正 |"), ("| 坐直 |", "| 松开 |"),
                ("不压膝。吸气慢慢松开", "不压膝。先解除交腿"),
                ("A → B → 候选、B → 候选 → C 两组三日", "B → 候选 → C"),
                ("| 准备 |", "| 参考 |"), ("仰卧 → 单膝跪地", "直接回站"), ("| 结束 |", "| 已练 |"),
                ("膝不能承托、手腕或肩不能撑地", "条件不限"), ("[hip]: https://", "[wrong]: https://"),
                ("不等缓解、保存或同步", "保存后再处理"), ("不能可靠辨认就不开始", "跟着走"),
                ("首版步行不撤换", "首版步行可撤换"), ("620 → 620 秒", "320 → 320 秒"),
                ("五项 300 秒", "五项 720 秒"), ("40 | 20 | 320", "20 | 40 | 320")]:
            with self.subTest(before=before):
                self.assertIn(before, self.md)
                with self.assertRaises(ValueError):
                    r.comparison(self.md.replace(before, after, 1), self.spec)

    def test_duplicate_side_or_swapped_steps_cannot_pass_by_total(self):
        for change in ("side", "order", "seconds", "breathing"):
            spec = copy.deepcopy(self.spec)
            steps = spec["stretches"]["rest"]["steps"]
            if change == "side":
                steps[2]["perSide"] = False
            elif change == "order":
                steps[0], steps[1] = steps[1], steps[0]
            elif change == "seconds":
                steps[0]["seconds"] += 1
                steps[1]["seconds"] -= 1
            else:
                steps[0]["breathing"] = steps[1]["breathing"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.comparison(self.md, spec)

    def teaching(self, text=None, spec=None):
        return r.teaching_case(text if text is not None else self.md, spec or self.spec,
                               self.report["comparison"])

    def test_teaching_sources_match_positions_but_do_not_license_a_dose(self):
        case = self.report["teachingCase"]
        self.assertFalse(case["publishable"])
        self.assertEqual(case["alternatives"], [])
        self.assertEqual(case["dayChoice"], ["stretch", "ride", r.FLEX])
        self.assertEqual(case["maxEveningChoices"], 1)
        self.assertEqual(case["originalLunch"], ["12:40", "12:55"])
        self.assertFalse(case["preparation"]["replacesLunch"])
        self.assertEqual(case["preparation"]["comparisonSeconds"], 300)
        self.assertEqual(len(case["positions"]), 5)
        self.assertEqual([p["name"] for p in case["positions"]], self.report["comparison"]["moves"])
        for item in case["positions"]:
            with self.subTest(item=item["name"]):
                self.assertEqual((item["perSide"], item["timesPerSide"], item["approximateEntry"]),
                                 (30, 1, 2))
                self.assertEqual(item["source"], "rest")
                self.assertIn(item["pose"], case["evidence"])
                self.assertIn(item["comparison"], case["evidence"])
                if item["name"] == "髋屈肌 · 跪姿弓步":
                    self.assertEqual(item["comparison"], "hiptrial")
                    self.assertIn("两组", item["limit"])
                else:
                    self.assertEqual(item["comparison"], "adulttrial")
        self.assertEqual([t["change"] for t in case["transfers"]], list(r.TRANSITIONS[1:-1]))
        self.assertTrue(all(not t["autoAdvance"] for t in case["transfers"]))

    def test_sitting_pause_is_kept_before_rising_and_on_early_exit(self):
        case = self.report["teachingCase"]
        self.assertEqual(case["risingGuard"], dict(source="rise", original="先侧身坐起来，停两三口气再站起来",
                                                  keepIfUnknown=True, includesEarlyExit=True,
                                                  supportRequiredForAll=True))
        self.assertIn("能侧身坐起并稳住", case["requiredSupports"])
        self.assertEqual([t["reference"] for t in case["transfers"]], ["ptstand", "ptstand", "aurora", "ortho"])
        for original, bad in [
                ("每个人都要核对侧身坐起时的承托", "可以直接起身"),
                ("未确认时保留同一提示是本项目的保守取舍", "没问过就省略"),
                ("明确没有高血压也要核对支撑", "明确没有就免核"),
                ("不提问、不保存、不导出个人条件", "导出个人结果"),
                ("或情况不确定时，先侧身坐起来，停两三口气。", "时直接起身。"),
                ("头晕或不稳就停，不勉强起身", "直接换膝"),
                ("也适用于中途退出", "只在结束时核对"),
                ("不换算成秒数，不屏息", "按秒倒数"),
                ("[第七章起身保护][rise]", "[第七章起身保护][rest]")]:
            self.reject_teaching_edit(original, bad)

    def test_time_budget_is_not_a_slot_or_a_new_weekly_quota(self):
        case = self.teaching()
        timing = case["timing"]
        self.assertEqual(timing["originalWindow"], ["20:00", "20:20"])
        self.assertEqual(timing["holdSeconds"], 300)
        self.assertEqual(timing["approximateEntrySeconds"], 20)
        self.assertEqual(timing["approximateSubtotal"], 620)
        self.assertEqual(timing["approximateRemainder"], 580)
        self.assertEqual(self.report["counterfactuals"]["lunchOnly"]["delta"], timing["holdSeconds"])
        self.assertEqual(self.report["counterfactuals"]["replaceRest"]["delta"], 0)
        self.assertIsNone(timing["courseSeconds"])
        self.assertIsNone(timing["fitsWindow"])
        self.assertFalse(timing["fixedTransferCountdown"])

    def test_stop_and_unknown_support_close_the_whole_candidate(self):
        supports = dict.fromkeys(r.SUPPORTS, True)
        self.assertEqual(r.review_conditions(supports, day_normal=True), "仅支撑条件齐全")
        for key in supports:
            for bad in (False, None, 1, "是"):
                with self.subTest(key=key, value=bad):
                    self.assertEqual(r.review_conditions({**supports, key: bad}, day_normal=True), "不开始")
            missing = {k: v for k, v in supports.items() if k != key}
            self.assertEqual(r.review_conditions(missing, day_normal=True), "不开始")
        for alternative in ("坐椅", "站姿弓步", "删掉跪姿", "剩余动作加时"):
            self.assertEqual(r.review_conditions(supports, day_normal=True, alternatives=[alternative]), "不开始")
        for normal in (None, False, 1):
            self.assertEqual(r.review_conditions(supports, day_normal=normal), "按原限制或待核")
        self.assertEqual(r.review_conditions(None, day_normal=None, prior_stop=True), "停止")

    def test_guard_each_stage_dose_reference_and_support(self):
        for name, *_ in r.CUES:
            for wrong in ("20 | 1", "30 | 2"):
                self.reject_teaching_edit(f"| {name} | 30 | 1 |", f"| {name} | {wrong} |")
        for original, bad in [
                ("先轻松走动 5 分钟", "午间走过就算准备"),
                ("午间原单 12:40–12:55 照旧", "把午间散步当作热身"),
                ("自行补记的其他运动即使没有不适也须另核", "无不适就不另核"),
                ("原草稿单列，不默默覆盖", "替换已有草稿"),
                ("20:00–20:20 是主动恢复窗口", "20:00–20:12 是主动恢复窗口"),
                ("已知部分约 620 秒", "整课 620 秒"),
                ("窗口余约 580 秒", "窗口余约 600 秒"),
                ("没有固定秒数，不表示零秒", "立即自动换侧"),
                ("换边后抱右大腿，拉左臀", "换边后抱右大腿，拉右臀"),
                ("稳稳回到原跪姿后", "直接收脚"),
                ("转换前先有承托", "无支撑换膝"),
                ("坐直，确认手和肘能承托身体", "必须 5 秒坐好"),
                ("仅限这次教学收尾，不推定身体已恢复", "已批准收尾"),
                ("[半跪对照试验][hiptrial]", "[半跪对照试验][adulttrial]"),
                ("https://link.springer.com/article/10.1186/s12891-024-07988-9", "https://example.org"),
                ("三者只取一项", "同时勾选全部")]:
            self.reject_teaching_edit(original, bad)

    def reject_teaching_edit(self, original, bad):
        self.assertIn(original, self.md)
        with self.subTest(edit=bad), self.assertRaises(ValueError):
            self.teaching(text=self.md.replace(original, bad, 1))

    def test_mislabeled_entry_and_zero_lower_body_exposure_fail(self):
        for i in range(5):
            spec = copy.deepcopy(self.spec)
            step = spec["stretches"]["rest"]["steps"][i]
            step["breathing"] = step["breathing"].replace("约 2 秒", "约 3 秒")
            with self.subTest(step=i), self.assertRaises(ValueError):
                self.teaching(spec=spec)
        for key in ("B", "C"):
            spec = copy.deepcopy(self.spec)
            spec["warmups"][key]["steps"] = []
            with self.subTest(day=key), self.assertRaises(ValueError):
                self.teaching(spec=spec)

    def test_reference_totals_and_no_replacement_of_meals(self):
        c = self.report["comparison"]
        self.assertEqual(c["perSide"]["D"], [20, 20, 0, 20, 0])
        self.assertEqual([c[k] for k in ("lower", "remaining", "rest", "afterTotal", "withRest")],
                         [300, 420, 720, 320, 620])
        examples = self.report["counterfactuals"]
        self.assertEqual(examples["lunchOnly"]["delta"], 300)
        self.assertEqual(examples["duplicate"]["after"], 920)
        self.assertEqual(examples["replaceRest"]["delta"], 0)
        self.assertEqual(examples["replaceRest"]["removedOtherSeconds"], 420)
        for original in ("午间已排", "慢骑已排", "原拉伸不可撤", "原件待核", "晚餐后正念散步"):
            with self.subTest(original=original), self.assertRaises(ValueError):
                r.ledger(c, original, replace=True)

    def test_new_day_does_not_inherit_training_durations(self):
        self.assertEqual(self.report["day"], {"lunchSeconds": 900, "eveningSeconds": 1200,
                                              "eveningOnMainSeconds": 900, "lunchIsWarmup": False})
        spec = copy.deepcopy(self.spec)
        next(a for a in spec["relax"] if a["id"] == "walk")["seconds"] = 900
        with self.assertRaises(ValueError):
            r.check_day(spec)
        spec = copy.deepcopy(self.spec)
        spec["schedule"]["exclusiveGroups"].pop()
        with self.assertRaises(ValueError):
            r.check_day(spec)

    def test_each_direction_and_four_consecutive_days_are_checked(self):
        for trial in self.report["trials"]:
            title = trial["title"]
            self.assertEqual(trial["missingDirections"], [["B", title], [title, "C"]])
            self.assertEqual(trial["threeDays"], [["A", "B", title], ["B", title, "C"]])
            self.assertEqual(trial["fourDays"], ["A", "B", title, "C"])
            self.assertEqual(trial["permutations"], {"tried": 2520, "compatible": 0, "minConflicts": 1})
            for extra in (["B", "A"], ["B", title], [title, "C"]):
                s = copy.deepcopy(self.spec["schedule"])
                s["adjacent"].append(extra)
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    r.week_proof(title, s)

    def test_windows_preserve_the_original_id_date_and_unknowns(self):
        expected = self.report["windows"]
        self.assertEqual([w["from"] for w in expected], ["2026-10-29", "2026-10-30", "2026-10-31",
                         "2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"])
        self.assertEqual(expected[-1]["to"], "2026-11-10")
        self.assertTrue(all(sum(i["id"] == "lunch" for i in w["items"]) == 1 for w in expected))
        self.assertEqual({i["id"] for i in expected[4]["items"] if i["state"] == "实做待核"}, {"A", "B"})
        day = r.WED
        event = ("lunch", day, "午餐后散步", "实做待核")
        sample = [event, event, ("evening", day, "晚餐后散步", "已核"),
                  ("before", day - timedelta(days=6), "原活动", "部分"),
                  ("after", day + timedelta(days=6), "下周", "已排"),
                  ("unpublished", day, "未采用", "草稿")]
        for index, window in enumerate(r.windows(sample)):
            ids = [i["id"] for i in window["items"]]
            self.assertEqual(ids.count("lunch"), 1)
            self.assertIn("evening", ids)
            self.assertNotIn("unpublished", ids)
            self.assertEqual("before" in ids, index == 0)
            self.assertEqual("after" in ids, index == 6)
        with self.assertRaises(ValueError):
            r.windows(sample + [("lunch", day + timedelta(days=1), "午餐后散步", "已核")])

    def test_planned_item_never_adds_to_or_overwrites_actual(self):
        reserved = ("x", r.WED, "拉伸", "已排")
        actual = ("x", r.WED, "拉伸", "部分")
        for pair in ([reserved, actual], [actual, reserved]):
            self.assertEqual(r.windows(pair), r.windows([actual]))
        with self.assertRaises(ValueError):
            r.windows([actual, ("x", r.WED, "拉伸", "已核")])

    def test_wall_first_has_distinct_sequence_and_no_approval(self):
        version = self.report["seatedCandidate"]
        self.assertEqual(version["route"], "wall-first-seated-v2")
        self.assertEqual(version["keys"], ["quad", "calf", "hipFlexor", "glute", "hamstring"])
        self.assertEqual(version["order"], ["扶墙股四头肌", "扶墙小腿", "站姿髋屈肌", "椅坐四字", "椅坐腘绳肌"])
        self.assertEqual(version["order"], self.report["route"]["grouped"]["wallTogether"]["moves"])
        self.assertNotEqual(version["order"], self.report["route"]["grouped"]["contacts"]["moves"])
        self.assertEqual([i["doseRef"] for i in version["items"]], ["rest", "rest", "tamu", "tamu", "osuham"])
        self.assertEqual(version["timing"], dict(preparationSeconds=300, holdSeconds=300,
                         standingSubtotalSeconds=480, subtotalSeconds=600, entrySeconds=None,
                         transferSeconds=None, exitSeconds=None, fullDuration=None, fitsSlot=None))
        self.assertEqual(version["transitions"], dict(down=0, up=0, changes=1, sit=1, rise=0))
        self.assertEqual(version["withLaterStand"]["rise"], 1)
        self.assertTrue(version["reviewOnly"])
        for flag in ("publishable", "approved", "autoReplace",
                     "independentExitObserved", "scheduleEnabled", "replacesLunch", "actualDoseVerified", "earnsCredit"):
            self.assertIs(version[flag], False)
        self.assertNotIn("换膝", str(self.report["trials"][0]["blockers"]))

    def test_one_figure_source_with_explicit_limits_and_historical_version(self):
        v = self.report["seatedCandidate"]
        figure = v["items"][3]
        self.assertEqual(figure["references"], ["qchair", "qphoto", "tamu"])
        self.assertEqual(v["handBasis"]["sha256"], "eba75dd6af0c732e7f44b44f512f42fcda8de8f70f0d6582801ff5b2d5411427")
        self.assertTrue(v["references"]["qphoto"].endswith("HWQld-Exercise-SeatedFigure4Pose-1240x750px-1.jpg"))
        self.assertIn(v["handBasis"]["position"], figure["exit"])
        self.assertFalse(v["handBasis"]["fixedLeftRight"] or v["handBasis"]["pressureInferred"])
        self.assertIsNone(v["handBasis"]["observed"])
        self.assertNotIn("双手轻放大腿", str(v["items"]))
        self.assertEqual(v["previous"]["route"], "wall-first-seated-v1")
        self.assertTrue(v["previous"]["historicalOnly"])
        self.assertFalse(v["previous"]["reusable"])
        for route in (v["previous"]["route"], None, "", "floor", "wall-first-seated-v3"):
            with self.subTest(route=route):
                self.assertEqual(r.seated_conditions(dict.fromkeys(r.SEATED_SUPPORTS, True),
                                                     route=route, day_normal=True), "不开始")
                self.assertEqual(r.close_seated_example([], stages={}, route=route,
                                                        stopped=True, confirmed=False), "停止")

    def test_compare_three_doses_without_importing_trial_clock_or_authority(self):
        v = self.report["seatedCandidate"]
        a, b, c = v["doseComparison"]
        self.assertEqual([row["scenario"] for row in (a, b, c)], ["teaching", "repeatFigureFour", "repeatAll"])
        self.assertEqual([row["purpose"] for row in (a, b, c)], ["旧案主对照", "只作对照", "只作对照"])
        for row, reps, holds, standing, subtotal in (
                (a, [1] * 5, 10, 480, 600), (b, [1, 1, 1, 2, 1], 12, 480, 660), (c, [2] * 5, 20, 660, 900)):
            self.assertEqual(row["timesPerSide"], reps)
            self.assertEqual(row["bilateralSeconds"], [count * 60 for count in reps])
            self.assertEqual(row["route"], v["route"])
            self.assertEqual((row["holdCount"], row["holdSeconds"]), (holds, holds * 30))
            self.assertEqual((row["standingSubtotalSeconds"], row["subtotalSeconds"]), (standing, subtotal))
            self.assertFalse(row["publishable"])
            for k in ("exitSeconds", "fullDuration", "fitsSlot"):
                self.assertIsNone(row[k])
        self.assertEqual(a["holdSeconds"], v["timing"]["holdSeconds"])
        self.assertEqual(a["subtotalSeconds"], v["timing"]["subtotalSeconds"])
        self.assertIsNone(v["timing"]["transferSeconds"])

    def test_only_same_form_can_be_added_to_the_paper_week(self):
        v = self.report["seatedCandidate"]
        week = v["weeklyComparison"]
        matched = week["alignedPerSide"]
        self.assertEqual(set(matched), {"quad", "calf"})
        for k, before, after in (("quad", 40, 70), ("calf", 20, 50)):
            self.assertEqual((matched[k]["before"], matched[k]["after"]), (before, after))
            for day in ("B", "C"):
                self.assertEqual(matched[k]["originalPerSide"][day], 0)
        self.assertEqual(week["separateBilateral"], dict(hipFlexor=60, glute=60, hamstring=60))
        self.assertIsNone(week["actualSeconds"])
        self.assertIsNone(week["observedSupportLoad"])
        self.assertFalse(week["adjacentApproved"] or week["replacesLunch"])
        for old in ("小腿每侧从 20 秒到 50 秒", "股四头肌每侧从 40 秒到 70 秒",
                    "两项双侧合计从 120 秒到 240 秒", "三个换姿势项目的 180 秒另列，不并入原动作"):
            with self.subTest(old=old), self.assertRaises(ValueError):
                r.seated_load(self.md.replace(old, "并入原动作"), v["items"], self.report["comparison"])

    def test_one_chair_is_a_comparison_not_a_lower_dose_route(self):
        candidate = self.report["seatedCandidate"]
        other = candidate["oneChairComparison"]
        a, b = candidate["contacts"], other["contacts"]
        self.assertEqual((a["objectChanges"], b["objectChanges"]), (1, 0))
        self.assertEqual((a["surfaceChanges"], b["surfaceChanges"]), (2, 1))
        self.assertEqual(b["surfaces"], ["椅背"] * 3 + ["椅座"] * 2)
        self.assertEqual(b["moves"][:2], ["扶椅背股四头肌", "扶椅背小腿"])
        self.assertEqual(b["moves"][2:], a["moves"][2:])
        self.assertEqual((a["supportChanges"], b["supportChanges"]), (3, 3))
        self.assertTrue(b["clearApproachRequired"])
        self.assertIsNone(b["handChanges"])
        self.assertFalse(other["inheritDose"] or other["loadVerified"] or other["alternateAllowed"])
        self.assertIsNone(other["fullDuration"])

    def test_seated_source_hand_foot_and_transfer_claims_cannot_drift(self):
        for old, bad in (
                ("原五项与其他排法仅作对照", "优先原五项"),
                ("旧排列只供比较", "优先站髋再做小腿"),
                ("编号 `wall-first-seated-v2`", "编号 `wall-first-seated-v1`"),
                ("仅供核对旧稿", "可以直接沿用"),
                ("eba75dd6af0c732e", "eba75dd6af0c732f"),
                ("HWQld-Exercise-SeatedFigure4Pose", "SeatedForwardFold"),
                ("图示只辨位置，不推断承重、握力或指定左右手", "借图固定手位"),
                ("建议重复 2–4 次，不能将一次写成它的完整建议", "建议重复一次"),
                ("由实验者在仰卧或俯卧位协助", "自助站立"),
                ("伸髋肌一项不是椅坐四字", "伸髋肌等同椅坐四字"),
                ("20 秒间隔和 500 秒整段均不移用", "按每段20秒转换"),
                ("| 教学熟悉 | 1、1、1、1、1", "| 教学熟悉 | 1、1、1、2、1"),
                ("| 12 | 360 | 480 | 660 | 只作对照", "| 12 | 360 | 480 | 660 | 旧案主对照"),
                ("| 20 | 600 | 660 | 900 |", "| 20 | 600 | 480 | 900 |"),
                ("JS%26CR8-48.pdf#page=24", "JS%26CR8-48.pdf#page=23"),
                ("先解腿放脚，能够稳坐调整才继续", "先挪到椅边再解腿"),
                ("先回正，再收回伸出的脚，双脚放平", "双脚放平"),
                ("仅旁证退出先后，不移用手位、座面、搭腿位置或用量", "照搬全部用量"),
                ("最后一侧放松回正、收回伸出的脚、双脚放平", "最后一侧放松回正、双脚放平"),
                ("左手扶墙，右手抓右踝", "左手扶墙，右手抓左踝"),
                ("左脚后撤，左脚跟贴地", "左脚后撤，左脚跟抬起"),
                ("右脚尖略向内", "两脚平行"),
                ("右脚踝搭左大腿，左脚踩稳", "右脚踝搭左膝，左脚踩稳"),
                ("一手在踝附近，另一手在膝附近，不向下压膝", "双手轻放大腿，不压膝"),
                ("不向下压膝", "用手向下压膝"),
                ("另一手在膝附近", "另一手向外推膝"),
                ("先坐直，再解开搭腿，双脚放平", "先移到椅边，直接伸腿"),
                ("右脚踩稳，双手轻扶右大腿", "右脚踩稳，双手轻扶左大腿"),
                ("髋关节置换后不做四字", "有置换也能尝试"),
                ("不能充作同一落点的直接证据", "已核准这个手位"),
                ("小步转身，确认腿后方是椅座", "直接落座"),
                ("课内不强制起立，不加一轮", "结束起立再做一轮"),
                ("| 30 | 1 | 坐在椅面", "| 15 | 2 | 坐在椅面"),
                ("已知小计为 600 秒", "全程 600 秒"),
                ("准备合计 480 秒", "准备合计 360 秒"),
                ("器物变换由一次减至零", "换手次数为零"),
                ("[同页原图][qphoto]", "[伯克利资料][ucpretzel]"),
                ("wellness-mindfulstretchingguide.pdf#page=17", "wellness-mindfulstretchingguide.pdf#page=16")):
            with self.subTest(text=old):
                self.assertIn(old, self.md)
                with self.assertRaises(ValueError):
                    r.seated_candidate(self.md.replace(old, bad, 1), self.report["route"], self.report["teachingCase"])

    def test_unknown_chair_support_or_floor_substitution_cannot_start(self):
        all_ok = dict.fromkeys(r.SEATED_SUPPORTS, True)
        self.assertEqual(r.seated_conditions(all_ok, route=r.SEATED_ID, day_normal=True), "仅支撑条件齐全")
        for key in all_ok:
            for bad in (False, 1, None):
                self.assertEqual(r.seated_conditions({**all_ok, key: bad}, route=r.SEATED_ID, day_normal=True), "不开始")
        self.assertEqual(r.seated_conditions(dict.fromkeys(r.SUPPORTS, True), route=r.SEATED_ID, day_normal=True), "不开始")
        self.assertEqual(r.seated_conditions(all_ok, route=r.SEATED_ID, day_normal=True, alternatives=["全椅"]), "不开始")
        self.assertEqual(r.seated_conditions(None, day_normal=None, prior_stop=True), "停止")

    @staticmethod
    def figure_contacts():
        return {s: dict(raisedLeg=s, ankleOn="对侧大腿", hands="踝附近和膝附近", pressesKnee=False)
                for s in ("左", "右")}

    def test_seated_close_must_verify_each_transfer_and_no_rise(self):
        stages = dict.fromkeys(r.SEATED_STAGES, "已完成")
        rows = [(name, side, "已回位并确认") for name in r.SEATED_MOVES for side in ("右", "左")]
        facts = self.report["seatedCandidate"]["returnChecks"]
        self.assertEqual(facts, {"椅坐四字": ["坐直", "解除搭腿", "双脚放平", "坐稳"],
                                 "椅坐腘绳肌": ["坐直", "收回伸出的脚", "双脚放平", "坐稳"]})
        def close(parts, **changes):
            returns = {(name, side): facts[name] for name, side, mark in parts
                       if name in facts and mark == "已回位并确认"}
            options = dict(route=r.SEATED_ID, stages=stages, confirmed=True, scenario="teaching",
                           contacts=self.figure_contacts() if ("椅坐四字", "左") in returns else {}, returns=returns,
                           exit_kind="finished", evidence="matched")
            return r.close_seated_example(parts, **{**options, **changes})
        self.assertEqual(close(rows), "结构齐全，未核处方")
        self.assertEqual(close(rows, route="ground"), "待核")
        self.assertEqual(close(rows, route="wall-first-seated-v1"), "待核")
        for scenario in (None, "repeatFigureFour", "repeatAll", "other"):
            self.assertEqual(close(rows, scenario=scenario), "待核")
        self.assertEqual(close(rows, contacts=None), "待核")
        for side, opposite in (("左", "右"), ("右", "左")):
            hands = self.figure_contacts()
            self.assertEqual(close(rows, contacts={side: hands[side]}), "待核")
            for edit in (dict(raisedLeg=opposite), dict(ankleOn="对侧膝"), dict(hands="双手在大腿"),
                         dict(pressesKnee=True), dict(pressesKnee=None), dict(pressesKnee=0)):
                with self.subTest(side=side, edit=edit):
                    self.assertEqual(close(rows, contacts={**hands, side: {**hands[side], **edit}}), "待核")
        self.assertEqual(close(rows[1:]), "待核")
        self.assertEqual(close(rows, confirmed=False), "待核")
        self.assertEqual(close(rows, returns=None), "待核")
        self.assertEqual(close(rows[::-1]), "结构齐全，未核处方")
        for stage in stages:
            self.assertEqual(close(rows, stages={**stages, stage: "未做"}), "待核")
        for index in (4, 6, 8):
            bad = rows.copy()
            bad[index] = (*bad[index][:2], "未回位")
            self.assertEqual(close(bad), "待核")
        partial = rows[:6] + [(name, side, "未做") for name, side, _ in rows[6:]]
        early = dict(zip(r.SEATED_STAGES, ["已完成"] * 4 + ["部分", "未做", "未做", "未做"]))
        self.assertEqual(close(partial, confirmed=False, exit_kind="early", stages=early), "未完整")
        self.assertEqual(close(partial, stages=early), "待核")
        self.assertEqual(close([], stages={}, route=None, unstable=True), "停止")
        self.assertEqual(close([], evidence="missing", emergency=True), "停止")
        with self.assertRaises(ValueError):
            close(rows + rows[:1])
        with self.assertRaises(ValueError):
            close([(a, b, "已回位并确认") for a, b in r.SIDES])

    def test_seated_return_needs_the_correct_release_in_order_for_each_side(self):
        marks = self.report["seatedCandidate"]["returnChecks"]
        complete = {(n, s): m for n, m in marks.items() for s in ("左", "右")}
        rows = [(n, s, "已回位并确认") for n in r.SEATED_MOVES for s in ("左", "右")]
        inputs = dict(route=r.SEATED_ID, scenario="teaching", contacts=self.figure_contacts(),
                      stages=dict.fromkeys(r.SEATED_STAGES, "已完成"),
                      confirmed=True, exit_kind="finished", evidence="matched")
        for key, steps in complete.items():
            other = next(v for k, v in marks.items() if k != key[0])
            for bad in (other, steps[1:], steps[:1] + steps[2:], steps[:2] + steps[3:], steps[:-1],
                        [steps[1], steps[0], *steps[2:]], ["双脚放平"], True):
                with self.subTest(side=key, bad=bad):
                    self.assertEqual(r.close_seated_example(rows, returns={**complete, key: bad}, **inputs), "待核")
            missing = {k: v for k, v in complete.items() if k != key}
            self.assertEqual(r.close_seated_example(rows, returns=missing, **inputs), "待核")
        key = ("椅坐腘绳肌", "右")
        rows[-1] = (*key, "未回位")
        inputs.update(confirmed=False, exit_kind="early")
        inputs["stages"][r.SEATED_STAGES[-1]] = "未做"
        incomplete = {**complete, key: ["坐直"]}
        self.assertEqual(r.close_seated_example(rows, returns=incomplete, **inputs), "未完整")
        self.assertEqual(r.close_seated_example(rows, returns=complete, **inputs), "待核")
        self.assertEqual(r.close_seated_example(rows, returns=incomplete, **inputs, unstable=True), "停止")

    def test_three_routes_count_floor_visits_separately_from_position_changes(self):
        route = self.report["route"]
        self.assertTrue(route["reviewOnly"])
        self.assertFalse(route["publishable"])
        old, chair, group = (route[k] for k in ("original", "chair", "grouped"))
        self.assertEqual(old["transitions"], dict(down=1, up=1, changes=4, sit=0, rise=0))
        self.assertEqual(old["numberOfOrdersByFloorVisits"], {"1": 36, "2": 72, "3": 12})
        self.assertEqual((old["sideChanges"], old["exits"]), (5, 10))
        self.assertFalse(old["teachFirstTransfer"])
        self.assertEqual(chair["transitions"], dict(down=0, up=0, changes=2, sit=1, rise=1))
        self.assertEqual((chair["originalThree"], chair["externalThree"]), (180, 360))
        self.assertEqual([row["lowerBothSides"] for row in chair["changes"]], [120, 120, 120])
        self.assertEqual(group["transitions"], dict(down=0, up=0, changes=1, sit=1, rise=0))
        self.assertEqual(group["withLaterStand"], chair["transitions"])
        self.assertEqual(group["numberOfOrdersByChanges"], {"1": 12, "3": 72, "5": 36})
        for version in (group, chair):
            self.assertFalse(version["inheritDose"])
            self.assertFalse(version["autoReplace"])
        self.assertFalse(group["approved"])
        self.assertTrue(group["requiresSeparateReview"])
        self.assertEqual(group["exampleHolds"], 300)
        self.assertIsNone(group["entrySeconds"])
        self.assertIsNone(group["fullDuration"])
        self.assertEqual([i["name"] for i in group["items"]],
                         ["扶墙股四头肌", "站姿髋屈肌", "扶墙小腿", "椅坐四字", "椅坐腘绳肌"])
        for item in group["items"]:
            self.assertIn(item["exampleRef"], route["sources"])
        with self.assertRaises(ValueError):
            r.route_counts(("站", "地坐", "椅坐"))
        with self.assertRaises(ValueError):
            r.route_counts(r.GROUPED, "跪")

    def test_adjacent_wall_moves_reduce_object_changes_but_not_all_support_changes(self):
        grouped = self.report["route"]["grouped"]
        base, nearby = grouped["contacts"], grouped["wallTogether"]
        self.assertEqual((base["objectChanges"], nearby["objectChanges"]), (3, 1))
        self.assertEqual((base["surfaceChanges"], nearby["surfaceChanges"]), (3, 2))
        self.assertEqual(nearby["surfaces"], ["墙", "墙", "椅背", "椅座", "椅座"])
        self.assertEqual(nearby["moves"], [base["moves"][i] for i in (0, 2, 1, 3, 4)])
        for candidate in (base, nearby):
            self.assertIsNone(candidate["handChanges"])
            self.assertEqual(candidate["supportChanges"], 3)
            self.assertTrue(candidate["clearApproachRequired"])
            self.assertFalse(candidate["approved"])
            self.assertEqual(candidate["postureChanges"], 1)
        with self.assertRaises(ValueError):
            r.contact_comparison(grouped["items"], [0, 2, 2, 3, 4])

    def test_exit_and_chair_limitations_are_not_optional(self):
        for text, wrong in (
                ("有可靠承托才能卸去前脚的负荷", "直接换膝"),
                ("不硬撑起身", "先起来再求助"),
                ("不必练另一侧", "退出前再做一侧"),
                ("原起身停顿照旧", "直接站起"),
                ("零次上下地面，一次坐下", "只需静坐"),
                ("30 | 2–4 | 120", "30 | 1 | 60"),
                ("三项对照共 360 秒", "三项对照共 180 秒"),
                ("一手扶椅背，另一手扶髋", "两手撑地"),
                ("右脚踝搭左大腿，左脚踩稳", "右脚踝搭左大腿，右脚踩稳"),
                ("另一手不压膝", "另一手压膝"),
                ("先坐直，再解开搭腿", "直接解腿"),
                ("双手轻扶左大腿", "双手压右膝"),
                ("髋关节置换后两种四字均不做", "改为膝下"),
                ("新动作不套原约 2 秒进入", "套原节奏"),
                ("最后坐稳、自然呼吸", "最后必须起立"),
                ("绕到椅前再平稳落座", "就地坐下"),
                ("由单手扶墙变双手扶墙", "支撑不变"),
                ("[Oregon 第 11 页][osuham]", "[Oregon 第 11 页][osuhip]"),
                ("reboot-4-move-muscles.pdf#page=16", "reboot-4-move-muscles.pdf#page=15")):
            self.assertIn(text, self.md)
            with self.subTest(text=text), self.assertRaises(ValueError):
                r.route_proof(self.md.replace(text, wrong), self.report["comparison"])

    def test_floor_switch_and_interruption_guards_apply_before_start(self):
        safe = dict.fromkeys(r.SUPPORTS, True)
        for condition in ("左右都能扶稳换膝", "椅子不挡膝脚且不用移椅", "任一侧能独立安全退出", "在地面也能求助"):
            self.assertIn(condition, safe)
            self.assertEqual(r.review_conditions({**safe, condition: False}, day_normal=True), "不开始")
        for proposed in (None, ["改成三站两坐"], ["站姿髋屈肌"]):
            self.assertEqual(r.review_conditions(safe, day_normal=True, alternatives=proposed), "不开始")
        for clause in ("把腿伸到身前", "双臂承托着慢慢降到侧卧", "靠手肘和手臂承托",
                       "仅限这次教学收尾，不推定身体已恢复"):
            self.reject_teaching_edit(clause, "省略")

    def test_close_requires_actual_sides_and_never_grants_credit(self):
        rows = [(name, side, "已回位并确认") for name, side in r.SIDES]
        complete = {stage: "已完成" for stage in r.TRANSITIONS}
        self.assertEqual((len(rows), len(complete)), (10, 6))
        self.assertEqual(r.close_example(rows, stages=complete, confirmed=True, evidence="matched", exit_kind="finished"),
                         "结构齐全，未核处方")
        self.assertEqual(r.close_example(rows, stages=complete, confirmed=False, evidence="matched", exit_kind="early"), "待核")
        with self.assertRaises(ValueError):
            r.close_example(rows[:-1] + [rows[0]], stages=complete, confirmed=True, evidence="matched", exit_kind="finished")
        with self.assertRaises(ValueError):
            r.close_example([("臀肌 · 仰卧 4 字", "抱左腿", "已回位并确认")],
                            stages=complete, confirmed=True, evidence="matched", exit_kind="finished")

    def test_partial_requires_known_facts_without_whole_lesson_confirmation(self):
        rows = [(name, side, "已回位并确认") for name, side in r.SIDES]
        complete = dict.fromkeys(r.TRANSITIONS, "已完成")

        def check(example, stages, expected):
            # 确认整节与部分实做矛盾时，保留事实，不能自行替本人取消确认。
            self.assertEqual(r.close_example(example, stages=stages, confirmed=True, evidence="matched", exit_kind="early"), "待核")
            self.assertEqual(r.close_example(example, stages=stages, confirmed=False, evidence="matched", exit_kind="early"), expected)

        for stage in complete:
            with self.subTest(missing=stage):
                check(rows, {k: v for k, v in complete.items() if k != stage}, "待核")
            for value in ("部分", "未做", "待核"):
                with self.subTest(stage=stage, value=value):
                    terminal = stage == "结束" and value != "待核"
                    check(rows, {**complete, stage: value}, "未完整" if terminal else "待核")
        for i, row in enumerate(rows):
            others = rows[:i] + rows[i + 1:]
            with self.subTest(missing=row[:2]):
                check(others, complete, "待核")
            for state in ("部分", "未回位", "未做", "待核"):
                with self.subTest(side=row[:2], state=state):
                    # 所有后续步骤乃至整课收尾都报已做，与当侧未回位、未做或缺证冲突。
                    check([*others, (*row[:2], state)], complete, "待核")

    def test_early_exit_keeps_either_side_and_never_creates_another_transfer(self):
        for i, (name, *_) in enumerate(r.CUES):
            stages = {stage: "已完成" if j <= i else "未做" for j, stage in enumerate(r.TRANSITIONS)}
            for side in ("左", "右"):
                for last in ("部分", "未回位", "已回位并确认"):
                    rows = [(m, s, "已回位并确认" if j // 2 < i else
                             last if (m, s) == (name, side) else "未做")
                            for j, (m, s) in enumerate(r.SIDES)]
                    original = copy.deepcopy((rows, stages))
                    with self.subTest(at=name, side=side, last=last):
                        for order in (rows, rows[::-1]):
                            self.assertEqual(r.close_example(order, stages=stages, evidence="matched", exit_kind="early",
                                                             confirmed=False), "未完整")
                        self.assertEqual(r.close_example(rows, stages=stages, evidence="matched", exit_kind="early",
                                                         confirmed=True), "待核")
                        advanced = {**stages, r.TRANSITIONS[i + 1]: "已完成"}
                        self.assertEqual(r.close_example(rows, stages=advanced, evidence="matched", exit_kind="early",
                                                         confirmed=False), "待核")
                        self.assertEqual(original, (rows, stages))

    def test_transfer_cannot_be_skipped_even_if_both_next_sides_are_claimed(self):
        for i, stage in enumerate(r.TRANSITIONS[:-1]):
            rows = [(m, s, "已回位并确认" if j // 2 < i else "未做")
                    for j, (m, s) in enumerate(r.SIDES)]
            stages = {k: "已完成" if j < i else "未做" for j, k in enumerate(r.TRANSITIONS)}
            stages[stage] = "部分"
            args = dict(stages=stages, evidence="matched", exit_kind="early", confirmed=False)
            with self.subTest(at=stage):
                self.assertEqual(r.close_example(rows, **args), "未完整")
                jumped = [(*row[:2], "已回位并确认") if j // 2 == i else row for j, row in enumerate(rows)]
                self.assertEqual(r.close_example(jumped, **args), "待核")
                for signal in ("unstable", "emergency"):
                    self.assertEqual(r.close_example(jumped, **args, **{signal: True}), "停止")
                    self.assertEqual(r.close_example([], stages={}, confirmed=False, **{signal: True}), "停止")

    def test_missing_or_conflicting_evidence_does_not_undo_stop(self):
        rows = [(name, side, "已回位并确认") for name, side in r.SIDES]
        stages = dict.fromkeys(r.TRANSITIONS, "已完成")
        partial = [*rows[:-1], (*r.SIDES[-1], "部分")]
        for evidence in ("missing", "conflict", None):
            for facts, confirmed in ((rows, True), (partial, False), (partial, True)):
                with self.subTest(evidence=evidence, confirmed=confirmed):
                    args = dict(stages=stages, confirmed=confirmed, evidence=evidence, exit_kind="finished")
                    self.assertEqual(r.close_example(facts, **args), "待核")
                    self.assertEqual(r.close_example(facts, **args, stopped=True), "停止")
        self.assertEqual(r.close_example(rows, stages=stages, confirmed=True), "待核")
        self.assertEqual(r.close_example(partial[1:], stages=stages, confirmed=False, evidence="matched", exit_kind="early"), "待核")

    def test_stop_unpracticed_and_incomplete_are_distinct(self):
        none = [(name, side, "未做") for name, side in r.SIDES]
        stages = dict.fromkeys(r.TRANSITIONS, "未做")
        self.assertEqual(r.close_example(none, stages=stages, confirmed=False, evidence="matched", exit_kind="early"), "已开始未实练")
        self.assertEqual(r.close_example(none, stages=stages, confirmed=True, evidence="matched", exit_kind="early"), "待核")
        self.assertEqual(r.close_example(none[:1], stages=stages, confirmed=False, evidence="matched", exit_kind="early"), "待核")
        self.assertEqual(r.close_example([], stages={}, confirmed=False, stopped=True), "停止")

    def test_explicit_exit_and_whole_lesson_confirmation_are_independent(self):
        stages = dict.fromkeys(r.TRANSITIONS, "已完成")
        full = [(name, side, "已回位并确认") for name, side in r.SIDES]
        for exit_kind in (None, "early", "finished", "stop"):
            for confirmed in (False, True):
                kwargs = dict(exit_kind=exit_kind, evidence="matched", confirmed=confirmed)
                normal = "结构齐全，未核处方" if exit_kind == "finished" and confirmed else "待核"
                partial = "未完整" if exit_kind == "early" and not confirmed else "待核"
                for ending, expected in (("已完成", normal), ("部分", partial)):
                    with self.subTest(exit=exit_kind, confirmed=confirmed, ending=ending):
                        result = r.close_example(full, stages={**stages, "结束": ending}, **kwargs)
                        self.assertEqual(result, "停止" if exit_kind == "stop" else expected)
        self.assertEqual(r.close_example(full, stages=stages, confirmed=True, evidence="matched"), "待核")
        self.assertEqual(r.close_example([], stages={}, confirmed=True, exit_kind="stop"), "停止")
