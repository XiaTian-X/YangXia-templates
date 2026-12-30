"""图源与使用位置对照。模板不签发课程或决定手机、网页是否显示。"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import make_figures
import motion_coverage as cover
from build import BuildError, DIST


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.plans, cls.rules, cls.clips = cover.load()
        cls.motion = cls.rules["motion"]
        cls.specs = cls.rules["readiness"]["byProduct"]
        cls.products = {v["name"]: v for v in cls.manifest["products"]}
        cls.basis = json.loads(cover.BASELINE.read_text(encoding="utf-8"))
        cls.report = cover.audit()

    def test_different_denominators(self):
        self.assertEqual(self.report["summary"], dict(figures=104, references=547, exercises=62,
                         withClips=50, clips=69, automaticLevels=129, manualLevels=8,
                         warmups=458, cooldowns=286, rest=120))
        levels = self.report["levels"]
        self.assertEqual(sum(x["registered"] for x in levels), 117)
        self.assertEqual({x["ladder"] for x in levels if not x["registered"]}, {"split-squat"})
        self.assertEqual(len({(x["family"], x["ladder"], x["level"]) for x in levels}), 129)
        self.assertIn(("a40·home", "split-squat", 3),
                      [(x["family"], x["ladder"], x["level"]) for x in levels])
        self.assertEqual(self.report["hide"], [{"family": "a13·bw", "exercise": "table-row"}])
        self.assertEqual(len(self.report["variants"]), 14)
        self.assertEqual(set(self.report["skip"]), {"a13-jump", "pushup"})

    def test_missing_clip_same_count_and_hidden_variant(self):
        for change in ("lost-registration", "wrong-clip", "missing", "hidden"):
            motion, clips = deepcopy(self.motion), dict(self.clips)
            with self.subTest(change=change), self.assertRaises(BuildError):
                if change == "hidden":
                    motion["hide"].clear()
                    cover.exercise_rows(self.manifest, clips, motion)
                elif change == "missing":
                    clips["squat"] = clips["glute-bridge"]
                    cover.level_rows(self.plans, clips, motion)
                else:
                    row = next(x for x in motion["levels"] if x["clip"] == "squat")
                    if change == "lost-registration":
                        motion["levels"].remove(row)
                    else:
                        row["clip"] = "glute-bridge"
                    cover.level_rows(self.plans, clips, motion)

    def test_independent_guide_positions(self):
        steps = self.report["steps"]
        self.assertEqual(len({(x["product"], x["section"], x["day"], x["position"]) for x in steps}), 864)
        self.assertEqual(Counter(x["product"] for x in steps if x["pilot"]), {cover.HOME: 62})
        for section, day, groups, expanded in (("warmups", False, 56, 458),
                                               ("stretches", False, 56, 474),
                                               ("stretches", True, 12, 204)):
            selected = [x for x in steps if x["section"] == section and (x["day"] == "rest") == day]
            self.assertEqual(len({(x["product"], x["day"]) for x in selected}), groups)
            self.assertEqual(sum(2 if x["perSide"] else 1 for x in selected), expanded)

    def test_rest_and_cooldown_share_only_the_matching_pose(self):
        pilot = [r for r in self.report["steps"] if r["pilot"] and r["section"] == "stretches"]
        rest = [r for r in pilot if r["day"] == "rest"]
        self.assertEqual([r["seconds"] for r in rest], [30] * 9 + [240])
        self.assertEqual(sum(1 + r["perSide"] for r in rest), 17)
        self.assertEqual(rest[-2]["sources"], [("st-home-c", 4)])
        self.assertEqual(rest[-1]["sources"], [("wu-mobility", 1), ("st-home-c", 4)])
        self.assertEqual(self.report["stillCandidates"],
                         {"st-home-c": {"背阔肌": [1, 0], "婴儿式": [4, 0]}})
        self.assertEqual([r["sources"] for r in pilot if r["day"] == "D"],
                         [[("st-home-a", i)] for i in (4, 1, 2)] + [[("st-home-c", 1)], []])
        self.assertEqual(sum(1 + r["perSide"] for r in pilot if r["day"] in "ACD" and r["sources"]), 23)
        for r in pilot:
            if r["day"] != "rest":
                self.assertEqual(r["seconds"], 50 if r["name"] == "收尾深呼吸" else 20)

    def test_audience_and_equipment_do_not_cross(self):
        steps = self.report["steps"]
        def sources(product, day, label):
            row, = [r for r in steps if r["product"] == product and r["day"] == day and r["name"] == label]
            return row["sources"]
        self.assertEqual(sources(cover.HOME, "B", "手腕"), [("st-wrist", 1, 2)])
        self.assertEqual(sources("18-39岁-健身房版", "B", "颈侧"), [("st-neck", 1)])
        self.assertEqual(sources("13-17岁-纯徒手版", "B", "手腕准备"), [("wu-a13-activate", 6, 7)])
        self.assertEqual(sources("65岁以上-椅子辅助版", "all", "扶椅左右移重心"), [("a65-warmup", 5)])
        self.assertEqual(sources(cover.HOME, "D", "关节绕环"), [])
        self.assertEqual(sources(cover.HOME, "A", "世界最伟大的拉伸"), [("wu-greatest", 1, 2)])
        self.assertEqual([r["name"] for r in self.report["warmupNotes"] if r["product"] == cover.HOME],
                         ["侧向摆腿", "空手肩外旋", "徒手 YTW"])
        self.assertEqual([r["name"] for r in steps if r["pilot"] and r["day"] == "C" and "YTW" in r["name"]], [])

    def test_changed_order_notes_timing_side_and_unknown_step(self):
        for change in ("order", "notes", "side", "shared", "unknown", "missing"):
            specs = dict(self.specs)
            target = cover.HOME if change != "unknown" else cover.BW
            specs[target] = deepcopy(specs[target])
            seq = specs[target]["stretches"]["rest"]
            steps = seq["steps"]
            if change == "notes":
                seq["notes"] = []
            elif change == "order":
                steps[1], steps[2] = steps[2], steps[1]
            elif change == "side":
                steps[0]["perSide"] = False
            elif change == "shared":
                steps[-1]["seconds"] = 120
            elif change == "unknown":
                steps[0]["name"] = "未核对项"
            else:
                del specs[target]["stretches"]["rest"]
            with self.subTest(change=change), self.assertRaises(BuildError):
                cover.guide_rows(self.products, self.plans, specs, self.basis["guides"])

    def test_manual_and_alternate_keep_their_own_scope(self):
        cases = self.report["previews"]
        self.assertEqual(Counter(c["move"] for c in cases), {"dead-bug": 30, "shoulder-tap": 12, "ytw": 15})
        self.assertEqual(Counter(c["first"] for c in cases if c["move"] == "dead-bug"),
                         {"rightLeg": 26, "leftLeg": 4})
        self.assertFalse(any(c["product"] == cover.HOME and c["move"] == "shoulder-tap" for c in cases))
        shoulders = self.report["manualLevels"]
        self.assertEqual({(x["family"], x["level"]) for x in shoulders if x["matchesStandard"]},
                         {(fam, 2) for fam in ("a18·bw", "a40·bw", "a13·bw")})
        self.assertFalse(any(x["family"] == "a13·bw" and x["level"] == 3 for x in shoulders))
        for key in cover.PREVIEW:
            self.assertNotIn(key, self.clips)
            plan = deepcopy(self.plans[cover.BW])
            row = next(r for r in plan["rows"] if key in r["moves"])
            if key == "dead-bug":
                row["alternate"]["first"] = "leftLeg"
            elif key == "shoulder-tap":
                row["manualAlternate"] = False
            else:
                row["export"]["ok"] = True
            with self.subTest(key=key), self.assertRaises(BuildError):
                cover.preview_rows(self.products, {cover.BW: plan})

    def test_wrong_panel_removed_or_moved(self):
        svg = (DIST / "img/st-home-c.svg").read_text(encoding="utf-8")
        with self.assertRaises(BuildError):
            cover.source_panels("st-home-c", svg.replace("背阔肌", "婴儿式"))
        # 只改图面坐标也要触发重核，不能靠名字和面板数都相同放过。
        keys = dict(self.basis["figures"])
        keys["st-home-c"] = keys["st-home-a"]
        with self.assertRaisesRegex(BuildError, "st-home-c 图源已变"):
            cover.sources(DIST, self.manifest, keys)


class SupportedStanding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        figures, _ = make_figures.load(["warmup_adult"])
        cls.fn = staticmethod(figures["wu-standing-cat"][1])

    def test_both_hands_and_feet_stay_fixed(self):
        js, _, bench = self.fn.__globals__["standing_cat_frames"]()
        top = max(p[1] for line in bench for p in line)
        corners = [p for line in bench for p in line if p[1] == top]
        self.assertEqual(js[0], js[-1])
        for frame in js:
            for side in ("_r", "_l"):
                for part in ("wr", "ankle", "toe"):
                    self.assertEqual(frame[part + side], js[0][part + side])
                x, y, z = frame["wr" + side]
                self.assertAlmostEqual(y, top)
                for pos, axis in ((x, 0), (z, 2)):
                    self.assertTrue(min(p[axis] for p in corners) < pos < max(p[axis] for p in corners))
                self.assertLess(frame["ankle" + side][1], frame["knee" + side][1])
                self.assertLess(frame["knee" + side][1], frame["hip" + side][1])
        # 同一个上身先塌腰抬头，随后弓背低头，两段均有变化且不解开手部支撑。
        elevation = [j["mid"][1] - (j["chest"][1] + j["pelvis"][1]) / 2 for j in js]
        self.assertLess(elevation[0], 0)
        self.assertGreater(max(elevation), 0)
        self.assertGreater(js[0]["head"][1], js[elevation.index(max(elevation))]["head"][1])

    def test_one_reviewed_context_and_no_other_standing_diagrams(self):
        item = "wu-standing-cat"
        source = (DIST / "img" / (item + ".svg")).read_text(encoding="utf-8")
        self.assertEqual(source, make_figures.render(item, self.fn))
        words = "".join(ET.fromstring(source).itertext())
        self.assertIn("双手扶长凳或桌沿", words)
        self.assertNotIn("穿针", words)
        self.assertNotIn("弓步", words)
        refs = [p.name for p in DIST.glob("*.md") if item in p.read_text(encoding="utf-8")]
        self.assertEqual(refs, [cover.HOME + ".md"])
