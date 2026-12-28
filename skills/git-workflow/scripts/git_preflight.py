"""离线核对 Git 工作树、暂存快照或待推历史。结果只供复核，不授予写权限。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


OID = re.compile(rb"(?:[a-f0-9]{40}|[a-f0-9]{64})")
PRIVATE = re.compile(rb"(?i)(?:^|/)(?:\.env(?:\..+)?|id_(?:rsa|ed25519)|[^/]+\.(?:pem|p12|pfx|key))$")
SECRET = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    rb"\b(?:gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[\w-]{24,})|"
    rb"(?i:\b(?:https?|postgres(?:ql)?|mysql|mongodb|redis)://[^/\s:@]+:"
    rb"(?!<[^>]+>@|\$\{[^}]+\}@)[^/\s@]+@)"
)
# 字面值与环境变量分开处理，避免把代码引用、调用或文档占位符当作凭证。
KEY = rb"(?:password|passwd|secret|token|api[_-]?key|accesstoken|clientsecret)"
LITERAL = re.compile(rb"(?:\b|_)" + KEY + rb"""["']?[ \t]*[:=][ \t]*["']"""
                     rb"""(?!<[^>\r\n]+>["']|\$\{[^}\r\n]+\}["'])[^"'\r\n]{8,}["']""", re.I)
SETTING = re.compile(rb"^[ \t]*(?:export[ \t]+)?(?:[\w.-]+[_-])?" + KEY +
                     rb"[ \t]*[:=][ \t]*(?!(?:process\.env|os\.environ|import\.meta\.env)\b)"
                     rb"[\w+./@~-][\w+./@!~=-]{7,}[ \t]*(?:[#;].*)?\r?$", re.I | re.M)
OPERATIONS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
              "rebase-merge", "sequencer", "BISECT_START", "index.lock")


class Incomplete(Exception):
    """可安全展示的缺证原因。"""


def reader(repo):
    """不跟随外部索引、替换对象或按需下载，不把原始错误（可能含 URL）写入报告。"""
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    if any(k in env for k in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE",
                              "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")):
        raise Incomplete("存在外部 Git 路径或索引设置，请在正常工作树核对")
    options = ["--no-optional-locks", "-c", "core.fsmonitor=false",
               "-c", "core.untrackedCache=false", "-c", "core.hooksPath=" + os.devnull]

    def git(*args, data=None):
        return subprocess.run(["git", *options, *args], cwd=repo, input=data, env=env,
                              capture_output=True, check=True, timeout=45).stdout

    if Path(os.fsdecode(git("rev-parse", "--show-toplevel").removesuffix(b"\n"))).resolve() != repo:
        raise Incomplete("需指定当前工作树根目录")
    # status 也可能调用 clean/process 过滤器。关闭外部程序，过滤后的差异留给人工。
    for name in git("config", "--name-only", "--list", "-z").split(b"\0"):
        if re.fullmatch(rb"filter\..+\.(clean|process)", name):
            prefix = os.fsdecode(name.rsplit(b".", 1)[0])
            options.extend(["-c", os.fsdecode(name) + "=", "-c", prefix + ".required=false"])
    return git


def snapshot(git):
    data = git("status", "--branch", "--porcelain=v2", "-z", "--no-renames",
               "--untracked-files=all", "--ignore-submodules=dirty")
    gitdir = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir").removesuffix(b"\n")))
    return data, [x for x in OPERATIONS if (gitdir / x).exists()]


def worktree(data, ops, report):
    report["operations"] = ops
    if ops:
        report["risks"].append("有在途操作或写锁")
    deleted, untracked = set(), set()
    for row in data.split(b"\0"):
        if row.startswith(b"# branch."):
            key, value = row[9:].split(b" ", 1)
            if key in (b"oid", b"head", b"upstream"):
                field = {b"oid": "head", b"head": "branch", b"upstream": "upstream"}[key]
                report[field] = os.fsdecode(value)
        elif row.startswith(b"? "):
            report["untracked"] += 1
            untracked.add(row[2:])
        elif row.startswith(b"u "):
            report["conflicts"] += 1
        elif row.startswith(b"1 "):
            x, y = row[2:3], row[3:4]
            if x == b"D":
                deleted.add(row.split(b" ", 8)[8])
            report["staged"] += x != b"."
            report["unstaged"] += y != b"."
            report["mixed"] += b"." not in (x, y)
        elif row:
            raise Incomplete("工作树记录格式未知")
    report["mixed"] += len(deleted & untracked)
    if report["conflicts"]:
        report["risks"].append("存在未解决冲突")
    if report["branch"] == "(detached)":
        report["risks"].append("HEAD 游离，核对目标分支")


