"""真实本地 Git 远端和隔离成员目录。行尾及路径模拟不能代替跨系统原生实测。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
ENTRY = "git-workflow/SKILL.md"
BRANCHES = "git-workflow/references/branches.md"
MESSAGE = "发布团队 Git 协作规则"


class TeamSkillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SSH_"))}
        self.env.update(HOME=str(self.root), USERPROFILE=str(self.root),
                        GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://example.invalid/.followRedirects",
                        GIT_CONFIG_VALUE_0="false",
                        XDG_CONFIG_HOME=str(self.root / "config"), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
        self.remote = self.root / "team.git"
        self.source = self.root / "release"
        self.git(self.root, "init", "-q", "--bare", "-b", "main", self.remote)
        self.git(self.root, "init", "-q", "-b", "main", self.source)
        self.git(self.source, "remote", "add", "origin", self.remote)
        for name in ("SKILL.md", "references/branches.md", "references/conflicts.md",
                     "references/recovery.md", "scripts/git_preflight.py", "tests/test_git_preflight.py"):
            target = self.source / "git-workflow" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((SOURCE / name).read_bytes())
        (self.source / "team_skill.py").write_bytes((SOURCE / "scripts/team_skill.py").read_bytes())
        (self.source / "README.md").write_bytes((SOURCE / "references/team.md").read_bytes())
        self.initial = self.publish()

    def git(self, directory, *args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-c", "user.name=team-skills", "-c", "user.email=publisher@example.invalid",
             *args], cwd=directory, env=self.env, timeout=15, stderr=subprocess.PIPE,
        ).decode("utf-8").strip()

    def publish(self):
        self.git(self.source, "add", "-A")
        self.git(self.source, "commit", "-qm", MESSAGE)
        self.git(self.source, "push", "-q", "origin", "main")
        return self.git(self.remote, "rev-parse", "main")

    def tool(self, member, *args, code=0):
        home = str(member.parent)
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-B", member / "team_skill.py", *args],
            cwd=self.root, env=dict(self.env, HOME=home, USERPROFILE=home),
            capture_output=True, timeout=25, encoding="utf-8",
        )
        if code is None:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        else:
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def clone(self, name="成员", crlf=False):
        directory = self.root / name / ".team-skills"
        self.git(self.root, "clone", "-q", "-b", "main", "-c", "core.autocrlf=" + str(crlf).lower(),
                 self.remote, directory)
        self.assertEqual(self.tool(directory, "install")["commit"], self.initial)
        return directory

    def project(self):
        repo = self.root / "项目 A"
        self.git(self.root, "init", "-q", "-b", "dev-a", repo)
        (repo / "AGENTS.md").write_bytes("已有约定\r\n".encode())
        (repo / "app").write_bytes(b"base")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "project")
        return repo

    def test_three_members_update_reopen_and_revert(self):
        members = [self.clone("Windows 成员", True), self.clone("macOS 成员"), self.clone("Linux 成员")]
        self.assertIn(b"\r\n", (members[0] / ENTRY).read_bytes())
        original = (self.source / BRANCHES).read_bytes()
        (self.source / BRANCHES).write_bytes(original + b"\nnew rule\n")
        new = self.publish()
        self.tool(members[0], "sync", "--loaded", self.initial, code=3)
        self.assertEqual(self.git(members[0], "rev-parse", "HEAD"), new)
        self.assertEqual(self.git(members[1], "rev-parse", "HEAD"), self.initial)
        for member in members:
            self.assertEqual(self.tool(member, "sync")["commit"], new)
            self.assertIn(b"new rule", (member / BRANCHES).read_bytes())
            self.assertEqual(self.git(member, "status", "--porcelain"), "")
        (self.source / BRANCHES).write_bytes(original)
        restored = self.publish()
        self.assertNotIn(restored, (self.initial, new))
        for member in members:
            self.assertEqual(self.tool(member, "sync")["commit"], restored)
            self.assertEqual((member / BRANCHES).read_bytes().replace(b"\r\n", b"\n"), original)

    def test_bind_both_hosts_then_check_does_not_change_project(self):
        member, repo = self.clone(), self.project()
        self.tool(member, "bind", "--repo", repo)
        self.assertTrue((repo / "AGENTS.md").read_bytes().startswith("已有约定\r\n".encode()))
        for rule, host in (("AGENTS.md", ".agents"), ("CLAUDE.md", ".claude")):
            entry = repo / host / "skills/team-git-workflow/SKILL.md"
            self.assertIn("team-git-workflow", (repo / rule).read_text(encoding="utf-8"))
            self.assertIn("team_skill.py", entry.read_text(encoding="utf-8"))
        self.assertFalse(self.git(repo, "diff", "--cached", "--name-only"))
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "bind")
        self.tool(member, "bind", "--repo", repo)
        self.assertFalse(self.git(repo, "status", "--porcelain"))
        (repo / "app").write_bytes(b"next")
        self.git(repo, "add", "app")
        before = self.git(repo, "write-tree")
        args = ("check", "--repo", repo, "--action", "commit", "--allow", "app", "--loaded")
        self.assertEqual(self.tool(member, *args, self.initial, "--developer", "dev-a")["commit"], self.initial)
        self.tool(member, *args, self.initial, "--developer", "dev-b", code=None)
        rule = self.source / BRANCHES
        rule.write_bytes(rule.read_bytes() + b"new rule\n")
        updated = self.publish()
        self.tool(member, *args, self.initial, "--developer", "dev-a", code=3)
        self.assertEqual(self.tool(member, *args, updated, "--developer", "dev-a")["commit"], updated)
        self.git(repo, "switch", "-q", "-c", "dev")
        self.tool(member, *args, updated, "--developer", "dev", code=None)
        self.assertEqual(self.git(repo, "write-tree"), before)
        self.assertEqual(self.git(repo, "status", "--porcelain"), "M  app")
        self.assertEqual((repo / "app").read_bytes(), b"next")

    def test_stale_check_stops_before_preflight(self):
        # 在隔离分发源里放探针，确认旧会话不会先运行预检再要求重读。
        probe = self.source / "git-workflow/scripts/git_preflight.py"
        probe.write_bytes(b"from pathlib import Path\n(Path.home() / 'ran').touch()\nprint('{}')\n")
        self.initial = self.publish()
        member, repo = self.clone(), self.project()
        self.tool(member, "bind", "--repo", repo)
        rule = self.source / BRANCHES
        rule.write_bytes(rule.read_bytes() + b"new rule\n")
        updated = self.publish()
        args = ("check", "--repo", repo, "--action", "commit", "--developer", "dev-a", "--allow", "app", "--loaded")
        result = self.tool(member, *args, self.initial, code=3)
        self.assertEqual(result["commit"], updated)
        self.assertNotIn("preflight", result)
        self.assertFalse((member.parent / "ran").exists())
        self.tool(member, *args, updated)
        self.assertTrue((member.parent / "ran").exists())

    def test_check_rejects_wrong_root_and_missing_entry_without_repair(self):
        member, repo = self.clone(), self.project()
        self.tool(member, "bind", "--repo", repo)
        entry = repo / ".claude/skills/team-git-workflow/SKILL.md"
        body = entry.read_bytes()
        self.assertIn(self.initial.encode(), body)
        altered = body.replace(self.initial.encode(), b"0" * len(self.initial))
        entry.write_bytes(altered)
        args = ("check", "--repo", repo, "--action", "write", "--loaded", self.initial)
        self.tool(member, *args, code=None)
        self.assertEqual(entry.read_bytes(), altered)
        entry.unlink()
        self.tool(member, *args, code=None)
        self.assertFalse(entry.exists())

    def test_bind_rejects_conflict_and_ignored_path_before_first_write(self):
        member, repo = self.clone(), self.project()
        existing = (repo / "AGENTS.md").read_bytes()
        exclude = repo / ".git/info/exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_bytes(b"/.claude/\n")
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                if conflict:
                    exclude.write_bytes(b"")
                    (repo / "CLAUDE.md").write_bytes(b"Use another git-workflow\n")
                    self.git(repo, "add", "CLAUDE.md")
                    self.git(repo, "commit", "-qm", "existing rule")
                self.tool(member, "bind", "--repo", repo, code=None)
                self.assertEqual((repo / "AGENTS.md").read_bytes(), existing)
                self.assertFalse((repo / ".agents").exists())
                self.assertFalse((repo / ".claude").exists())
                self.assertFalse(self.git(repo, "status", "--porcelain"))

    def test_solo_mode_requires_project_agreement_and_cannot_skip_record(self):
        member, repo = self.clone(), self.project()
        self.tool(member, "bind", "--repo", repo, "--solo")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "solo")
        self.git(repo, "switch", "-q", "-c", "dev")
        (repo / "app").write_bytes(b"work")
        self.git(repo, "add", "app")
        args = ("check", "--repo", repo, "--loaded", self.initial)
        commit = (*args, "--action", "commit", "--allow", "app", "--developer", "dev")
        self.assertEqual(self.tool(member, *commit)["preflight"]["branch"], "dev")
        self.tool(member, *commit, "--solo", code=None)
        legacy = self.tool(member, *args, "--action", "merge", "--branch", "main",
                           "--tested", self.initial, code=2)
        self.assertIn("--record", legacy["reason"])
        self.tool(member, "bind", "--repo", repo, code=None)

    def test_changed_client_restarts_before_binding(self):
        member, repo = self.clone(), self.project()
        script = self.source / "team_skill.py"
        script.write_bytes(script.read_bytes() + b"\n# client update\n")
        head = self.publish()
        result = self.tool(member, "bind", "--repo", repo, code=3)
        self.assertEqual(result["commit"], head)
        self.assertFalse(self.git(repo, "status", "--porcelain"))
        self.assertEqual(len(self.tool(member, "bind", "--repo", repo)["changed"]), 4)

    def test_untrusted_git_config_cannot_replace_origin(self):
        member = self.clone()
        self.env.update(GIT_CONFIG_KEY_0="remote.origin.url", GIT_CONFIG_VALUE_0="unexpected")
        self.assertEqual(self.tool(member, "sync", code=2)["status"], "blocked")

    def test_project_bind_will_not_write_through_link(self):
        member, repo = self.clone(), self.project()
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (repo / ".claude").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"无目录链接权限 {exc.errno}")
        self.git(repo, "add", ".claude")
        self.git(repo, "commit", "-qm", "linked")
        self.tool(member, "bind", "--repo", repo, code=None)
        self.assertFalse(list(outside.iterdir()))
        self.assertFalse(self.git(repo, "status", "--porcelain"))

    def test_offline_and_changed_remote_reject_even_with_fresh_cache(self):
        member = self.clone()
        self.assertEqual(self.tool(member, "install")["commit"], self.initial)
        moved = self.remote.rename(self.root / "elsewhere.git")
        self.tool(member, "sync", code=None)
        self.git(member, "remote", "set-url", "origin", moved)
        self.tool(member, "install", code=None)
        self.tool(member, "sync", code=None)
        self.assertEqual(self.git(member, "rev-parse", "HEAD"), self.initial)

    def test_dirty_and_diverged_clones_keep_local_work(self):
        dirty, diverged = self.clone("A"), self.clone("B")
        (dirty / ENTRY).write_bytes(b"personal")
        (diverged / ENTRY).write_bytes(b"diverged")
        self.git(diverged, "commit", "-qam", "local")
        local = self.git(diverged, "rev-parse", "HEAD")
        rule = self.source / BRANCHES
        rule.write_bytes(rule.read_bytes() + b"new rule\n")
        self.publish()
        for member, head, contents in ((dirty, self.initial, b"personal"), (diverged, local, b"diverged")):
            self.tool(member, "sync", code=None)
            self.assertEqual(self.git(member, "rev-parse", "HEAD"), head)
            self.assertEqual((member / ENTRY).read_bytes(), contents)

    def test_extra_file_rejected_before_checkout(self):
        member = self.clone()
        (self.source / "unexpected").write_bytes(b"private")
        self.publish()
        self.tool(member, "sync", code=None)
        self.assertFalse((member / "unexpected").exists())
        self.assertEqual(self.git(member, "rev-parse", "HEAD"), self.initial)

    def test_remote_symlink_rejected_before_checkout(self):
        member = self.clone()
        # 直接构造树条目，Windows 无符号链接权限时同样验证文件模式。
        link = self.root / "target"
        link.write_bytes(b"../SKILL.md")
        oid = self.git(self.source, "hash-object", "-w", link)
        self.git(self.source, "update-index", "--cacheinfo", f"120000,{oid},{BRANCHES}")
        self.git(self.source, "commit", "-qm", MESSAGE)
        self.git(self.source, "push", "-q", "origin", "main")
        self.tool(member, "sync", code=None)
        self.assertEqual(self.git(member, "rev-parse", "HEAD"), self.initial)
        self.assertFalse((member / BRANCHES).is_symlink())


if __name__ == "__main__":
    unittest.main()
