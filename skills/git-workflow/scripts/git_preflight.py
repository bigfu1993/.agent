"""离线核对工作树、暂存快照、反合结果或待推历史。不能证明远端新鲜或已执行 pull。"""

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


def branch_policy(args, report):
    """按调用方已确认的成员分支核对开发归属，不从账号或分支名推断本人身份。"""
    branch = report["branch"]
    if args.action == "push" and any(b.startswith("temp-") for b in (branch, args.branch or "")):
        report["risks"].append("临时分支仅限本地")
        return
    integration = args.action == "merge" or args.integrated is not None
    if any(x is not None for x in (args.role, args.self_tested, args.tested)) and not (args.team and integration):
        raise Incomplete("角色与测试证据仅用于团队正合及其推送")
    if args.integrated is not None and (args.action != "push" or args.first):
        raise Incomplete("合入结果只用于已有目标分支的推送")
    if args.team and integration:
        if args.action == "merge" and args.branch in ("test", "main"):
            if not re.fullmatch(r"temp-[^/]+", branch) or report["upstream"]:
                report["risks"].append("负责人须在无上游的本地 temp-xxx 反合，禁止在共享分支操作")
        return  # 来源、角色和版本在正合及推送两个入口统一核对。
    if args.action == "commit" and branch.startswith("temp-") and args.developer is None:
        if not re.fullmatch(r"temp-[^/]+", branch):
            report["risks"].append("临时分支名无效")
        return
    if args.integrated is not None:
        if args.developer is not None:
            raise Incomplete("非团队合入结果不能混用开发分支")
        if branch not in ("main", "test", "dev"):
            report["risks"].append("不能把个人分支作为核心分支合入结果")
    elif args.developer is not None:
        if args.team and branch == "dev":
            report["risks"].append("多人开发不能直接在 dev 提交或推送，须从本人分支合入")
        elif not re.fullmatch(r"dev(?:-[^/]+)?", args.developer) or branch != args.developer:
            report["risks"].append("当前分支与已确认的本人开发分支不符或命名无效")
    elif args.team or args.action == "merge" or branch == "dev" or branch.startswith("dev-"):
        raise Incomplete("需指定本人开发分支，推送核心分支合入结果时提供已验源提交")


def commit_id(git, oid, head):
    """仅接受与当前仓库格式一致的完整提交号。"""
    if not oid or len(oid) != len(head) or not OID.fullmatch(oid.encode()):
        raise Incomplete("需提供已实查的完整提交号")
    if git("cat-file", "-t", oid).strip() != b"commit":
        raise Incomplete("指定对象不是提交")
    return oid


def includes(git, head, tip):
    """区分祖先关系不成立与 Git 查询失败。"""
    try:
        git("merge-base", "--is-ancestor", tip, head)
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 1:
            return False
        raise
    return True


def reverse_merge(git, args, report):
    """核对正合前的最新目标，实际反合记录仍需另核。"""
    if args.branch == report["branch"]:
        report["risks"].append("正合的源和目标不能相同")
    if args.branch.startswith("temp-"):
        report["risks"].append("临时分支不能作为团队正合目标")
    tip = commit_id(git, args.expected, report["head"])
    report.update(expected=tip, target_included=includes(git, report["head"], tip))
    if not report["target_included"]:
        report["risks"].append("源提交未包含最新目标，需重新反合并验证")
    if args.team:
        team_merge(git, args, report, report["head"], tip)


def shape(git, oid):
    tree, *parents = git("show", "-s", "--no-notes", "--no-show-signature",
                         "--format=%T %P", oid, "--").decode().split()
    return tree, parents


def verify_result(git, head, source, base):
    """只认可已验源的快进或保留双方亲本、内容未变的正合。"""
    if not includes(git, source, base):
        return False
    if head == source:
        return True
    tree, parents = shape(git, head)
    return parents == [base, source] and tree == git("rev-parse", source + "^{tree}").decode().strip()


def from_candidate(git, source, candidate, target):
    """只接受指定 dev 版本本身（已含目标），或从该版本直接反合本次目标。"""
    if includes(git, target, candidate):
        return False  # 已送达，不接受把目标本身或额外提交当作新版本。
    if includes(git, candidate, target):
        return source == candidate
    return shape(git, source)[1] == [candidate, target]


def test_landing(git, result, candidate):
    """还原送测时的快进或双亲正合。仅为祖先不能证明该次送测的版本。"""
    if result == candidate:
        return True
    parents = shape(git, result)[1]
    if len(parents) != 2:
        return False
    base, source = parents
    if base == candidate:  # 反合后 test 快进至反合结果
        return from_candidate(git, result, candidate, source)
    return verify_result(git, result, source, base) and from_candidate(git, source, candidate, base)


