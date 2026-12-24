"""练前限制、手册来源和只读校验的回归反例。"""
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
import check
import compat
import make_figures
import readiness
import section_review

DIST = ROOT / "dist"


def document(name):
    return (DIST / (name + ".md")).read_text(encoding="utf-8")


class SafetyContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.plans = compat.current()
        cls.rules = json.loads((DIST / "data/rules.json").read_text(encoding="utf-8"))
        cls.day = cls.rules["readiness"]

    def test_head_and_heat_only_for_teen_plans(self):
        teen_ids = {"hit-head", "head-medical", "hot"}
        self.assertEqual(self.day["counts"]["hot"], self.day["counts"]["lower"])
        for name, spec in self.day["byProduct"].items():
            with self.subTest(product=name):
                q = {x["id"]: x for x in spec["questions"]}
                v = {x["id"]: x for x in spec["variants"]}
                teen = spec["age"] == "a13"
                self.assertEqual(teen_ids.intersection(q), teen_ids if teen else set())
                self.assertEqual("hot" in v, teen)
                self.assertEqual("hot" in spec["schedule"]["guideVariants"], teen)
                if not teen:
                    continue
                for key in ("hit-head", "head-medical"):
                    self.assertEqual(q[key]["outcome"], "今天不练")
                    self.assertFalse(q[key].get("variants") or q[key].get("relax"))
                    self.assertIs(q[key].get("medical", False), key == "head-medical")
                self.assertIn("医生同意", q["head-medical"]["notice"])
                self.assertIn("120", q["head-medical"]["notice"])
                self.assertEqual(q["hot"]["outcome"], "精简版")
                self.assertEqual(q["hot"]["variants"], ["hot"])
                self.assertEqual(v["hot"]["setsLess"], 1)
                self.assertNotIn("levelsDown", v["hot"])
                self.assertIn("每个动作少做一组", "".join(v["hot"]["evidence"]))
                # 若以后出现单组，须先核对退路，不能擅自保留一组或减到零组。
                for row in self.plans["products"][name]["rows"]:
                    self.assertGreater(row["sets"], 1)

    def test_teen_invalid_derivations(self):
        name = "13-17岁-纯徒手版"
        for key, field, wrong in (("hit-head", "结论", "照常"), ("head-medical", "标记", ""),
                                  ("hit-head", "问题", "今天天热吗？"), ("head-medical", "提示", "明天照常。"),
                                  ("hot", "名称", "照常"), ("hot", "问题", "今天撞过头吗？"),
                                  ("hot", "依据", "这天每个动作少做一组／这天每个动作少做一组"),
                                  ("hot", "变体", "lower"), ("hot", "派生参数", '{"setsLess":true}')):
            with self.subTest(key=key, field=field):
                tables = list(build.md_tables(readiness.PATH))
                row, = [r for head, rows in tables if field in head and
                        (field != "依据" or "派生参数" in head) for r in rows if r["编号"] == key]
                row[field] = wrong
                with self.assertRaises(build.BuildError):
                    readiness.product_spec(name, self.plans["products"][name], document(name),
                                           tables, build.load_params(), check.RULES)

    def test_teen_single_set_requires_review(self):
        name = "13-17岁-纯徒手版"
        for wrong in (1, True, None):
            plan = copy.deepcopy(self.plans["products"][name])
            plan["rows"][0]["sets"] = wrong
            with self.subTest(sets=wrong), self.assertRaisesRegex(build.BuildError, "单组"):
                readiness.product_spec(name, plan, document(name), build.md_tables(readiness.PATH),
                                       build.load_params(), check.RULES)

    def test_warmup_alternative_is_available_at_the_move(self):
        for name, spec in self.day["byProduct"].items():
            if spec["age"] not in ("a18", "a40"):
                continue
            for day, guide in spec["warmups"].items():
                with self.subTest(product=name, day=day):
                    step = [s for s in guide["steps"] if s["name"] == "猫牛式"]
                    if day == "D" and spec["venue"] != "gym":
                        self.assertFalse(step)
                        continue
                    self.assertIn("膝盖下面垫一块折起来的垫子", step[0]["text"])
                    self.assertIn("双手扶长凳或桌沿、站着弯腰做", step[0]["text"])

    def test_all_released_screening_items_and_order(self):
        old = {"intake": self.manifest["intake"]}
        self.assertEqual(len(old["intake"]["screening"]), 6)
        for i, original in enumerate(old["intake"]["screening"]):
            with self.subTest(age=original["age"]):
                current = copy.deepcopy(old)
                row = current["intake"]["screening"][i]
                row["items"].append("新增待答题")
                self.assertFalse(compat.check_screening(old, current))
                row["items"].pop()
                a = original.get("legacyCount", 0)
                row["items"][a:a+2] = reversed(row["items"][a:a+2])
                self.assertTrue(compat.check_screening(old, current))
                row["items"] = original["items"][:-1]
                self.assertTrue(compat.check_screening(old, current))
                row.update(items=original["items"], kind="错")
                self.assertTrue(compat.check_screening(old, current))

    def test_version_prefix_in_body_cannot_escape_digests(self):
        spec = build.load_products()[0]
        text = document(spec["文件名"])
        original = build.product_digest(text)
        line = next(s for s in text.splitlines() if s.startswith(build.STAMP))
        for extra in (line, build.STAMP + "改动正文", "<!-- cover:start -->隐藏正文<!-- cover:end -->"):
            with self.subTest(extra=extra):
                body = "# 题目\n\n## 正文\n" + extra + "\n"
                builder = build.Builder(spec, build.load_params())
                with patch.object(builder, "body", return_value=body), self.assertRaises(build.BuildError):
                    builder.build()
        for inserted in (line, build.STAMP + "新增内容"):
            changed = text.replace("<!-- basis:start -->", inserted + "\n<!-- basis:start -->")
            self.assertNotEqual(original, build.product_digest(changed))
            self.assertNotEqual(section_review.split_sections(text), section_review.split_sections(changed))
        self.assertEqual(original, build.product_digest(text.replace(build.release_label(), "已发布 v2026.01.01（2026-01-01）")))

    def test_svg_animation_and_source(self):
        with tempfile.TemporaryDirectory() as d, patch.object(check, "DIST", Path(d)), \
                patch.object(check, "USED_FIGS", set()), patch.object(check, "ERR", []) as errors:
            folder = Path(d) / "img"
            folder.mkdir()
            f = folder / "test.svg"
            clean = '<svg xmlns="http://www.w3.org/2000/svg"><text>呼气<animate attributeName="x"/></text></svg>'
            f.write_text(clean, encoding="utf-8")
            with patch.object(make_figures, "load", return_value=({"test": ("标题", lambda: clean)}, {})):
                check.check_figure_sources()
                check.check_figures("样例", "a13", "![示意](img/test.svg)")
                self.assertFalse(errors)
                f.write_text(clean.replace("呼气", "不做力<tspan>竭</tspan>测试"), encoding="utf-8")
                check.check_figures("样例", "a13", "![示意](img/test.svg)")
                self.assertIn("力竭", errors[-1])
                check.check_figure_sources()
                self.assertIn("示意图源", errors[-1])

    def test_meatball_shopping_and_freezing(self):
        manual = document("三餐菜谱手册")
        recipe = manual.split("### ⑥ 白菜猪肉汆丸子汤", 1)[1].split("### ⑦", 1)[0]
        self.assertIn("Day 3 当天买未冷冻过的肉馅", recipe)
        self.assertIn("猪后腿肉馅 200g · 鸡蛋 1 个", recipe)
        self.assertLess(recipe.index("下锅前先分成两份"), recipe.index("立即分装冷冻"))
        self.assertLess(recipe.index("立即分装冷冻"), recipe.index("挤丸子下锅"))
        self.assertIn("生丸子不用解冻，直接冻着下锅", recipe)
        self.assertIn(build.load_params()["GROUND_PORK_TEMP"]["取值"], recipe)
        self.assertIn("新拌丸子时共 400g，其中 200g 肉馅留到 Day 3 当天买", manual)
        self.assertIn("已有上周的冻丸子时只买 200g 瘦肉，不买肉馅", manual)
        self.assertIn("已有上周的冻丸子时少买 1 个拌馅用的蛋", manual)
        self.assertIn("⑥ 的肉馅不提前买来冷冻", manual)
        self.assertIn("化过的肉不要再冻回去", manual)
        self.assertNotIn("肉馅就可以少买 100g", manual)

    def test_food_and_source_wording(self):
        manual = document("三餐菜谱手册")
        family = document("全家餐饮模板")
        self.assertIn(build.DISCLAIMER, manual.split("\n\n")[1])
        self.assertIn("不能替代注册营养师的判断", manual.split("\n\n")[1])
        self.assertNotIn("按这个算，本手册在范围内", manual)
        self.assertIn("下表只算做菜另放的盐", manual)
        params = build.load_params()
        for text in (family, manual, document("65岁以上-椅子辅助版"), document("65岁以上-椅子辅助版（稳定期）")):
            self.assertIn(params["GROUND_PORK_TEMP"]["取值"], text)
            self.assertIn("食品温度计", text)
            self.assertNotIn("粉红色", text)
        self.assertIn(params["POULTRY_TEMP"]["取值"], family)
        for old in ("晾凉后", "热透到冒热气"):
            self.assertNotIn(old, family)
        for text in (family, manual):
            self.assertIn("从出锅算起", text)
            self.assertIn("夏天或环境炎热时限 1 小时", text)
        self.assertIn("区分官方原句、摘要和本计划的取舍", params["ADDENDUM"]["取值"])
        for row in manual.splitlines():
            if row.startswith(("| **工具**", "| 工具 ")):
                self.assertEqual(row.count("|"), 4)
        for anchor in ("### 带饭", "鸡腿剁块", "### 食品安全（全家版）"):
            paragraph = family.split(anchor, 1)[1].split("\n---", 1)[0].split("\n### ", 1)[0]
            self.assertIn("浅盒", paragraph)
            self.assertIn(params["REHEAT_TEMP"]["取值"], paragraph)
        for text in (family, manual):
            self.assertIn(params["REHEAT_TEMP"]["取值"], text)
        for age in ("18-39", "40-64"):
            booklet = document(age + "岁-超重与肥胖（附册）")
            self.assertNotIn("只摘官方原句", booklet)
            self.assertIn("官方原句、摘要和本计划的取舍", booklet)
        self.assertIn("GOAL_REST_CYCLE", params["GOAL_GATE"]["取值"])
        self.assertIn("OBESE_CUT_GATE", params["GOAL_GATE"]["取值"])
        self.assertIn("第 4 周保持", params["GYM_DB_STEP"]["取值"])
