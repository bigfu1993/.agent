"""记录命令执行状态。passed 仅表示命令正常退出，断言与跳过数以项目报告为准。"""

import argparse
from datetime import datetime, timezone
import json
import os
import shutil
import stat
import xml.etree.ElementTree as ET
from os import SEEK_END
from pathlib import Path
import signal
import subprocess
import sys
from time import monotonic


STATUS_LABELS = {
    "passed": "命令执行成功",
    "failed": "命令执行失败",
    "not_started": "未启动",
    "interrupted": "中断",
}
INTERRUPT_SIGNALS = (-signal.SIGINT, -signal.SIGTERM)


def resolve_command(command: list[str], cwd: Path) -> list[str]:
    """Windows 按受信 PATH 查找工具，显式相对路径以被检查目录为准。"""
    if os.name != "nt":
        return command
    name, *args = command
    if os.path.dirname(name):
        candidate = shutil.which(str(cwd / name))
    else:
        # 不让调用目录中偶然同名的批处理抢在 PATH 前面。
        candidate = None
        for folder in os.get_exec_path():
            if Path(folder).is_absolute():
                candidate = shutil.which(os.path.join(folder, name))
                if candidate:
                    break
    if not candidate:
        raise FileNotFoundError(f"未在指定路径或 PATH 找到命令 {name}")
    # 批处理由系统命令解释器读取。遇到可能二次解释的文字，拒绝启动，
    # 调用方可改用原生可执行文件和脚本入口传递任意参数。
    if Path(candidate).suffix.lower() in (".cmd", ".bat"):
        if any(c in value for value in (candidate, *args) for c in '&|<>^%!"\r\n'):
            raise OSError("批处理参数含命令解释符，请使用原生程序和脚本入口")
    return [candidate, *args]


def run_command(command: list[str], cwd: Path) -> int:
    """将包装器收到的终止请求转发给前台命令，并等待其退出。"""
    process = None
    interrupted = False
    forwarded = False

    def forward_termination(_signum, _frame):
        nonlocal interrupted, forwarded
        interrupted = True
        if process is not None and not forwarded:
            forwarded = True
            try:
                process.terminate()
            except ProcessLookupError:
                pass

    previous_handler = signal.signal(signal.SIGTERM, forward_termination)
    try:
        with subprocess.Popen(resolve_command(command, cwd), cwd=str(cwd)) as process:
            if interrupted:
                forward_termination(signal.SIGTERM, None)
            returncode = process.wait()
    finally:
        signal.signal(signal.SIGTERM, previous_handler)

    return -signal.SIGTERM if interrupted else returncode


def signature(path):
    """记录报告文件身份和更新时间，未产生本轮报告时拒用旧结果。"""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("报告需为普通文件")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def junit_counts(node):
    """汇总嵌套套件，分别核对各层声明，避免父子计数相加。"""
    tag = node.tag.split("}")[-1]
    if tag not in ("testsuite", "testsuites"):
        raise ValueError("非测试套件")
    counts = dict(tests=0, skipped=0, failures=0, errors=0)
    for child in node:
        kind = child.tag.split("}")[-1]
        if kind in ("testsuite", "testsuites"):
            for key, number in junit_counts(child).items():
                counts[key] += number
        elif kind == "testcase" and tag == "testsuite":
            counts["tests"] += 1
            labels = {part.tag.split("}")[-1] for part in child}
            status = child.get("status", "").lower()
            if "error" in labels or status == "error":
                counts["errors"] += 1
            elif "failure" in labels or status in ("failed", "failure"):
                counts["failures"] += 1
            elif "skipped" in labels or status in ("notrun", "disabled", "skipped"):
                counts["skipped"] += 1
            elif (status not in ("", "passed", "success", "run") or
                  labels - {"properties", "system-out", "system-err"}):
                raise ValueError("未识别的用例结果")
        elif kind not in ("properties", "system-out", "system-err"):
            raise ValueError("未识别的套件内容")
    for key, number in counts.items():
        if key in node.attrib and int(node.attrib[key]) != number:
            raise ValueError("报告计数不符")
    return counts


