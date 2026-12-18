"""检查预算、分步基线和实测输入的独立失败路径。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
import token_budget as budget
from check_skills import check_routes


class RoutingTests(unittest.TestCase):
    """同一题不同目标可以有不同作用，同一目标不能重复计数。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "routes.json"
        self.data = {"version": 1, "targets": {"D11": "sample"}, "cases": [
            dict(target="D11", stage=stage, scope="范围", prompt="题目" + stage)
            for stage in ("now", "later", "skip")
        ]}

    def check(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        return check_routes(self.path, {"D11": "sample"})

    def test_valid(self):
        self.assertEqual(self.check(), 3)

    def test_version_and_duplicate_fields(self):
        for invalid in (True, 1.0):
            self.data["version"] = invalid
            with self.assertRaisesRegex(ValueError, "版本"):
                self.check()
        self.path.write_text('{"version":1,"version":1}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "字段重复"):
            check_routes(self.path, {})

    def test_unknown_target(self):
        self.data["targets"]["D11"] = "another"
        with self.assertRaisesRegex(ValueError, "基线不符"):
            self.check()

    def test_missing_stage(self):
        self.data["cases"].pop()
        with self.assertRaisesRegex(ValueError, "skip"):
            self.check()

    def test_repeated_prompt(self):
        self.data["cases"][1]["prompt"] = self.data["cases"][0]["prompt"]
        with self.assertRaisesRegex(ValueError, "重复"):
            self.check()

    def test_invalid_case(self):
        for field, value in (("scope", " "), ("stage", "unknown"), ("target", "D10")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.data["cases"][0] = dict(target="D11", stage="now", scope="范围", prompt="题")
                self.data["cases"][0][field] = value
                self.check()


class BudgetTests(unittest.TestCase):
    """直接测试判定逻辑，只有端到端分词测试需要本地公开词表。"""

    def test_thresholds(self):
        for value, warnings, errors in [(95, 0, 0), (105, 0, 0), (106, 1, 0), (110, 1, 0), (111, 0, 1)]:
            report = {"warnings": [], "errors": []}
            delta = budget.compare({"x": 100}, {"x": value}, report)
            self.assertEqual(delta["x"], [100, value])
            self.assertEqual((len(report["warnings"]), len(report["errors"])), (warnings, errors))

    def test_incomparable_metrics(self):
        for before in ({}, {"x": -1}, {"x": True}, {"x": 0}, {"x": "1"}, {"y": 5}):
            with self.assertRaises(ValueError):
                budget.compare(before, {"x": 1}, {})
        with self.assertRaisesRegex(ValueError, "缺少"):
            budget.compare({"entry": 10}, {"entry": 0}, {})

    def test_repeated_inputs_are_counted(self):
        event = dict(kind="entry", text="abc")
        report = budget.trace_metrics([event, event, dict(kind="output", text="defg")], len)
        self.assertEqual((report["total"], report["repeated"], report["entry"]), (10, 3, 6))

    def test_empty_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.md"
            path.write_text("  \n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "为空"):
                budget.required_text(path)

    def test_missing_inputs_and_unbalanced_totals(self):
        pair = [dict(kind="entry", text="a"), dict(kind="reference", text="b")]
        sample = budget.trace_metrics(pair, len)
        for expected in [dict(sample, total=42), dict(sample, repeated=3), dict(sample, events=5)]:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                budget.check_trace("team-business", pair, expected, {})
        with self.assertRaisesRegex(ValueError, "选读章节"):
            budget.check_trace("team-internal", pair, sample, {"small-team-development": HERE.parent / "small-team-development"})

    def test_wrong_output_sample(self):
        for name in ("asset-alpha", "c5-debug"):
            events = [dict(kind="output", text="{}")]
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "样本"):
                budget.check_trace(name, events, budget.trace_metrics(events, len), {})

    def test_unusable_trace(self):
        for events in ([], {}, [dict(kind="host", text="  ")], [dict(kind="cmd", text="x")], [dict(kind="entry", text="")],
                       [dict(kind="output", text="a", path="other")]):
            with self.assertRaises(ValueError):
                budget.trace_metrics(events, len)

    def test_missing_and_invalid_vocabulary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dictionary"
            with self.assertRaisesRegex(ValueError, "缺少"):
                budget.make_counter(path)
            path.write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "指纹"):
                budget.make_counter(path)

    def invoke(self, *args, payload=""):
        proc = subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                               "--root", HERE.parent, *args], input=payload,
                              text=True, capture_output=True, timeout=40)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        return report

    def test_wrong_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "budget.json"
            path.write_text('{"version":2}', encoding="utf-8")
            report = self.invoke("--budget", path)
            self.assertIn("不可比较", report["errors"][-1])

    @unittest.skipUnless(budget.VOCAB.is_file(), "未提供离线词表")
    def test_known_token_counts(self):
        count = budget.make_counter(budget.VOCAB)
        self.assertEqual([count(s) for s in ("", "antidisestablishmentarianism", "2 + 2 = 4",
                                             "お誕生日おめでとう", "hello world")], [0, 6, 7, 8, 2])
        self.assertEqual(count("a" * 8000), 1000)

    @unittest.skipUnless(budget.VOCAB.is_file(), "未提供离线词表")
    def test_cli_repeated_output_is_not_echoed(self):
        raw = "private-input-sentinel"
        payload = json.dumps([{"kind": "output", "text": raw}] * 2)
        report = self.invoke("--trace", "asset-alpha", payload=payload)
        self.assertNotIn(raw, json.dumps(report))
        self.assertTrue(any("repeated" in error for error in report["errors"]))
        self.assertGreater(report["tokens"]["trace"]["repeated"], 0)


if __name__ == "__main__":
    unittest.main()
