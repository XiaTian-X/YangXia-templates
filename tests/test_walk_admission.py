"""时段碰撞、外部样表与现行居家训练周的反例。仅使用发布物和合成输入。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import walk_admission as study


class WalkAdmission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plan, cls.spec = study.source()
        cls.report = study.report()
        cls.times = cls.report["times"]

    def test_external_first_week_cannot_follow_the_yangxia_week_number(self):
        self.assertEqual(self.report["date"], "2026-11-04")
        self.assertEqual(self.report["exampleMinutes"], (5, 5, 5))
        self.assertEqual(self.report["reference"],
                         "https://howdyhealth.tamu.edu/wp-content/uploads/2023/07/12-week-walking-plan-for-beginners.pdf")
        weeks = self.report["weekCases"]
        self.assertEqual(weeks["original"]["days"], ["A", "B", None, "C", None, "D", None])
        self.assertEqual(weeks["original"]["gaps"], [])
        trial = weeks["wednesday"]
        self.assertEqual(trial["gaps"], [["B", study.WALK], [study.WALK, "C"]])
        self.assertEqual((trial["count"], trial["wholeReferenceMinutes"], trial["briskReferenceMinutes"]),
                         (1, 15, 5))
        full = weeks["externalFirstWeek"]
        self.assertEqual((full["count"], full["wholeReferenceMinutes"], full["briskReferenceMinutes"]),
                         (3, 45, 15))
        self.assertEqual(full["days"], ["A", "B", study.WALK, "C", study.WALK, "D", study.WALK])
        self.assertEqual(full["gaps"], trial["gaps"] +
                         [["C", study.WALK], [study.WALK, "D"], ["D", study.WALK]])
        self.assertTrue(full["nextMondayUnknown"])

    def test_open_clock_space_does_not_establish_availability(self):
        self.assertEqual((self.report["firstWindowStart"], self.report["lastWindowEnd"]),
                         ("2026-10-29", "2026-11-10"))
        for label, start, end, spare in (
                ("晨间锚定后至早餐", "06:28", "06:40", -3),
                ("借训练日到家点至晚餐", "18:15", "18:30", 0),
                ("借训练日开始点至晚餐", "18:20", "18:30", -5),
                ("早班训练时段对照", "17:10", "18:00", 35),
                ("下午一般建议至晚餐", "16:00", "18:30", 135),
                ("原晚间散步后至恢复", "19:30", "20:00", 15),
                ("晚间原走满半小时再比", "19:40", "20:00", 5),
                ("恢复窗口后至收屏", "20:20", "21:00", 25)):
            with self.subTest(case=label):
                row = self.times[label]
                self.assertEqual((row["start"], row["end"], row["margin"]), (start, end, spare))
                self.assertEqual(row["clockOnly"], spare >= 0)
                self.assertIs(row["fitsWithOverhead"], None if spare >= 0 else False)
        self.assertIsNone(self.report["actualAvailableWindow"])
        self.assertIsNone(self.report["observedExit"])
        self.assertIsNone(self.report["actualLoad"])
        self.assertFalse(self.report["publishable"])

    def test_rest_day_notes_are_not_timetable_rows(self):
        dinner = "| 18:30 | 晚餐 |"
        note = "\n> 晚餐后散步照旧，20:00–20:20 只留给原恢复。"
        self.assertIn(dinner, self.text)
        with_note = self.text.replace(dinner, dinner + note)
        self.assertEqual(study.timetable(with_note, self.spec)["dinner"], study.minute("18:30"))
        for rows in ("", dinner + "\n| 18:40 | 晚餐 |"):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                study.timetable(with_note.replace(dinner, rows), self.spec)

    def test_existing_walk_and_low_intensity_window_remain_reserved(self):
        for label, role in (("原午间整段", "午餐后散步"), ("原晚间散步", "晚餐后散步"),
                            ("原恢复窗口", "低强度恢复窗口")):
            row = self.times[label]
            self.assertGreaterEqual(row["margin"], 0)
            self.assertEqual(row["overlaps"], [role])
            self.assertFalse(row["clockOnly"])
            self.assertFalse(row["fitsWithOverhead"])
        # 已排午间整体后移仍按原时段保护，不能以成品示例的结束点推断该活动已结束。
        time = study.timetable(self.text, self.spec)
        time["noon"] = study.minute("12:40")
        row = study.compare_times(time)["原午间整段"]
        self.assertEqual((row["start"], row["end"], row["clockOnly"]), ("12:40", "12:55", False))

    def test_time_comparisons_keep_one_minute_overlap_and_missing_cost_distinct(self):
        # 整分合成边界，不为实际路线设最低转换时间。
        a = study.minute("18:15")
        b = study.minute("18:30")
        self.assertIsNone(study.interval(a, b)["fitsWithOverhead"])
        self.assertFalse(study.interval(a, b, overhead=1)["fitsWithOverhead"])
        self.assertTrue(study.interval(a-1, b, overhead=1)["fitsWithOverhead"])
        self.assertTrue(study.interval(a, b, occupied=[("晚餐", b, b+1)])["clockOnly"])
        self.assertFalse(study.interval(a, b, occupied=iter([("原事件", b-1, b+1)]))["clockOnly"])
        for bad in (True, -1, "0"):
            with self.assertRaises(ValueError):
                study.interval(a, b, overhead=bad)
        for start, end in ((b, a), (a, a), (a, 1441), (None, b)):
            with self.assertRaises(ValueError):
                study.interval(start, end)

    def test_stale_scope_or_cardio_is_not_a_new_walking_course(self):
        for field in ("catalog", "week", "replaceBike", "omitWarmup", "adjacency"):
            plan, spec = deepcopy(self.plan), deepcopy(self.spec)
            if field == "catalog":
                plan["lessonCatalog"]["walk"] = {"title": "步行"}
            elif field == "week":
                spec["schedule"]["standard"][1] = 3
            elif field == "replaceBike":
                for row in plan["rows"]:
                    if row.get("cardio"):
                        row["moves"] = ["快走"]
            elif field == "omitWarmup":
                spec["warmups"]["C"]["steps"] = []
            else:
                spec["schedule"]["adjacent"].append(["B", study.WALK])
            with self.subTest(field=field), self.assertRaises(ValueError):
                study.week_cases(plan, spec)

    def test_activity_rules_and_aggregates_cannot_be_borrowed(self):
        for before, after in (("只做低强度", "随意提速"), ("晨间 3 分钟", "晨间另定"),
                              ("至少 4 天做到午餐、晚餐后两次散步", "步行课可抵散步"),
                              ("能正常说话、不喘，比逛街稍快", "按有氧课算")):
            with self.subTest(before=before), self.assertRaises(ValueError):
                study.timetable(self.text.replace(before, after), self.spec)
        bad = deepcopy(self.spec)
        bad["schedule"]["exclusiveGroups"] = []
        with self.assertRaises(ValueError):
            study.timetable(self.text, bad)

    def test_mismatched_dist_never_returns_a_window(self):
        raw = Path.read_text
        for filename in (study.PRODUCT + ".md", "plans.json", "rules.json"):
            def changed(path, *args, **kwargs):
                text = raw(path, *args, **kwargs)
                if path.name != filename:
                    return text
                if filename.endswith(".md"):
                    return text.replace("18:30", "18:45")
                return json.dumps({**json.loads(text), "changed": True})
            with self.subTest(filename=filename), patch.object(Path, "read_text", changed), self.assertRaises(ValueError):
                study.report()


if __name__ == "__main__":
    unittest.main()
