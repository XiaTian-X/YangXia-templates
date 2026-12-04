"""运行 python3 -m unittest discover -s tests，使用本仓生成的发布物和临时目录。"""
import contextlib
import copy
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import intake
import make_manual
import verify


def read_json(name):
    return json.loads((build.DIST / name).read_text(encoding="utf-8"))


class Content(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = read_json("manifest.json")
        cls.rules = read_json("data/rules.json")
        cls.plans = read_json("data/plans.json")["products"]

    def test_reduced_pike(self):
        self.assertTrue(self.rules["conditions"]["高血压"]["default"])
        for age in ("18-39", "40-64"):
            plan = self.plans[age + "岁-纯徒手版"]
            rows = [r for r in plan["rows"] if r["day"] == "B+C" and r["order"] == 3]
            for week in range(1, 5):
                current = [r for r in rows if week in r["weeks"]]
                self.assertEqual(len(current), 2)
                self.assertTrue(all(r["condition"]["name"] == "高血压" for r in current))
                by_value = {r["condition"]["value"]: r for r in current}
                self.assertEqual(by_value[False]["moves"], ["pike-pushup"])
                self.assertTrue(by_value[False]["export"]["ok"])
                self.assertEqual(by_value[False]["sets"], 2 if week == 1 else 3)
                self.assertEqual(by_value[True]["moves"], ["pushup"])
                self.assertEqual(by_value[True]["sets"], 1)
                self.assertFalse(by_value[True]["export"]["ok"])
                self.assertIn("多做 1 组俯卧撑", str(by_value[True]["quotes"]))

    def test_step_requires_both(self):
        step = next(a for a in self.rules["stable"]["addOns"] if a["id"] == "step")
        self.assertEqual(step["requires"], {"name": "家里没有别人", "value": False})
        self.assertIn("家人在旁边", step["requiresEachTime"])

    def test_printable_pages(self):
        for suffix in ("", "（稳定期）"):
            text = (build.DIST / f"65岁以上-椅子辅助版{suffix}.md").read_text(encoding="utf-8")
            self.assertIn("即使自查等级是低", text)
            self.assertIn("按可能的最高一级", text)
            if suffix:
                self.assertNotIn("第 4 周结束 | 重测一次坐站", text)
                self.assertIn("前两轮第 4 周留空坐站格", text)
            checkin = text.split("## 九、每周打卡")[1].split("### 月度总结")[0]
            for w in range(1 if suffix else 3, 5):
                page = checkin.split(f"### 第 {w} 周｜")[1].split("### ")[0]
                self.assertIn("8 号两只手扶，9 号不做", page)
                self.assertIn("6 号每侧多站一次", page)
                if suffix:
                    self.assertIn("第 4 周", page)
                    self.assertIn("2 组", page)
                    self.assertNotIn("1 组", page)
                    self.assertIn("每次都要有家人在旁边", page)

    def test_summary(self):
        products = [p for p in self.manifest["products"]
                    if p["phase"] == "稳定" and p["venue"] in ("home", "bw")]
        self.assertEqual(len(products), 5)
        for p in products:
            text = (build.DIST / p["file"]).read_text(encoding="utf-8")
            rows = [line for line in text.splitlines() if " 轮 · 第 " in line]
            self.assertEqual(len(rows), 12)
            self.assertIn("上一周期习惯", " ".join(rows[:4]))
            for i, line in enumerate(rows):
                if i % 4:
                    self.assertIn("YTW 2 组", line)
                if p["age"] != "a13":
                    self.assertIn("划船", line)
                    if i % 4 >= 2:
                        self.assertIn("37.5", line)
                        self.assertIn("医生同意", line)

    def test_digest(self):
        for p in self.manifest["products"]:
            text = (build.DIST / p["file"]).read_text(encoding="utf-8")
            self.assertEqual(p["version"], self.manifest["version"])
            self.assertEqual(p["contentSha256"], build.product_digest(text))
            self.assertEqual(text.count(p["contentSha256"][:16]), 2)
        for data in self.manifest["data"]:
            text = (build.DIST / data["file"]).read_text(encoding="utf-8")
            self.assertEqual(data["contentSha256"], build.data_digest(text))


class BuildRules(unittest.TestCase):
    def test_manual_cover_and_footer_label(self):
        for pending, state in ((True, "未发布，最近发布"), (False, "已发布")):
            with self.subTest(pending=pending), patch.object(build, "PENDING", pending):
                html, label, _ = make_manual.build_html()
                cover = html.split("</section>", 1)[0]
                self.assertEqual(label, f"{state} {build.VERSION}（{build.TODAY}）")
                self.assertIn(label, cover)
                self.assertIn("未经专业审核，不是医学建议，不能替代医生的判断", cover)

    def test_autolink(self):
        self.assertEqual(build.autolink("https://a/（一）.pdf；转载（https://b/c）。"),
                         "<https://a/（一）.pdf>；转载（<https://b/c>）。")
        linked = "[甲](https://a/b) 和 <https://c/d>"
        self.assertEqual(build.autolink(linked), linked)

    def test_verified_only(self):
        params = build.load_params()
        pid = "PA_YOUTH_MVPA"
        product = dict(build.load_products()[0], 相关官方参数=pid)
        for flag in ("", "待核", "✅ 待核", "⚠️", "✅ ⚠️"):
            params[pid]["核实"] = flag
            builder = build.Builder(product, params)
            with self.assertRaises(build.BuildError):
                builder.subst("{{" + pid + "}}")
            with self.assertRaises(build.BuildError):
                builder.basis()
        for flag in ("✅", "☑️", "✅ ☑️", "☑️ ✅"):
            params[pid]["核实"] = flag
            build.Builder(product, params).subst("{{" + pid + "}}")

    def test_screening_contract(self):
        params = build.load_params()
        tables = list(build.md_tables(intake.PATH))
        for mode in ("missing", "duplicate", "wrong_kind"):
            changed = copy.deepcopy(tables)
            rows = next(rows for head, rows in changed if "小节标题" in head)
            senior = next(r for r in rows if r["年龄段"] == "a65")
            if mode == "missing":
                rows.remove(senior)
            elif mode == "duplicate":
                rows.append(senior)
            else:
                senior["类型"] = "任一项"
            with patch.object(intake, "md_tables", return_value=changed):
                with self.assertRaises(build.BuildError):
                    intake.load(params)

    def test_ignore_only_release(self):
        text = "<!-- cover:start -->\n> **版本记录** 已发布 v1.0（2026-10-01）｜原编号 v3.4\n<!-- cover:end -->\n正文日期 2026-10-01\n"
        norm = lambda s: verify.norm("a.md", s.encode(), True)
        self.assertEqual(norm(text), norm(text.replace("2026-10-01", "2026-12-01", 1)))
        self.assertNotEqual(norm(text), norm(text.replace("2026-10-01", "2026-12-01")))
        data = {"version": "v1", "rule": {"version": "v1", "date": "2026-10-01"}}
        norm_json = lambda: verify.norm("data/rules.json", json.dumps(data).encode(), True)
        base = norm_json()
        data["version"] = "v2"
        self.assertEqual(base, norm_json())
        data["rule"]["version"] = "v2"
        self.assertNotEqual(base, norm_json())

    def test_verify_missing_and_changed_data(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            left, right = Path(tmp) / "a", Path(tmp) / "b"
            for folder in (left, right):
                (folder / "data").mkdir(parents=True)
                (folder / "manifest.json").write_text("{}")
                for key in ("plans", "motions", "rules"):
                    (folder / "data" / f"{key}.json").write_text("{}")
            with patch.object(verify, "DIST", left):
                self.assertEqual(verify.main([str(right)]), 0)
                (right / "data/rules.json").write_text('{"changed":true}')
                self.assertEqual(verify.main([str(right)]), 1)
                for f in right.rglob("*.json"):
                    f.unlink()
                self.assertEqual(verify.main([str(right)]), 1)

    def test_env_example_only_exempts_env_name(self):
        hook = runpy.run_path(str(ROOT / ".githooks/pre-commit"))["main"]
        for path, expected in ((".env.example", 0), ("docs/.env.example", 0),
                               (".env.example.local", 1), ("profiles/.env.example", 1),
                               (".secrets/.env.example", 1)):
            def git(cmd, *args):
                return path.encode() + b"\0" if cmd == "diff" else b""

            with self.subTest(path=path), patch.dict(hook.__globals__, git=git, template_checks=lambda _: []):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(hook(), expected)

    def test_private_records(self):
        pattern = runpy.run_path(str(ROOT / ".githooks/pre-commit"))["PRIVATE_RECORD"]
        for kind in ("consents", "day", "activity"):
            blob = json.dumps([{"schema": "yangxia." + kind + "/1"}]).encode()
            self.assertIsNotNone(pattern.search(blob))

    def test_missing_template_entry(self):
        check = runpy.run_path(str(ROOT / ".githooks/pre-commit"))["template_checks"]
        with tempfile.TemporaryDirectory() as tmp:
            for changed, tracked, reject in ((["tpl.py"], False, True),
                                             (["CHANGELOG.md"], True, True),
                                             (["CHANGELOG.md"], False, False)):
                def git(cmd, *args):
                    return tmp.encode() if cmd == "rev-parse" else (b"tpl.py\n" if tracked else b"")

                with self.subTest(changed=changed, tracked=tracked), patch.dict(check.__globals__, git=git):
                    self.assertEqual(bool(check(changed)), reject)

    def test_staged_deletion_runs_template_check(self):
        # 模拟 git 的两种路径清单。删除项没有可读取的暂存内容。
        hook = runpy.run_path(str(ROOT / ".githooks/pre-commit"))["main"]
        seen = []

        def paths(*args):
            self.assertEqual(args[0], "diff")
            return b"" if "--diff-filter=ACMRT" in args else b"dist/data/rules.json\0"

        def check(changed):
            seen.extend(changed)
            return ["缺少规则"]

        with patch.dict(hook.__globals__, git=paths, template_checks=check), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(hook(), 1)
        self.assertEqual(seen, ["dist/data/rules.json"])
