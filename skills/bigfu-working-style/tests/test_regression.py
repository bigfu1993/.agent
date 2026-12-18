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

    def test_combined_inputs(self):
        sources = {folder.name: folder for folder in HERE.parent.iterdir() if folder.is_dir()}
        for name, length in (("team-async", 6), ("team-migration", 8), ("web-state", 10), ("resume-team", 5),
                             ("team-batch", 8), ("team-history", 9)):
            events = budget.reading_events(name, sources)
            self.assertEqual(len(events), length, name)
            expected = budget.trace_metrics(events, len)
            self.assertEqual(expected["repeated"], 0)
            budget.check_trace(name, events, expected, sources)
            for changed in (events[:-1] + [events[0]], events[:-1], events + [events[0]]):
                with self.assertRaises(ValueError):
                    budget.check_trace(name, changed, expected, sources)

    def test_session_uses_deltas_and_last_complete_turn(self):
        from io import StringIO
        def event(kind, **fields):
            source = "response_item" if kind.endswith("_output") else "event_msg"
            return json.dumps(dict(type=source, payload=dict(type=kind, **fields))) + "\n"

        def totals(n, cached, out):
            return event("token_count", info={"total_token_usage": dict(
                input_tokens=n, cached_input_tokens=cached, output_tokens=out)})

        base = totals(100, 40, 10)
        start = event("task_started", turn_id="a")
        end = event("task_complete", turn_id="a")
        outputs = event("function_call_output", output="abc") + event(
            "custom_tool_call_output", output=[{"text": "abc"}, {"text": "ok"}, {"type": "image"}])
        log = base + start + outputs + totals(190, 55, 12) * 2 + end
        log += event("task_started", turn_id="b") + totals(245, 75, 17)
        last = budget.session_metrics(StringIO(log), "last", len)
        self.assertEqual(last, dict(input=90, cached=15, uncached=75, output=2, complete=True,
                                    calls=2, text_estimate=8, repeated_estimate=3, uncounted=1,
                                    largest=[(2, 5), (1, 3)]))
        active = budget.session_metrics(StringIO(log), "current", len)
        self.assertEqual((active["input"], active["calls"], active["complete"]), (55, 0, False))
        for bad in (start + totals(5, 1, 1) + end, log + totals(75, 20, 5),
                    base + start + end, base + start + totals(105, 55, 11) + end,
                    log + end, base + start + totals(120, 50, 12) + event("turn_aborted")):
            with self.assertRaises(ValueError):
                budget.session_metrics(StringIO(bad), "last", len)

    def test_session_rejects_invalid_counters_and_input(self):
        for value in (None, {}, {"total_token_usage": dict(input_tokens=True,
                      cached_input_tokens=0, output_tokens=1)}):
            with self.assertRaises(ValueError):
                budget.usage_totals(value)
        for raw in ('{"secret":"sentinel"', '["sentinel"]', '{"type":"event_msg"}',
                    '{"type":"sentinel","type":"sentinel"}'):
            with self.assertRaises(ValueError) as err:
                budget.session_metrics([raw], "last", len)
            self.assertNotIn("sentinel", str(err.exception))

    @unittest.skipUnless(budget.VOCAB.is_file(), "未提供离线词表")
    def test_session_does_not_echo_invalid_logs(self):
        report = self.invoke("--summary", "--session", "last", payload='{"source":"hidden-sentinel"')
        self.assertNotIn("hidden-sentinel", json.dumps(report))
        self.assertIn("JSON", report["errors"][-1])

    def test_summary_keeps_failures(self):
        from check_skills import summarize
        for where in ("errors", "warnings"):
            value = {"warnings": [], "errors": [], "tokens": {"delta": {"x": [50, 80]}, "metrics": 1}}
            value[where].append("x 需复查")
            before = json.dumps(value)
            summarize(value)
            self.assertEqual(before, json.dumps(value))

    def test_summary_hides_only_clean_deltas(self):
        from check_skills import summarize
        value = {"errors": [], "warnings": [], "tokens": {"delta": {"x": [100, 99]}, "metrics": 1,
                 "trace": {"events": 3, "repeated": 6}, "trace_delta": {"x": [12, 13]}}}
        summarize(value)
        self.assertEqual(value["tokens"], {"changed": 1, "metrics": 1, "trace": {"events": 3, "repeated": 6},
                                          "trace_changed": 1})

    @unittest.skipUnless(budget.VOCAB.is_file(), "未提供离线词表")
    def test_session_cli_success_hides_text_and_uses_latest_snapshots(self):
        def event(kind, **payload):
            return {"type": "event_msg", "payload": dict(type=kind, **payload)}

        def snapshot(n):
            return event("token_count", info={"total_token_usage": dict(
                input_tokens=5*n, cached_input_tokens=3*n, output_tokens=n)})

        records = [snapshot(8), event("task_started", turn_id="never-reveal"),
                   {"type": "response_item", "payload": dict(type="function_call_output",
                                                             output="never-reveal")},
                   snapshot(11), snapshot(11), event("task_complete", turn_id="never-reveal")]
        proc = subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                               "--root", HERE.parent, "--session", "last", "--summary"],
                              input="\n".join(map(json.dumps, records)), text=True,
                              capture_output=True, timeout=40)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("never-reveal", proc.stderr + proc.stdout)
        sample = json.loads(proc.stdout)["tokens"]["session"]
        self.assertEqual((sample["input"], sample["uncached"], sample["calls"]), (15, 6, 1))

    def test_wrong_phase_order(self):
        sources = {folder.name: folder for folder in HERE.parent.iterdir() if folder.is_dir()}
        items = budget.reading_events("web-state", sources)
        counts = budget.trace_metrics(items, len)
        items[6], items[8] = items[8], items[6]
        with self.assertRaisesRegex(ValueError, "顺序"):
            budget.check_trace("web-state", items, counts, sources)

    def test_heading_selection_requires_unique_nonempty_body(self):
        for text in ("## 甲\n\n", "## 甲\n片段\n## 甲\n重复", "## 乙\n内容"):
            with self.assertRaises(ValueError):
                budget.section(text, "## 甲")
        self.assertEqual(budget.section("## 甲\n内容\n### 子节\n内容\n## 乙\n内容", "## 甲"),
                         "## 甲\n内容\n### 子节\n内容\n")

    def test_missing_or_empty_selected_prefix(self):
        for text in ("## 甲\n正文", "## 甲\n### 乙\n正文", "## 甲\n正文\n### 乙\n### 乙\n"):
            with self.assertRaisesRegex(ValueError, "分界标题"):
                budget.section(text, "## 甲", "### 乙")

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