def outbound(git, args, report):
    if not (args.remote and args.branch and args.expected and
            OID.fullmatch(args.expected.encode()) and OID.fullmatch(report["head"].encode())):
        raise Incomplete("需提供已核远端、目标分支及其完整提交号，并确认本地已有提交")
    if args.branch != report["branch"]:
        report["risks"].append("目标与当前分支不同")
    if args.remote.startswith("-") or args.remote not in git("remote").decode().splitlines():
        raise Incomplete("远端名无效或未配置")
    urls = git("remote", "get-url", "--push", "--all", args.remote).splitlines()
    report["push_targets"] = len(urls)
    if len(urls) != 1 or not urls[0]:
        report["risks"].append("推送地址不唯一或为空")
    if urls != git("remote", "get-url", "--all", args.remote).splitlines():
        report["risks"].append("读写地址不同，核对实际目标")
    if git("config", "--type=bool", "--default=false", "--get",
           f"remote.{args.remote}.mirror").strip() == b"true":
        report["risks"].append("镜像推送会扩大范围")
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise Incomplete("浅克隆，历史可能不完整")
    if git("cat-file", "-t", args.expected).strip() != b"commit":
        raise Incomplete("目标对象不是提交")
    head = report["head"]
    left, right = map(int, git("rev-list", "--left-right", "--count",
                               args.expected + "..." + head).split())
    report.update(incoming=left, outgoing=right, expected=args.expected,
                  relation=("diverged" if right else "behind") if left else ("ahead" if right else "equal"))
    if left:
        report["risks"].append("远端有本地未包含的提交")
    if not right:
        return b""
    return git("log", args.expected + ".." + head, "--format=%H", "--raw", "-z",
               "--diff-merges=first-parent", "--root", "--no-renames", "--no-abbrev",
               "--no-notes", "--ignore-submodules=none", "--no-ext-diff", "--no-textconv", "--no-show-signature", "--")


def inspect_changes(raw, args, report):
    """逐个提交检查新增版本，含合并结果、删除路径和提交说明；不读磁盘上的同名文件。"""
    allowed = {os.fsencode(x) for x in args.allow}
    records = iter(raw.split(b"\0"))
    objects = {}
    label = "暂存区"
    commits = 0
    for item in records:
        item = item.lstrip(b"\n")
        if not item:
            continue
        if OID.fullmatch(item):
            commits += 1
            label = item[:12].decode()
            objects[item] = label
            continue
        if not item.startswith(b":"):
            raise Incomplete("差异记录不完整")
        _, mode, _, oid, _ = item.split()
        path = next(records, None)
        if not path or not OID.fullmatch(oid):
            raise Incomplete("差异路径或版本缺失")
        if allowed and path not in allowed:
            report["risks"].append(label + " 含范围外路径")
        if mode == b"000000":
            continue
        if mode == b"160000":
            report["unknown"].append(label + " 子模块需另验")
            continue
        if PRIVATE.search(path) and path.split(b"/")[-1].lower() != b".env.example":
            report["risks"].append(label + " 疑似私有文件")
        objects.setdefault(oid, label)
    if commits != report["outgoing"]:
        raise Incomplete("待推范围与已读提交数不一致")
    return objects


