"""成员专用。install 信任首个已核实来源，sync 仅快进规则，bind 显式接入项目，check 复用只读预检。"""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
MAIN = "refs/heads/main"
FILES = {"README.md", "team_skill.py", "git-workflow/SKILL.md",
         "git-workflow/references/branches.md", "git-workflow/references/conflicts.md",
         "git-workflow/references/recovery.md", "git-workflow/scripts/git_preflight.py",
         "git-workflow/tests/test_git_preflight.py"}
NAME = "team-git-workflow"


class Stop(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise Stop(reason)


def check_config():
    # 宿主可能按 HTTPS 站点传入凭据配置。只核键名，不读取或输出凭据。
    count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    safe = re.compile(r"(?:credential\.https://[^\s@]+\.(?:helper|usehttppath)|"
                      r"http\.https://[^\s@]+\.(?:proactiveauth|followredirects))", re.I)
    require(0 <= count <= len(os.environ) and all(
        safe.fullmatch(os.environ.get(f"GIT_CONFIG_KEY_{i}", "")) for i in range(count)),
        "存在未核实的外部 Git 配置")


def git(repo, *args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    cmd = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
           "-c", "submodule.recurse=false", "-c", "fetch.recurseSubmodules=false", *args]
    return subprocess.run(cmd, cwd=repo, env=env, timeout=60, capture_output=True, check=True).stdout


def value(*args):
    return git(ROOT, *args).decode("utf-8").rstrip("\r\n")


def regular(root, path):
    """拒绝链接、Windows 目录联接、已有非普通文件和越界路径。"""
    for parent in (path, *path.parents):
        if parent == root:
            break
        require(not parent.is_symlink(), "目标路径存在链接")
        if parent.exists():
            info = parent.lstat()
            require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    "目标路径存在重解析点")
    require(path.resolve() == path and (not path.exists() or path.is_file()), "目标路径异常")


def contents(ref):
    found = {}
    for row in git(ROOT, "ls-tree", "-rz", ref).split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            require(meta.startswith(b"100644 blob "), "规则包含非常规文件")
            found[name.decode()] = meta.split()[2].decode()
    require(found.keys() == FILES, "发布清单不符，保留原版本")
    files = {name: git(ROOT, "cat-file", "blob", oid) for name, oid in found.items()}
    validate_payload(files)
    return files


def validate_payload(files):
    """维护端和成员端使用同一份内容契约，只解析，不执行待检文件。"""
    require(files.keys() == FILES, "发布清单不符")
    require(all(data.strip() and b"\0" not in data for data in files.values())
            and files["git-workflow/SKILL.md"].splitlines()[:2] == [b"---", b"name: git-workflow"],
            "规则包不完整")
    for name, data in files.items():
        data.decode("utf-8")
        if name.endswith(".py"):
            compile(data, name, "exec")


def clean(head):
    require(value("symbolic-ref", "HEAD") == MAIN and value("rev-parse", "HEAD") == head,
            "仅支持已安装的 main，版本变化请重试")
    require(not value("status", "--porcelain", "--untracked-files=all", "--ignored")
            and all(x.startswith(b"H ") for x in git(ROOT, "ls-files", "-v").splitlines()),
            "规则目录有本地改动或隐藏项，保留现场")
    for name, blob in contents(head).items():
        path = ROOT / name
        regular(ROOT, path)
        require(path.read_bytes().replace(b"\r\n", b"\n") == blob.replace(b"\r\n", b"\n"),
                "本地规则与提交不符")


