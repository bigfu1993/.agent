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

    def test_decisions_include_all_active_blockers_without_reordering(self):
        source = (
            "## 决策变更\n- 仍待批准\n## 交付顺序\n"
            "- [ ] **阻塞** 核写入权\n- [x] **阻塞** 已解决\n"
            "- [ ] 独立核对\n- [ ] 第二项\n- [ ] **阻塞** 核旧端契约\n"
            "## 实现边界\n- [ ] **阻塞** 无关\n"
        )
        self.assertEqual(self.next_item(source), "独立核对")
        result = self.invoke("task_card.py", "next", self.card, "--decisions").stdout
        for term in ("仍待批准", "核写入权", "核旧端契约", "依赖"):
            self.assertIn(term, result)
        for term in ("已解决", "第二项", "无关"):
            self.assertNotIn(term, result)
        self.assertEqual(result.splitlines()[-1], "独立核对")
        self.assertEqual(source, self.card.read_text(encoding="utf-8"))

    def test_decisions_show_boundary_and_all_blocked_only_once(self):
        self.invoke("task_card.py", "new", self.card, "--title", "审批", "--goal", "隔离",
                    "--item", "**阻塞** 授权未定")
        source = self.card.read_text(encoding="utf-8")
        self.assertIn("设计依据与重评条件｜", source)
        self.card.write_text(source.replace("设计依据与重评条件｜", "设计依据与重评条件｜写入方变化"),
                             encoding="utf-8")
        result = self.invoke("task_card.py", "next", self.card, "--decisions").stdout
        self.assertIn("写入方变化", result)
        self.assertEqual(result.count("授权未定"), 1)
        self.assertIn("暂无可执行项", result)

    def test_decisions_ignore_examples_and_reject_ambiguous_sections(self):
        example = "## 决策变更\n- 已定\n## 交付顺序\n- [ ] 独立检查\n"
        hidden = "## 交付顺序\n- [ ] **阻塞** 示例\n"
        for start, end in (("```", "```"), ("<!--", "-->")):
            self.next_item(example + start + "\n" + hidden + end)
            self.assertEqual(self.invoke("task_card.py", "next", self.card, "--decisions").stdout,
                             "- 已定\n独立检查\n")
        for suffix in ("\n```\n", "## 决策变更\n- 冲突", hidden):
            self.card.write_text(example + suffix, encoding="utf-8")
            result = self.invoke("task_card.py", "next", self.card, "--decisions", code=1)
            self.assertFalse(result.stdout)
            self.assertTrue(result.stderr)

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

    @unittest.skipUnless(os.name == "nt", "Windows 批处理入口")
    def test_cmd_path_lookup_and_arguments(self):
        tools = self.root / "工具 目录"
        tools.mkdir()
        script = tools / "sample.cmd"
        script.write_bytes(b"@echo off\r\nif not \"%~1\"==\"a b\" exit /b 8\r\nexit /b 7\r\n")
        (self.root / script.name).write_bytes(b"@exit /b 9\r\n")
        with patch.dict(os.environ, PATH=str(tools) + os.pathsep + os.environ["PATH"]):
            self.check("sample", "a b", code=7)
            self.check("sample.cmd", "a b", code=7)
            self.check(r".\sample.cmd", code=9)
            self.check("sample", "x&echo", code=126)
        self.assertEqual([json.loads(line)["status"] for line in self.log.read_text(
            encoding="utf-8").splitlines()], ["failed", "failed", "failed", "not_started"])

    def test_native_arguments_stay_literal(self):
        arg = "中文 文件 & 100% | 测试"
        result = self.check(*PYTHON, "-c", "import sys; print(sys.argv[1])", arg)
        self.assertEqual(result.stdout.strip(), arg)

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

    def init_repo(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args):
            subprocess.run(
                ["git", "-c", "user.name=Local", "-c", "user.email=test@example.invalid", *args],
                cwd=self.root, env=env, timeout=10, check=True, capture_output=True,
            )

        git("init", "-q", "--template=")
        return git

    def seed(self, entries):
        git = self.init_repo()
        for name, data in entries.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data if isinstance(data, bytes) else data.encode())
        git("add", ".")
        git("commit", "-qm", "base")
        return git

    def audit(self, *args, code=0):
        result = self.invoke("change_scope.py", "--repo", self.root, "--audit", *args, code=code)
        return result.stderr if code else json.loads(result.stdout)

    def boundaries(self, rules, *args, code=0):
        """保留非零退出时的结构化诊断，避免只检查退出码。"""
        self.card.write_text(json.dumps(rules))
        result = self.invoke("change_scope.py", "--repo", self.root, "--audit",
                             "--boundaries", self.card, *args, code=code)
        return json.loads(result.stdout)["boundaries"]

    def test_boundary_policy_rejects_unknown_and_empty_inputs(self):
        self.seed({"x/a.ts": "export {}"})
        for payload in ('{}', '{"modules":{"x":{}},"tables":["app.Orders"]}',
                        '{"modules":{"x":{"alow":[]}}}', '{"modules":{"x":{},"x":{}}}',
                        '{"modules":{"x":{"allow":["y"]}}}', '{"modules":{"../x":{}}}',
                        '{"modules":{"x":{},"x/y":{}}}', '{"modules":{"x":{}},"watch":"secret"}'):
            self.card.write_text(payload)
            result = self.invoke("change_scope.py", "--repo", self.root, "--audit",
                                 "--boundaries", self.card, code=1)
            self.assertEqual(result.stdout, "")
            self.assertIn("规则", result.stderr)
        self.card.write_text('{"modules":{"x":{}}}')
        with patch.dict(os.environ, SKILL_TYPESCRIPT=""):
            self.assertIn("SKILL_TYPESCRIPT", self.audit("--boundaries", self.card, code=1))

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_boundaries_include_unchanged_callers_types_alias_and_lazy(self):
        self.seed({"src/a/index.ts": """import {type T} from '@/b/internal.js'
export type {X} from '../b/internal'
const sample = "import('../b/internal')" // import('../b/internal')
const later = () => import('../b')
export const value = 1
""", "src/b/index.ts": "import {value} from '../a'; export {value}",
                   "src/b/internal.ts": "export type T = number; export type X = string"})
        rules = {"aliases": {"@/": "src"}, "modules": {
            "src/a": {"allow": ["src/b"]}, "src/b": {"allow": [], "public": ["index.ts"]}}}
        report = self.boundaries(rules, "--path", "nothing", code=1)
        self.assertEqual(report["files"], 3)
        self.assertEqual(report["edges"], {"static": 1, "type": 2, "lazy": 1})
        self.assertEqual(report["violations"]["count"], 3)
        self.assertEqual([hit[:3] for hit in report["violations"]["sample"]],
                         [["direction", "src/b/index.ts", 1], ["private", "src/a/index.ts", 1],
                          ["private", "src/a/index.ts", 2]])
        self.assertEqual(report["static_cycles"]["count"], 0)
        self.assertEqual(report["lazy_cycles"]["count"], 2)
        self.assertNotIn("sample =", json.dumps(report))
        self.assertNotIn("boundaries", self.audit())

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_writers_and_dynamic_gaps_are_not_permission_verdicts(self):
        self.seed({"mock/a.ts": """state.status = 'PRIVATE_VALUE'
if (state.status === 'PRIVATE_VALUE') use(state.status)
db.query('UPDATE app.orders SET done = true')
db.query('SELECT id FROM app.orders FOR UPDATE')
db.query('UPDATE app.orders_log SET done = true')
""", "app/b.ts": """state['status'] ??= next
db.query(`INSERT INTO app.orders(id) VALUES (${id})`)
db.query(`DELETE FROM app.${name} WHERE id=$1`)
const load = import('./' + suffix)
items.push(row)
""", "app/c.ts": "const doc = 'UPDATE app.orders SET done=true'"})
        rules = {"modules": {"mock": {}, "app": {}}, "watch": ["state.status", "items"],
                 "tables": ["app.orders"]}
        report = self.boundaries(rules, code=1)
        self.assertEqual(report["violations"]["count"], 0)
        self.assertEqual(report["gaps"]["count"], 2)
        self.assertEqual(report["writers"]["state.status"]["count"], 2)
        self.assertEqual(report["writers"]["items"]["count"], 1)
        self.assertEqual(report["writers"]["sql:app.orders"]["count"], 2)
        self.assertEqual(report["writers"]["sql:app.orders"]["modules"], ["app", "mock"])
        self.assertNotIn("PRIVATE_VALUE", json.dumps(report))

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_snapshot_boundaries_report_coverage_and_keep_history_isolated(self):
        self.seed({"a/main.ts": "import {x} from '../b/api'; state.count++",
                   "b/api.ts": "export const x = 2"})
        rules = {"modules": {"a": {"allow": ["b"]}, "b": {"public": ["api.ts"]}},
                 "watch": ["state.count"]}
        (self.root / "a/main.ts").write_text("import '../b/missing';\n")
        (self.root / "b/too-big.ts").write_bytes(b" " * (1024 * 1024 + 1))
        (self.root / "b/bad.ts").write_bytes(b"const =")
        (self.root / "b/link.ts").symlink_to(self.root / "a/main.ts")
        index = self.root / ".git/index"
        original = index.read_bytes()
        report = self.boundaries(rules, code=1)
        self.assertEqual({item[0] for item in report["gaps"]["sample"]},
                         {"skipped", "syntax", "unresolved"})
        self.assertEqual(report["gaps"]["count"], 4)
        self.assertEqual(original, index.read_bytes())
        old = self.boundaries(rules, "--since", "HEAD", "--until", "HEAD")
        self.assertEqual(old["violations"]["count"] + old["gaps"]["count"], 0)
        self.assertEqual(old["writers"]["state.count"]["count"], 1)
        self.assertEqual(old["edges"]["static"], 1)
        self.assertTrue(self.boundaries({"modules": {"wrong": {}}}, code=1)["gaps"]["count"])

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_extension_families_and_type_edges_are_distinct(self):
        self.seed({"a/use.ts": """import '../b/x.mjs'
import '../b/x.cjs'
import type {X} from '../b/types'
type Other = import('../b/x.mjs').Value
export {type X} from '../b/types'
""", "b/x.ts": "export {}", "b/x.mts": "export type Value = string",
                   "b/x.cts": "export {}", "b/types.d.ts": "export type X = boolean"})
        report = self.boundaries({"modules": {"a": {}, "b": {"public": ["x.ts", "types.d.ts"]}}}, code=1)
        self.assertEqual(report["gaps"]["count"], 0)
        self.assertEqual(report["edges"], {"static": 2, "type": 3, "lazy": 0})
        self.assertEqual([v[-1] for v in report["violations"]["sample"]], ["b/x.mts", "b/x.cts", "b/x.mts"])

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_unknown_imports_are_not_proven_contract_breaches(self):
        self.seed({"a/main.ts": """const fn = (require: any) => require('../b/private')
import '@/b/private'
import 'react'
""", "b/private.ts": "export {}"})
        report = self.boundaries({"modules": {"a": {}, "b": {"public": []}}}, code=1)
        self.assertEqual(report["violations"]["count"], 0)
        self.assertEqual(report["bare_imports"], 1)
        self.assertEqual({v[0] for v in report["gaps"]["sample"]}, {"alias", "shadowed-require"})

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_require_and_sql_forms_are_not_silently_dropped(self):
        self.seed({"a/main.ts": """(require)('../b/impl')
module.require('../b/impl')
db.query('UPDATE ONLY app.orders SET done = true')
db.query('DELETE FROM app.orders;')
db.query(`UPDATE ONLY ${name} SET done = true`)
""", "b/impl.ts": "export {}"})
        report = self.boundaries({"modules": {"a": {"allow": []}, "b": {}},
                                  "tables": ["app.orders"]}, code=1)
        self.assertEqual(report["violations"]["count"], 2)
        self.assertEqual(report["gaps"]["sample"], [["sql-review", "a/main.ts", 5]])
        self.assertEqual(report["writers"]["sql:app.orders"]["count"], 2)

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_cycles_and_same_table_writes_alone_do_not_fail(self):
        self.seed({"a/index.ts": """import '../b'
db.query('UPDATE app.flags SET visible = true')
""", "b/index.ts": """import '../a'
db.query('UPDATE app.flags SET enabled = true')
"""})
        rules = {"modules": {"a": {}, "b": {}}, "tables": ["app.flags"]}
        report = self.boundaries(rules)
        self.assertEqual(report["violations"]["count"] + report["gaps"]["count"], 0)
        self.assertEqual(report["static_cycles"]["count"], 2)
        self.assertEqual(report["lazy_cycles"]["count"], 0)
        self.assertEqual(report["writers"]["sql:app.flags"]["modules"], ["a", "b"])
        rules["modules"]["b"]["public"] = []
        blocked = self.boundaries(rules, code=1)
        self.assertEqual(blocked["violations"]["sample"], [["private", "a/index.ts", 1, "static", "b/index.ts"]])

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_explicit_directory_cannot_resolve_to_sibling_file(self):
        self.seed({"a/main.js": "require('../b/')", "b.js": "", "b/index.js": ""})
        report = self.boundaries({"modules": {"a": {"allow": []}, "b": {}}}, code=1)
        self.assertEqual(report["violations"]["sample"], [["direction", "a/main.js", 1, "static", "b/index.js"]])
        self.assertEqual(report["outside"]["count"], 0)

    @unittest.skipUnless(os.getenv("SKILL_TYPESCRIPT"), "需显式指定受信 TypeScript")
    def test_local_module_is_not_a_proven_commonjs_dependency(self):
        self.seed({"a/main.js": "function f(module) { module.require('../b/private') }",
                   "b/private.js": ""})
        report = self.boundaries({"modules": {"a": {}, "b": {"public": []}}}, code=1)
        self.assertEqual(report["violations"]["count"], 0)
        self.assertEqual(report["gaps"]["sample"], [["shadowed-require", "a/main.js", 1]])

    def test_audit_counts_endpoints_and_untracked_once(self):
        git = self.seed({"src/a.ts": "start\n", "note.md": "one\n", "image.bin": b"\x00ab"})
        (self.root / "src/a.ts").write_bytes(b"staged\n")
        git("add", "src")
        # Windows 文件名禁止制表符与换行，保留 POSIX 对 NUL 分隔路径的原始反例。
        special = "src/中文 new [1].ts" if os.name == "nt" else "src/\tnew\n.ts"
        for name, data in {"src/a.ts": b"last\nline", special: b"x",
                           "image.bin": b"\x00abcd", "note.md": b"two\n",
                           "-": b"a\nb", "other.bin": b"x\x00z"}.items():
            (self.root / name).write_bytes(data)
        index = self.root / ".git/index"
        previous = index.read_bytes()
        result = self.audit()
        self.assertEqual(previous, index.read_bytes())
        self.assertEqual(result["files"], 6)
        totals = result["totals"]
        self.assertEqual(totals["code.lines"], {"added": 3, "deleted": 1, "net": 2})
        self.assertEqual(totals["other.lines"]["added"], 2)
        self.assertEqual(totals["other.bytes"], {"added": 8, "deleted": 3, "net": 5})
        self.assertEqual(totals["docs.lines"]["net"], 0)
        self.assertEqual(self.audit("--path", "src")["files"], 2)
        git("add", ".")
        self.assertEqual(self.audit()["totals"], totals)

    def test_category_and_whitespace_hints(self):
        self.seed({"main.ts": "let i=1;\n"})
        (self.root / "main.ts").write_text("   let i=1;\n")
        for name in ("lib.test.js", "test_x.py", "admin-mock/sample.ts", "x.generated.ts",
                     "migrations/v2.sql", "scripts/go.py", "static/items.json"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"row\n")
        result = self.audit()
        self.assertEqual(result["whitespace_candidates"]["sample"], ["main.ts"])
        self.assertEqual(result["totals"]["tests.lines"]["net"], 2)
        for key in ("mock", "generated", "migration", "tools", "static"):
            self.assertEqual(result["totals"][key + ".lines"]["net"], 1)

    def test_moves_and_compatibility_shim(self):
        git = self.seed({"old.ts": "export const value = 2\n", "a.bin": b"\0one"})
        for old, new in [("old.ts", "new.ts"), ("a.bin", "b.bin")]:
            (self.root / old).rename(self.root / new)
        result = self.audit()
        self.assertEqual(result["moves"]["count"], 2)
        self.assertEqual(result["totals"], {})
        git("add", ".")
        self.assertEqual(self.audit()["totals"], {})
        (self.root / "old.ts").write_bytes(b"export * from './new'\n")
        report = self.audit()
        self.assertNotIn("old.ts", report["removed"]["sample"])
        self.assertEqual(report["totals"]["code.lines"]["added"], 1)
        self.assertEqual(report["moves"]["count"], 2)

    def test_dynamic_reference_outside_scope_and_rollback(self):
        self.seed({"src/old.ts": "export const OldApi = 3",
                   "tests/guard.ts": "import {OldApi} from '../src/old'",
                   "router.ts": "lazy(() => import('./src/old'))",
                   "config.json": '["src/old.ts"]', "scripts/build.js": "readFile('src/old.ts')",
                   "docs/history.md": "OldApi", "restore.ts": "fallback('OldApi')",
                   "implicit.ts": "fetch('o' + 'ld')"})
        (self.root / "src/old.ts").unlink()
        report = self.audit("--path", "src", "--old", "OldApi", "--old", "missing")
        self.assertEqual(report["files"], 1)
        refs = report["references"]
        self.assertEqual(refs["src/old.ts"]["sample"], ["config.json", "scripts/build.js"])
        self.assertIn("router.ts", refs["old"]["sample"])
        self.assertEqual(refs["OldApi"]["sample"], ["docs/history.md", "restore.ts", "tests/guard.ts"])
        self.assertEqual(refs["missing"]["count"], 0)
        self.assertIn("兼容与回退", report["manual_review"])
        self.assertIn("动态及外部依赖", report["manual_review"])
        self.assertNotIn("readFile(", json.dumps(report))

    def test_history_isolated_from_worktree_and_newer_head(self):
        git = self.seed({"mod.ts": "old\n", "data.txt": "111"})
        (self.root / "mod.ts").write_bytes(b"new\nadded\n")
        git("commit", "-qam", "next")
        (self.root / "mod.ts").write_bytes(b"PRIVATE-HEAD")
        git("commit", "-qam", "last")
        (self.root / ".gitattributes").write_bytes(b"*.ts -diff\n")
        (self.root / "extra.ts").write_bytes(b"PRIVATE-WORKTREE")
        report = self.audit("--since", "HEAD~2", "--until", "HEAD~1", "--old", "PRIVATE")
        self.assertEqual(report["references"]["PRIVATE"]["count"], 0)
        self.assertEqual(report["totals"], {"code.lines": {"added": 2, "deleted": 1, "net": 1}})
        self.assertEqual(report["files"], 1)
        self.assertEqual(self.audit("--since", "HEAD", "--until", "HEAD")["files"], 0)

    def test_cross_module_duplicate_excludes_fixtures_and_imports(self):
        block = "".join(f"const secretName{i} = validate(input[{i}]);\n" for i in range(6))
        imports = "".join(f"import {{thing{i}}} from './path{i}';\n" for i in range(6))
        self.seed({"other.ts": block, "tests/helper.ts": block, "generated/copy.ts": block,
                   "imports.ts": imports, "old.ts": block.replace("input", "another")})
        (self.root / "new.ts").write_text(block + imports)
        result = self.audit("--path", "new.ts")
        self.assertEqual(result["similar"]["sample"], [["new.ts", 1, "other.ts", 1]])
        self.assertNotIn("secretName", json.dumps(result))

    def test_relative_cycle_through_lazy_load_after_move(self):
        git = self.seed({"old.ts": "import './dir'\n", "dir/index.ts": "export * from '../c.js'",
                         "c.ts": "const lazy = import('./new')"})
        git("mv", "old.ts", "new.ts")
        result = self.audit()
        self.assertEqual(result["cycles"]["sample"], [["new.ts", "dir/index.ts", "c.ts", "new.ts"]])
        (self.root / "c.ts").write_bytes(b"// import './new'\nimport type { New } from './new'\n")
        self.assertEqual(self.audit()["cycles"]["count"], 0)

    def test_bulk_removals_keep_counts_and_requested_samples(self):
        files = {f"src/Legacy{i}.ts": "old" for i in range(8)}
        files.update({f"ref{i}.md": "Legacy1 Legacy2" for i in range(15)})
        git = self.seed(files)
        git("rm", "-qr", "src")
        report = self.audit("--old", "Legacy1")
        self.assertEqual(report["auto_reference_counts"]["Legacy2"], 15)
        self.assertEqual(report["auto_reference_counts"]["src/Legacy2.ts"], 0)
        self.assertEqual(report["references"]["Legacy1"]["count"], 15)
        self.assertEqual(len(report["references"]["Legacy1"]["sample"]), 12)

    def test_unknown_coverage_and_no_symlink_follow(self):
        self.seed({"one.md": "one", "input.txt": b"a\x00x", "bad": b"\xff", "large.ts": b"x" * (1024 * 1024 + 1)})
        (self.root / "ln").symlink_to(self.root / "one.md")
        result = self.audit("--old", "one")
        self.assertEqual(result["skipped"]["sample"], ["bad", "input.txt", "large.ts", "ln"])
        self.assertEqual(result["references"]["one"]["sample"], ["one.md"])

    def test_fail_closed_for_unknown_and_sparse_inputs(self):
        git = self.seed({"one.md": "one"})
        self.assertIn("--since", self.audit("--until", "HEAD", code=2))
        self.assertIn("--old", self.audit("--old", " ", code=2))
        self.audit("--since", "no-such-commit", code=128)
        git("update-index", "--skip-worktree", "one.md")
        self.assertIn("稀疏", self.audit(code=1))
        self.assertEqual(self.audit("--since", "HEAD", "--until", "HEAD")["files"], 0)
        git("update-index", "--no-skip-worktree", "one.md")
        git("rm", "--cached", "-q", "one.md")
        self.assertIn("重建", self.audit(code=1))

    def test_scoped_git_does_not_hide_outside_changes_on_full_check(self):
        git = self.init_repo()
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
