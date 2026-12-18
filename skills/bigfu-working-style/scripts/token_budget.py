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


# 一次读取一个入口或一节。组合预算不含项目源码与工具输出。
FLOWS = ("team-async", "team-migration", "web-state", "resume-team", "team-batch", "team-history")


def section(text, heading, stop=None):
    """读取唯一标题到下一个同级或更高级标题，标题消失时拒绝低估。"""
    parts = re.split(r"(?=^#{1," + str(len(heading.split()[0])) + r"} )", text, flags=re.M)
    matches = [p for p in parts if p.partition("\n")[0] == heading]
    if len(matches) != 1 or not matches[0].partition("\n")[2].strip():
        raise ValueError(f"缺少、重复或空章节 {heading}")
    if not stop:
        return matches[0]
    split = re.split(r"(?=^" + re.escape(stop) + r"$)", matches[0], flags=re.M)
    if len(split) != 2 or not split[0].partition("\n")[2].strip():
        raise ValueError(f"缺少或重复分界标题 {stop}，或标题前无正文")
    return split[0]


def reading_events(name, sources):
    """固定场景只定义一次。实测输入另由调用者提供，按所需阶段独立比对。"""
    if name not in ("team-internal", "team-business", *FLOWS):
        raise ValueError("未知规则组合")
    staged = []

    def add(skill, filename="SKILL.md", text=None):
        if skill not in sources:
            raise ValueError(f"缺少组合技能 {skill}")
        value = required_text(sources[skill] / filename) if text is None else text
        staged.append({"kind": "entry" if filename == "SKILL.md" else "reference", "text": value})

    team = "small-team-development"
    if name == "resume-team":
        add("bigfu-working-style")
    add(team)
    guide = "references/engineering.md"
    doc = required_text(sources[team] / guide)
    numbers = "136" if name in ("team-internal", "resume-team") else "1236"
    if name in ("team-migration", "team-batch", "team-history"):
        numbers += "7"
    for num in numbers:
        labels = re.findall(r"^## " + num + r"\. .+$", doc, re.M)
        if len(labels) != 1:
            raise ValueError(f"工程约束第 {num} 节缺失或重复")
        add(team, guide, section(doc, labels[0]))
    if name in FLOWS and name != "resume-team":
        extra = "references/decisions.md"
        decisions = required_text(sources[team] / extra)
        add(team, extra, section(decisions, "## 时序与不变量"))
        if name in ("team-migration", "team-history"):
            add(team, extra, section(decisions, "## 边界与切换"))
        if name == "team-batch":
            add(team, extra, section(decisions, "## 授权与批次"))
        if name == "team-history":
            add(team, extra, section(decisions, "## 规则版本与历史"))
    if name == "web-state":
        dev, verify = "frontend-development", "frontend-validation-optimization"
        add(dev)
        state = required_text(sources[dev] / "references/state.md")
        add(dev, "references/state.md", section(state, "# React 与状态", "### Props 命名一致性"))
        add(verify)
        visual = required_text(sources[verify] / "references/visual.md")
        add(verify, "references/visual.md", section(visual, "## 页面与控件", "### 检查布局跳动"))
    return staged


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
    if {"frontend-development", "frontend-validation-optimization", "bigfu-working-style"} <= sources.keys():
        for name in FLOWS:
            metrics["flow/" + name] = sum(count(e["text"]) for e in reading_events(name, sources))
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
    if name in ("team-internal", "team-business", *FLOWS):
        required = [(e["kind"], e["text"].strip()) for e in reading_events(name, sources)]
        observed = [(e["kind"], e["text"].strip()) for e in events]
        if sorted(required) != sorted(observed):
            raise ValueError("实测条目与入口或选读章节不符")
        if name in FLOWS and required != observed:
            raise ValueError("技能读取顺序与场景不符")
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


def usage_totals(info):
    """只取累计计数。重复快照相减，不累加每次上报的总量。"""
    data = info.get("total_token_usage") if isinstance(info, dict) else None
    if not isinstance(data, dict):
        raise ValueError("缺少累计用量")
    keys = ("input_tokens", "cached_input_tokens", "output_tokens")
    values = tuple(data.get(key) for key in keys)
    if any(type(n) is not int or n < 0 for n in values) or values[1] > values[0]:
        raise ValueError("累计用量无效")
    return values


def session_metrics(stream, mode, count):
    """只处理调用者提供的单会话 JSONL。按轮分隔，不读文件或输出正文。"""
    if mode not in ("last", "current"):
        raise ValueError("不支持的轮次选择")
    totals = active = last = None
    for number, line in enumerate(stream, 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            raise ValueError(f"第 {number} 行 JSON 无效") from None
        if not isinstance(row, dict):
            raise ValueError(f"第 {number} 行不是事件")
        if row.get("type") not in ("event_msg", "response_item"):
            continue
        p = row.get("payload")
        if not isinstance(p, dict):
            raise ValueError(f"第 {number} 行缺少事件数据")
        kind = p.get("type")
        if row["type"] == "response_item":
            if active and kind in ("function_call_output", "custom_tool_call_output"):
                active["calls"].append(p.get("output"))
            continue
        if kind == "task_started":
            if not isinstance(p.get("turn_id"), str) or not p["turn_id"]:
                raise ValueError("缺少轮次标识")
            active = dict(turn=p["turn_id"], start=totals, end=None, calls=[])
        elif kind == "token_count" and p.get("info") is not None:
            now = usage_totals(p["info"])
            if totals and any(b < a for a, b in zip(totals, now)):
                raise ValueError("累计计数回退，请核对会话范围")
            totals = now
            if active:
                active["end"] = now
        elif kind == "turn_aborted":
            active = None
        elif kind == "task_complete":
            if not active or p.get("turn_id") != active["turn"]:
                raise ValueError("轮次起止不匹配")
            last, active = active, None

    target = last if mode == "last" else active
    if not target or not target["start"] or not target["end"]:
        raise ValueError("缺少目标轮次或起止用量，不能把累计值当成单轮用量")
    inputs, cached, outputs = (b - a for a, b in zip(target["start"], target["end"]))
    if cached > inputs or not (inputs or outputs):
        raise ValueError("轮次用量不可比较")

    # 工具文本可能已计入宿主输入，只用于定位来源，不能再相加。
    seen, costs = set(), []
    repeated = uncounted = 0
    for index, result in enumerate(target["calls"], 1):
        parts = result if isinstance(result, list) else [result]
        cost = 0
        for part in parts:
            value = part.get("text") if isinstance(part, dict) else part
            if not isinstance(value, str):
                uncounted += 1
                continue
            size = count(value)
            cost += size
            digest = sha256(value.encode()).digest()
            if digest in seen:
                repeated += size
            seen.add(digest)
        costs.append((index, cost))
    return dict(complete=mode == "last", input=inputs, cached=cached, uncached=inputs - cached,
                output=outputs, calls=len(costs), text_estimate=sum(v for _, v in costs),
                repeated_estimate=repeated, uncounted=uncounted,
                largest=heapq.nlargest(3, costs, key=lambda item: item[1]))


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
    if args.session:
        report["tokens"]["session"] = session_metrics(stream, args.session, count)
    if args.trace:
        traces = budget.get("traces")
        if not isinstance(traces, dict) or args.trace not in traces:
            raise ValueError("缺少指定实测场景的预算")
        events = json.load(stream, object_pairs_hook=unique_fields)
        measured = trace_metrics(events, count)
        report["tokens"]["trace"] = measured
        report["tokens"]["trace_delta"] = compare(traces[args.trace], measured, report)
        check_trace(args.trace, events, traces[args.trace], sources)