def sync(install):
    base = value("rev-parse", "HEAD")
    clean(base)
    remote = value("config", "--get-all", "remote.origin.url")
    valid = (Path(remote).is_absolute() and not remote.startswith(("//", "\\\\"))) or re.fullmatch(
        r"(?:(?:https://|ssh://git@)[\w.-]+(?::\d+)?/|git@[\w.-]+:)[\w./-]+", remote)
    require(valid and not any(c in remote for c in "\r\n\t")
            and value("remote", "get-url", "--all", "origin") == remote, "源地址异常")
    root = value("rev-list", "--max-parents=0", base)
    require("\n" not in root and value("rev-parse", "--is-shallow-repository") == "false"
            and not value("rev-list", "--merges", "-1", base), "要求完整独立线性历史")
    pin = ROOT / ".git" / "team-origin"
    regular(ROOT, pin)
    source = json.dumps([remote, root]).encode()
    if pin.exists():
        require(pin.read_bytes() == source, "来源已变化，停止更新")
    else:
        require(install, "未安装，请先核对可信来源再运行 install")
    git(ROOT, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "origin", MAIN)
    head = value("rev-parse", "FETCH_HEAD")
    require(value("rev-parse", "refs/remotes/origin/main") == head, "规则版本变化，请重试")
    client_changed = False
    if head != base:
        git(ROOT, "merge-base", "--is-ancestor", base, head)
        require(not value("rev-list", "--merges", base + ".." + head), "分发历史出现合并")
        client_changed = bool(value("diff", "--name-only", base, head, "--", "team_skill.py"))
        contents(head)
        clean(base)
        git(ROOT, "merge", "--ff-only", "--no-autostash", head)
        clean(head)
    if not pin.exists():
        with pin.open("xb") as stream:
            stream.write(source)
    return root, dict(status="updated" if head != base else "current", commit=head, client_changed=client_changed,
                      entry=str(ROOT / "git-workflow" / "SKILL.md"))


