"""模板版本记录和新发版预检。只用合成记录与临时目录，不改项目和标签。"""
import contextlib
from datetime import date, datetime, timezone
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import build
import check
import compat
import template_release as release
import tpl

LEGACY = """## v1.0.0 · 2026-11-24
## v3.4 · 2026-11-18
## v3.3 · 2026-11-18
"""
TODAY = date(2028, 2, 29)
NEW = "## v2028.02.29 · 2028-02-29\n"
LIST_TAGS = ("tag", "--list", "--format=%(refname:strip=2)", "v*")
DESCRIBE = ("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", "--exclude", "*-*")
PREVIOUS = "## v2026.12.13 · 2026-12-13\n"


class ReleaseNotes(unittest.TestCase):
    def test_history_and_development(self):
        previous = "# 更新记录\n\n这是旧版说明。\n" + LEGACY
        history, pending = release.parse(previous, TODAY)
        self.assertFalse(pending)
        self.assertEqual(history, [("v1.0.0", "2026-11-24"), ("v3.4", "2026-11-18"), ("v3.3", "2026-11-18")])
        example = ("## 未发布\n### 1. 修正\n### v2.0 兼容性\n示例：`## v1.2`\n"
                   "````md\n## 未发布\n```\n## v1.1\n````\n~~~\n## v0\n~~~\n")
        self.assertEqual(release.parse(example + LEGACY, TODAY), (history, True))
        dates = [("v2028.02.29", "2028-02-29"), ("v2026.12.13", "2026-12-13")]
        for prefix, pending in [("", False), (example, True)]:
            self.assertEqual(release.parse(prefix + NEW + PREVIOUS + LEGACY, TODAY),
                             (dates + history, pending))

    def test_bad_title_never_falls_through_to_old_version(self):
        for title in [
            "## v1.1.0 · 2027-01-01", "## v2027.01.02 · 2027-01-01",
            "## v2027.02.29 · 2027-02-29", "## v2027.13.01 · 2027-13-01",
            "## v2027.1.01 · 2027-01-01", "## v2027.01.01 · 2027-1-1",
            "## v2027.01.01-rc.1 · 2027-01-01", "## v２０２７.０１.０１ · 2027-01-01",
            "## v2027.01.01", "## 2027.01.01 · 2027-01-01", "##v2027.01.01 · 2027-01-01",
            "＃＃ v2027.01.01 · 2027-01-01", "### v2027.01.01",
            "    ## v2027.01.01 · 2027-01-01", "2027.01.01 · 2027-01-01",
            "v2027.01.01·2027-01-01", "### v2027.01.01 · 2027-01-01", "## v2026.12.12 · 2026-12-12",
            "## v2028.03.01 · 2028-03-01", "## 未发版",
        ]:
            with self.subTest(title=title), self.assertRaisesRegex(release.ReleaseError, "CHANGELOG.md:2"):
                release.parse("## 未发布\n" + title + "\n" + LEGACY, TODAY)

    def test_boundary_and_order(self):
        for notes in ["", "## 未发布\n", NEW, NEW + NEW + LEGACY, PREVIOUS + NEW + LEGACY,
                      LEGACY + NEW, LEGACY + LEGACY, LEGACY.replace("2026-11-24", "2026-11-23"),
                      "## 未发布\n## 未发布\n" + LEGACY, NEW + "## 未发布\n" + LEGACY]:
            with self.subTest(notes=notes), self.assertRaises(release.ReleaseError):
                release.parse(notes, TODAY)

    def test_beijing_midnight(self):
        for hour, expected in [(15, date(2028, 2, 28)), (16, TODAY)]:
            instant = datetime(2028, 2, 28, hour, tzinfo=timezone.utc)
            with patch.object(release, "datetime") as clock:
                clock.now.side_effect = instant.astimezone
                self.assertEqual(release.beijing_today(), expected)

    def test_bad_record_blocks_commands_before_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copy(ROOT / "tpl.py", root)
            shutil.copytree(ROOT / "tools", root / "tools")
            (root / "CHANGELOG.md").write_text("## v1.1.0 · 2027-01-01\n" + LEGACY, encoding="utf-8")
            for args in [["build"], ["build", "18-39岁-健身房版"], ["all"], ["check"], ["check", "--new-release"]]:
                with self.subTest(args=args):
                    result = subprocess.run([sys.executable, "-B", "tpl.py", *args], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("[错误] CHANGELOG.md:1", result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertFalse((root / "dist").exists())


class Preflight(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = self.root / "CHANGELOG.md"
        self.log.write_text(NEW + LEGACY, encoding="utf-8")
        self.git = {
            ("rev-parse", "--show-toplevel"): str(self.root) + "\n",
            ("rev-parse", "--is-shallow-repository"): "false\n",
            LIST_TAGS: "v1.0.0\nv3.4\nv2028.02.29-rc.1\n",
            DESCRIBE: "v1.0.0\n",
            ("show", "refs/tags/v1.0.0:CHANGELOG.md"): LEGACY,
        }
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.clock = stack.enter_context(patch.object(release, "beijing_today", return_value=TODAY))
        stack.enter_context(patch.object(compat, "ROOT", self.root))
        stack.enter_context(patch.object(compat, "_git", side_effect=lambda *args: self.git[args]))
        stack.enter_context(patch.multiple(build, VERSION="v2028.02.29", TODAY="2028-02-29", PENDING=False))
        self.check = stack.enter_context(patch.object(check, "main", return_value=0))

    def test_new_release_is_explicit(self):
        self.assertEqual(tpl.main(["check", "--new-relase"]), 2)
        self.assertEqual(tpl.main(["all", "--new-release"]), 2)
        self.check.assert_not_called()
        self.assertEqual(tpl.main(["check", "--new-release"]), 0)
        self.check.assert_called_once_with(require_baseline=True)

    def test_ordinary_check_allows_old_rebuild_but_preflight_requires_today(self):
        self.clock.return_value = date(2028, 3, 1)
        self.assertEqual(tpl.main(["check"]), 0)
        self.assertNotEqual(tpl.main(["check", "--new-release"]), 0)
        self.check.assert_called_once_with()

    def test_pending_and_last_legacy_are_not_new_releases(self):
        for prefix in ["", "## 未发布\n"]:
            self.log.write_text(prefix + LEGACY, encoding="utf-8")
            with patch.multiple(build, VERSION="v1.0.0", TODAY="2026-11-24", PENDING=bool(prefix)):
                self.assertNotEqual(tpl.main(["check", "--new-release"]), 0)
        self.check.assert_not_called()

    def test_following_release_uses_date_tag_as_baseline(self):
        self.log.write_text(NEW + PREVIOUS + LEGACY, encoding="utf-8")
        self.assertEqual(tpl.main(["check", "--new-release"]), 1)  # 有记录但还查不到对应标签
        self.git[LIST_TAGS] += "v2026.12.13\n"
        self.git[DESCRIBE] = "v2026.12.13\n"
        self.git["show", "refs/tags/v2026.12.13:CHANGELOG.md"] = PREVIOUS + LEGACY
        self.assertEqual(tpl.main(["check", "--new-release"]), 0)

    def test_invalid_history_or_occupied_tag(self):
        for args, response in [
            (("rev-parse", "--show-toplevel"), str(self.root.parent)),
            (("rev-parse", "--is-shallow-repository"), "true\n"),
            (LIST_TAGS, None),
            (LIST_TAGS, "v1.0.0\nv2026.12.13\n"),
            (LIST_TAGS, "v2028.02.29\n"),
            (DESCRIBE, None),
            (("show", "refs/tags/v1.0.0:CHANGELOG.md"), LEGACY.replace("v3.4", "v3.5")),
        ]:
            with self.subTest(args=args, response=response), patch.dict(self.git, {args: response}):
                self.assertEqual(tpl.main(["check", "--new-release"]), 1)
        self.check.assert_not_called()

    def test_missing_previous_artifact_can_only_be_skipped_in_ordinary_checks(self):
        for missing in ["dist/manifest.json", "dist/data/plans.json"]:
            files = {("show", "refs/tags/v1.0.0:" + p): "{}" for p in ["dist/manifest.json", "dist/data/plans.json"]}
            files["show", "refs/tags/v1.0.0:" + missing] = None
            with self.subTest(missing=missing), patch.dict(self.git, files), \
                    patch.dict(os.environ, {compat.REQUIRE_ENV: ""}), \
                    patch.object(check, "ERR", []), patch.object(check, "INFO", []), \
                    patch.object(compat, "current", return_value=({}, {})), \
                    patch.object(compat, "check_units", return_value=[]):
                check.check_move_library()
                self.assertFalse(check.ERR)
                check.check_move_library(require_baseline=True)
                self.assertIn("缺少上一发布版基线", check.ERR[0])

    def test_recheck_rejects_modified_changelog(self):
        def reopen(*, require_baseline):
            self.log.write_text("## 未发布\n" + NEW + LEGACY, encoding="utf-8")
            return 0

        self.check.side_effect = reopen
        self.assertEqual(tpl.main(["check", "--new-release"]), 1)
        self.assertIn("检查期间发布记录已变更", self.out.getvalue())

    def test_check_failure_or_crossing_midnight_must_not_pass(self):
        self.check.return_value = 1
        self.assertEqual(tpl.main(["check", "--new-release"]), 1)

        def cross_midnight(*, require_baseline):
            self.clock.return_value = date(2028, 3, 1)
            return 0

        self.check.side_effect = cross_midnight
        self.assertEqual(tpl.main(["check", "--new-release"]), 1)
        self.assertNotIn("预检通过", self.out.getvalue())
