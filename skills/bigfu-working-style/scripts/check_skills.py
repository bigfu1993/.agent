"""只读核对个人技能目录、内联本地链接与回归用例。Python 3.9+，依赖 PyYAML。"""

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

import token_budget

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


def read_header(entry):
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
    return name, header["description"]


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
    sources, descriptions = {}, {}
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
                name, description = read_header(actual / "SKILL.md")
                if name in sources:
                    errors.append(f"{name} 重复来源 {sources[name]} 和 {actual}")
                else:
                    sources[name] = actual
                    descriptions[name] = description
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
    return sources, descriptions


def check_baseline(path, names, report):
    """核对基线结构与覆盖。语义、真实触发及副作用须独立验证。"""
    path = path.expanduser()
    if not path.is_file():
        raise ValueError("找不到基线文件")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=token_budget.unique_fields)
    if (not isinstance(data, dict) or type(data.get("version")) is not int
            or data["version"] != 1 or not isinstance(data.get("skills"), list)):
        raise ValueError("基线须提供 version 1 及 skills 数组")
    text_field(data, "baseline")
    covered, ids = set(), {}
    errors = report["errors"]
    for index, row in enumerate(data["skills"], 1):
        try:
            name = text_field(row, "name")
            key = text_field(row, "id")
            if name in covered or key in ids:
                raise ValueError(f"{key} 或 {name} 重复")
            covered.add(name)
            ids[key] = name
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
    return ids


def check_routes(path, ids):
    """分步用例与四类历史用例独立，按同一技能 ID 校验当前、后续与跳过。"""
    data = json.loads(path.expanduser().read_text(encoding="utf-8"), object_pairs_hook=token_budget.unique_fields)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("分步用例版本无效")
    targets, cases = data.get("targets"), data.get("cases")
    if not isinstance(targets, dict) or not targets or not isinstance(cases, list):
        raise ValueError("分步用例须提供 targets 和 cases")
    missing = {}
    for key, name in targets.items():
        if key not in ids or ids[key] != name:
            raise ValueError(f"分步目标 {key} 与基线不符")
        missing[key] = {"now", "later", "skip"}
    seen = set()
    for row in cases:
        key, prompt, stage = (text_field(row, field) for field in ("target", "prompt", "stage"))
        text_field(row, "scope")
        if key not in targets or stage not in ("now", "later", "skip") or (key, prompt) in seen:
            raise ValueError(f"分步用例 {key} 重复或目标、阶段无效")
        seen.add((key, prompt))
        missing[key].discard(stage)
    for key, stages in missing.items():
        if stages:
            raise ValueError(f"{key} 缺少分步阶段 {sorted(stages)}")
    return len(cases)


