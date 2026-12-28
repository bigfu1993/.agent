"""用独立目录验证检查器的命令行契约，不读取真实个人配置。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_skills.py"


class PlatformTests(unittest.TestCase):
    """防止后续同步漏掉平台要求、还原私有路径或损坏 Shell 换行。"""

    def test_host_rules_and_shell_files(self):
        root = SCRIPT.parents[3]
        guide = "skills/bigfu-working-style/references/platforms.md"
        self.assertTrue((root / guide).is_file())
        for name in ("AGENTS.md", "CLAUDE.md"):
            text = (root / name).read_text(encoding="utf-8")
            rules = [line for line in text.splitlines() if guide in line]
            self.assertTrue(any(all(os_name in line for os_name in ("Windows", "macOS", "Linux"))
                                for line in rules), name)
            self.assertNotRegex(text, r"(?i)(?:^|[\s`])(?:[a-z]:[\\/]users[\\/]|/(?:users|home)/)[^/\\\s]+[\\/]")
        for folder in ("scripts", "tests"):
            for script in (SCRIPT.parents[1] / folder).glob("*.sh"):
                self.assertNotIn(b"\r\n", script.read_bytes(), script)


class SkillCheckTests(unittest.TestCase):
    """通过同一套最小样本，逐项引入异常，防止负例因无关错误通过。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "skills"
        self.other = self.base / "other"
        self.other.mkdir()
        self.skill = self.root / "sample"
        (self.skill / "references").mkdir(parents=True)
        self.entry = self.skill / "SKILL.md"
        self.entry.write_text(
            "---\nname: sample\ndescription: 审阅样本\n---\n"
            "[说明](references/guide.md)\n[外链](https://example.invalid/)\n"
            "```sh\ntouch should-not-exist\n```\n"
            "```md\n[仅示例](absent.md)\n```\n", encoding="utf-8"
        )
        self.guide = self.skill / "references" / "guide.md"
        self.guide.write_text("# 说明\n", encoding="utf-8")
        self.cases = [
            {"type": kind, "prompt": f"输入 {kind}", "expected": "按约定处理"}
            for kind in ("positive", "negative", "permission", "recovery")
        ]
        self.skills = [{"id": "D01", "name": "sample", "cases": self.cases}]

    def snapshot(self):
        """比较文件内容、写入时间和目录项，包含无效符号链接。"""
        return {
            p: (p.lstat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in self.base.rglob("*")
        }

    def check(self, ok, *args):
        baseline = self.base / "cases.json"
        data = {"version": 1, "baseline": "17f97fd", "skills": self.skills}
        baseline.write_text(json.dumps(data), encoding="utf-8")
        before = self.snapshot()
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, "--root", self.root, *args, "--baseline", baseline],
            cwd=self.base, capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(before, self.snapshot())
        self.assertTrue(result.stdout, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0 if ok else 1, report)
        self.assertIs(report["ok"], ok)
        self.assertIsInstance(report["errors"], list)
        self.assertEqual(bool(report["errors"]), not ok, report)
        return report

    def test_valid_read_only(self):
        report = self.check(True)
        for field, count in {"skills": 1, "links": 1, "aliases": 0, "cases": 4}.items():
            self.assertEqual(report[field], count)

    @unittest.skipUnless(os.name == "nt", "Windows 重定向使用本机代码页")
    def test_redirected_sections_are_utf8(self):
        env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="gbk")
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, "--root", SCRIPT.parents[2], "--sections", "业务"],
            env=env, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("通用实现", result.stdout.decode("utf-8"))

    def test_empty_synced_placeholder(self):
        placeholder = self.root / "synced"
        placeholder.mkdir()
        self.assertEqual(self.check(True)["skills"], 1)
        (placeholder / "references").mkdir()
        self.assertIn("缺少 SKILL.md", self.check(False)["errors"][0])

    def test_missing_entry(self):
        (self.root / "incomplete").mkdir()
        self.assertIn("缺少 SKILL.md", self.check(False)["errors"][0])

    def test_alias_counts_once(self):
        (self.other / "sample").symlink_to(self.skill, target_is_directory=True)
        report = self.check(True, "--also", self.other)
        self.assertEqual((report["skills"], report["aliases"], report["cases"]), (1, 1, 4))

    def test_independent_copy(self):
        shutil.copytree(self.skill, self.other / "sample")
        report = self.check(False, "--also", self.other)
        self.assertIn("重复来源", report["errors"][0])

    def test_broken_alias(self):
        (self.other / "sample").symlink_to(self.base / "absent", target_is_directory=True)
        self.check(False, "--also", self.other)

    def test_broken_reference(self):
        self.guide.unlink()
        self.assertIn("guide.md", self.check(False)["errors"][0])

    def test_unclosed_link(self):
        self.guide.write_text("[参考](references/" + "chapter-" * 40, encoding="utf-8")
        self.assertIn("内联链接格式异常", self.check(False)["errors"][0])

    def test_invalid_metadata(self):
        source = self.entry.read_text(encoding="utf-8")
        for desc in ("[", "''"):
            with self.subTest(desc=desc):
                self.entry.write_text(source.replace("审阅样本", desc), encoding="utf-8")
                self.check(False)

    def test_ambiguous_name(self):
        source = self.entry.read_text(encoding="utf-8")
        for field in ("name: invalid\nname: sample", "name: ' sample '", "name: other"):
            with self.subTest(field=field):
                self.entry.write_text(source.replace("name: sample", field), encoding="utf-8")
                self.check(False)

    def test_local_reference_with_fragment(self):
        self.guide.rename(self.guide.with_name("a b.md"))
        source = self.entry.read_text(encoding="utf-8")
        self.entry.write_text(source.replace("guide.md", "a%20b.md#part"), encoding="utf-8")
        self.assertEqual(self.check(True)["links"], 1)

    def test_system_and_inline_examples_skipped(self):
        (self.root / ".system" / "other").mkdir(parents=True)
        self.guide.write_text("`[示例](missing.md)`\n", encoding="utf-8")
        self.assertEqual(self.check(True)["links"], 1)

    def test_same_prompt_twice(self):
        self.cases[1]["prompt"] = self.cases[0]["prompt"]
        self.check(False)

    def test_duplicate_case(self):
        self.cases.append(self.cases[0])
        self.check(False)

    def test_missing_case(self):
        self.cases.pop()
        self.assertIn("recovery", self.check(False)["errors"][0])

    def test_empty_expected_action(self):
        self.cases[0]["expected"] = " "
        self.check(False)

    def test_uncovered_skill(self):
        extra = self.root / "extra"
        extra.mkdir()
        (extra / "SKILL.md").write_text("---\nname: extra\ndescription: 新技能\n---\n# 示例\n", encoding="utf-8")
        self.check(False)

    def test_stale_baseline(self):
        self.skills.append({"id": "D02", "name": "gone", "cases": [
            dict(c, prompt="旧" + c["prompt"]) for c in self.cases
        ]})
        self.check(False)


if __name__ == "__main__":
    unittest.main()
