"""预览或发布已验证的 Git Skill，只从本仓 main 的提交对象读取白名单。"""

import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parents[1]
FILES = {name: "git-workflow/" + name for name in (
    "SKILL.md", "references/branches.md", "references/conflicts.md",
    "references/recovery.md", "scripts/git_preflight.py", "tests/test_git_preflight.py",
)}
FILES.update({"scripts/team_skill.py": "team_skill.py", "references/team.md": "README.md"})
MESSAGE = "发布团队 Git 协作规则"
MAIN = "refs/heads/main"
AUTHOR = "team-skills"
EMAIL = "publisher@example.invalid"


class Stop(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Stop(message)


def git(root, *args):
    # 不接受外部索引、替换对象或作者信息，凭据仍交给已有 Git / SSH 配置。
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    env.update(GIT_AUTHOR_NAME=AUTHOR, GIT_COMMITTER_NAME=AUTHOR,
               GIT_AUTHOR_EMAIL=EMAIL, GIT_COMMITTER_EMAIL=EMAIL)
    options = [] if root == SOURCE else [
        "-c", "core.autocrlf=false", "-c", "core.attributesFile=" + os.devnull]
    return subprocess.run(["git", "--no-optional-locks", *options, *args],
                          cwd=root, capture_output=True, timeout=90, check=True, env=env).stdout


def tree(root, ref, *paths):
    result = {}
    for row in git(root, "ls-tree", "-rz", ref, "--", *paths).split(b"\0"):
        if row:
            desc, path = row.split(b"\t", 1)
            require(desc.startswith(b"100644 blob "), "发布文件类型异常")
            result[path.decode()] = desc.split()[2].decode()
    return result


def snapshot():
    require(git(SOURCE, "symbolic-ref", "HEAD").strip() == MAIN.encode() and
            not git(SOURCE, "status", "--porcelain", "--untracked-files=all"),
            "仅发布已提交、干净的 main")
    blobs = tree(SOURCE, "HEAD", *FILES)
    require(blobs.keys() == FILES.keys(), "提交中缺少必需文件")
    return {FILES[p]: git(SOURCE, "cat-file", "blob", oid) for p, oid in blobs.items()}


def validate(files):
    # 只加载维护端已提交的校验器，远端对象不检出、不执行。
    path = SOURCE / "scripts/team_skill.py"
    require(not path.is_symlink() and path.read_bytes().replace(b"\r\n", b"\n") ==
            files["team_skill.py"].replace(b"\r\n", b"\n"), "本地校验器与提交不符")
    client = runpy.run_path(str(path))
    require("Stop" in client and callable(client.get("validate_payload")), "维护端缺少成员校验器")
    try:
        client["check_config"]()
        client["validate_payload"](files)
    except client["Stop"] as exc:
        raise Stop(str(exc)) from None


def preflight(repo, action, *options):
    command = [sys.executable, "-I", "-B", repo / FILES["scripts/git_preflight.py"],
               "--repo", repo, "--action", action, "--format", "json", *options]
    for path in FILES.values():
        command.extend(("--allow", path))
    report = subprocess.run(command, capture_output=True, timeout=90)
    require(report.returncode == 0, f"{action} 预检阻断，核对白名单、内容和仓库状态")


def origin(repo, remote):
    local = Path(remote).is_absolute() and not remote.startswith(("//", "\\\\"))
    require(local or re.fullmatch(
        r"(?:(?:https://|ssh://git@)[\w.-]+(?::\d+)?/|git@[\w.-]+:)[\w./-]+", remote),
        "远端仅接受本地绝对路径、Git SSH 或无凭据 HTTPS")
    require(not any(c in remote for c in "\r\n\t") and ".." not in Path(remote).parts, "远端路径异常")
    if local:
        path = Path(remote).resolve(strict=True)
        require(git(path, "rev-parse", "--is-bare-repository").strip() == b"true", "本地目标需为裸仓")
        remote = path.as_posix()
    git(repo, "remote", "add", "origin", remote)
    for opts in ([], ["--push"]):
        require(git(repo, "remote", "get-url", "--all", *opts, "origin").splitlines()
                == [os.fsencode(remote)], "读写地址不唯一或被重写")


def target(repo, initial):
    refs = {ref: oid.decode() for oid, ref in
            (row.split() for row in git(repo, "ls-remote", "origin").splitlines())}
    if initial:
        require(not refs, "--initial 仅用于核实无引用的空仓")
        return None
    base = refs.get(MAIN.encode())
    require(base and set(refs) <= {b"HEAD", MAIN.encode()} and refs.get(b"HEAD", base) == base,
            "需核实只维护 main 的团队仓，空仓首发加 --initial")
    return base


def release(repo, args):
    require(not any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_NAMESPACE", "GIT_CONFIG_PARAMETERS")), "存在外部 Git 路径或配置")
    files = snapshot()
    validate(files)
    git(repo, "init", "-q", "--template=", "-b", "main")
    origin(repo, args.remote)
    base = target(repo, args.initial)
    if base:
        git(repo, "fetch", "--no-tags", "--no-recurse-submodules", "origin", MAIN)
        require(git(repo, "rev-parse", "--is-shallow-repository").strip() == b"false"
                and not git(repo, "rev-list", "--merges", "-1", base),
                "仅更新历史完整、无合并的团队主线")
        require(git(repo, "rev-parse", "FETCH_HEAD").strip().decode() == base
                and tree(repo, base).keys() == set(files)
                and git(repo, "log", "-1", "--no-show-signature", "--format=%an%n%ae%n%cn%n%ce%n%s",
                        base).decode().splitlines() == [AUTHOR, EMAIL, AUTHOR, EMAIL, MESSAGE],
                "远端已变化或不属于此分发流程")
        header = git(repo, "cat-file", "commit", base).partition(b"\n\n")[0]
        require(not re.search(rb"^gpgsig(?:-sha256)? ", header, re.M), "不接管已有签名的版本")
        git(repo, "update-ref", MAIN, base, "")
    for name, data in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    git(repo, "add", "--", *files)
    result_tree = git(repo, "write-tree").strip().decode()
    candidate = tree(repo, result_tree)
    require(candidate.keys() == files.keys() and
            all(git(repo, "cat-file", "blob", oid) == files[name] for name, oid in candidate.items()),
            "候选内容与源提交不一致")
    changed = git(repo, "diff", "--cached", "--name-only").decode().splitlines()
    report = dict(status="preview" if changed else "unchanged", base=base, commit=base, changed=changed)
    if not changed:
        return report
    preflight(repo, "commit")
    if not args.publish:
        return report
    git(repo, "commit", "-q", "--no-gpg-sign", "-m", MESSAGE)
    head = git(repo, "rev-parse", "HEAD").strip().decode()
    require(git(repo, "log", "-1", "--format=%T %P").decode().split() ==
            [result_tree] + ([base] if base else []), "发布树或亲本异常")
    # 空仓无可拉取的主线，已核查根提交的全部暂存内容、提交树及无父关系。
    if base:
        git(repo, "pull", "--no-rebase", "--no-squash", "--ff-only", "--no-autostash",
            "--no-recurse-submodules", "origin", MAIN)
        preflight(repo, "push", "--branch", "main", "--remote", "origin", "--expected", base)
    require(git(repo, "rev-parse", "HEAD").strip().decode() == head and snapshot() == files
            and target(repo, args.initial) == base, "版本已变，请重新预览")
    try:
        git(repo, "push", "--no-follow-tags", "--recurse-submodules=no", "origin", head + ":" + MAIN)
    except subprocess.SubprocessError:
        pass  # 未知回执只对账，不重复外写。
    require(target(repo, False) == head, "远端未确认本次提交，先对账")
    return dict(report, status="published", commit=head)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--remote", required=True)
    parser.add_argument("--initial", action="store_true", help="仅限首次创建空仓主线")
    parser.add_argument("--publish", action="store_true", help="实际发布，默认只预览")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            report = release(Path(tmp), args)
    except (Stop, OSError, subprocess.SubprocessError, ValueError, SyntaxError) as exc:
        print(json.dumps(dict(status="error", reason=str(exc) if isinstance(exc, Stop)
                              else "检查失败，请核对 Git、权限和实际远端状态")))
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