def inspect_junit(path, previous):
    """仅输出状态和数字，不回显报告内的用例或失败正文。"""
    try:
        current = signature(path)
        if current is None:
            return {"state": "missing"}
        if current == previous:
            return {"state": "stale"}
        text = path.read_text(encoding="utf-8-sig")
        if "<!DOCTYPE" in text or "\x00" in text:
            raise ValueError("不支持的 XML")
        values = junit_counts(ET.fromstring(text))
        if current != signature(path):
            raise ValueError("报告读取中发生变化")
    except (ET.ParseError, OSError, ValueError, RecursionError):
        return {"state": "invalid"}
    executed = values["tests"] - values["skipped"]
    if values["failures"] or values["errors"]:
        state = "failed"
    elif not values["tests"]:
        state = "empty"
    elif not executed:
        state = "all_skipped"
    else:
        state = "passed"
    return dict(state=state, executed=executed, **values)


def main() -> int:
    """按原参数启动前台命令，保留实际退出状态和可复查的执行摘要。"""
    parser = argparse.ArgumentParser(
        description=f"{__doc__}证据文件的相对路径以调用位置为基准。",
        usage="%(prog)s --label TEXT [--cwd PATH] [--evidence FILE] [--junit FILE] -- COMMAND [ARGS...]",
        allow_abbrev=False,
    )
    parser.add_argument("--label", required=True, help="验收项名称")
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="命令工作目录，默认当前目录")
    parser.add_argument("--evidence", type=Path, help="追加结果的 JSONL 文件，默认仅在终端报告")
    parser.add_argument("--junit", type=Path, help="核本次命令生成的 JUnit XML，相对 --cwd")
    arguments = sys.argv[1:]
    separator = arguments.index("--") if "--" in arguments else len(arguments)
    options = parser.parse_args(arguments[:separator])
    command = arguments[separator + 1:]
    if not command or not command[0]:
        parser.error("请在 -- 后指定验收命令")
    if not options.label.strip():
        parser.error("验收项名称不能为空")

    evidence = None
    try:
        cwd = options.cwd.resolve()
        if options.junit:
            report = cwd / options.junit
            previous = signature(report)
            if options.evidence and (options.evidence.resolve() == report.resolve() or
                                     (previous and options.evidence.exists() and options.evidence.samefile(report))):
                raise ValueError("报告与留证文件必须分开")
        if options.evidence:
            evidence = options.evidence.open("a+b", buffering=0)
            if evidence.seek(0, SEEK_END):
                evidence.seek(-1, SEEK_END)
                if evidence.read(1) != b"\n":
                    raise OSError("证据文件末行缺少换行，请确认末条记录完整并补齐换行后重试")
    except (OSError, RuntimeError, ValueError) as error:
        if evidence is not None:
            evidence.close()
        print(f"验收命令未启动。无法准备执行目录或证据文件：{error}", file=sys.stderr)
        return 2

    started_at = datetime.now(timezone.utc)
    start = monotonic()
    status = "not_started"
    try:
        returncode = run_command(command, cwd)
    except KeyboardInterrupt:
        exit_code = 130
        status = "interrupted"
    except OSError as error:
        missing_command = isinstance(error, FileNotFoundError) and error.filename != str(cwd)
        exit_code = 127 if missing_command else 126
        print(f"验收命令未启动（工作目录 {cwd}）：{error}", file=sys.stderr)
    else:
        exit_code = returncode if returncode >= 0 else 128 - returncode
        if returncode in INTERRUPT_SIGNALS:
            status = "interrupted"
        else:
            status = "passed" if returncode == 0 else "failed"

    duration = round(monotonic() - start, 3)
    record = {
        "label": options.label,
        "cwd": str(cwd),
        "started_at": started_at.isoformat(),
        "duration_seconds": duration,
        "status": status,
        "exit_code": exit_code,
    }
    if options.junit:
        tests = inspect_junit(report, previous) if status != "not_started" else {"state": "not_started"}
        record["tests"] = tests
        print("JUnit｜" + json.dumps(tests, separators=(",", ":")), file=sys.stderr)
        if tests["state"] != "passed":
            exit_code = exit_code or 1
    if evidence is not None:
        try:
            with evidence:
                line = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
                if evidence.write(line) != len(line):
                    raise OSError("证据记录未完整写入")
        except (OSError, UnicodeError) as error:
            print(f"验收证据写入失败。{STATUS_LABELS[status]}，退出码 {exit_code}。{error}", file=sys.stderr)
            return exit_code or 1

    print(f"{options.label}｜{STATUS_LABELS[status]}｜命令退出码 {record['exit_code']}｜{duration:.3f} 秒", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
