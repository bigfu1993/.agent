"""查看 Git 仓库的工作树和已提交变更范围。"""

import argparse
from collections import deque
import io
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import subprocess
import sys


def git_bytes(repo, *arguments, data=None):
    """按指定目录读取 Git 输出，保持索引只读。"""
    # Git hook 可能设置这些变量并覆盖调用者指定的仓库。
    environment = os.environ.copy()
    environment["GIT_NO_LAZY_FETCH"] = "1"
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        environment.pop(name, None)
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *arguments],
        cwd=repo,
        env=environment,
        check=True,
        capture_output=True,
        input=data,
    ).stdout


def git(repo, *arguments):
    return git_bytes(repo, *arguments).decode("utf-8", "surrogateescape").removesuffix("\n")


def print_section(title, contents):
    """展示当前 scope 内的结果，并标明空项。"""
    print(f"\n{title}")
    print(contents or "没有匹配的改动。")


# 分类仅用于复核。从路径无法区分业务实现与静态声明时，由调用方校正。
JS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
SOURCE = JS + (".py", ".java", ".go", ".rs", ".cs", ".kt", ".swift", ".vue",
               ".c", ".cc", ".cpp", ".h", ".hpp", ".rb", ".php", ".sql", ".sh")
LIMIT = 1024 * 1024


def category(name):
    path = PurePosixPath(name.lower())
    dirs = set(path.parts[:-1])
    if dirs & {"generated", "__generated__", "dist", "vendor", "node_modules"} or ".generated." in path.name:
        return "generated"
    if dirs & {"tests", "test", "__tests__", "fixtures", "spec"} or re.search(
            r"(^test_|[._](test|spec)\.)", path.name):
        return "tests"
    if dirs & {"mock", "mocks", "__mocks__", "admin-mock"} or ".mock." in path.name:
        return "mock"
    if dirs & {"migrations", "migration"}:
        return "migration"
    if path.suffix in {".md", ".rst", ".adoc"}:
        return "docs"
    if dirs & {"scripts", "tools"}:
        return "tools"
    if path.suffix in {".json", ".csv", ".tsv", ".svg", ".css", ".scss"} or dirs & {"assets", "static"}:
        return "static"
    return "code" if path.suffix in SOURCE else "other"


def inventory(root, revision):
    """相对路径 → (字节数，历史对象 ID)。不跟随链接或进入子模块。"""
    files, skipped = {}, []
    if revision:
        output = git(root, "ls-tree", "-rlz", revision, "--")
        for entry in output.split("\0")[:-1]:
            meta, name = entry.split("\t", 1)
            mode, _, oid, size = meta.split()
            if mode.startswith("100"):
                files[name] = (int(size), oid)
            else:
                skipped.append(name)
    else:
        if git(root, "ls-files", "-u", "-z"):
            raise ValueError("存在未合并文件，不能可靠汇总。")
        names = git(root, "ls-files", "-vz", "--cached", "--others", "--exclude-standard")
        for entry in names.split("\0")[:-1]:
            if entry[0] == "S" or entry[0].islower():
                raise ValueError("存在稀疏检出或忽略变动的索引项，请改用提交区间审计。")
            name = entry[2:]
            path = Path(root, name)
            if path.parent.resolve() != path.parent:
                skipped.append(name)
                continue
            try:
                info = path.lstat()
            except (FileNotFoundError, NotADirectoryError):
                continue  # 索引中存在，工作树已删
            if stat.S_ISREG(info.st_mode):
                files[name] = (info.st_size, None)
            else:
                skipped.append(name)
    return files, skipped


