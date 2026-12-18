"""check_skills 的离线计量。只处理普通文本，不访问网络、执行项目命令或记录输入。"""

import base64
from functools import lru_cache
from hashlib import sha256
import heapq
import json
from pathlib import Path
import re
import unicodedata

# https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py
VOCAB_HASH = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
VOCAB = Path.home() / ".cache/tiktoken/o200k_base.tiktoken"
BUDGET = Path(__file__).resolve().parents[1] / "tests/token-budget.json"
KINDS = ("host", "entry", "reference", "output")


def unique_fields(pairs):
    """重复字段会使前一条记录消失，拒绝覆盖，不回显输入。"""
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("JSON 字段重复")
    return data


def required_text(path):
    """空文件不能视作节省。"""
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{path.name} 内容为空")
    return text


def make_counter(path):
    """按 o200k_base 的 Unicode 分组和合并顺序估算，固定词表，缺失时拒绝比较。"""
    if not path.is_file():
        raise ValueError("缺少离线词表，请用 --vocab 指定 o200k_base.tiktoken")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != VOCAB_HASH:
        raise ValueError("o200k_base 词表指纹不符")
    ranks = {base64.b64decode(k): int(v) for k, v in (line.split() for line in raw.splitlines())}

    @lru_cache(maxsize=32768)
    def size(piece):
        """每轮先合并排名最低的相邻字节对，相同时取最左。"""
        data = piece.encode("utf-8")
        if data in ranks:
            return 1
        # 链表维护仍有效的字节边界，用堆避免对长日志片段反复全量扫描。
        n = len(data)
        prev = list(range(-1, n))
        nxt = list(range(1, n + 1))
        pairs = []

        def enqueue(i):
            if i >= 0 and nxt[i] < n:
                end = nxt[nxt[i]]
                rank = ranks.get(data[i:end])
                if rank is not None:
                    heapq.heappush(pairs, (rank, i, nxt[i], end))

        for i in range(n - 1):
            enqueue(i)
        remaining = n
        while pairs:
            _, i, mid, end = heapq.heappop(pairs)
            if nxt[i] != mid or nxt[mid] != end:
                continue
            nxt[i], nxt[mid], prev[end] = end, -1, i
            remaining -= 1
            enqueue(prev[i])
            enqueue(i)
        return remaining

    def count(value):
        # 标准库 re 不支持 Unicode 属性，按该段实际字符构造大小写、标记和数字集合。
        groups = {c: unicodedata.category(c) for c in sorted(set(value + "Aa0"))}
        upper = "".join(c for c, g in groups.items() if g in ("Lu", "Lt", "Lm", "Lo") or g[0] == "M")
        lower = "".join(c for c, g in groups.items() if g in ("Ll", "Lm", "Lo") or g[0] == "M")
        number = "".join(c for c, g in groups.items() if g[0] == "N")
        letters = "".join(c for c, g in groups.items() if g[0] in "LN")
        contraction = r"(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
        pattern = (rf"[^\r\n{letters}]?[{upper}]*[{lower}]+{contraction}|"
                   rf"[^\r\n{letters}]?[{upper}]+[{lower}]*{contraction}|"
                   rf"[{number}]{{1,3}}| ?[^\s{letters}]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+")
        return sum(size(part) for part in re.findall(pattern, value))

    return count


def fixed_metrics(root, sources, descriptions, count):
    """逐个入口和固定选读范围计数，单列宿主指令，避免重复相加。"""
    metrics = {host: count(required_text(root.parent / host))
               for host in ("AGENTS.md", "CLAUDE.md")}
    metrics["descriptions"] = sum(count(text) for text in descriptions.values())
    entries = {name: count(required_text(folder / "SKILL.md"))
               for name, folder in sources.items()}
    metrics["entries"] = sum(entries.values())
    metrics.update({"entry/" + name: amount for name, amount in sorted(entries.items())})
    for name, relative in (("frontend-development", "state.md"), ("bigfu-working-style", "regression.md")):
        if name in sources:
            metrics["reference/" + relative] = count(required_text(sources[name] / "references" / relative))
    if "small-team-development" not in sources:
        return metrics
    refs = sources["small-team-development"] / "references"
    doc = required_text(refs / "engineering.md")
    sections = re.split(r"(?=^## \d+\. )", doc, flags=re.M)[1:]
    if [s.split(".")[0] for s in sections] != [f"## {i}" for i in range(1, 8)]:
        raise ValueError("工程约束章节缺失、重复或顺序变化，请核对计量范围")
    if any(not section.partition("\n")[2].strip() for section in sections):
        raise ValueError("工程约束有空章节")
    costs = {str(i): count(section) for i, section in enumerate(sections, 1)}
    for task, scope in {"internal": "136", "business": "1236", "api": "12367",
                        "move": "1356", "full": "1234567"}.items():
        metrics["team/" + task] = entries["small-team-development"] + sum(costs[k] for k in scope)
    metrics["team/tools"] = metrics["team/internal"] + count(required_text(refs / "tools.md"))
    return metrics