def compare_blind(rubric, grades, strict=False):
    """汇总版本隐藏的成对答卷的独立判分。严格配对，不能以缺题或漏项掩盖退步。"""
    dimensions = ("must", "insight", "delivery")
    counters = ("assumptions", "questions")
    if (not isinstance(rubric, dict) or not rubric or not isinstance(grades, dict)
            or rubric.keys() != grades.keys()):
        raise ValueError("题集为空或与冻结的题号不符")
    # 旧答卷没有可避免提问的独立标注，不能按零次处理，也不能只标一端。
    classified = any(isinstance(answer, dict) and "avoidable" in answer
                     for pair in grades.values() if isinstance(pair, dict)
                     for answer in pair.values())
    if strict and not classified:
        raise ValueError("严格模式需独立标注可避免提问和必要澄清漏项")
    if classified:
        counters += ("avoidable",)
    if strict:
        counters += ("missed",)
    review = {"must_missed": [], "assumptions_added": []}
    if classified:
        review["avoidable_added"] = []
    if strict:
        review.update(clarifications_missed=[], unsupported=[], shared_missed=[])
    totals = {side: dict.fromkeys(dimensions + counters, 0) for side in ("a", "b")}
    possible = dict.fromkeys(dimensions, 0)
    only = {"a": [], "b": []}
    for key, labels in rubric.items():
        if (not isinstance(key, str) or not re.fullmatch(r"[A-Z][0-9]{1,6}", key)
                or not isinstance(labels, list) or not labels or any(k not in dimensions for k in labels)):
            raise ValueError("题号或判据分类无效")
        pair = grades[key]
        if not isinstance(pair, dict) or pair.keys() != totals.keys():
            raise ValueError("每题必须有两份匿名判分")
        for side, item in pair.items():
            if not isinstance(item, dict) or set(item) != {"checks", *counters}:
                raise ValueError("盲评分字段不符")
            checks = item["checks"]
            if (not isinstance(checks, list) or len(checks) != len(labels)
                    or any(type(n) is not int or n not in (0, 1) for n in checks)):
                raise ValueError("每个判据须逐项给出整数 0 或 1")
            for name in counters:
                if type(item[name]) is not int or item[name] < 0:
                    raise ValueError("假设和提问数须为非负整数")
                totals[side][name] += item[name]
            if classified and item["avoidable"] > item["questions"]:
                raise ValueError("可避免提问数不能超过提问总数")
        # 按题列出损失，不能由其他题的改进抵消。由评审者核对证据及必要澄清。
        for name in ("assumptions", "avoidable"):
            if name in counters and pair["b"][name] > pair["a"][name]:
                review[name + "_added"].append(key)
        if strict:
            if pair["b"]["missed"]:
                review["clarifications_missed"].append(key)
            if pair["b"]["assumptions"]:
                review["unsupported"].append(key)
        for i, dimension in enumerate(labels):
            possible[dimension] += 1
            a, b = (pair[side]["checks"][i] for side in ("a", "b"))
            totals["a"][dimension] += a
            totals["b"][dimension] += b
            if dimension == "must" and not b:
                review["must_missed"].append(f"{key}.{i + 1}")
            if strict and not a and not b:
                review["shared_missed"].append(f"{key}.{i + 1}")
            if a != b:
                only["a" if a else "b"].append(f"{key}.{i + 1}")
    result = dict(cases=len(rubric), possible=possible, **totals,
                  a_only=only["a"], b_only=only["b"], review=review)
    if strict:
        # 不以平均分或预算抵消逐条损失。多问与漏问分别复核。
        result["quality_ok"] = not (only["a"] or review["must_missed"] or
                                    review["unsupported"] or review["clarifications_missed"])
    return result



