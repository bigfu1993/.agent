"""通过命令行验证任务卡、验收证据和变更范围，仓库与记录均在临时目录。"""

from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PYTHON = (sys.executable, "-B")


class TeamToolsTests(unittest.TestCase):
    """核对终端提示、退出状态和文件副作用。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.card = self.root / "card.md"
        self.log = self.root / "checks.jsonl"

    def invoke(self, name, *args, code=0):
        result = subprocess.run(
            [*PYTHON, SCRIPTS / name, *args], cwd=self.root, timeout=15,
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def next_item(self, source, code=0):
        self.card.write_text(source, encoding="utf-8")
        result = self.invoke("task_card.py", "next", self.card, code=code)
        self.assertEqual(self.card.read_text(encoding="utf-8"), source)
        return result.stdout.strip() if not code else result.stderr

    def test_create_once_and_skip_unavailable(self):
        args = ("new", self.card, "--title", "回归", "--goal", "可回读", "--item", "可交付")
        self.invoke("task_card.py", *args)
        self.invoke("task_card.py", *args, "--item", "不得覆盖", code=1)
        source = self.card.read_text(encoding="utf-8")
        self.assertNotIn("不得覆盖", source)
        queue = "- [X] 完成\n- [ ] **阻塞** 缺数据\n"
        self.assertEqual(self.next_item(source.replace("- [ ]", queue + "- [ ]")), "可交付")
        self.assertIn("缺数据", self.next_item("## 交付顺序\n" + queue + "## 他项\n- [ ] 无关"))

    def test_decision_context_keeps_queue_and_old_cards_compatible(self):
        self.invoke("task_card.py", "new", self.card, "--title", "调整", "--goal", "复验",
                    "--item", "下一项")
        contents = self.card.read_text(encoding="utf-8")
        self.assertIn("## 决策变更", contents)
        source = contents.replace("已确认与依据｜", "已确认与依据｜用新版").replace(
            "替代的旧判断与影响范围｜", "替代的旧判断与影响范围｜旧版作废")
        self.assertEqual(self.next_item(source), "下一项")
        result = self.invoke("task_card.py", "next", self.card, "--decisions").stdout
        self.assertIn("用新版", result)
        self.assertIn("旧版作废", result)
        self.assertEqual(result.splitlines()[-1], "下一项")
        self.assertNotIn("负责人", result)
        self.next_item("## 交付顺序\n- [ ] 旧卡")
        self.assertEqual(self.invoke("task_card.py", "next", self.card, "--decisions").stdout.strip(), "旧卡")

    def test_examples_hide_headings_tasks_and_section_breaks(self):
        for start, stop in (("```md", "```"), ("  ~~~~", "  ~~~~~"), ("<!--", "-->")):
            with self.subTest(start=start):
                source = (
                    f"{start}\n## 交付顺序\n- [ ] 假标题\n{stop}\n"
                    f"## 交付顺序\n{start}\n- [ ] 假任务\n# 无关\n{stop}\n- [ ] 正确\n"
                )
                self.assertEqual(self.next_item(source), "正确")

    def test_close_requires_matching_marker_length_and_no_suffix(self):
        source = (
            "## 交付顺序\n````text\n```\n- [ ] 短\n~~~~\n- [ ] 异类\n"
            "````text\n- [ ] 后缀\n<!--\n`````  \n- [ ] 正确\n"
        )
        self.assertEqual(self.next_item(source), "正确")

    def test_invalid_example_cannot_signal_completion(self):
        for start in ("~~~", "<!--"):
            with self.subTest(start=start):
                source = f"## 交付顺序\n- [x] 已完成\n{start}\n- [ ] 示例\n"
                self.assertIn("未闭合", self.next_item(source, code=1))
        self.assertIn("找不到", self.next_item("~~~\n## 交付顺序\n~~~", code=1))

    def check(self, *args, code=0):
        return self.invoke("run_check.py", "--label", "核验", "--evidence", self.log, "--", *args, code=code)

    def test_zero_tests_are_only_command_success(self):
        # unittest discover 在部分 Python 版本对空套件返回 5。这里显式模拟正常退出。
        result = self.check(*PYTHON, "-c", "import unittest; unittest.TextTestRunner().run(unittest.TestSuite())")
        self.assertIn("Ran 0 tests", result.stderr)
        self.assertIn("命令执行成功", result.stderr)
        self.assertNotIn("通过", result.stderr)
        record = json.loads(self.log.read_text(encoding="utf-8"))
        self.assertEqual(set(record), {"label", "cwd", "started_at", "duration_seconds", "status", "exit_code"})
        self.assertEqual((record["status"], record["exit_code"]), ("passed", 0))

    def run_xml(self, xml, expected, code=1, command_code=0):
        report_dir = self.root / "reports"
        report_dir.mkdir(exist_ok=True)
        target = report_dir / "suite.xml"
        if xml is not None:
            target.unlink(missing_ok=True)
        command = "from pathlib import Path;"
        if xml is not None:
            command += f"Path('suite.xml').write_text({xml!r}, encoding='utf-8');"
        command += f"raise SystemExit({command_code})"
        self.invoke("run_check.py", "--label", "报告", "--cwd", report_dir, "--junit",
                    "suite.xml", "--evidence", self.log, "--", *PYTHON, "-c", command, code=code)
        row = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["exit_code"], command_code)
        self.assertEqual(row["tests"]["state"], expected)
        self.assertNotIn("redacted_case_body", json.dumps(row))
        return row["tests"]

    def test_run_and_report_outcomes_are_independent(self):
        self.run_xml(None, "missing")
        xml = ('<testsuites tests="2"><testsuite tests="2" skipped="1">'
               '<testcase name="redacted_case_body"/><testcase><skipped/></testcase></testsuite></testsuites>')
        summary = self.run_xml(xml, "passed", 0)
        self.assertEqual((summary["executed"], summary["skipped"]), (1, 1))
        self.run_xml(None, "stale")
        self.run_xml(xml, "passed", 7, 7)

    def test_no_run_skips_failures_and_malformed_xml(self):
        for body, state in (("", "empty"), ("<testcase><skipped/></testcase>", "all_skipped"),
                            ("<testcase><error/></testcase>", "failed"),
                            ("<testcase status='failed'/>", "failed"),
                            ("<testcase status='disabled'/>", "all_skipped"),
                            ("<testcase status='pending'/>", "invalid"),
                            ("<testcase><failure>redacted_case_body</failure></testcase>", "failed")):
            with self.subTest(body=body):
                self.run_xml("<testsuite>" + body + "</testsuite>", state)
        for bad in ("<x>", "<x/>", "<testsuite tests='2'><testcase/></testsuite>",
                    "<!DOCTYPE testsuite><testsuite><testcase/></testsuite>"):
            self.run_xml(bad, "invalid")

    def test_report_output_cannot_be_evidence_target(self):
        result = self.invoke("run_check.py", "--label", "拒绝", "--evidence", self.log,
                             "--junit", self.log, "--", *PYTHON, "-c", "print(42)", code=2)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.log.exists())

    def test_failure_and_missing_executable(self):
        self.check(*PYTHON, "-c", "raise SystemExit(7)", code=7)
        self.check(self.root / "absent", code=127)
        records = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["status"], r["exit_code"]) for r in records], [("failed", 7), ("not_started", 127)])

    def test_incomplete_record_prevents_launch(self):
        self.log.write_bytes(b"{}")
        result = self.check(*PYTHON, "-c", "print('launched')", code=2)
        self.assertIn("未启动", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.log.read_bytes(), b"{}")

    def test_append_error_does_not_rerun_command(self):
        main = runpy.run_path(str(SCRIPTS / "run_check.py"))["main"]
        args = ["run_check.py", "--label", "核验", "--evidence", str(self.log), "--", "sample"]
        for code in (0, 7):
            run = Mock(return_value=code)
            with self.subTest(code=code), patch.object(Path, "open") as opened, \
                    patch.object(sys, "argv", args), redirect_stderr(io.StringIO()) as errors, \
                    patch.dict(main.__globals__, run_command=run):
                opened.return_value.seek.return_value = 0
                opened.return_value.write.side_effect = OSError("设备空间不足")
                self.assertEqual(main(), code or 1)
                run.assert_called_once()
                self.assertIn("验收证据写入失败", errors.getvalue())

    def test_scoped_git_does_not_hide_outside_changes_on_full_check(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args):
            subprocess.run(
                ["git", "-c", "user.name=Local", "-c", "user.email=test@example.invalid", *args],
                cwd=self.root, env=env, timeout=10, check=True, capture_output=True,
            )

        git("init", "-q", "--template=")
        target = self.root / "src"
        target.mkdir()
        (target / "a").write_bytes(b"base\n")
        git("add", "src")
        git("commit", "-qm", "base")
        (target / "b").write_bytes(b"added\n")
        git("add", "src")
        git("commit", "-qm", "next")
        (target / "a").write_bytes(b"staged\n")
        git("add", "src")
        (target / "a").write_bytes(b"unstaged\n")
        (target / "new").touch()
        (self.root / "outside").touch()
        args = ("change_scope.py", "--repo", target, "--since", "HEAD~1")
        scoped = self.invoke(*args, "--path", "src").stdout
        for expected in ("MM src/a", "?? src/new", "src/b"):
            self.assertIn(expected, scoped)
        self.assertNotIn("outside", scoped)
        self.assertIn("?? outside", self.invoke(*args).stdout)


if __name__ == "__main__":
    unittest.main()
