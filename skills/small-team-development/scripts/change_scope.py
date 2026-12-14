"""查看 Git 仓库的工作树和已提交变更范围。"""

import argparse
import os
import subprocess
import sys


def git(repo, *arguments):
    """按指定目录读取 Git 输出，保持索引只读。"""
    # Git hook 可能设置这些变量并覆盖调用者指定的仓库。
    environment = os.environ.copy()
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        environment.pop(name, None)
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *arguments],
        cwd=repo,
        env=environment,
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="surrogateescape",
    ).stdout.removesuffix("\n")


def print_section(title, contents):
    """展示当前 scope 内的结果，并标明空项。"""
    print(f"\n{title}")
    print(contents or "没有匹配的改动。")


def main():
    """从仓库根目录执行同一范围的状态和差异查询。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="Git 工作树内的目录")
    parser.add_argument("--since", metavar="REV", help="对照 HEAD 的基准提交")
    parser.add_argument(
        "--path", action="append", default=[], metavar="PATHSPEC",
        help="从仓库根匹配的 Git 路径，可重复使用",
    )
    args = parser.parse_args()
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
        print(error.stderr.strip() or "Git 无法完成变更检查。", file=sys.stderr)
        return error.returncode
    except OSError as error:
        print(f"无法运行 Git：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
