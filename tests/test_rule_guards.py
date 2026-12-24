"""用更改过的内存副本核对规则表。正常输入仍发布原有字段和取值。"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import fallrisk
import plans
import stable


def read_product(name):
    return (build.DIST / (name + ".md")).read_text(encoding="utf-8")


def named(rows, field, value):
    return next(r for r in rows if r[field] == value)


class RuleGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = build.load_products()
        cls.fall = fallrisk.load()
        cls.stable = stable.load(stable._family_codes(cls.products))

    def test_current_rules(self):
        self.assertEqual(fallrisk.check(read_product), [])
        self.assertEqual(stable.check(self.products, read_product), [])
        current = json.loads((build.DIST / "data/rules.json").read_text(encoding="utf-8"))
        for key, value in {**fallrisk.data(), **stable.data(self.products)}.items():
            self.assertEqual(value, current[key])

    def reject_fall(self, state):
        self.assertTrue(fallrisk.check(read_product, state))
        with patch.object(fallrisk, "load", return_value=state), self.assertRaises(build.BuildError):
            fallrisk.data()

    def test_gait_values_and_units(self):
        for test, key, value in [
            ("walk4m", "distance", 5), ("walk4m", "distance", True), ("walk4m", "line", 0),
            ("walk4m", "margin", 4), ("tug", "margin", 4.5), ("tug", "line", 14),
            ("tug", "distance", 4), ("tug", "margin", float("nan")),
        ]:
            with self.subTest(test=test, key=key, value=value):
                state = copy.deepcopy(self.fall)
                named(state["gait"], "id", test)[key] = value
                self.reject_fall(state)
        state = copy.deepcopy(self.fall)
        del named(state["gait"], "id", "walk4m")["distance"]
        self.reject_fall(state)

    def test_parameters_bind_to_their_own_source(self):
        for name, change in [
            ("中风险再查天数", dict(value="365", number=365)),
            ("中风险再查天数", dict(value="6", number=6)),
            ("问卷有效天数", dict(value="90", number=90)),
            ("正式评估合并天数", dict(value="30", number=30)),
            ("高风险随访提醒天数", dict(value="260–369", min=260, max=369)),
            ("高风险随访提醒天数", dict(value="90–30", min=90, max=30)),
            ("高风险随访提醒天数", dict(min=True)),
            ("衰弱条数", dict(value="2")),
            ("生效日期", dict(value="2026-11-31")),
        ]:
            with self.subTest(name=name, change=change):
                state = copy.deepcopy(self.fall)
                named(state["params"], "name", name).update(change)
                self.reject_fall(state)
        for key in ("gait", "params"):
            state = copy.deepcopy(self.fall)
            state[key].append(state[key][0])
            self.reject_fall(state)
            del state[key]
            self.reject_fall(state)

    def reject_stable(self, state):
        self.assertTrue(stable.check(self.products, read_product, state))
        with patch.object(stable, "load", return_value=state), self.assertRaises(build.BuildError):
            stable.data(self.products)

    def test_no_missing_or_conflicting_protection(self):
        for when in ("severeObeseNoDoctor", "hypertensionNoDoctor", "selfCheckFailed", "selfCheckPassed"):
            for change in (None, dict(weeks=[3]), dict(mode="间歇", when="always")):
                with self.subTest(when=when, change=change):
                    state = copy.deepcopy(self.stable)
                    row = named(state["cardio"], "when", when)
                    if change is None:
                        state["cardio"].remove(row)
                    else:
                        row.update(change)
                    self.reject_stable(state)
        for change in (dict(weeks=[1]), dict(weeks=[True, 2, 3, 4]), dict(duration="每次 20 分钟")):
            state = copy.deepcopy(self.stable)
            row = next(c for c in state["cardio"] if c.get("phase") == "稳定" and c["when"] == "hypertensionNoDoctor")
            row.update(change)
            self.reject_stable(state)
        state = copy.deepcopy(self.stable)
        state["cardio"].append(dict(state["cardio"][0], weeks=[3, 4]))
        self.reject_stable(state)

    def test_derived_requires_both_conditions_and_literal_booleans(self):
        for index in (0, 1):
            for change in ("missing", "duplicate", "partial", "inverted", "integer", "wrong"):
                with self.subTest(index=index, change=change):
                    state = copy.deepcopy(self.stable)
                    rows = state["derived"]
                    parts = rows[index]["all"]
                    if change == "missing":
                        rows.pop(index)
                    elif change == "duplicate":
                        rows.append(rows[index])
                    elif change == "partial":
                        parts.pop()
                    elif change == "wrong":
                        parts[0]["name"] = "家里没有别人"
                    else:
                        parts[1]["value"] = True if change == "inverted" else 0
                    self.reject_stable(state)

    def test_unconfirmed_cardio_and_cycle_limits(self):
        conditions = plans.load_conditions(stable._family_codes(self.products))
        for name in ("高血压", "重度肥胖", "有氧问过医生"):
            for value in (not conditions[name]["default"], int(conditions[name]["default"])):
                changed = copy.deepcopy(conditions)
                changed[name].update(default=value, text=not value)
                with self.subTest(name=name, value=value), patch.object(plans, "load_conditions", return_value=changed):
                    self.reject_stable(self.stable)
        for name in ("周期达标训练数", "习惯达标周数"):
            state = copy.deepcopy(self.stable)
            named(state["params"], "name", name).update(value="12", number=12)
            self.reject_stable(state)

    def test_next_cycle_result_and_destination(self):
        for order, change in [
            (0, dict(next={"phase": "稳定"})), (1, dict(next={"phase": "稳定"})),
            (1, dict(order=True)), (2, dict(next={"phase": "起始", "type": "减量"})),
            (3, dict(next={"phase": "稳定"})), (3, dict(next={"phase": "稳定", "hold": 1})),
            (4, dict(result="训练没达标")), (4, dict(when=[{"kind": "habitsMiss"}])),
        ]:
            with self.subTest(order=order, change=change):
                state = copy.deepcopy(self.stable)
                named(state["next"], "order", order).update(change)
                self.reject_stable(state)
        for field in ("order", "when", "next", "result"):
            state = copy.deepcopy(self.stable)
            del state["next"][0][field]
            self.reject_stable(state)
