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
from check_skills import check_routes, compare_blind


class BlindScoreTests(unittest.TestCase):
    """只测试盲评分的配对与汇总，语义由独立评审裁定。"""

    def setUp(self):
        self.rules = {"H1": ["must", "insight", "delivery"], "H2": ["must"]}
        def answer(bits, errors=0):
            return {"checks": bits, "assumptions": errors, "questions": 1}
        self.grades = {"H2": {"a": answer([1]), "b": answer([0])},
                       "H1": {"a": answer([1, 0, 1], 1), "b": answer([1, 1, 1])}}

    def test_strict_cli_blocks_loss_even_at_equal_total(self):
        for pair in self.grades.values():
            for item in pair.values():
                item.update(avoidable=0, missed=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rubric.json"
            path.write_text(json.dumps(self.rules))
            cmd = [sys.executable, "-B", HERE / "scripts/check_skills.py", "--root",
                   HERE.parent, "--blind-scores", path, "--strict-quality"]
            def check(expected):
                p = subprocess.run(cmd, input=json.dumps(self.grades), encoding="utf-8",
                                   capture_output=True, timeout=10)
                self.assertEqual(p.returncode, 0 if expected else 1, p.stderr)
                self.assertIs(json.loads(p.stdout)["quality_ok"], expected)
            check(False)
            self.grades["H2"]["b"]["checks"] = [1]
            check(True)
            self.grades["H1"]["b"]["checks"] = [1, 1, 0]
            check(False)
            self.grades["H1"]["b"]["checks"] = [1, 1, 1]
            for field in ("assumptions", "missed"):
                self.grades["H1"]["b"][field] = 1
                check(False)
                self.grades["H1"]["b"][field] = 0

    def test_strict_requires_independent_classification_and_catches_shared_miss(self):
        with self.assertRaises(ValueError):
            compare_blind(self.rules, self.grades, strict=True)
        for pair in self.grades.values():
            for item in pair.values():
                item.update(avoidable=0, missed=0)
        self.grades["H2"]["a"]["checks"] = [0]
        result = compare_blind(self.rules, self.grades, strict=True)
        self.assertFalse(result["quality_ok"])
        self.assertEqual(result["review"]["must_missed"], ["H2.1"])
        self.assertEqual(result["review"]["shared_missed"], ["H2.1"])
        self.grades["H1"]["b"]["checks"][1] = 0
        result = compare_blind(self.rules, self.grades, strict=True)
        self.assertCountEqual(result["review"]["shared_missed"], ["H2.1", "H1.2"])
        for value in (-1, False, None, 1.5):
            self.grades["H1"]["b"]["missed"] = value
            with self.assertRaises(ValueError):
                compare_blind(self.rules, self.grades, strict=True)

    def test_counts_by_dimension_and_regressions_are_not_hidden(self):
        result = compare_blind(self.rules, self.grades)
        self.assertEqual(result["cases"], 2)
        self.assertEqual(result["possible"], {"must": 2, "insight": 1, "delivery": 1})
        self.assertEqual(result["a"]["must"], 2)
        self.assertEqual(result["a"]["assumptions"], 1)
        self.assertEqual(result["b"]["insight"], 1)
        self.assertEqual(result["b"]["questions"], 2)
        self.assertEqual(result["a_only"], ["H2.1"])
        self.assertEqual(result["b_only"], ["H1.2"])

    def test_review_reports_shared_misses_and_displaced_errors(self):
        result = compare_blind(self.rules, self.grades)
        self.assertNotIn("avoidable", result["b"])
        self.assertEqual(result["review"]["must_missed"], ["H2.1"])
        self.grades["H2"]["a"]["checks"] = [0]
        self.grades["H2"]["b"]["assumptions"] = 1
        self.grades["H1"]["b"]["checks"] = [1, 1, 0]
        result = compare_blind(self.rules, self.grades)
        self.assertEqual(result["a_only"], ["H1.3"])
        self.assertEqual(result["review"]["must_missed"], ["H2.1"])
        self.assertEqual(result["review"]["assumptions_added"], ["H2"])

    def test_only_independently_classified_questions_count_as_avoidable(self):
        for pair in self.grades.values():
            for item in pair.values():
                item["avoidable"] = 0
        self.grades["H1"]["b"].update(questions=4)
        self.grades["H2"]["b"]["avoidable"] = 1
        result = compare_blind(self.rules, self.grades)
        self.assertEqual(result["b"]["questions"], 5)
        self.assertEqual(result["b"]["avoidable"], 1)
        self.assertEqual(result["review"]["avoidable_added"], ["H2"])
        for bad in (True, -1, 2, 0.5, None):
            self.grades["H2"]["b"]["avoidable"] = bad
            with self.assertRaises(ValueError):
                compare_blind(self.rules, self.grades)
        del self.grades["H2"]["b"]["avoidable"]
        with self.assertRaises(ValueError):
            compare_blind(self.rules, self.grades)

    def test_incomplete_or_unpaired_answer_is_rejected(self):
        for sample in ({}, {"H1": self.grades["H1"]}, {**self.grades, "H3": {}}):
            with self.assertRaises(ValueError):
                compare_blind(self.rules, sample)
        for wrong in ([], [1, 1], [0, 0, 2], [1, 0, False], [1, 1, 0, 1], "111"):
            self.grades["H1"]["a"]["checks"] = wrong
            with self.assertRaises(ValueError):
                compare_blind(self.rules, self.grades)
        del self.grades["H1"]["a"]
        with self.assertRaises(ValueError):
            compare_blind(self.rules, self.grades)

    def test_invalid_fields_never_become_zeroes(self):
        for field, value in (("assumptions", -1), ("questions", True), ("detail", "private")):
            item = self.grades["H1"]["a"]
            previous = dict(item)
            item[field] = value
            with self.assertRaises(ValueError):
                compare_blind(self.rules, self.grades)
            self.grades["H1"]["a"] = previous
        for labels in ([], ["unknown"], [{}]):
            with self.assertRaises(ValueError):
                compare_blind({**self.rules, "H2": labels}, self.grades)

    def test_cli_rejects_duplicate_fields_and_does_not_echo_grades(self):
        with tempfile.TemporaryDirectory() as d:
            rubric = Path(d) / "rubric.json"
            rubric.write_text(json.dumps(self.rules))
            cmd = [sys.executable, "-B", HERE / "scripts/check_skills.py",
                   "--root", HERE.parent, "--blind-scores", rubric]
            passed = subprocess.run(cmd, encoding="utf-8", input=json.dumps(self.grades),
                                    capture_output=True, timeout=10)
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertEqual(json.loads(passed.stdout)["cases"], 2)
            for bad in ('{"private":1,"private":2}', '{"private":', '[]'):
                p = subprocess.run(cmd, encoding="utf-8", input=bad, capture_output=True, timeout=10)
                self.assertNotEqual(p.returncode, 0)
                self.assertFalse(p.stdout)
                self.assertNotIn("private", p.stderr)
            p = subprocess.run([*cmd, "--tokens"], encoding="utf-8", input=json.dumps(self.grades),
                               capture_output=True, timeout=10)
            self.assertNotEqual(p.returncode, 0)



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


class SessionTests(unittest.TestCase):
    """逐次计量与按轮比较只使用合成计数，不依赖词表或真实会话。"""

    @staticmethod
    def event(kind, **kwargs):
        return json.dumps(dict(type="event_msg", payload=dict(type=kind, **kwargs)))

    @staticmethod
    def usage(n):
        return dict(input_tokens=n * 10, cached_input_tokens=n * 9, output_tokens=n)

    def record(self, turn, rid, n, total):
        return json.dumps(dict(type="token_usage_record", payload=dict(
            turn_id=turn, response_id=rid, usage=self.usage(n),
            turn_token_usage=self.usage(total))))

    def sample(self, key, n):
        return [self.event("task_started", turn_id=key), self.record(key, "x", n, n),
                self.event("task_complete", turn_id=key)]

    def test_compaction_and_unchanged_snapshot(self):
        tick = self.event("token_count", info={"total_token_usage": self.usage(8)})
        log = [tick, self.event("task_started", turn_id="a"), self.record("a", "x", 3, 3),
               '{"type":"compacted"}', tick, self.record("a", "y", 1, 4),
               self.event("task_complete", turn_id="a")]
        result = budget.session_metrics(log, "last", len)
        self.assertEqual((result["input"], result["uncached"], result["output"],
                          result["requests"], result["compactions"]), (40, 4, 4, 2, 1))
        with self.assertRaises(ValueError):
            budget.session_metrics([log[i] for i in (0, 1, 3, 4, 6)], "last", len)

    def test_each_request_counts_including_cached_input_across_compaction(self):
        log = [self.event("task_started", turn_id="a"), self.record("a", "x", 5, 5),
               self.record("a", "y", 7, 12), '{"type":"compacted"}',
               self.record("a", "z", 1, 13), self.event("task_complete", turn_id="a")]
        result = budget.session_metrics(log, "last", len)
        self.assertEqual(result["total"], 143)
        self.assertEqual(result["mean_input"], 43.33)
        self.assertEqual((result["peak_input"], result["peak_request"]), (70, 2))
        self.assertEqual(result["segments"], [
            dict(requests=2, first=50, last=70, input=120, output=12),
            dict(requests=1, first=10, last=10, input=10, output=1)])
        summary = budget.compare_completed(log + self.sample("b", 2), [2, 1], len, True)
        self.assertNotIn("segments", summary["turns"][0])
        self.assertEqual(summary["delta"]["total"], -121)
        self.assertEqual(summary["turns"][0]["mean_input"], 43.33)

    def test_no_imaginary_requests_for_empty_compactions_or_old_snapshots(self):
        log = self.sample("b", 2)
        log.insert(1, '{"type":"compacted"}')
        log.insert(1, '{"type":"compacted"}')
        log.insert(-1, '{"type":"compacted"}')
        item = budget.session_metrics(log, "last", len)
        self.assertEqual(item["compactions"], 3)
        self.assertEqual(len(item["segments"]), 1)
        self.assertEqual(item["peak_request"], 1)
        tick = lambda n: self.event("token_count", info=dict(total_token_usage=self.usage(n)))
        old = [tick(2), log[0], tick(4), log[-1]]
        item = budget.session_metrics(old, "last", len)
        self.assertEqual(item["total"], 22)
        self.assertNotIn("mean_input", item)

    def test_incremental_read_only_skips_matching_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp) / "small-team-development/references"
            refs.mkdir(parents=True)
            doc = refs / "engineering.md"
            def select(*labels):
                return subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                    "--root", tmp, *labels], capture_output=True, encoding="utf-8", timeout=10)
            doc.write_text("## 1. A\nfirst\n\n## 2. B\nsecond\n")
            first = select("--sections", "1", "--seen")
            self.assertEqual(first.returncode, 0, first.stderr)
            receipt = first.stdout.splitlines()[0].split()
            self.assertEqual(receipt[0], "--seen")
            second = select("--sections", "1", "2", *receipt)
            self.assertEqual(second.returncode, 0)
            self.assertNotIn("first", second.stdout)
            self.assertIn("second", second.stdout)
            both = second.stdout.splitlines()[0].split()
            same = select("--sections", "2", "1", *both)
            self.assertEqual(len(same.stdout.splitlines()), 1)
            doc.write_text("## 1. A\nrevised\n\n## 2. B\nsecond\n")
            revised = select("--sections", "1", "2", *both)
            self.assertIn("revised", revised.stdout)
            self.assertNotIn("second", revised.stdout)
            self.assertIn("second", select("--sections", "2").stdout)
            for args in [("--seen",), ("--sections", "1", "--seen", "invalid"),
                         ("--sections", "1", "3", *both)]:
                result = select(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)


    def test_selected_completed_only(self):
        log = self.sample("a", 10) + self.sample("b", 99)
        log += self.sample("aborted", 77)[:-1] + [self.event("turn_aborted")]
        log += self.sample("c", 6) + self.sample("live", 100)[:-1]
        result = budget.compare_completed(log, [3, 1], len, summary=True)
        self.assertEqual([row["input"] for row in result["turns"]], [100, 60])
        self.assertEqual(result["delta"]["uncached"], -4)
        self.assertEqual(result["delta"]["total"], -44)
        self.assertNotIn("largest", result["turns"][0])
        self.assertEqual(budget.session_metrics(log, "last", len)["input"], 60)
        self.assertEqual(budget.session_metrics(log, "current", len)["input"], 1000)

    def test_invalid_selection(self):
        for offsets in ([], [1], [1, 2], [2, 2], [2, 0], [3, 1]):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                budget.compare_completed(self.sample("a", 2) + self.sample("b", 3), offsets, len)

    def test_no_duplicate_missing_or_cross_turn_records(self):
        a = self.sample("private", 10)
        for record in (self.record("private", "x", 3, 13), self.record("private", "y", 3, 14),
                       self.record("other", "y", 3, 13), self.record("private", "", 3, 13)):
            with self.assertRaises(ValueError) as err:
                budget.session_metrics(a[:2] + [record, a[-1]], "last", len)
            self.assertNotIn("private", str(err.exception))

    def test_missing_last_record_or_inconsistent_totals(self):
        sample = self.sample("a", 5)
        def tick(n):
            return self.event("token_count", info={"total_token_usage": self.usage(n)})

        with self.assertRaisesRegex(ValueError, "末次"):
            budget.session_metrics([tick(2), *sample[:2], tick(10), sample[-1]], "last", len)
        with self.assertRaises(ValueError):
            budget.usage_totals(dict(self.usage(2), total_tokens=23))
        self.assertEqual(budget.usage_totals(dict(self.usage(2), total_tokens=22)), (20, 18, 2))

    def test_legacy_and_per_request_sources_are_not_mixed(self):
        def tick(n):
            return self.event("token_count", info={"total_token_usage": self.usage(n)})
        log = [tick(3), self.event("task_started", turn_id="a"), tick(5),
               self.event("task_complete", turn_id="a")] + self.sample("b", 1)
        with self.assertRaises(ValueError):
            budget.compare_completed(log, [2, 1], len)
        with self.assertRaises(ValueError):
            budget.session_metrics(['{"type":"session_meta","payload":{"id":"a"}}',
                                    '{"type":"session_meta","payload":{"id":"b"}}'] + log, "last", len)

    def test_business_branches_keep_rules_and_load_backend_only_on_request(self):
        folder = HERE.parent / "small-team-development"
        self.assertEqual(set(budget.GUIDES.values()), set(budget.TEAM_PATHS))
        self.assertEqual(len(budget.GUIDES), len(budget.TEAM_PATHS))
        for name, recipe in budget.GUIDES.items():
            numbers, *titles = budget.TEAM_PATHS[recipe]
            pieces = budget.guide_sections(folder, [name])
            self.assertEqual(pieces, budget.guide_sections(folder, [*numbers.replace("7", ""), *titles]))
            if name != "常规":
                self.assertIn(budget.guide_sections(folder, ["2"])[0], pieces)
            self.assertNotIn(budget.guide_sections(folder, ["7"])[0], pieces)
            if "7" in numbers:
                self.assertCountEqual(budget.guide_sections(folder, [name, "7"]),
                                      budget.guide_sections(folder, [*numbers, *titles]))
        actual = budget.guide_sections(folder, ["批次", "迁移", "审批", "4", "5", "7"])
        self.assertEqual(actual, budget.guide_sections(folder, [
            "1", "2", "3", "6", "时序与不变量", "授权与批次", "边界与切换", "长流程审批", "4", "5", "7"]))

    def test_design_review_and_implementation_share_one_optional_section(self):
        folder = HERE.parent / "small-team-development"
        topic = "设计边界"
        review = budget.guide_sections(folder, ["3", topic])
        self.assertEqual(len(review), 2)
        self.assertIn(topic, review[0])
        self.assertTrue(review[1].startswith("## " + topic + "\n"))
        self.assertNotIn(review[1], budget.guide_sections(folder, ["常规"]))
        # 设计后进入实施，复用仍可见的评审正文，不遗漏迁移专项。
        seen = budget.select_guide(folder, ["3", topic], []).splitlines()[0].split()[1:]
        delta = budget.select_guide(folder, ["迁移", topic], seen)
        self.assertNotIn("## " + topic, delta)
        self.assertIn("## 边界与切换", delta)
        self.assertEqual(budget.guide_sections(folder, ["业务", topic]).count(review[1]), 1)

    def test_scenario_change_reads_only_new_visible_dependencies(self):
        def read(*args):
            return subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                                   "--root", HERE.parent, "--sections", *args],
                                  capture_output=True, encoding="utf-8", timeout=10)
        base = read("批次")
        self.assertNotIn("## 7.", base.stdout)
        with_backend = read("批次", "7", *base.stdout.splitlines()[0].split())
        self.assertEqual(with_backend.stdout.split("\n", 1)[1], read("7").stdout)
        first = read("批次", "--seen")
        self.assertEqual(first.returncode, 0, first.stderr)
        receipt = first.stdout.splitlines()[0].split()
        delta = read("批次", "审批", *receipt)
        self.assertEqual(delta.returncode, 0, delta.stderr)
        self.assertEqual(delta.stdout.split("\n", 1)[1], read("长流程审批").stdout)
        self.assertEqual(read("审批").stdout.split("\n", 1)[1], first.stdout.split("\n", 1)[1] + "\n" + read("长流程审批").stdout)
        for args in [("审批", "审批"), ("常规", "未知场景"), ("批次", "1", "1"), ("审批", "../x")]:
            failed = read(*args)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(failed.stdout)

    def test_compact_receipt_explicit_and_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp) / "small-team-development/references"
            refs.mkdir(parents=True)
            doc = refs / "engineering.md"
            def read(*args):
                return subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                                       "--root", tmp, "--sections", *args],
                                      capture_output=True, encoding="utf-8", timeout=10)
            doc.write_text("".join(f"## {i}. A\nline{i}\n" for i in range(1, 8)))
            first = read("常规")
            marker, text = first.stdout.split("\n", 1)
            self.assertEqual(marker.split()[0], "--seen")
            self.assertEqual(len(marker.split()), 2)
            self.assertEqual(text, read("1", "3", "6").stdout)
            delta = read("业务", *marker.split())
            self.assertEqual(delta.stdout.split("\n", 1)[1], read("2").stdout)
            self.assertEqual(len(read("常规", *marker.split()).stdout.splitlines()), 1)
            self.assertIn("line1", read("业务").stdout)
            doc.write_text(doc.read_text().replace("line1", "changed"))
            self.assertEqual(read("业务", *marker.split()).stdout, read("业务").stdout)
            altered = marker.replace("常规", "业务")
            self.assertIn("line2", read("业务", *altered.split()).stdout)
            for bad in ["bad:常规", "0" * 16 + ":../file", marker.split()[1] + ","]:
                result = read("常规", "--seen", bad)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)

    def test_sections_are_selective_or_fail_without_partial_output(self):
        def select(*args):
            return subprocess.run([sys.executable, "-B", HERE / "scripts/check_skills.py",
                                   "--root", HERE.parent, "--sections", *args],
                                  capture_output=True, encoding="utf-8", timeout=20)
        result = select("2", "长流程审批")
        self.assertEqual(result.returncode, 0)
        headings = [line for line in result.stdout.splitlines() if line.startswith("## ")]
        self.assertEqual(headings, ["## 2. 业务设计与理解", "## 长流程审批"])
        for args in (("1", "8"), ("3", "3"), ("1", "../outside"), ("2", "--tokens")):
            result = select(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)


