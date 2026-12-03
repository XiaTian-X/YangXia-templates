"""规则发布、旧题和逐章失效的独立反例。审核样例只写到临时目录。"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import external_moves
import intake
import readiness
import redlines
import section_review as review


def read(file):
    return (ROOT / "dist" / file).read_text(encoding="utf-8")


def product(name):
    return read(name + ".md")


M = json.loads(read("manifest.json"))
FORM = M["intake"]
PLANS = json.loads(read("data/plans.json"))["products"]
RULES = json.loads(read("data/rules.json"))
READY = RULES["readiness"]
SPECS = READY["byProduct"]
BW = "18-39岁-纯徒手版"
GYM = "40-64岁-健身房版"
TEEN = "13-17岁-纯徒手版"
OLDER = "65岁以上-椅子辅助版"


class Adaptation(unittest.TestCase):
    def test_screening_appends_and_rejects_old_question_swap(self):
        for s in FORM["screening"]:
            before = dict(a06=9, a13=9, a18=8, a40=8).get(s["age"])
            self.assertEqual(s.get("legacyCount"), before)
            if before:
                self.assertEqual(len(s["items"]), 12)
        for stage in FORM["stages"]:
            if stage.get("age") in ("a06", "a13"):
                self.assertIn("更早", stage["bedtimeNote"])
                self.assertEqual("住校" in stage["bedtimeNote"], stage["age"] == "a13")
        old = intake.extract_items

        def changed(text, heading):
            items = old(text, heading)
            return items[1:2] + items[:1] + items[2:]

        with patch.object(intake, "extract_items", changed), self.assertRaisesRegex(build.BuildError, "旧题"):
            intake.with_screening_items(copy.deepcopy(FORM), product)

    def test_coverage_and_safety(self):
        self.assertEqual(set(SPECS), set(PLANS))
        self.assertEqual(len(SPECS), 16)
        for name, spec in SPECS.items():
            text = product(name)
            for x in [spec, *spec["questions"], *spec["variants"], *spec["relax"]]:
                self.assertTrue(x["evidence"] and all(q in text for q in x["evidence"]))
            qs = {q["id"]: q for q in spec["questions"]}
            for key, symptom in dict(calf="pain", pain="pain", dizzy="dizzy", chest="chest").items():
                self.assertEqual(qs[key]["symptom"], symptom)
                self.assertEqual(qs[key]["outcome"], "今天不练")
            self.assertEqual(qs["ill"]["outcome"], "生病停练")
            self.assertEqual(qs["ill"]["recovery"], spec["recoveryRule"]["kind"])
            self.assertNotIn("fall", qs)
            if spec["age"] == "a65":
                self.assertEqual(spec["moveRule"], "none")
                self.assertFalse(spec["relax"] or spec["variants"])
                self.assertEqual(spec["recoveryRule"], dict(kind="senior", doctor=True, restartWeek=1))
                self.assertNotIn("symptom", qs["sleep"])
                self.assertTrue({"sleep", "pressure", "glucose"} <= qs.keys())
            else:
                self.assertNotIn("symptom", qs["postIll"])
                self.assertTrue(spec["recoveryRule"]["firstHalf"])

    def test_stop_collects_independent_obligations(self):
        for spec in SPECS.values():
            q = {x["id"]: x for x in spec["questions"]}
            for key in ("calf", "chest", "painMedical", "dizzyMedical", "otherMedical"):
                self.assertIs(q[key]["medical"], True)
                self.assertEqual(q[key]["outcome"], "今天不练")
            self.assertNotIn("symptom", q["otherMedical"])
            if spec["age"] == "a65":
                self.assertEqual(q["ill"]["recovery"], "senior")
                self.assertTrue(q["ill"]["medical"])
                for key in ("glucose", "glucoseSymptoms", "glucoseDizzy", "glucoseChest", "glucoseSpeech"):
                    self.assertIn("胰岛素", q[key]["text"])
                    self.assertEqual(q[key]["outcome"], "今天不练")
                self.assertIn("还没吃饭", q["glucose"]["text"])
                self.assertNotIn("吃糖", q["glucose"]["notice"])
                for key in ("glucose", "glucoseSymptoms", "glucoseSpeech"):
                    self.assertNotIn("symptom", q[key])
                self.assertEqual(q["glucoseDizzy"]["symptom"], "dizzy")
                self.assertEqual(q["glucoseChest"]["symptom"], "chest")
                self.assertTrue(q["glucoseSpeech"]["medical"])
                self.assertIn("120", q["glucoseSpeech"]["notice"])
            else:
                expected = "teen" if spec["age"] == "a13" else "adult"
                for key in ("postIll", "illChest"):
                    self.assertTrue(q[key]["medical"])
                    self.assertEqual(q[key]["recovery"], expected)
                self.assertEqual(q["illChest"]["symptom"], "chest")
                if expected == "adult":
                    self.assertIn("咳嗽到胸口发闷", q["illChest"]["text"])
                self.assertNotIn("胸口发闷", q["ill"]["text"])

    def test_reject_missing_parallel_obligation(self):
        for flags in ("chest adult", "adult medical", "chest medical", "chest teen medical", "chest adult medical pain"):
            tables = build.md_tables(readiness.PATH)
            row = next(r for r in tables[0][1] if r["范围"] == "成人" and r["编号"] == "illChest")
            row["标记"] = flags
            with self.subTest(flags=flags), self.assertRaises(build.BuildError):
                readiness.product_spec(BW, PLANS[BW], product(BW), tables, build.load_params(), redlines.load())

    def test_lookup_keeps_later_levels_and_step_limits(self):
        def find(name, key):
            selected = [m for m in RULES["externalMoves"] if m.get("moveId") == key and name in m["products"]]
            self.assertEqual(len(selected), 1)
            m = selected[0]
            loc = next(x for x in m["locations"] if x["product"] == name)
            self.assertIn(loc["requirement"], m["reason"])
            return m, loc

        for suffix in ("", "（稳定期）"):
            for age, earliest in (("18-39", 2), ("40-64", 3)):
                for venue in ("居家", "纯徒手"):
                    name = age + "岁-" + venue + "版" + suffix
                    _, bss = find(name, "bss")
                    self.assertEqual((bss["day"], bss["order"], bss["level"], bss["minRound"]), ("A", 2, 3, earliest))
                    _, stool = find(name, "split-squat-stool")
                    self.assertEqual(stool.get("minRound"), None if earliest == 2 else 2)
            step, loc = find(OLDER + suffix, "a65-10-step")
            self.assertIn("上下台阶", step["aliases"])
            self.assertEqual((loc["order"], loc["kind"]), (10, "addOn" if suffix else "optional"))
            self.assertIn(loc["requiresEachTime"], step["reason"])
            self.assertIn("膝盖疼、没有扶手也不做", step["reason"])
            if suffix:
                self.assertIn("医生须同意加这一项", loc["requirement"])
                self.assertIn("每轮最多加一项", loc["requirement"])

    def test_school_and_alternatives(self):
        teen = SPECS[TEEN]
        self.assertIn("不做 A 日", teen["school"]["beforeTest"])
        self.assertIn("不要连着两天", teen["school"]["highSchool"])
        self.assertEqual(teen["recoveryRule"]["waitDaysAfterEnergyAndAppetiteReturn"], 2)
        versions = {v["id"]: v for v in teen["variants"]}
        self.assertEqual(versions["pe"]["moves"], ["squat", "split-squat"])
        self.assertEqual(versions["short"]["take"], 3)
        self.assertEqual(versions["lower"]["setsLess"], 1)
        self.assertEqual(SPECS[BW]["recoveryRule"]["waitHoursAfterFever"], 48)
        self.assertFalse(SPECS[GYM]["variants"])
        self.assertIn("周末集中", SPECS[GYM]["moveDay"])
        self.assertNotIn("late", [q["id"] for q in SPECS[GYM]["questions"]])
        for name, spec in SPECS.items():
            for v in spec["variants"]:
                if v["id"] == "grip":
                    self.assertIn("纯徒手", name)
                    self.assertEqual((v["day"], v["order"], v["move"], v["reps"]), ("D", 3, "superman", 15))
                    self.assertEqual(v["breathing"], "呼气，抬起约 1 秒 → 吸气，放下约 1 秒。")
                    self.assertTrue(any(v["breathing"] in line for line in v["evidence"]))
        self.assertFalse(READY["counts"]["minimum-squat"]["advance"])
        self.assertTrue(READY["counts"]["short"]["advance"])
        for key in ("minimum-squat", "short"):
            self.assertTrue(READY["counts"][key]["training"])
            self.assertTrue(READY["counts"][key]["breaksGap"])
            self.assertFalse(READY["counts"][key]["increase"])
        self.assertFalse(any(READY["counts"]["activity"].values()))
        self.assertTrue(all(not r["export"]["ok"] for r in PLANS[BW]["rows"] if r["day"] == "B+C"))

    def test_reject_rule_damage(self):
        for name, mode in [(OLDER, "missing"), (OLDER, "redline"), (TEEN, "quote"), (TEEN, "wrong"), (TEEN, "dose"),
                           (TEEN, "timer"), (BW, "allow"), (BW, "grip")]:
            with self.subTest(mode=mode), self.assertRaises(build.BuildError):
                tables = build.md_tables(readiness.PATH)
                questions, variants, relax = [t[1] for t in tables[:3]]
                plan = copy.deepcopy(PLANS[name])
                if mode == "missing":
                    questions.remove(next(q for q in questions if q["编号"] == "pressure"))
                elif mode == "redline":
                    questions[0]["提示"] = "闭眼"
                elif mode == "quote":
                    questions[0]["依据"] = "这行不在成品里"
                elif mode == "wrong":
                    questions[0]["依据"] = "考试周练 2 次"
                elif mode == "dose":
                    variants[-1]["派生参数"] = '{"levelsDown":0,"setsLess":1}'
                elif mode == "timer":
                    relax[-1]["秒"] = "1"
                elif mode == "allow":
                    questions[0]["结论"] = "照常"
                else:
                    next(r for r in plan["rows"] if r["day"] == "D" and r["block"] == "circuit"
                         and r["order"] == 3)["breathing"] = "换成别的节奏"
                readiness.product_spec(name, plan, product(name), tables, build.load_params(), redlines.load())

    def test_lookup_rejects_wrong_product_or_status(self):
        import exercises
        for field, value in [("原文定位", "不存在的说明"), ("家族", "a65·chair"), ("状态", "已入库")]:
            with self.subTest(field=field):
                tables = build.md_tables(external_moves.PATH)
                tables[0][1][0][field] = value
                with patch.object(external_moves, "md_tables", return_value=tables), self.assertRaises(build.BuildError):
                    external_moves.data(PLANS, exercises.load(), product)

    def test_lookup_never_creates_a_prescription(self):
        moves = RULES["externalMoves"]
        self.assertFalse(any("hint" in m for m in moves))
        bar = next(m for m in moves if m["name"] == "单杠")
        self.assertEqual(bar["status"], "候选")
        self.assertIn("引体向上", bar["aliases"])
        self.assertIn(BW, bar["products"])
        self.assertNotIn(TEEN, bar["products"])
        self.assertNotIn("moveId", bar)
        self.assertTrue(any(x["name"] == "鸟狗式" and x["status"] == "候选" for x in moves))
        self.assertTrue(any(x["status"] == "不收" and OLDER in x["products"] for x in moves))
        for x in moves:
            if x["status"] == "已入库":
                self.assertIn(x["moveId"], {m["id"] for m in M["exercises"]})
                for pos in x["locations"]:
                    self.assertIn((pos["day"], pos["order"]), external_moves.rows_for(PLANS[pos["product"]], x["moveId"]))


class Chapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = next(x for x in build.load_products() if x["文件名"] == BW)
        cls.body = build.Builder(cls.p, build.load_params()).build()
        cls.clips = json.loads(read("data/motions.json"))["clips"]
        cls.chapters = next(x["sections"] for x in M["products"] if x["name"] == BW)

    def sections(self, **options):
        args = dict(product=self.p, text=self.body, intake=FORM, plans=PLANS, rules=RULES,
                    clips=self.clips, approvals={})
        args.update(options)
        return review.sections(**args)

    def test_no_approval_preserves_declaration_and_release_is_independent(self):
        sections = self.sections()
        plain, _ = review.cover(self.body, self.p["审核"], sections)
        self.assertEqual(plain, self.body)
        self.assertIn(build.DECLARATION, plain)
        self.assertEqual(sections, self.sections(text=self.body.replace(build.STAMP, build.STAMP + "改版")))
        self.assertEqual(sections, [{k: v for k, v in x.items() if k != "review"} for x in self.chapters])
        self.assertTrue(any(x["title"] == "附：依据版本" for x in sections))

    def test_matching_partial_review_then_body_change(self):
        first, second = self.sections()[1:3]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "核对.md")
            # 虚构审核仅进临时文件，绝不放进 content 或 dist。
            header = "| " + " | ".join(review.HEAD) + " |\n|" + "---|" * len(review.HEAD) + "\n"

            def row(s, verified="是", scope="本章", status="已核对定稿", role="运动医学医师"):
                return (f"| {BW} | {s['title']} | {s['contentSha256']} | {role} | {verified} | "
                        f"{scope} | 2000-01-01 | {status} |\n")

            path.write_text(header + row(first) + row(second), encoding="utf-8")
            approvals = review.records(path)
            with patch.object(review, "PATH", path):
                out = build.expected_outputs()
            manifest = json.loads(out["manifest.json"])
            entry = next(x for x in manifest["products"] if x["name"] == BW)
            self.assertIn(entry["review"], out[entry["file"]])
            self.assertIn(first["title"], entry["review"])
            self.assertEqual(entry["contentSha256"], build.product_digest(out[entry["file"]]))
            self.assertEqual(sum("review" in x for x in entry["sections"]), 2)
            self.assertTrue(all("review" not in x for p in manifest["products"] if p["name"] != BW
                                for x in p["sections"]))
            sections = self.sections(approvals=approvals)
            rendered, label = review.cover(self.body, self.p["审核"], sections)
            self.assertIn(first["title"], label)
            self.assertIn(second["title"], label)
            self.assertIn(build.product_digest(rendered)[:16], rendered)
            self.assertIn(build.DECLARATION, rendered)
            self.assertEqual(sections, self.sections(text=rendered, approvals=approvals))
            changed = self.body.replace("## " + first["title"] + "\n", "## " + first["title"] + "\n\n改动。\n")
            after = self.sections(text=changed, approvals=approvals)
            self.assertNotIn("review", after[1])
            self.assertIn("review", after[2])
            for args in (dict(verified="否"), dict(scope="未确认"), dict(status="待处理"), dict(status="撤回")):
                path.write_text(header + row(first, **args), encoding="utf-8")
                self.assertNotIn("review", self.sections(approvals=review.records(path))[1])
            path.write_text(header + row(first, role="私人身份"), encoding="utf-8")
            with self.assertRaises(build.BuildError):
                review.records(path)

    def test_figure_and_machine_rule_dependencies(self):
        text = "# 示例\n## 甲\n![图](img/test.svg)\n## 乙\n无图\n"
        with tempfile.TemporaryDirectory() as d:
            image = Path(d, "test.svg")
            image.write_text("<svg/>", encoding="utf-8")
            a = self.sections(text=text, image_dir=Path(d))
            image.write_text("<svg>改图</svg>", encoding="utf-8")
            b = self.sections(text=text, image_dir=Path(d))
            self.assertNotEqual(a[1], b[1])
            self.assertEqual(a[2], b[2])
        changed = copy.deepcopy(RULES)
        changed["readiness"]["byProduct"][TEEN]["questions"][0]["notice"] += "改"
        self.assertEqual(self.sections(), self.sections(rules=changed))
        changed["readiness"]["byProduct"][BW]["questions"][0]["notice"] += "改"
        a, b = self.sections(), self.sections(rules=changed)
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(a[-1], b[-1])