def ref_tip(git, ref):
    """只取确切引用，拒绝把分支名解析为提交表达式。"""
    return git("show-ref", "--verify", "--hash", ref).decode().strip()


def team_merge(git, args, report, source, target):
    """两个入口使用同一合入权限表。身份、分支归属和测试结论由调用方独立核实。"""
    risks = report["risks"]
    if args.branch == "dev":
        if args.self_tested is not None or args.tested is not None:
            raise Incomplete("个人合入 dev 不混用送测或上线参数")
        if not args.developer:
            raise Incomplete("需提供已确认的本人分支 dev-xxx")
        if (not re.fullmatch(r"dev-[^/]+", args.developer)
                or (args.action == "merge" and report["branch"] != args.developer)
                or ref_tip(git, "refs/heads/" + args.developer) != source):
            risks.append("只能将本人 dev-xxx 的已验提交合入 dev")
        return
    if args.branch not in ("test", "main") or args.role != "lead" or args.developer is not None:
        risks.append("成员仅可将本人分支合入 dev，送测和上线限负责人从已验 dev 版本操作")
        return
    if not args.remote or args.remote.startswith("-") or args.remote not in git("remote").decode().splitlines():
        raise Incomplete("需指定已核实并刷新 dev、test 引用的远端")
    if not args.self_tested:
        raise Incomplete("缺少自测通过的 dev 完整提交号")
    candidate = commit_id(git, args.self_tested, source)
    tracking = "refs/remotes/" + args.remote + "/"
    if not includes(git, ref_tip(git, tracking + "dev"), candidate):
        risks.append("自测提交不在已核远端 dev 历史中")
    if not from_candidate(git, source, candidate, target):
        risks.append("源提交与指定 dev 版本或本次反合目标不符")
    if args.action == "push":
        refs = git("for-each-ref", "--points-at=" + source, "--format=%(refname) %(upstream)",
                   "refs/heads/temp-*").splitlines()
        if not any(re.fullmatch(rb"refs/heads/temp-[^/ ]+ ", ref) for ref in refs):
            risks.append("未找到指向已验源的无上游本地 temp-xxx")
    if args.branch == "main":
        if not args.tested:
            raise Incomplete("缺少测试通过记录对应的 test 送测落点")
        tested = commit_id(git, args.tested, source)
        if not includes(git, ref_tip(git, tracking + "test"), tested) or not test_landing(git, tested, candidate):
            risks.append("test 送测记录与指定 dev 版本不符")
    elif args.tested is not None:
        raise Incomplete("送测不混用上线测试记录")