def summarize(report):
    """只折叠通过且没有告警的数字差量，保留诊断和实测计数。"""
    if report["errors"] or report.get("warnings") or "tokens" not in report:
        return
    tokens = report["tokens"]
    tokens["changed"] = len(tokens.pop("delta"))
    if "trace_delta" in tokens:
        tokens["trace_changed"] = len(tokens.pop("trace_delta"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="个人技能根目录")
    parser.add_argument("--also", type=Path, action="append", default=[], help="同一宿主的其他来源，可重复")
    parser.add_argument("--baseline", type=Path, default=BASELINE, help="回归样本 JSON")
    parser.add_argument("--routes", type=Path, help="分步 JSON，默认随内置基线检查")
    parser.add_argument("--tokens", action="store_true", help="离线检查 o200k_base 预算")
    parser.add_argument("--budget", type=Path, help="指定预算 JSON，启用 Token 检查")
    parser.add_argument("--vocab", type=Path, help="指定本地词表，启用 Token 检查")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--summary", action="store_true", help="无告警通过时仅汇总差量数量")
    output.add_argument("--details", action="store_true", help="显示全部固定指标并检查预算")
    parser.add_argument("--seen", nargs="*", metavar="HASH", help="正文仍可见时回传选段首行。实现情境自动附凭据，编号或标题加此选项取指纹")
    parser.add_argument("--strict-quality", action="store_true", help="盲评须标 avoidable 和 missed，硬约束缺失、退步、臆断或必要澄清漏项返回非零")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--sections", nargs="+", help="只读工程编号、完整标题或实现情境，可组合：" + "、".join(token_budget.GUIDES))
    source.add_argument("--session", choices=("last", "current"), help="从标准输入的 Codex JSONL 汇总最近完成轮或当前轮")
    source.add_argument("--completed", type=int, nargs="+", metavar="N", help="比较同一会话中选定的已完成轮，按旧到新给序号，1 为最新")
    source.add_argument("--blind-scores", type=Path, metavar="RUBRIC", help="按冻结分类汇总标准输入中的匿名成对评分")
    source.add_argument("--trace", metavar="NAME", help="从标准输入核对指定场景的去敏事件 JSON")
    args = parser.parse_args()
    if args.strict_quality and not args.blind_scores:
        parser.error("--strict-quality 仅用于 --blind-scores")
    if args.seen is not None and not args.sections:
        parser.error("--seen 需与 --sections 同用")
    if args.sections or args.blind_scores:
        if (args.also or args.baseline != BASELINE or args.routes or args.tokens
                or args.budget or args.vocab or args.details or args.summary):
            parser.error("选段或盲评不能与其他检查合并")
    if args.blind_scores:
        if sys.stdin.isatty():
            parser.error("盲评分请从标准输入提供")
        try:
            with args.blind_scores.expanduser().open(encoding="utf-8") as source_file:
                rules = json.load(source_file, object_pairs_hook=token_budget.unique_fields)
            grades = json.load(sys.stdin, object_pairs_hook=token_budget.unique_fields)
            result = compare_blind(rules, grades, strict=args.strict_quality)
        except (OSError, ValueError, RecursionError):
            print("盲评失败，请核对题号、分类及两份完整判分", file=sys.stderr)
            return 1
        print(json.dumps(result, separators=(",", ":")))
        return 0 if result.get("quality_ok", True) else 1
    if args.sections:
        try:
            team = args.root.expanduser() / "small-team-development"
            result = token_budget.select_guide(team, args.sections, args.seen)
        except (OSError, ValueError) as exc:
            print(f"选读失败 {exc}", file=sys.stderr)
            return 1
        print(result)
        return 0
    report = dict(skills=0, aliases=0, links=0, cases=0, errors=[])
    if yaml is None:
        report["errors"].append("请使用已有 PyYAML 的 Python 3.9+ 解释器")
    else:
        sources, descriptions = discover([args.root, *args.also], report)
        try:
            ids = check_baseline(args.baseline, set(sources), report)
            if args.routes or args.baseline.resolve() == BASELINE:
                route_file = args.routes or BASELINE.with_name("routing-cases.json")
                report["routes"] = check_routes(route_file, ids)
        except (OSError, ValueError, RuntimeError) as exc:
            report["errors"].append(f"用例检查失败 {exc}")
        if args.tokens or args.budget or args.vocab or args.details or args.trace is not None or args.session or args.completed:
            try:
                if (args.session or args.completed) and sys.stdin.isatty():
                    raise ValueError("请通过标准输入提供单个会话的 JSONL")
                if args.trace == "":
                    raise ValueError("场景名不能为空")
                args.budget = args.budget or token_budget.BUDGET
                args.vocab = args.vocab or token_budget.VOCAB
                token_budget.check_budget(args, sources, descriptions, report, sys.stdin)
            except (ImportError, OSError, ValueError, RuntimeError) as exc:
                report["errors"].append(f"Token 不可比较 {exc}")
    report["ok"] = not report["errors"]
    if args.summary:
        summarize(report)
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":") if args.summary else None))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    # Windows 重定向时可能使用本机代码页，统一 CLI 的 JSON 和工程选段。
    if sys.platform == "win32":
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if stream is not None and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    sys.exit(main())
