"""只在隔离仓库操作。逐次核对工作树、索引、对象库与模拟远端的原始内容。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/git_preflight.py"
MARKER = "ghp_" + "xY1234" * 6  # 运行时生成占位值


class PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "local"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
        self.git("init", "-q", "-b", "main", "--template=")
        self.stage("app", "original")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args, code=0):
        result = subprocess.run(
            ["git", "-c", "user.name=Local", "-c", "user.email=test@example.invalid", *args],
            cwd=self.repo, env=self.env, timeout=10, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout.strip()

    def stage(self, name, text):
        (self.repo / name).write_text(text + "\n", encoding="utf-8")
        self.git("add", "--", name)

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file()}

    def check(self, action, *args, code=0, repo=None):
        before = self.snapshot()
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, "--repo", repo or self.repo,
             "--action", action, "--format", "json", *args],
            cwd=self.root, env=self.env, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        if code or action != "push" or "--role" not in args or "lead" not in args:
            self.assertNotIn("record_draft", data)
        self.assertEqual(bool(data["unknown"]), code == 2)
        if code != 2:
            self.assertEqual(bool(data["risks"]), code == 1)
        return data

    def remote(self):
        bare = self.root / "remote.git"
        self.git("init", "-q", "--bare", "-b", "main", "--template=", bare)
        self.git("remote", "add", "origin", bare)
        self.git("push", "-qu", "origin", "main")

    def push_check(self, *args, expected=None, code=0):
        return self.check("push", "--remote", "origin", "--branch", "main",
                          "--expected", expected or self.base, *args, code=code)

    def test_worktree_uses_selected_checkout(self):
        other = self.root / "parallel"
        self.git("worktree", "add", "-qb", "feature", other)
        self.stage("pending", "unrelated")
        (other / "scratch").write_bytes(b"untracked")
        report = self.check("status", repo=other)
        self.assertEqual((report["branch"], report["head"]), ("feature", self.base))
        self.assertEqual((report["staged"], report["untracked"]), (0, 1))

    def test_partial_stage_and_existing_unrelated_index(self):
        self.stage("app", "target")
        self.stage("prior", "not mine")
        self.check("commit", "--allow", "app", code=1)
        self.check("commit", "--allow", "app", "--allow", "prior")
        (self.repo / "app").write_bytes(b"another edit")
        report = self.check("commit", code=1)
        self.assertEqual((report["staged"], report["unstaged"], report["mixed"]), (2, 1, 1))

    def test_rename_includes_old_path_and_handles_special_names(self):
        new = "app 批次" + ("\n2" if os.name != "nt" else " 2")
        self.git("mv", "app", new)
        self.check("commit", "--allow", new, code=1)
        self.check("commit", "--allow", new, "--allow", "app")

    def test_staged_secret_survives_restoring_working_file(self):
        self.stage("app", MARKER)
        self.check("commit", code=1)
        (self.repo / "app").write_bytes(b"original\n")
        self.assertEqual(self.check("commit", code=1)["mixed"], 1)

    def test_recreated_deleted_file(self):
        self.git("rm", "-q", "app")
        self.assertEqual(self.check("commit")["mixed"], 0)
        (self.repo / "app").write_bytes(b"replacement")
        self.assertEqual(self.check("commit", code=1)["mixed"], 1)

    def test_credential_assignments_and_code_references(self):
        self.stage("app", "token = os.getenv('SERVICE')\npassword = getSecret()\n"
                   "token = process.env.SECRET\nSECRET = re.compile('dummy')")
        self.check("commit")
        for name, value in (("DATABASE_PASSWORD", "aB123456#7"),
                            ("SERVICE_API_KEY", "'a#b+c=12345'")):
            self.stage("app", name + "=" + value)
            self.assertNotIn(value, json.dumps(self.check("commit", code=1)))

    def test_push_mirror_or_unchecked_submodule(self):
        self.remote()
        self.git("config", "remote.origin.mirror", "true")
        self.push_check(code=1)
        self.git("config", "remote.origin.mirror", "false")
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.base + ",vendor")
        self.git("commit", "-qm", "submodule")
        self.git("config", "diff.ignoreSubmodules", "all")
        self.push_check(code=2)

    def test_documentation_placeholders_and_literal_credentials(self):
        self.stage("app", '{"token":"<placeholder>"}\npostgres://user:<password>@localhost\\n'
                   "const args = { token: user.session }")
        self.check("commit")
        self.stage("app", "postgres://user:" + "demo1234" + "@localhost")
        self.check("commit", code=1)

    def test_commit_message_and_unavailable_object(self):
        self.remote()
        self.git("commit", "--allow-empty", "-qm", MARKER)
        self.push_check(code=1)
        self.push_check(expected="0" * len(self.base), code=2)

    def test_detached_and_alternate_index(self):
        self.git("switch", "--detach", "-q")
        self.check("status", code=1)
        self.env["GIT_INDEX_FILE"] = str(self.root / "foreign")
        self.check("commit", code=2)

    def test_sparse_and_unresolved_merge(self):
        self.git("update-index", "--skip-worktree", "app")
        self.stage("other", "pending")
        self.check("commit", code=2)
        self.git("update-index", "--no-skip-worktree", "app")
        self.git("switch", "-qc", "topic")
        self.stage("app", "one")
        self.git("commit", "-qm", "one")
        self.git("switch", "-q", "main")
        self.stage("app", "two")
        self.git("commit", "-qm", "two")
        self.git("merge", "topic", code=1)
        report = self.check("commit", code=1)
        self.assertEqual(report["conflicts"], 1)
        self.assertIn("MERGE_HEAD", report["operations"])

    def test_new_repository_and_oversize(self):
        new = self.root / "new"
        new.mkdir()
        self.git("-C", new, "init", "-q", "-b", "main", "--template=")
        (new / "first").write_bytes(b"first")
        self.git("-C", new, "add", "first")
        self.assertEqual(self.check("commit", repo=new)["checked"], 1)
        self.stage("large", "a" * (2 * 1024 * 1024))
        self.check("commit", code=2)

    def test_private_file_and_example(self):
        self.stage(".env.example", "SERVICE_HOST=localhost")
        self.check("commit")
        self.stage(".env.local", "SERVICE_HOST=localhost")
        self.check("commit", code=1)

    def test_binary_not_claimed_safe(self):
        (self.repo / "data.bin").write_bytes(b"\x00\xff\x00")
        self.git("add", "data.bin")
        self.check("commit", code=2)

    def test_unfinished_merge_even_without_conflict(self):
        self.git("switch", "-qc", "side")
        self.stage("feature", "side")
        self.git("commit", "-qm", "side")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-commit", "--no-ff", "side")
        self.check("commit", code=1)

    def test_equal_and_ahead(self):
        self.remote()
        report = self.push_check()
        self.assertEqual((report["relation"], report["outgoing"]), ("equal", 0))
        self.stage("app", "new")
        self.git("commit", "-qm", "change")
        report = self.push_check("--allow", "app")
        self.assertEqual((report["relation"], report["outgoing"]), ("ahead", 1))

    def test_expected_tip_overrides_cached_tracking_ref(self):
        self.remote()
        self.git("switch", "-qc", "peer")
        self.stage("other", "peer")
        self.git("commit", "-qm", "peer")
        peer = self.git("rev-parse", "HEAD")
        self.git("push", "-q", self.root / "remote.git", "HEAD:refs/heads/main")
        self.git("switch", "-q", "main")
        self.assertEqual(self.git("rev-parse", "origin/main"), self.base)
        self.assertEqual(self.push_check(expected=peer, code=1)["relation"], "behind")
        self.stage("app", "mine")
        self.git("commit", "-qm", "mine")
        self.assertEqual(self.push_check(expected=peer, code=1)["relation"], "diverged")
        self.git("push", "-q", "origin", "main", code=1)
        self.assertEqual(self.git("--git-dir", self.root / "remote.git", "rev-parse", "main"), peer)

    def test_missing_remote_evidence(self):
        self.remote()
        self.check("push", "--remote", "origin", "--branch", "main", code=2)
        self.push_check(expected=self.base[:8], code=2)

    def test_multiple_push_destinations(self):
        self.remote()
        for name in ("remote.git", "second.git"):
            self.git("remote", "set-url", "--add", "--push", "origin", self.root / name)
        self.stage("app", "new")
        self.git("commit", "-qm", "change")
        self.push_check(code=1)

    def test_removed_secret_still_in_outgoing_history(self):
        self.remote()
        self.stage("app", MARKER)
        self.git("commit", "-qm", "intermediate")
        self.stage("app", "original")
        self.git("commit", "-qm", "undo")
        self.assertFalse(self.git("diff", self.base, "HEAD"))
        self.assertEqual(self.push_check(code=1)["outgoing"], 2)

    def test_merged_side_branch_still_in_outgoing_scope(self):
        self.remote()
        self.git("switch", "-qc", "topic")
        self.stage("prior", "unrelated")
        self.git("commit", "-qm", "unrelated")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "-s", "ours", "--no-ff", "-m", "join", "topic")
        self.assertFalse(self.git("diff", self.base, "HEAD"))
        self.assertEqual(self.push_check("--allow", "app", code=1)["outgoing"], 2)

    def test_temp_stays_local_even_under_a_different_destination(self):
        self.remote()
        self.git("switch", "-qc", "temp-fix")
        self.stage("app", "experiment")
        self.check("commit")
        for destination in ("temp-fix", "main"):
            data = self.check("push", "--remote", "origin", "--branch", destination,
                              "--expected", self.base, "--main", self.base, code=1)
            self.assertIn("临时分支仅限本地", data["risks"])
        self.git("switch", "-q", "main")
        data = self.check("push", "--remote", "origin", "--branch", "temp-out",
                          "--first", "--main", self.base, code=1)
        self.assertIn("临时分支仅限本地", data["risks"])

    def test_member_identity_and_solo_dev(self):
        self.git("switch", "-qc", "dev")
        self.stage("app", "solo")
        self.check("commit", "--developer", "dev")
        self.check("commit", "--team", "--developer", "dev", code=1)
        self.check("commit", "--developer", "dev-li", code=1)
        self.check("commit", code=2)
        self.git("switch", "-qc", "dev-li")
        self.check("commit", "--developer", "dev-li")
        self.check("commit", "--developer", "dev-lin", code=1)
        self.check("commit", code=2)
        self.git("switch", "-qc", "dev-")
        self.check("commit", "--developer", "dev-", code=1)

    def test_personal_first_push_scans_since_main_and_checks_identity(self):
        self.remote()
        self.git("switch", "-qc", "dev-li")
        args = ("--remote", "origin", "--branch", "dev-li", "--first", "--main", self.base)
        self.check("push", *args, code=2)
        self.check("push", *args, "--developer", "dev-lin", code=1)
        self.check("push", *args, "--developer", "dev-li", "--expected", self.base, code=2)
        self.stage("app", "first")
        self.git("commit", "-qm", "work")
        report = self.check("push", *args, "--developer", "dev-li", "--allow", "app")
        self.assertEqual((report["relation"], report["outgoing"], report["main_included"]),
                         ("new", 1, True))
        self.assertIsNone(report["expected"])
        self.git("commit", "--allow-empty", "-qm", MARKER)
        self.git("commit", "--allow-empty", "-qm", "clean")
        self.check("push", *args, "--developer", "dev-li", code=1)

    def test_main_must_be_current_on_first_and_later_push(self):
        self.remote()
        self.git("branch", "dev-li")
        self.stage("main-only", "new")
        self.git("commit", "-qm", "new main")
        tip = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "dev-li")
        self.stage("app", "mine")
        self.git("commit", "-qm", "work")
        args = ("--remote", "origin", "--branch", "dev-li", "--developer", "dev-li")
        for target in (("--first",), ("--expected", self.base)):
            self.check("push", *args, *target, code=2)
            self.check("push", *args, *target, "--main", tip[:7], code=2)
            report = self.check("push", *args, *target, "--main", tip, code=1)
            self.assertFalse(report["main_included"])
        self.git("merge", "-q", "--no-edit", tip)
        for target in (("--first",), ("--expected", self.base)):
            self.assertTrue(self.check("push", *args, *target, "--main", tip)["main_included"])

    def test_reverse_merge_expires_on_target_advance(self):
        self.remote()
        self.git("branch", "dev-li")
        self.git("switch", "-qc", "dev")
        self.stage("dev-only", "peer")
        self.git("commit", "-qm", "peer")
        tip = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "dev-li")
        self.stage("app", "mine")
        self.git("commit", "-qm", "work")
        args = ("--branch", "dev", "--developer", "dev-li")
        self.check("merge", *args, "--expected", self.base)
        self.assertFalse(self.check("merge", *args, "--expected", tip, code=1)["target_included"])
        self.check("merge", *args, "--expected", "0" * len(tip), code=2)
        self.git("merge", "-q", "--no-edit", tip)
        self.assertTrue(self.check("merge", *args, "--expected", tip)["target_included"])
        self.check("merge", "--branch", "dev-li", "--developer", "dev-li", "--expected", tip, code=1)
        self.check("merge", "--branch", "dev", "--expected", tip, code=2)
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "dev")
        args = ("--remote", "origin", "--branch", "dev", "--main", self.base, "--expected", tip)
        self.check("push", *args, "--integrated", source, code=1)
        self.git("merge", "-q", "--ff-only", source)
        self.check("push", *args, "--integrated", source)
        self.check("push", *args, "--integrated", self.base, code=1)
        self.check("push", *args, "--developer", "dev-li", code=1)
        self.check("push", *args, code=2)

    def test_push_main_is_its_own_baseline(self):
        self.remote()
        self.assertTrue(self.push_check()["main_included"])
        self.git("commit", "--allow-empty", "-qm", "one")
        self.push_check("--main", self.git("rev-parse", "HEAD"), code=2)
        self.check("push", "--remote", "origin", "--branch", "main", "--first", code=2)

    def test_team_mode_requires_role_without_blocking_local_temporary_work(self):
        self.remote()
        self.stage("app", "unexpected")
        self.check("commit", "--team", code=2)
        self.push_check("--team", code=2)
        for name in ("test", "dev_li", "feature"):
            self.git("switch", "-qc", name)
            self.check("commit", "--team", code=2)
        self.git("switch", "-qc", "temp-local")
        self.check("commit", "--team")
        self.git("switch", "-qc", "temp-")
        self.check("commit", "--team", code=1)

    def test_existing_tracking_ref_contradicts_first_publication(self):
        self.remote()
        self.git("switch", "-qc", "dev-li")
        self.git("update-ref", "refs/remotes/origin/dev-li", self.base)
        self.check("push", "--remote", "origin", "--branch", "dev-li", "--first",
                   "--main", self.base, "--developer", "dev-li", code=2)

    def test_member_only_integrates_own_branch_into_dev(self):
        self.remote()
        self.git("branch", "dev")
        self.git("switch", "-qc", "dev-li")
        self.stage("app", "member")
        self.git("commit", "-qm", "member")
        source = self.git("rev-parse", "HEAD")
        args = ("--team", "--expected", self.base)
        own = ("--developer", "dev-li")
        self.check("merge", *args, *own, "--branch", "dev")
        self.check("merge", *args, "--branch", "dev", code=2)
        self.check("merge", *args, "--branch", "dev", "--developer", "dev-lin", code=1)
        for target in ("main", "test", "dev-peer", "other"):
            self.check("merge", *args, *own, "--branch", target, code=1)
            self.check("merge", *args, *own, "--role", "lead", "--branch", target, code=1)
        self.git("switch", "-q", "dev")
        self.git("merge", "-q", "--ff-only", source)
        push = (*args, "--branch", "dev", "--main", self.base, "--remote", "origin")
        self.check("push", *push, "--integrated", source, *own)
        self.check("push", *push, "--integrated", source, code=2)
        self.git("branch", "dev-lin", self.base)
        self.check("push", *push, "--integrated", source, "--developer", "dev-lin", code=1)
        self.check("push", *push, "--developer", "dev", code=1)
        self.check("push", "--branch", "dev", "--main", self.base, "--remote", "origin",
                   "--expected", self.base, "--developer", "dev")  # 已确认单人直用 dev
        self.git("switch", "-q", "dev-li")
        self.git("commit", "--allow-empty", "-qm", "later")
        self.git("switch", "-q", "dev")
        self.check("push", *push, "--integrated", source, *own, code=1)
        self.check("push", *push, "--integrated", source, "--developer", "dev-li~1", code=2)

    def candidate(self):
        self.remote()
        self.git("branch", "test")
        self.git("switch", "-qc", "dev")
        self.stage("app", "source")
        self.git("commit", "-qm", "verified")
        self.git("push", "-q", "origin", "dev", "test")
        return self.git("rev-parse", "HEAD")

    def test_lead_requires_local_temp_and_stage_specific_records(self):
        a = self.candidate()
        args = ("--team", "--remote", "origin", "--expected", self.base)
        lead = (*args, "--role", "lead")
        submit = ("--branch", "test", "--self-tested", a)
        self.check("merge", *lead, *submit, code=1)  # 不在共享 dev 反合
        self.git("switch", "-qc", "temp-test-a")
        self.check("merge", *args, *submit, code=1)
        self.check("merge", *lead, "--branch", "test", code=2)
        self.check("merge", *lead, *submit, "--tested", a, code=2)
        self.check("merge", *lead, *submit)
        release = ("--branch", "main", "--self-tested", a)
        self.check("merge", *lead, *release, code=2)
        self.check("merge", *lead, *release, "--tested", a, code=1)  # 尚未送测
        self.check("merge", *lead, *release, "--tested", self.base, code=1)
        self.git("branch", "--set-upstream-to", "origin/dev")
        self.check("merge", *lead, *submit, code=1)
        self.git("switch", "-q", "test")
        self.git("merge", "-q", "--ff-only", a)
        self.check("push", *args, *submit, "--integrated", a, "--main", self.base, code=1)
        self.check("push", *lead, *submit, "--integrated", a, "--main", self.base, code=1)
        self.git("push", "-q", "origin", "test")
        self.check("merge", *lead, *release, "--tested", a, code=1)  # test 本身不能上线
        self.git("switch", "-qc", "temp-main-a", a)
        self.check("merge", *lead, *release, "--tested", a)
        self.check("merge", *args, "--role", "member", *release, "--tested", a, code=1)
        self.check("merge", "--role", "lead", "--developer", "dev", *submit, code=2)

    def test_record_only_accepts_one_passed_unreleased_pair(self):
        a = self.candidate()
        self.git("switch", "-q", "test")
        self.git("merge", "-q", "--ff-only", a)
        self.git("push", "-q", "origin", "test")
        self.git("switch", "-qc", "temp-release", a)
        target = ("--team", "--remote", "origin", "--branch", "main", "--expected", self.base)
        lead = (*target, "--role", "lead")
        line = f"dev={a} test={a} 结论=通过 main=-"
        self.check("merge", *lead, "--record", line)
        for result in ("待测", "未通过", "阻塞"):
            self.check("merge", *lead, "--record", line.replace("通过", result), code=1)
        self.check("merge", *lead, "--record", line.replace("main=-", "main=" + a), code=1)
        for invalid in (line.replace(a, a[:8]), line + " 结论=未通过", line + "\n" + line,
                        line.replace("通过", "有条件通过"), MARKER):
            self.check("merge", *lead, "--record", invalid, code=2)
        for extra in (("--record", line), ("--self-tested", a), ("--tested", a)):
            self.check("merge", *lead, "--record", line, *extra, code=2)
        self.check("merge", *target, "--role", "member", "--record", line, code=1)
        self.check("status", "--record", line, code=2)
        self.check("merge", "--team", "--role", "lead", "--branch", "test",
                   "--expected", self.base, "--record", line, code=2)
        self.check("merge", *lead, "--record", line.replace("test=" + a, "test=" + self.base), code=1)

    def test_isolated_delivery_excludes_parallel_test_and_later_dev(self):
        self.repo = self.repo.rename(self.root / "开发 worktree")
        a = self.candidate()
        self.stage("C", "later")
        self.git("commit", "-qm", "C")
        self.git("push", "-q", "origin", "dev")
        c = self.git("rev-parse", "dev")
        self.git("switch", "-q", "test")
        self.stage("B", "other version")
        self.git("commit", "-qm", "B")
        self.git("push", "-q", "origin", "test")
        b = self.git("rev-parse", "test")
        lead = ("--team", "--role", "lead", "--remote", "origin")
        submit = (*lead, "--branch", "test", "--expected", b)
        self.git("switch", "-qc", "temp-test-a", a)
        self.check("merge", *submit, "--self-tested", a, code=1)  # 尚未反合
        self.git("merge", "-q", "--no-edit", b)
        s = self.git("rev-parse", "HEAD")
        self.check("merge", *submit, "--self-tested", a)
        self.check("merge", *submit, "--self-tested", c, code=1)
        self.git("switch", "-q", "test")
        self.git("merge", "-q", "--ff-only", s)
        delivery = self.check("push", *submit, "--self-tested", a, "--integrated", s, "--main", self.base)
        self.assertEqual(delivery["record_draft"], f"dev={a} test={s} 结论=待测 main=-")
        self.git("push", "-q", "origin", "test")
        self.assertEqual(self.git("rev-parse", "origin/test"), s)
        self.git("commit", "--allow-empty", "-qm", "later test")
        self.git("push", "-q", "origin", "test")
        self.git("switch", "-q", "main")
        self.stage("fix", "production")
        self.git("commit", "-qm", "fix")
        main = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "main")
        release = (*lead, "--branch", "main", "--expected", main)
        for name, wrong in (("delivery", s), ("latest", c), ("other", b)):
            self.git("switch", "-qc", "temp-" + name, wrong)
            self.git("merge", "-q", "--no-edit", main)
            self.check("merge", *release, "--self-tested", a, "--tested", s, code=1)
            self.check("merge", *release, "--self-tested", wrong, "--tested", s, code=1)
        self.git("switch", "-qc", "temp-main-a", a)
        self.git("merge", "-q", "--no-edit", main)
        approved = ("--self-tested", a, "--tested", s)
        verified = self.check("merge", *release, *approved)["head"]
        record = delivery["record_draft"].replace("待测", "通过")
        self.assertEqual(self.check("merge", *release, "--record", record)["head"], verified)
        for wrong in (record.replace(a, c), record.replace(s, self.git("rev-parse", "test"))):
            self.check("merge", *release, "--record", wrong, code=1)
        self.check("merge", *release, "--self-tested", a, "--tested",
                   self.git("rev-parse", "test"), code=1)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-edit", verified)
        legacy = self.check("push", *release, *approved, "--integrated", verified)
        self.assertNotIn("record_draft", legacy)  # 不凭旧接口的版本号代填结论
        args = (*release, "--integrated", verified, "--record")
        self.check("push", *args, delivery["record_draft"], code=1)
        self.check("push", *args, record, "--allow", "unrelated", code=1)
        draft = self.check("push", *args, record)["record_draft"]
        m = self.git("rev-parse", "main")
        self.assertNotIn(m, (a, s, verified))
        self.assertEqual(draft, f"dev={a} test={s} 结论=通过 main={m}")
        self.assertEqual(self.git("rev-parse", "origin/main"), main)
        self.push_check("--team", "--integrated", verified, expected=main, code=1)
        self.check("push", *release, "--self-tested", a, "--integrated", verified, code=2)
        self.check("push", *release, *approved, "--integrated", s, code=1)
        self.git("push", "-q", "origin", "main")
        self.assertEqual(self.git("rev-parse", "origin/main"), m)
        self.check("push", *args, draft, code=1)
        self.assertEqual(self.git("ls-tree", "--name-only", "main").splitlines(), ["app", "fix"])
        self.assertEqual(self.git("show", "main:app"), "source")
        for excluded in (b, c):
            self.git("merge-base", "--is-ancestor", excluded, "main", code=1)
        self.assertEqual(self.git("rev-parse", "dev"), c)
        self.assertNotIn("temp-", self.git("ls-remote", "--heads", "origin"))

    def test_verified_source_does_not_cover_later_commits_or_changed_merge_tree(self):
        source = self.candidate()
        self.git("branch", "temp-test", source)
        self.git("switch", "-q", "test")
        self.git("merge", "-q", "--no-ff", "--no-edit", source)
        args = ("--team", "--role", "lead", "--remote", "origin", "--branch", "test",
                "--main", self.base, "--expected", self.base, "--integrated", source,
                "--self-tested", source)
        draft = self.check("push", *args)["record_draft"]
        self.git("push", "-q", "origin", "test")
        result = self.git("rev-parse", "test")
        self.assertNotEqual(result, source)
        self.assertEqual(draft, f"dev={source} test={result} 结论=待测 main=-")
        self.git("commit", "--allow-empty", "-qm", "unverified")
        self.check("push", *args, code=1)
        self.git("switch", "-qc", "temp-main", source)
        lead = ("--team", "--role", "lead", "--self-tested", source, "--tested", result)
        self.check("merge", *lead, "--branch", "main", "--remote", "origin", "--expected", self.base)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-commit", source)
        self.stage("unexpected", "not reviewed")
        self.git("commit", "-qm", "changed merge tree")
        report = self.push_check(*lead, "--integrated", source, code=1)
        self.assertEqual(report["risks"], ["合入结果与已验源或目标不符，另核提交、亲本及内容"])


if __name__ == "__main__":
    unittest.main()