def inspect_objects(git, objects, report):
    """先查大小再分批读取；相同版本只查一次。仅输出归属和类别。"""
    if not objects:
        return
    rows = git("cat-file", "--batch-check", data=b"\n".join(objects) + b"\n").splitlines()
    batch, total = [], 0

    def read_batch():
        data = git("cat-file", "--batch", data=b"\n".join(batch) + b"\n")
        start = 0
        for expected in batch:
            end = data.index(b"\n", start)
            oid, kind, length = data[start:end].split()
            start = end + 1 + int(length)
            if oid != expected or start >= len(data) or data[start] != 10:
                raise Incomplete("对象读取不完整")
            contents = data[end+1:start]
            start += 1
            if kind == b"commit":
                contents = contents.partition(b"\n\n")[2]
            if SECRET.search(contents) or LITERAL.search(contents) or SETTING.search(contents):
                report["risks"].append(objects[oid] + " 疑似凭证 " + oid[:12].decode())
            if b"\0" in contents or contents.startswith(b"version https://git-lfs.github.com/spec/"):
                report["unknown"].append(objects[oid] + " 二进制或 LFS 内容需另验")
            report["checked"] += 1

    for row in rows:
        oid, kind, length = row.split()
        size = int(length)
        if size > 2 * 1024 * 1024 or kind not in (b"blob", b"commit"):
            report["unknown"].append(objects[oid] + " 大文件或特殊对象需另验")
            continue
        if batch and (total + size > 8 * 1024 * 1024 or len(batch) >= 512):
            read_batch()
            batch, total = [], 0
        batch.append(oid)
        total += size
    if len(rows) != len(objects):
        raise Incomplete("缺少对象")
    if batch:
        read_batch()


def check(args, report):
    git = reader(args.repo.resolve(strict=True))
    before = snapshot(git)
    worktree(*before, report)
    if args.action == "status":
        return
    if args.action == "commit":
        if any(entry.startswith(b"S ") for entry in git("ls-files", "-t", "-z").split(b"\0")):
            report["unknown"].append("存在跳过工作树的路径，需另核稀疏范围")
        if report["mixed"]:
            report["risks"].append("同一路径有暂存和未暂存改动")
        if not report["staged"]:
            report["risks"].append("无可提交的暂存内容")
        if report["conflicts"]:
            return
        raw = git("diff", "--cached", "--raw", "-z", "--no-renames", "--no-abbrev",
                  "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", "--")
        report["snapshot"] = hashlib.sha256(raw).hexdigest()
    else:
        raw = outbound(git, args, report)
    inspect_objects(git, inspect_changes(raw, args, report), report)
    if before != snapshot(git):
        report["unknown"].append("检查期间状态变化，重新核对")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="工作树根目录")
    parser.add_argument("--action", choices=("status", "commit", "push"), default="status",
                        help="仅查看本地概况、全暂存内容或相对给定目标的待推历史")
    parser.add_argument("--format", choices=("summary", "json"), default="summary")
    parser.add_argument("--allow", action="append", default=[], help="允许的仓库相对文件路径，可重复")
    parser.add_argument("--remote", help="远端名称")
    parser.add_argument("--branch", help="目标分支短名")
    parser.add_argument("--expected", help="已独立核实的目标分支完整提交号")
    args = parser.parse_args()
    report = dict(action=args.action, branch="", head="", upstream="", staged=0, unstaged=0,
                  untracked=0, mixed=0, conflicts=0, relation="unknown", outgoing=0,
                  checked=0, risks=[], unknown=[])
    try:
        check(args, report)
    except Incomplete as exc:
        report["unknown"].append(str(exc))
    except (OSError, subprocess.SubprocessError, KeyError, ValueError):
        report["unknown"].append("读取失败，请核对仓库、Git 版本、权限和本地对象")
    for key in ("risks", "unknown"):
        report[key] = list(dict.fromkeys(report[key]))
    code = 2 if report["unknown"] else int(bool(report["risks"]))
    for field in ("branch", "upstream"):
        if SECRET.search(os.fsencode(report[field])):
            report[field] = "<已脱敏>"
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=True, separators=(",", ":")))
    else:
        print(f'{args.action} {report["branch"]} {report["head"][:12]} '
              f'暂存 {report["staged"]} 未暂存 {report["unstaged"]} '
              f'未跟踪 {report["untracked"]} 混合 {report["mixed"]} 已查对象 {report["checked"]}')
        if args.action == "push":
            print(f'按给定目标比较 {report["relation"]} 待推 {report["outgoing"]}')
        if not code:
            print("已查范围内无阻断项")
        for key in ("risks", "unknown"):
            for line in report[key][:8]:
                print(key, line)
            if len(report[key]) > 8:
                print(key, "更多项见 --format json")
    return code


if __name__ == "__main__":
    sys.exit(main())
