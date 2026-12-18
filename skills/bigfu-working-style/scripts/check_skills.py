"""只读核对个人技能目录、内联本地链接与回归用例。Python 3.9+，依赖 PyYAML。"""

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

try:
    import yaml
except ImportError:
    yaml = None

BASELINE = Path(__file__).resolve().parents[1] / "tests" / "skill-cases.json"
TYPES = {"positive", "negative", "permission", "recovery"}
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LINK_START = re.compile(r"!?\[[^\[\]\n]*\]\(")
LINK_TARGET = re.compile(r"\s*(?:<([^>]+)>|((?:[^\s()]|\([^()\n]*\))+))"
                         r"""(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)""")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


def text_field(row, key):
    """校验非空字符串，拒绝把数值、空白或容器当作名称和用例。"""
    value = row.get(key) if isinstance(row, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} 缺失或不是非空字符串")
    return value.strip()


def read_name(entry):
    """只解析入口的 YAML 头，保留各宿主支持的扩展字段。"""
    if not entry.is_file():
        raise ValueError("缺少 SKILL.md 文件")
    with entry.open(encoding="utf-8-sig") as stream:
        if stream.readline().strip() != "---":
            raise ValueError("缺少 YAML 头")
        lines = []
        for line in stream:
            if line.rstrip() == "---":
                break
            lines.append(line)
        else:
            raise ValueError("YAML 头未闭合")
    # PyYAML 默认用后值覆盖同名字段。先核对顶层键，再安全解析元数据。
    loader = yaml.SafeLoader("".join(lines))
    try:
        node = loader.get_single_node()
        if not isinstance(node, yaml.MappingNode):
            raise ValueError("YAML 头须为字段映射")
        fields = [key.value for key, _ in node.value if isinstance(key, yaml.ScalarNode)]
        if len(set(fields)) != len(node.value):
            raise ValueError("YAML 头字段重复或键格式错误")
        header = loader.construct_document(node)
    finally:
        loader.dispose()
    name = text_field(header, "name")
    text_field(header, "description")
    if name != header["name"] or not NAME.fullmatch(name) or len(name) > 64 or name != entry.parent.name.lower():
        raise ValueError("名称须为小写字母、数字和单连字符，至多 64 字符，且匹配目录名")
    return name


def check_links(doc, report):
    """按文档位置检查行内链接的文件部分，不访问网络或解析示例代码。"""
    fence = ""
    for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
        marker = FENCE.match(line)
        if marker:
            marks, tail = marker.groups()
            if not fence:
                fence = marks
            elif marks.startswith(fence) and not tail.strip():
                fence = ""
            continue
        if fence:
            continue
        line = re.sub(r"(`+).*?\1", "", line)
        for start in LINK_START.finditer(line):
            match = LINK_TARGET.match(line, start.end())
            if not match:
                report["errors"].append(f"{doc}:{number} 内联链接格式异常")
                continue
            target = re.split(r"[?#]", match[1] or match[2], 1)[0]
            if not target or re.match(r"[a-zA-Z][\w+.-]*:|//", target):
                continue
            report["links"] += 1
            if not (doc.parent / unquote(target)).exists():
                report["errors"].append(f"{doc}:{number} 本地引用失效 {target}")
    if fence:
        report["errors"].append(f"{doc} 代码围栏未闭合")


def discover(roots, report):
    """同一物理目录只扫描一次，独立副本即使内容一致也须报告。"""
    seen = set()
    sources = {}
    errors = report["errors"]
    for root in roots:
        try:
            folders = sorted(root.expanduser().iterdir())
        except OSError as exc:
            errors.append(f"{root} 无法读取目录 ({exc.strerror})")
            continue
        for folder in folders:
            if folder.name.startswith("."):
                continue
            try:
                actual = folder.resolve(strict=True)
                if not actual.is_dir():
                    continue
                # 两端都保留空的 synced 占位目录。有内容或是链接时照常检查。
                if folder.name == "synced" and not folder.is_symlink() and not any(actual.iterdir()):
                    continue
                if actual in seen:
                    report["aliases"] += 1
                    continue
                seen.add(actual)
                name = read_name(actual / "SKILL.md")
                if name in sources:
                    errors.append(f"{name} 重复来源 {sources[name]} 和 {actual}")
                else:
                    sources[name] = actual
                for doc in sorted(actual.rglob("*.md")):
                    if doc.is_file():
                        check_links(doc, report)
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                line = f" 第 {mark.line + 1} 行" if mark else ""
                errors.append(f"{folder}/SKILL.md YAML 无效{line}")
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f"{folder} {exc}")
    report["skills"] = len(sources)
    if not sources:
        errors.append("没有可核验的个人技能")
    return set(sources)


def check_baseline(path, names, report):
    """核对基线结构与覆盖。语义、真实触发及副作用须独立验证。"""
    path = path.expanduser()
    if not path.is_file():
        raise ValueError("找不到基线文件")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("skills"), list):
        raise ValueError("基线须提供 version 1 及 skills 数组")
    text_field(data, "baseline")
    covered, ids = set(), set()
    errors = report["errors"]
    for index, row in enumerate(data["skills"], 1):
        try:
            name = text_field(row, "name")
            key = text_field(row, "id")
            if name in covered or key in ids:
                raise ValueError(f"{key} 或 {name} 重复")
            covered.add(name)
            ids.add(key)
            kinds, prompts = set(), set()
            if not isinstance(row.get("cases"), list):
                raise ValueError("cases 须为数组")
            for case in row["cases"]:
                kind = text_field(case, "type")
                prompt = text_field(case, "prompt")
                text_field(case, "expected")
                if kind not in TYPES or kind in kinds or prompt in prompts:
                    raise ValueError(f"{name} 用例重复或类型无效 {kind}")
                kinds.add(kind)
                prompts.add(prompt)
                report["cases"] += 1
            if TYPES - kinds:
                errors.append(f"{name} 缺少用例 {', '.join(sorted(TYPES - kinds))}")
        except ValueError as exc:
            errors.append(f"基线第 {index} 个技能 {exc}")
    errors.extend(f"{name} 未覆盖" for name in sorted(names - covered))
    errors.extend(f"{name} 未找到对应技能" for name in sorted(covered - names))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="个人技能根目录")
    parser.add_argument("--also", type=Path, action="append", default=[], help="同一宿主的其他来源，可重复")
    parser.add_argument("--baseline", type=Path, default=BASELINE, help="回归样本 JSON")
    args = parser.parse_args()
    report = dict(skills=0, aliases=0, links=0, cases=0, errors=[])
    if yaml is None:
        report["errors"].append("请使用已有 PyYAML 的 Python 3.9+ 解释器")
    else:
        names = discover([args.root, *args.also], report)
        try:
            check_baseline(args.baseline, names, report)
        except (OSError, ValueError, RuntimeError) as exc:
            report["errors"].append(f"{args.baseline} {exc}")
    report["ok"] = not report["errors"]
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