def write_entry(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        tmp.write(data)
    try:
        temp.chmod(stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def project(repo, root, bind, solo):
    require(repo and repo.resolve(strict=True) == Path(os.fsdecode(
        git(repo, "rev-parse", "--show-toplevel").rstrip(b"\r\n"))).resolve(), "需业务仓库根目录")
    repo = repo.resolve()
    require(repo != ROOT and repo not in ROOT.parents and ROOT not in repo.parents, "项目和规则目录须独立")
    require(not (repo / "AGENTS.override.md").exists(), "需先核对项目覆盖规则")
    updates = {}
    originals = {}
    mode = "单人直用 dev" if solo else "多人各用 dev-xxx"
    for host, doc in ((".agents", "AGENTS.md"), (".claude", "CLAUDE.md")):
        rel = f"{host}/skills/{NAME}/SKILL.md"
        line = f"- Git 操作使用项目 [{NAME}]({rel})。写入前核对当前规则版本，失败停写，不降级。"
        rule = repo / doc
        entry = repo / rel
        for path in (rule, entry):
            regular(repo, path)
        old = rule.read_bytes() if rule.exists() else b""
        originals[rule] = old if rule.exists() else None
        originals[entry] = None
        text = old.decode("utf-8-sig")
        if line not in text.splitlines():
            require(bind and NAME not in text and "git-workflow" not in text, "项目规则缺失或冲突")
            nl = b"\r\n" if b"\r\n" in old else b"\n"
            updates[rule] = old + (nl * 2 if old else b"") + line.encode() + nl
        existing = entry.read_text(encoding="utf-8") if entry.exists() else None
        if not bind and host == ".agents" and existing and "协作模式为单人直用 dev。" in existing:
            solo = True
            mode = "单人直用 dev"
        body = f"""---
name: {NAME}
description: 本项目 Git 状态、提交、分支、推送、合并、送测与回退。排除表单和事务。
---

本项目规则根提交 `{root}`。协作模式为{mode}。先开发再提交时，验证后才触发本技能。只读查状态、历史可离线。
写前用 macOS/Linux 的 `python3` 或 Windows PowerShell 的 `py -3` 加以下参数。
1. `-I -X utf8 -B "$HOME/.team-skills/team_skill.py" sync`，核 root 与上方一致，再读返回的 entry 和相关引用。只复用同一 commit 的已读规则。
2. 写前执行 `-I -X utf8 -B "$HOME/.team-skills/team_skill.py" check --repo "<项目根>" --loaded <已读完整提交号> --action <动作>`。commit、正合 merge、push 沿用规则参数，自动按项目模式处理 --team。其它写操作用 write 只核版本，另核授权与行为。
3. 退出 3 重读新版本并重新判断，其他非零暂停写入。不得改用个人副本、旧参数放行上线或跳过核验。更新规则不授予项目写权限。
"""
        if existing is not None:
            require(existing == body, "项目入口不同，需人工核对")
        else:
            require(bind, "项目入口缺失")
            updates[entry] = body.encode()
    if updates:
        require(not git(repo, "status", "--porcelain", "--untracked-files=all"), "项目不干净，暂停接入")
        for path in updates:
            rel = path.relative_to(repo).as_posix()
            rc = subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=repo, timeout=10).returncode
            require(rc == 1, "项目忽略了接入路径，请先评估")
        written = []
        try:
            for path, data in updates.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                regular(repo, path)
                require((path.read_bytes() if path.exists() else None) == originals[path], "接入时项目已变")
                write_entry(path, data)
                written.append(path)
        except (OSError, Stop):
            for path in reversed(written):
                regular(repo, path)
                if path.read_bytes() == updates[path]:
                    if originals[path] is None:
                        path.unlink()
                    else:
                        write_entry(path, originals[path])
            raise
    return [p.relative_to(repo).as_posix() for p in updates], solo


def run():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("command", choices=["install", "sync", "bind", "check"])
    p.add_argument("--loaded", help="本会话已读取的完整规则提交号")
    p.add_argument("--repo", type=Path)
    p.add_argument("--solo", action="store_true", help="仅限接入时明确指定单人开发")
    p.add_argument("--action", choices=["write", "commit", "merge", "push"])
    args, rest = p.parse_known_args()
    require(not any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
            "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_NAMESPACE", "GIT_CONFIG_PARAMETERS")), "存在外部 Git 参数")
    check_config()
    require(ROOT == (Path.home().resolve() / ".team-skills") and (ROOT / ".git").is_dir()
            and (ROOT / ".git").resolve() == ROOT / ".git", "需独立克隆至用户目录 .team-skills")
    check = args.command == "check"
    require((not args.solo or args.command == "bind")
            and bool(args.repo) == (check or args.command == "bind") and bool(args.action) == check
            and (not check or args.loaded) and (not rest or (check and args.action != "write")),
            "请核对入口、项目路径、动作和已读版本")
    lock = ROOT / ".git" / "team-sync.lock"
    with lock.open("x"):
        pass
    try:
        root, report = sync(args.command == "install")
        report["root"] = root
        if (args.loaded is not None and args.loaded != report["commit"]) or (args.repo and report["client_changed"]):
            return 3, dict(report, status="reload")
        if args.repo:
            report["changed"], solo = project(args.repo, root, args.command == "bind", args.solo)
        if check and args.action != "write":
            flags = {s.partition("=")[0] for s in rest if s.startswith("--")}
            require(not any("--tested".startswith(s) for s in flags), "上线须用 --record 提供测试单原行")
            direct = solo and args.action != "merge" and "--integrated" not in flags
            if direct:
                require("--developer" in flags and "--team" not in flags, "单人开发请指定本人开发分支")
            cmd = [sys.executable, "-I", "-X", "utf8", "-B", ROOT / "git-workflow/scripts/git_preflight.py",
                   *rest, *([] if direct else ["--team"]), "--repo", args.repo, "--action", args.action,
                   "--format", "json"]
            result = subprocess.run(cmd, capture_output=True, timeout=120)
            require(result.stdout, "预检参数或执行异常")
            return result.returncode, dict(report, preflight=json.loads(result.stdout))
        return 0, report
    finally:
        lock.unlink()


if __name__ == "__main__":
    try:
        code, output = run()
    except (Stop, OSError, ValueError, SyntaxError, subprocess.SubprocessError) as exc:
        code = 2
        output = dict(status="blocked", reason=str(exc) if isinstance(exc, Stop)
                      else "操作未确认，检查网络、权限、分叉、在途操作、锁与文件完整性")
    print(json.dumps(output, ensure_ascii=False))
    sys.exit(code)
