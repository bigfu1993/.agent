"""在现有项目没有任务卡时创建 Markdown 记录，并读取下一项可交付工作。"""

import argparse
import re
import sys
from pathlib import Path

DECISION_HEADING = "## 决策变更"
QUEUE_HEADING = "## 交付顺序"
TASK = re.compile(r"^- \[([ xX])\][ \t]+(\S.*)$")
SECTION = re.compile(r"^#{1,2}[ \t]+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def single_line(value):
    """确保一个命令行字段只占模板的一行。"""
    value = value.strip()
    if not value or len(value.splitlines()) != 1:
        raise argparse.ArgumentTypeError("请输入一行非空文字")
    return value


def create_card(path, title, goal, items):
    """按已知目标生成卡片，保留已有文件内容。"""
    queue = "".join(f"- [ ] {item}\n" for item in items)
    content = (
        f"# {title}\n\n"
        "## 目标与范围\n\n"
        f"- 目标｜{goal}\n"
        "- 本次边界与权威依据｜\n"
        "- 负责人｜\n\n"
        f"{DECISION_HEADING}\n\n"
        "- 已确认与依据｜\n- 设计依据与重评条件｜\n- 替代的旧判断与影响范围｜\n- 待决与复验项｜\n\n"
        f"{QUEUE_HEADING}\n\n"
        f"{queue}"
        "<!-- 按优先顺序写顶层复选项。受阻项及依赖它的事项以 **阻塞** 开头并记录原因。 -->\n\n"
        "## 实现边界\n\n"
        "- 真实入口、权威源、裁决与写入方、生效点｜\n"
        "<!-- 涉及契约、权限或持久数据变化时，补充影响、兼容性与恢复方式。 -->\n\n"
        "## 功能验收\n\n"
        "- 正反例、各入口应见结果与禁止副作用｜\n"
        "- 复现步骤、环境与实测结果｜\n"
    )
    with path.open("x", encoding="utf-8") as card:
        card.write(content)


def visible_lines(lines):
    """识别卡片中的块级注释和代码围栏，避免把示例标题和任务当成正文。"""
    fence = ""
    comment = False
    for line in lines:
        if comment:
            comment = "-->" not in line
            continue
        marker = FENCE.match(line)
        if fence:
            # 结束标记须同类、至少与起始标记等长，且没有语言标识等后缀。
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
        elif line.lstrip().startswith("<!--"):
            comment = "-->" not in line
        else:
            yield line
    if fence or comment:
        raise ValueError("代码围栏或注释未闭合，请核实任务卡")


def show_decisions(lines):
    """仅展示原卡的决定和待决，不从队列推断授权。兼容旧卡。"""
    active = False
    for line in lines:
        if SECTION.match(line):
            if active:
                break
            active = line.rstrip() == DECISION_HEADING
        elif active and line.strip():
            print(line)


def report_next_item(path, decisions=False):
    """只读取任务队列。依赖未满足的事项由执行者先标记为阻塞。"""
    original = path.read_text(encoding="utf-8-sig").splitlines()
    lines = visible_lines(original)
    if decisions:
        # 汇报前核完整卡片，防止示例截断或同名章节掩盖另一处待决。
        body = list(lines)
        for heading in (QUEUE_HEADING, DECISION_HEADING):
            if sum(line.rstrip() == heading for line in body) > 1:
                raise ValueError(f"重复小节「{heading[3:]}」，请核实任务卡")
        lines = iter(body)
    if not any(line.rstrip() == QUEUE_HEADING for line in lines):
        raise ValueError(f"找不到「{QUEUE_HEADING[3:]}」小节")

    candidate = None
    blocked = []
    checked = 0
    for line in lines:
        if SECTION.match(line):
            break
        task = TASK.match(line)
        if not task:
            continue
        mark, item = task.groups()
        if mark.lower() == "x":
            checked += 1
        elif item.startswith("**阻塞**"):
            blocked.append(item)
        elif candidate is None:
            candidate = item
            if not decisions:
                break

    if decisions:
        show_decisions(body)
    if candidate is not None:
        if decisions and blocked:
            print("仍有阻塞，请核对候选项的前置依赖与授权。")
            for item in blocked:
                print(f"- {item}")
        print(candidate)
    elif blocked:
        print("暂无可执行项。队列中的阻塞原因如下。")
        for item in blocked:
            print(f"- {item}")
    elif checked:
        print(f"交付顺序中的 {checked} 项已勾选，请按实测证据收口。")
    else:
        print("交付顺序暂无条目。")


def main():
    """解析创建或读取任务卡的命令，报告输入和文件错误。"""
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="action", required=True)
    create = subcommands.add_parser("new", help="创建任务卡")
    create.add_argument("file", type=Path, help="新 Markdown 文件路径")
    create.add_argument("--title", type=single_line, required=True, help="任务标题")
    create.add_argument("--goal", type=single_line, required=True, help="可观察的交付目标")
    create.add_argument("--item", type=single_line, action="append", default=[], help="一项可独立验收的结果，可重复")
    next_item = subcommands.add_parser("next", help="从任务卡读取下一项")
    next_item.add_argument("file", type=Path, help="任务卡路径")
    next_item.add_argument("--decisions", action="store_true", help="显示决策、待决和未解除的阻塞，再列候选项")
    args = parser.parse_args()

    try:
        if args.action == "new":
            create_card(args.file, args.title, args.goal, args.item)
            print(f"已创建任务卡 {args.file}")
        else:
            report_next_item(args.file, args.decisions)
    except FileExistsError:
        print(f"任务卡已存在，请在原文件维护 {args.file}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"任务卡操作失败｜{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
