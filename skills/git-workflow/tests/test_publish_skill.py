"""维护端发布只对隔离 bare 仓演练，不联系真实远端或使用用户 Git 配置。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
EXPECTED = {"team_skill.py", "README.md", "git-workflow/SKILL.md",
            "git-workflow/references/branches.md", "git-workflow/references/conflicts.md",
            "git-workflow/references/recovery.md", "git-workflow/scripts/git_preflight.py",
            "git-workflow/tests/test_git_preflight.py"}


class PublishTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "维护端" / "skills" / "git-workflow"
        self.remote = self.root / "团队 skill.git"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("GIT_", "SSH_"))}
        config = self.root / "gitconfig"
        config.write_bytes(b"[author]\nname=NEVER-SHARE\n[committer]\nname=NEVER-SHARE\n")
        self.env.update(GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_GLOBAL=str(config),
                        GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="credential.https://example.invalid/.useHttpPath",
                        GIT_CONFIG_VALUE_0="true",
                        GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
        shutil.copytree(SOURCE, self.source, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.git("init", "--template=", "-q", "-b", "main", self.source.parents[1])
        self.git("init", "--template=", "-q", "-b", "main", "--bare", self.remote)
        self.git("config", "core.autocrlf", "true")
        entry = self.source / "SKILL.md"
        entry.write_bytes(entry.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        (self.source.parents[1] / "private").write_text("NEVER-SHARE")
        self.commit()

    def git(self, *args, bare=False):
        return subprocess.run(["git", "-c", "user.name=Private", "-c", "user.email=owner@example.invalid",
                               *args], cwd=self.remote if bare else self.source,
                              env=self.env, check=True, capture_output=True, timeout=20).stdout

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "NEVER-SHARE")

    def publish(self, *args, fail=False, remote=None):
        result = subprocess.run([sys.executable, "-I", "-B", self.source / "scripts/publish_skill.py",
                                 "--remote", remote or self.remote, *args], cwd=self.root,
                                env=self.env, capture_output=True, timeout=60)
        self.assertNotIn(b"NEVER-SHARE", result.stdout + result.stderr)
        self.assertEqual(result.returncode, int(fail), result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_preview_release_update_repeat_and_recover(self):
        self.publish("--publish", fail=True)
        self.assertEqual(self.publish("--initial")["status"], "preview")
        self.assertFalse(self.git("ls-remote", self.remote))
        first = self.publish("--publish", "--initial")
        self.assertEqual(first["status"], "published")
        self.assertEqual(set(first["changed"]), EXPECTED)
        self.assertEqual(self.git("rev-list", "--parents", "main", bare=True).decode().split(),
                         [first["commit"]])
        header = self.git("cat-file", "commit", "main", bare=True)
        self.assertNotIn(b"NEVER-SHARE", header)
        self.assertEqual(header.count(b"team-skills <publisher@example.invalid>"), 2)
        self.publish("--publish", "--initial", fail=True)
        self.assertEqual(self.publish("--publish")["status"], "unchanged")
        rule = self.source / "SKILL.md"
        old = rule.read_bytes()
        original = self.git("show", "HEAD:skills/git-workflow/SKILL.md")
        self.assertNotIn(b"\r\n", original)
        self.assertIn(b"\r\n", old)
        rule.write_bytes(rule.read_bytes() + b"\r\n# v2\r\n")
        self.publish("--publish", fail=True)
        self.commit()
        second = self.publish("--publish")
        self.assertEqual(second["base"], first["commit"])
        self.assertEqual(second["changed"], ["git-workflow/SKILL.md"])
        self.assertEqual(self.git("show", "main:git-workflow/SKILL.md", bare=True),
                         self.git("show", "HEAD:skills/git-workflow/SKILL.md"))
        rule.write_bytes(old)
        self.commit()
        self.assertEqual(self.publish("--publish")["base"], second["commit"])
        self.assertEqual(self.git("rev-list", "--count", "main", bare=True).strip(), b"3")
        self.assertEqual(self.git("show", "main:git-workflow/SKILL.md", bare=True), original)

    def test_credentials_source_path_and_foreign_target(self):
        address = "https://user:" + "NEVER-SHARE" + "@example.org/a/b"
        self.publish("--initial", "--publish", remote=address, fail=True)
        self.publish("--initial", "--publish", remote="relative", fail=True)
        self.publish("--initial", "--publish", remote=self.source.parents[1], fail=True)
        self.git("push", str(self.remote), "main")
        self.publish("--publish", fail=True)
        self.assertEqual(self.git("rev-parse", "main", bare=True), self.git("rev-parse", "HEAD"))

    def test_refuse_secret_and_missing_files(self):
        entry = self.source / "SKILL.md"
        entry.write_bytes(entry.read_bytes() + b"\nghp_" + b"Abcd" * 10)
        self.commit()
        self.publish("--initial", "--publish", fail=True)
        self.git("rm", "SKILL.md")
        self.commit()
        self.publish("--initial", "--publish", fail=True)
        self.assertFalse(self.git("ls-remote", self.remote))

    def test_external_git_redirect_is_blocked(self):
        self.env.update(GIT_CONFIG_KEY_0="url.https://example.invalid/.insteadOf", GIT_CONFIG_VALUE_0="unused")
        self.publish("--initial", "--publish", fail=True)
        self.assertFalse(self.git("ls-remote", self.remote))

    def test_preview_and_publication_reject_unusable_payload(self):
        for name, data in (("SKILL.md", b"---\nname: other\n---\n"),
                           ("references/team.md", b" \n"),
                           ("scripts/team_skill.py", b"def broken(")):
            with self.subTest(name=name):
                path = self.source / name
                original = path.read_bytes()
                path.write_bytes(data)
                self.commit()
                self.publish("--initial", fail=True)
                self.publish("--initial", "--publish", fail=True)
                self.assertFalse(self.git("ls-remote", self.remote))
                path.write_bytes(original)

    def test_refuse_merged_distribution(self):
        first = self.publish("--initial", "--publish")["commit"]

        def create(*parents):
            return self.git("-c", "author.name=team-skills", "-c", "committer.name=team-skills",
                            "-c", "user.email=publisher@example.invalid",
                            "commit-tree", "main^{tree}", "-m", "发布团队 Git 协作规则",
                            *parents, bare=True).decode().strip()

        side = create("-p", first)
        merge = create("-p", first, "-p", side)
        self.git("update-ref", "refs/heads/main", merge, first, bare=True)
        self.publish("--publish", fail=True)
        self.assertEqual(self.git("rev-parse", "main", bare=True).decode().strip(), merge)

    def test_remote_code_is_not_run_and_shallow_target_is_refused(self):
        self.publish("--initial", "--publish")
        other = self.root / "other"
        self.git("clone", "-q", self.remote, other)
        paths = ["team_skill.py", "git-workflow/scripts/git_preflight.py"]
        for name in paths:
            (other / name).write_bytes(b"raise SystemExit(42)\n")
        self.git("-C", other, "-c", "author.name=team-skills", "-c", "committer.name=team-skills",
                 "-c", "user.email=publisher@example.invalid", "commit", "-qam", "发布团队 Git 协作规则")
        self.git("-C", other, "push", "-q", "origin", "main")
        self.assertEqual(set(self.publish()["changed"]), set(paths))
        shallow = self.root / "shallow.git"
        self.git("clone", "--bare", "--depth=1", "-q", self.remote.as_uri(), shallow)
        self.publish("--publish", remote=shallow, fail=True)


if __name__ == "__main__":
    unittest.main()