def outbound(git, args, report):
    if not args.remote or (args.first and (args.expected is not None or args.branch == "main")):
        raise Incomplete("需指定远端，首发不得伪造同名旧值或跳过 main 核对")
    if args.branch != report["branch"]:
        report["risks"].append("目标与当前分支不同")
    if args.remote.startswith("-") or args.remote not in git("remote").decode().splitlines():
        raise Incomplete("远端名无效或未配置")
    if args.first:
        tracking = f"refs/remotes/{args.remote}/{args.branch}"
        if tracking.encode() in git("for-each-ref", "--format=%(refname)", tracking).splitlines():
            raise Incomplete("已有同名跟踪记录，核实是否曾发布或被删除")
    urls = git("remote", "get-url", "--push", "--all", args.remote).splitlines()
    report["push_targets"] = len(urls)
    if len(urls) != 1 or not urls[0]:
        report["risks"].append("推送地址不唯一或为空")
    if urls != git("remote", "get-url", "--all", args.remote).splitlines():
        report["risks"].append("读写地址不同，核对实际目标")
    if git("config", "--type=bool", "--default=false", "--get",
           f"remote.{args.remote}.mirror").strip() == b"true":
        report["risks"].append("镜像推送会扩大范围")
    head = report["head"]
    if args.branch == "main" and args.main is not None and args.main != args.expected:
        raise Incomplete("main 的两个实查值不一致")
    main = commit_id(git, args.expected if args.branch == "main" else args.main, head)
    report.update(main=main, main_included=includes(git, head, main))
    if not report["main_included"]:
        report["risks"].append("未包含最新 main，合入并复验后再推送")
    # 首发没有同名旧值。以远端已公开的 main 为界检查新增可达历史。
    base = main if args.first else commit_id(git, args.expected, head)
    if args.integrated is not None:
        source = commit_id(git, args.integrated, head)
        if args.team:
            team_merge(git, args, report, source, base)
        if not verify_result(git, head, source, base):
            report["risks"].append("合入结果与已验源或目标不符，另核提交、亲本及内容")
    left, right = map(int, git("rev-list", "--left-right", "--count",
                               base + "..." + head).split())
    relation = ("diverged" if right else "behind") if left else ("ahead" if right else "equal")
    report.update(incoming=left, outgoing=right, expected=args.expected,
                  relation="new" if args.first else relation)
    if left and not args.first:
        report["risks"].append("远端有本地未包含的提交")
    if not right:
        return b""
    return git("log", base + ".." + head, "--format=%H", "--raw", "-z",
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


def read_record(args, report):
    """同一行代替两次手填提交号。状态由测试记录提供，脚本不推断测试结论。"""
    if (not args.team or args.branch != "main" or args.action not in ("merge", "push")
            or (args.action == "push" and args.integrated is None)):
        raise Incomplete("测试单仅用于团队合入 main 及其结果推送")
    if len(args.record) != 1 or args.self_tested is not None or args.tested is not None:
        raise Incomplete("只传一行测试记录，不能与单独的版本参数混用")
    oid = OID.pattern.decode("ascii")
    match = re.fullmatch(rf"dev=({oid})[ \t]+test=({oid})[ \t]+结论=(待测|通过|未通过|阻塞)[ \t]+main=(-|{oid})",
                         args.record[0].strip(" \t"))
    if not match:
        raise Incomplete("需完整单行 dev=<提交号> test=<提交号> 结论=<待测|通过|未通过|阻塞> main=-")
    args.self_tested, args.tested, verdict, landed = match.groups()
    if verdict != "通过":
        report["risks"].append("本次送测尚无通过结论")
    if landed != "-":
        report["risks"].append("该记录已有 main 合入结果，请核回执，勿重复操作")


def check(args, report):
    git = reader(args.repo.resolve(strict=True))
    before = snapshot(git)
    worktree(*before, report)
    if args.record:
        read_record(args, report)
        if report["risks"]:
            return
    if args.action == "status":
        return
    if args.action != "push" and (args.first or args.main is not None):
        raise Incomplete("首发和主线参数仅用于推送预检")
    branch_policy(args, report)
    if args.action in ("merge", "push"):
        if not args.branch or not OID.fullmatch(report["head"].encode()):
            raise Incomplete("需核实目标分支和本地提交")
        git("check-ref-format", "refs/heads/" + args.branch)
        if git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise Incomplete("浅克隆，历史可能不完整")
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
    elif args.action == "merge":
        reverse_merge(git, args, report)
        raw = b""
    else:
        raw = outbound(git, args, report)
    inspect_objects(git, inspect_changes(raw, args, report), report)
    if before != snapshot(git):
        report["unknown"].append("检查期间状态变化，重新核对")
    # 仅给通过全部检查的目标分支生成草稿。HEAD 是正合结果，可能不同于反合源。
    if (args.team and args.action == "push" and args.integrated and args.role == "lead"
            and (args.branch == "test" or args.record) and report["relation"] == "ahead"
            and not report["risks"] and not report["unknown"]):
        head = report["head"]
        fields = (f"test={head} 结论=待测 main=-" if args.branch == "test"
                  else f"test={args.tested} 结论=通过 main={head}")
        report["record_draft"] = f"dev={args.self_tested} {fields}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="工作树根目录")
    parser.add_argument("--action", choices=("status", "commit", "merge", "push"), default="status",
                        help="仅查看本地概况、暂存内容、反合结果或待推历史")
    parser.add_argument("--format", choices=("summary", "json"), default="summary")
    parser.add_argument("--allow", action="append", default=[], help="允许的仓库相对文件路径，可重复")
    parser.add_argument("--remote", help="远端名称")
    parser.add_argument("--branch", help="目标分支短名")
    parser.add_argument("--expected", help="已独立核实的目标分支完整提交号")
    parser.add_argument("--team", action="store_true", help="多人开发及团队正合必传，单人直用 dev 时省略")
    parser.add_argument("--role", choices=("member", "lead"), help="团队正合角色，默认成员，负责人用 lead")
    parser.add_argument("--self-tested", help="自测通过的 dev 提交号，送测和上线使用同一个值")
    parser.add_argument("--tested", help="上线时指定测试通过记录对应的 test 送测落点提交号")
    parser.add_argument("--record", action="append", help="上线复用测试单一行，替代 --self-tested 和 --tested")
    parser.add_argument("--developer", help="已确认的本人开发分支 dev-xxx，单人直用 dev 时传 dev")
    parser.add_argument("--integrated", help="推送核心分支合入结果时给出已验证的源提交号")
    parser.add_argument("--main", help="实查远端 main 完整提交号，推 main 本身复用 --expected")
    parser.add_argument("--first", action="store_true", help="已确认首次创建同名远端分支，替代 --expected")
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
            if "record_draft" in report:
                print("测试单草稿（远端结果核实后再登记）")
                print(report["record_draft"])
        for key in ("risks", "unknown"):
            for line in report[key][:8]:
                print(key, line)
            if len(report[key]) > 8:
                print(key, "更多项见 --format json")
    return code


if __name__ == "__main__":
    sys.exit(main())