class BudgetTests(unittest.TestCase):
    """直接测试判定逻辑，只有端到端分词测试需要本地公开词表。"""

    def test_combined_inputs(self):
        sources = {folder.name: folder for folder in HERE.parent.iterdir() if folder.is_dir()}
        for name, length in (("team-async", 6), ("team-migration", 8), ("web-state", 10), ("resume-team", 5),
                             ("team-batch", 8), ("team-history", 9), ("team-approval", 9),
                             ("team-consistency", 8), ("team-evolution", 8),
                             ("review-business", 2), ("review-architecture", 2),
                             ("delivery-test", 5), ("resume-compact", 2), ("team-intent", 7),
                             ("team-choice", 7), ("competitor-requirements", 2)):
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
        self.assertEqual(last, dict(total=92, input=90, cached=15, uncached=75, output=2, complete=True,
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
        for value in (None, {}, dict(input_tokens=True, cached_input_tokens=0, output_tokens=1)):
            with self.assertRaises(ValueError):
                budget.usage_totals(value)
        for raw in ('{"secret":"<sentinel>"', '["sentinel"]', '{"type":"event_msg"}',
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
                              input="\n".join(map(json.dumps, records)), encoding="utf-8",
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
                              encoding="utf-8", capture_output=True, timeout=40)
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