def read_files(root, files, names):
    """历史内容批量按对象读取，工作树只读普通文件。"""
    batch = []
    size = 0
    for name in names:
        length, oid = files[name]
        if not oid:
            with open(Path(root, name), "rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) != length:
                raise ValueError("工作树正在变化，请重查。")
            yield name, data
        else:
            batch.append(name)
            size += length
            if size >= 4 * LIMIT or len(batch) >= 512:
                yield from blobs(root, files, batch)
                batch, size = [], 0
    if batch:
        yield from blobs(root, files, batch)


def blobs(root, files, names):
    request = "".join(files[name][1] + "\n" for name in names).encode()
    stream = io.BytesIO(git_bytes(root, "cat-file", "--batch", data=request))
    for name in names:
        length, oid = files[name]
        if stream.readline() != f"{oid} blob {length}\n".encode():
            raise ValueError("历史对象不完整。")
        yield name, stream.read(length)
        if stream.read(1) != b"\n":
            raise ValueError("历史对象长度异常。")


def numstat(output):
    entries = iter(output.split("\0")[:-1])
    for entry in entries:
        plus, minus, name = entry.split("\t", 2)
        old, new = (name, name) if name else (next(entries), next(entries))
        counts = (None, None) if plus == "-" else (int(plus), int(minus))
        yield new, (old, *counts)


def changes(root, base, end, paths, before, after):
    """首尾比较，历史模式锁定 Git 属性来源。附加空白差异候选。"""
    revs = [base, end] if end else [base]
    options = [f"--attr-source={end}"] if end else []
    options.extend(["diff", "--no-ext-diff", "--no-textconv", "--find-renames", "-z"])
    scope = [*revs, "--", *paths]
    result = dict(numstat(git(root, *options, "--numstat", *scope)))
    non_space = dict(numstat(git(root, *options, "--numstat", "-w", *scope)))
    whitespace = [n for n, (old, a, d) in result.items()
                  if old == n and n not in non_space and a and d]
    pure = set()
    if any(old != name for name, (old, _, _) in result.items()):
        names = iter(git(root, *options, "--name-status", *scope).split("\0")[:-1])
        for status in names:
            next(names)
            if status.startswith("R"):
                new = next(names)
                if status == "R100":
                    pure.add(new)
    if not end:
        include_untracked(root, result, paths, before, after, pure)
    return result, pure, whitespace


def include_untracked(root, result, paths, before, after, pure):
    """未暂存移动仅配对唯一同内容对象。重名或多份副本不能据此认定迁移。"""
    others = git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", *paths)
    removed = {}
    for name in result:
        if name in before and name not in after:
            removed.setdefault(before[name][1], []).append(name)
    added = {}
    for name in others.split("\0")[:-1]:
        if name in result:
            raise ValueError("同一路径同时删除和重建，请先核对索引与工作树。")
        if name not in after:
            continue
        if removed:
            oid = git(root, "hash-object", "--no-filters", "--", name)
            added.setdefault(oid, []).append(name)
        try:
            git(root, "diff", "--no-index", "--no-ext-diff", "--no-textconv",
                "--numstat", "-z", "--", os.devnull, "./" + name)
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1:
                raise
            plus, minus, _ = exc.stdout.split(b"\t", 2)
            result[name] = (name, None, None) if plus == b"-" else (name, int(plus), int(minus))
        else:
            result[name] = (name, 0, 0)
    for oid in removed.keys() & added.keys():
        if len(removed[oid]) == len(added[oid]) == 1:
            old, new = removed[oid][0], added[oid][0]
            del result[old]
            result[new] = (old, 0, 0)
            pure.add(new)


def summarize(delta, before, after, pure):
    totals, moves, removed, touched = {}, [], [], set()
    for new, (old, added, deleted) in delta.items():
        if old != new:
            moves.append([old, new])
        if old in before and old not in after:
            removed.append(old)
        if new in after:
            touched.add(new)
        if new in pure or (old not in before and new not in after):
            continue
        binary = added is None
        if binary:
            added = after.get(new, (0,))[0]
            deleted = before.get(old, (0,))[0]
        key = category(new) + (".bytes" if binary else ".lines")
        row = totals.setdefault(key, dict(added=0, deleted=0, net=0))
        row["added"] += added
        row["deleted"] += deleted
        row["net"] += added - deleted
    return totals, moves, removed, touched


def sample(items):
    return {"count": len(items), "sample": sorted(items)[:12]}


def windows(text):
    """连续五行实质代码，保留字面量和内部空格，排除纯标点、注释和导入。"""
    group = deque(maxlen=5)
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith(("#", "//", "/*", "*", "import ", "from ")) or not re.search(r"\w", line):
            group.clear()
            continue
        group.append((number, line))
        if len(group) == 5:
            block = "\n".join(value for _, value in group)
            if len(block) >= 100:
                yield block, group[0][0]


IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)['"](\.[^'"\n]+)['"]""")


def dependencies(name, text, files):
    # 忽略明确的类型声明和整行注释。混合导入、别名及运行时解析仍须复查。
    text = re.sub(r"(?m)^[ \t]*(?://|/\*|\*).*", "", text)
    text = re.sub(r"\b(?:import|export)\s+type\s+(?:\{[^}]*\}|[\w*]+)\s+from\s*", "", text)
    for spec in IMPORT.findall(text):
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), spec))
        candidates = [target]
        if target.endswith((".js", ".jsx", ".mjs", ".cjs")):
            candidates.extend(posixpath.splitext(target)[0] + ext for ext in JS)
        for prefix in (target, target + "/index"):
            candidates.extend(prefix + ext for ext in JS)
        for path in candidates:
            if path in files:
                yield path
                break


def cycles(graph, touched):
    """每个受影响入口至多报一条可回到自身的路径。"""
    for start in sorted(touched & graph.keys()):
        queue, parent = deque([start]), {start: None}
        while queue:
            node = queue.popleft()
            if start in graph[node]:
                route = [start, node]
                while parent[node] is not None:
                    node = parent[node]
                    route.append(node)
                yield route[::-1]
                break
            for other in sorted(graph[node] & graph.keys()):
                if other not in parent:
                    queue.append(other)
                    parent[other] = node


def scan(root, files, touched, terms, skipped):
    """只存变动文件的片段索引。旧引用始终跨目录查找，结果不回显源码。"""
    hits = {term: [] for term in terms}
    graph, index, matches = {}, {}, {}
    for name, content in read_files(root, files, sorted(
            (p for p, (size, _) in files.items() if size <= LIMIT),
            key=lambda p: (p not in touched, p))):
        if b"\0" in content:
            skipped.append(name)
            continue
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            skipped.append(name)
            continue
        for term, found in hits.items():
            if term in text:
                found.append(name)
        if not name.endswith(SOURCE) or category(name) not in ("code", "tools"):
            continue
        if name.endswith(JS):
            graph[name] = set(dependencies(name, text, files))
        for block, line in windows(text):
            if block in index:
                other, start = index[block]
                if other != name:
                    matches.setdefault((other, name), [other, start, name, line])
            elif name in touched:
                index[block] = (name, line)
    skipped.extend(p for p, (size, _) in files.items() if size > LIMIT)
    return {"references": {k: sample(v) for k, v in sorted(hits.items())},
            "similar": sample(matches.values()), "cycles": sample(list(cycles(graph, touched))),
            "skipped": sample(set(skipped))}


def audit(root, base, end, paths, terms):
    before, excluded = inventory(root, base)
    files, skipped = inventory(root, end)
    delta, pure, whitespace = changes(root, base, end, paths, before, files)
    totals, moves, removed, touched = summarize(delta, before, files, pure)
    requested = set(terms)
    terms = requested.copy()
    for old in set(removed) | {a for a, _ in moves}:
        terms.add(old)
        path = PurePosixPath(old)
        if path.suffix in SOURCE:
            terms.add(path.parent.name if path.stem == "index" else path.stem)
    terms.discard("")
    report = dict(base=base, end=end or "worktree", paths=paths, files=len(delta),
                  totals=totals, moves=sample(moves), removed=sample(removed),
                  whitespace_candidates=sample(whitespace),
                  manual_review=["范围与分类", "语义与维护点", "动态及外部依赖", "兼容与回退"])
    report.update(scan(root, files, touched, terms, skipped + excluded))
    # 大批删除时避免重复列出同一批文件。显式指定的符号始终保留样例。
    if len(terms - requested) > 12:
        refs = report["references"]
        report["auto_reference_counts"] = {k: refs.pop(k)["count"] for k in sorted(terms - requested)}
    output = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    print(output.encode("utf-8", "backslashreplace").decode("utf-8"))


def main():
    """从仓库根目录执行同一范围的状态和差异查询。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="Git 工作树内的目录")
    parser.add_argument("--since", metavar="REV", help="对照 HEAD 的基准提交")
    parser.add_argument(
        "--path", action="append", default=[], metavar="PATHSPEC",
        help="从仓库根匹配的 Git 路径，可重复使用",
    )
    parser.add_argument(
        "--audit", action="store_true",
        help="首尾差异及线索。JSON 每项最多列 12 例。跨目录查 UTF-8 文本，跳过非普通、含 NUL "
             "或超过 1 MiB 的文件。比较终点手写源码及工具连续五行至少 100 字符的相同片段，"
             "查 JS/TS 相对导入环。线索含既有问题，须复核归属。二进制增删分别为终点和起点字节数",
    )
    parser.add_argument("--until", metavar="REV", help="审计截止提交（Git 需支持 --attr-source），默认工作树")
    parser.add_argument("--old", action="append", default=[], help="终点查字面量，可重复。自动查删除及改名前路径和源码短名。"
                             "自动项超过 12 个只列文件数，指定 --old 展开样例")
    args = parser.parse_args()
    if (args.until is not None or args.old) and not args.audit:
        parser.error("--until 和 --old 仅适用于 --audit")
    if args.until is not None and args.since is None:
        parser.error("历史审计请同时指定 --since 与 --until")
    if any(not term.strip() for term in args.old):
        parser.error("--old 不能为空")
    paths = ["--", *args.path]
    diff = ["diff", "--stat", "--no-ext-diff", "--no-textconv", "--no-color"]

    try:
        root = git(args.repo, "rev-parse", "--show-toplevel")
        baseline = (
            git(root, "rev-parse", "--verify", "--end-of-options", f"{args.since}^{{commit}}")
            if args.since is not None else None
        )
        try:
            head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:
                raise
            head = None

        if args.audit:
            if not (baseline or head):
                parser.error("审计需要已有基线提交")
            end = (git(root, "rev-parse", "--verify", "--end-of-options", f"{args.until}^{{commit}}")
                   if args.until is not None else None)
            audit(root, baseline or head, end, args.path, args.old)
            return 0

        print(f"仓库：{root}")
        print_section(
            "工作树状态",
            git(root, "status", "--porcelain=v1", "--untracked-files=all", *paths),
        )
        print_section("已暂存差异", git(root, *diff, "--cached", *paths))
        print_section("未暂存差异", git(root, *diff, *paths))
        if head is None:
            print("\n当前分支还没有提交。")
        elif baseline is not None:
            print_section("已提交差异", git(root, *diff, baseline, head, *paths))
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode("utf-8", "replace").strip() or "Git 无法完成变更检查。", file=sys.stderr)
        return error.returncode
    except ValueError as error:
        print(f"无法完成审计：{error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"无法读取仓库：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