def trace_metrics(events, count):
    """只汇总调用方给出的去敏事件，重复文本仍计费，另列重复部分。"""
    if not isinstance(events, list) or not events:
        raise ValueError("需提供非空的去敏事件数组")
    totals = dict.fromkeys(KINDS, 0)
    seen = set()
    repeated = 0
    for event in events:
        if not isinstance(event, dict) or set(event) != {"kind", "text"}:
            raise ValueError("事件仅允许 kind 和 text")
        kind, text = event["kind"], event["text"]
        if kind not in KINDS or not isinstance(text, str) or not text.strip():
            raise ValueError("事件类别无效或文本为空")
        amount = count(text)
        totals[kind] += amount
        digest = sha256(text.encode()).digest()
        if digest in seen:
            repeated += amount
        seen.add(digest)
    return dict(totals, total=sum(totals.values()), repeated=repeated, events=len(events))


def compare(baseline, current, report):
    """只报增量，严格超过 5% 告警，超过 10% 失败。"""
    if not isinstance(baseline, dict) or set(baseline) != set(current):
        raise ValueError("指标集合变化，请审核新增或遗漏的基线项")
    deltas = {}
    for key, value in current.items():
        prior = baseline[key]
        if type(prior) is not int or prior < 0 or (prior == 0 and key not in KINDS + ("repeated",)):
            raise ValueError("预算须为非负整数")
        if prior and value == 0 and key in KINDS:
            raise ValueError(f"实测缺少 {key} 类输入")
        if value == prior:
            continue
        deltas[key] = [prior, value]
        if value * 100 > prior * 110:
            report["errors"].append(f"{key} 增长超过 10%")
        elif value * 100 > prior * 105:
            report["warnings"].append(f"{key} 增长超过 5%")
    return deltas


def check_trace(name, events, expected, sources):
    """样本范围、各类费用和必读段必须匹配。验证样本形状，不代替业务断言。"""
    if (expected["total"] != sum(expected[k] for k in KINDS)
            or expected["repeated"] > expected["total"]):
        raise ValueError("场景预算合计不一致")
    if len(events) != expected["events"]:
        raise ValueError("事件数与样本不符")
    if name in {"team-internal", "team-business"}:
        team = sources.get("small-team-development")
        if not team:
            raise ValueError("未找到小团队入口")
        sections = re.split(r"(?=^## \d+\. )", required_text(team / "references/engineering.md"), flags=re.M)
        scope = [1, 3, 6] if name == "team-internal" else [1, 2, 3, 6]
        required = [("entry", required_text(team / "SKILL.md").strip())]
        required += [("reference", sections[i].strip()) for i in scope]
        if sorted(required) != sorted((e["kind"], e["text"].strip()) for e in events):
            raise ValueError("实测条目与入口或选读章节不符")
    if name in {"asset-alpha", "c5-debug"}:
        result = json.loads(events[0]["text"], object_pairs_hook=unique_fields)
        if len(events) != 1 or events[0]["kind"] != "output" or not isinstance(result, dict):
            raise ValueError("只接受单份 JSON 输出")
        if name == "asset-alpha":
            errors = result.get("errors")
            if (result.get("checked") != 87 or result.get("failed") != 8 or result.get("ok") is not False
                    or not isinstance(errors, list) or len(errors) != 8):
                raise ValueError("素材样本计数或结果不符")
        else:
            presets = result.get("requestedPresets")
            if (result.get("ok") is not True or not isinstance(presets, list) or not presets
                    or not all(isinstance(p, dict) and p.get("name") == "debug_GCC_NUCLEO-C562RE"
                               for p in presets)):
                raise ValueError("C5 样本预设或结果不符")


def check_budget(args, sources, descriptions, report, stream):
    """基线与版本必须可比。固定场景不替代实际输入，未提供的实测不计为通过。"""
    budget = json.loads(required_text(args.budget.expanduser()), object_pairs_hook=unique_fields)
    if (not isinstance(budget, dict) or type(budget.get("version")) is not int
            or budget["version"] != 1 or budget.get("vocab_sha256") != VOCAB_HASH):
        raise ValueError("预算版本或词表不匹配")
    count = make_counter(args.vocab.expanduser())
    actual = fixed_metrics(args.root.expanduser().resolve(), sources, descriptions, count)
    report["warnings"] = []
    delta = compare(budget.get("fixed"), actual, report)
    report["tokens"] = {"encoding": "o200k_base", "metrics": len(actual), "delta": delta}
    if args.details:
        report["tokens"]["current"] = actual
    if args.trace:
        traces = budget.get("traces")
        if not isinstance(traces, dict) or args.trace not in traces:
            raise ValueError("缺少指定实测场景的预算")
        events = json.load(stream, object_pairs_hook=unique_fields)
        measured = trace_metrics(events, count)
        report["tokens"]["trace"] = measured
        report["tokens"]["trace_delta"] = compare(traces[args.trace], measured, report)
        check_trace(args.trace, events, traces[args.trace], sources)
