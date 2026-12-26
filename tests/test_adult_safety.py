"""成人成品逐页核对。稳定期每一轮都可能单独打印。"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import plans


def product(name):
    return (ROOT / "dist" / (name + ".md")).read_text(encoding="utf-8")


def weeks(text):
    _, chapter = plans.find_section(text, "每周打卡")
    return [plans.find_section(chapter, f"第 {i} 周｜")[1] for i in range(1, 5)]


ADULTS = [(f"{age}岁-{venue}版{suffix}", venue, bool(suffix))
          for age in ("18-39", "40-64") for venue in ("健身房", "居家", "纯徒手")
          for suffix in ("", "（稳定期）")]


class AdultSafety(unittest.TestCase):
    def test_emergency_is_immediate_in_print_and_readiness(self):
        specs = json.loads((ROOT / "dist/data/rules.json").read_text(encoding="utf-8"))["readiness"]["byProduct"]
        for name, venue, _ in ADULTS:
            with self.subTest(name=name):
                text = product(name)
                flags = plans.find_section(text, "训练中的红旗信号")[1]
                self.assertIn("当场停止整次训练", flags)
                self.assertIn("突发胸痛、胸闷、胸口压迫感或呼吸困难，在中国大陆立即拨打 120", flags)
                self.assertIn("突然出现一侧手脚发麻无力、说话不清、剧烈头痛", flags)
                self.assertIn("不等症状缓解，不等保存、登录或同步", flags)
                self.assertIn("不要自己走去医院或自行驾车", flags)
                self.assertIn("即使胸痛已缓解，也要到医院就诊", flags)
                self.assertNotIn("几分钟", flags)
                self.assertLess(flags.index("立即拨打 120"), flags.index("对于非急症"))
                self.assertNotRegex(text, r"胸(?:痛|闷|口压迫感)[^。\n]*几分钟")
                for page in [*weeks(text), plans.find_section(text, "练习 3 · 4-7-8 呼吸")[1],
                             plans.find_section(text, "5. 生病了还练不练")[1], specs[name]["recovery"]]:
                    self.assertIn("突发胸痛、胸闷或呼吸困难，立即拨打 120", page)
                qs = {q["id"]: q for q in specs[name]["questions"]}
                for key in ("illChest", "chest"):
                    q = qs[key]
                    self.assertEqual((q["outcome"], q["symptom"], q["medical"]), ("今天不练", "chest", True))
                    self.assertIn("在中国大陆立即拨打 120", q["notice"])
                    self.assertIn("不等保存、登录或同步，不自行驾车", q["notice"])
                    self.assertNotIn("几分钟", q["notice"])
                    self.assertTrue(any("立即拨打 120" in quote and quote in flags for quote in q["evidence"]))
                self.assertIn("恢复前还要核对病后条件", qs["illChest"]["notice"])
                self.assertEqual(qs["illChest"]["recovery"], "adult")
                if venue == "纯徒手":
                    self.assertIn("喘不上气、头晕**：当场停止整次训练", text)
                    self.assertNotIn("立刻换成慢步踏步", text)
                if venue == "健身房":
                    self.assertIn("胸口不适就停止整次训练", text)
                    self.assertNotIn("胸口压着难受", text)
        figure = (ROOT / "dist/img/gym-cs-row.svg").read_text(encoding="utf-8")
        self.assertIn("胸口不适停练。突发胸痛、胸闷、胸口压迫感或呼吸困难，立即拨打 120", figure)
        self.assertNotIn("胸口压着难受", figure)

    def test_food_guide_and_diet_agree(self):
        for name in [p[0] for p in ADULTS] + ["18-39岁-超重与肥胖（附册）", "40-64岁-超重与肥胖（附册）"]:
            with self.subTest(name=name):
                text = product(name)
                guide = plans.find_section(text, "附：官方食养指南")[1]
                self.assertIn("有高血压的，饮食按医生或注册营养师的方案执行", guide)
                self.assertIn("有骨质疏松的，想对照官方指南时先问医生", guide)
                self.assertNotIn("饮食照常", text)
                if "附册" not in name:
                    diet = plans.find_section(text, "饮食框架")[1]
                    self.assertRegex(diet, r"这套吃法不适用于谁.*高血压.*按医生或注册营养师的方案执行")
                    self.assertIn("有医生或营养师的方案按他们的安排", plans.find_section(text, "热量账")[1])
                if "稳定期" in name:
                    goals = plans.find_section(text, "目标：保持、减脂、增肌")[1]
                    self.assertRegex(goals, r"安全筛查第 3 项.*减脂、增肌只做有氧和训练这一半.*吃照医生的意见")
                    self.assertRegex(goals, r"有高血压.*或者没确认的.*没问之前，有氧照保持的量")
        family = plans.find_section(product("全家餐饮模板"), "这些家庭成员，先问医生或营养师")[1]
        self.assertRegex(family, r"有医生开的饮食要求.*高血压.*按医生的建议来")

    def test_wall_sit_and_both_row_fallbacks(self):
        for name, venue, _ in ADULTS:
            if venue != "纯徒手":
                continue
            with self.subTest(name=name):
                text = product(name)
                for page in (plans.find_section(text, "开始前的一次性准备")[1], weeks(text)[-1]):
                    self.assertIn("有高血压或没确认的，靠墙静蹲测试最多 30 秒", page)
                    self.assertIn("姿势快保持不住", page)
                rows = [line for line in text.splitlines() if "毛巾自阻划船多做一组" in line]
                self.assertEqual(len(rows), 2)
                for row in rows:
                    self.assertIn("有高血压或没确认的，不做毛巾自阻划船", row)
                    self.assertIn("确认没有高血压", row)

    def test_each_week_keeps_safety_and_progression_conditions(self):
        for name, venue, stable in ADULTS:
            for i, page in enumerate(weeks(product(name)), 1):
                with self.subTest(name=name, week=i):
                    self.assertIn("哮喘、慢性呼吸系统疾病、心血管疾病或高血压的，不做屏息练习", page)
                    self.assertIn("吸 4 秒、呼 6 秒，不屏息", page)
                    if stable:
                        self.assertIn("上一周期习惯没达标，本周期第 1 轮不升级", page)
                        self.assertIn("下一轮先有一整周没有不适", page)
                    if venue != "健身房":
                        if stable and i <= 2:
                            self.assertNotIn("太轻升一级", page)
                            self.assertNotIn("起始难度级", page)
                            self.assertIn("直接进入稳定期的第 1 轮、断了四周以上回来后的头两周", page)
                        continue
                    if stable or i >= 3:
                        self.assertIn("有高血压或没确认的，未获医生同意前保持每次 15 分钟，坡度不再往上加", page)
                        self.assertNotIn("有氧加到每次 20 分钟", page)
                    if stable:
                        self.assertIn("稳定期每个动作 3 组", page)
                        self.assertIn("双进阶", page)
                        self.assertIn("未达标不加重", page)
                        self.assertNotRegex(page, "比第 2 周加一档|加到 3 组|3 组 × 10 次，加重|6 下以上就加一档")
                    elif i == 3:
                        self.assertIn("比第 2 周加一档", page)

    def test_gym_setting_checker_rejects_wrong_phase_and_missing_limits(self):
        for suffix, replacements in (
            ("", [("2 组 × 12 次", "3 组 × 12 次")]),
            ("（稳定期）", [("稳定期每个动作 3 组", "每个动作 2 组 × 12 次"),
                       ("双进阶", "按周加重"), ("有高血压或没确认的，未获医生同意前", ""),
                       ("| 本周设定 |", "| 旧设定 |")]),
        ):
            name = "40-64岁-健身房版" + suffix
            text = product(name)
            self.assertEqual(plans.check_checkin(text, name), [])
            page = weeks(text)[0]
            for old, new in replacements:
                with self.subTest(name=name, old=old):
                    self.assertIn(old, page)
                    edited = text.replace(page, page.replace(old, new, 1))
                    self.assertTrue(plans.check_checkin(edited, name))

    def test_rescheduling_text_matches_published_adjacency(self):
        specs = json.loads((ROOT / "dist/data/rules.json").read_text(encoding="utf-8"))["readiness"]["byProduct"]
        for name, venue, _ in ADULTS:
            with self.subTest(name=name):
                spec = specs[name]
                self.assertEqual(spec["schedule"]["adjacent"], [["A", "B"]])
                move = spec["moveDay"]
                self.assertIn("跨周也要看", move)
                self.assertIn("其他组合至少隔一天", move)
                if venue != "健身房":
                    self.assertIn("只有“腿臀训练”后接“胸肩与核心”可以连着两天练", move)
                    self.assertIn("“全身循环”就不能挪到周日", move)
                    self.assertNotIn("改在周三补", move)

    def test_gym_reduced_schedule_on_each_printed_page(self):
        products = json.loads((ROOT / "dist/data/plans.json").read_text(encoding="utf-8"))["products"]
        for name, venue, stable in ADULTS:
            if venue != "健身房":
                continue
            text = product(name)
            for week, page in enumerate(weeks(text), 1):
                with self.subTest(name=name, week=week):
                    self.assertIn("提踵、平板支撑、死虫式、面拉、农夫行走", page)
                    if stable:
                        self.assertNotIn("减量段", page)
                        continue
                    order = products[name]["segments"]["减量"]["daysByWeek"][str(week)]
                    self.assertIn("减量段本周只按 " + "、".join(order) + " 的顺序练", page)
                    self.assertIn("重练沿用这个顺序", page)
                    self.assertIn("标准段 4 次，减量段 3 次", page)
                    self.assertIn("只看三餐、散步、睡觉、冥想", page)
                    self.assertIn("考核 4 项，做到 3 项算达标", page)
                    self.assertIn("标准段 ___/4　减量段 ___/3", page)
            monthly = plans.find_section(text, "月度总结")[1]
            self.assertEqual("减量段 ___/12" in monthly, not stable)

    def test_breathing_stop_and_home_warmup(self):
        for name, venue, _ in ADULTS:
            with self.subTest(name=name):
                text = product(name)
                bedtime = plans.find_section(text, "练习 3 · 4-7-8 呼吸")[1]
                self.assertIn("心慌、头晕或胸闷，就停下来正常呼吸", bedtime)
                self.assertNotIn("4-4-6", bedtime)
                for week, page in enumerate(weeks(text), 1):
                    self.assertIn("心慌、头晕或胸闷就停下来", page)
                    if venue != "健身房":
                        self.assertIn("常规动作", page)
                        self.assertIn("划船、循环和其他例外照第五、七章", page)
                    if venue == "居家" and week <= 2:
                        minutes = 15 if week == 1 else 20
                        row, = [s for s in page.splitlines() if s.startswith("| 单车 |")]
                        self.assertIn(f"稳态 {minutes} 分钟", row.replace("**", ""))
                        self.assertIn("含前 5 分钟低阻力热身，之后中等阻力", row)
