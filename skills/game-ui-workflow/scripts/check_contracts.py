"""只读预检游戏 UI v1 交付记录。检查范围见 SKILL.md，通过不代表批准。"""

import argparse
from graphlib import CycleError, TopologicalSorter
import json
import os
from pathlib import Path
import re
import stat

try:
    import yaml
except ImportError:
    yaml = None

ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def file_in(root, value):
    """仅读文档目录内的非空普通文件，不跟随链接。"""
    if not isinstance(value, str) or not value.strip() or any(c in value for c in "\x00\\:"):
        return None
    path = root
    for part in value.split("/"):
        if part in ("", ".", ".."):
            return None
        path /= part
        if path.is_symlink():
            return None
        # Windows 目录联接不是普通符号链接，Python 3.9 也须在进入下一层前拦截。
        if os.name == "nt" and path.exists() and path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT:
            return None
    return path if path.is_file() and path.stat().st_size else None


def parse_contract(path):
    """拒绝 YAML 重键、合并或隐式布尔写法造成的审批歧义。"""
    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            result = super().construct_mapping(node, deep=deep)
            if len(result) != len(node.value):
                raise ValueError("重复键")
            for k, v in node.value:
                if (k.value in ("approved", "stale", "complete", "text_free")
                        and (v.value not in ("true", "false") or not isinstance(result[k.value], bool))):
                    raise ValueError("布尔字段须为 true 或 false")
            return result

    try:
        return yaml.load(path.read_text(encoding="utf-8-sig"), Loader=Loader)
    except (yaml.YAMLError, ValueError, TypeError, LookupError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError("YAML 或布尔字段无效，检查格式和重键") from exc


def check(root, report):
    """检查整份清单，分别报告结构错误、待批或过期、未能核验的记录。"""
    errors, blocked, unknown = report["errors"], report["blocked"], report["unverified"]

    def status(row, label, key="status"):
        value = row.get(key)
        if not isinstance(value, str) or not value.strip():
            unknown.append(f"{label} 缺 {key}")
        elif value != "approved":
            blocked.append(f"{label} {key}={value}")
        if row.get("stale") is True:
            blocked.append(f"{label} stale=true")
        if row.get("approved") is False and value == "approved":
            errors.append(f"{label} approved 与 {key} 冲突")

    def contract(name):
        path = file_in(root, f"contracts/{name}.yaml")
        if not path:
            unknown.append(f"{name}.yaml 缺失、为空或路径无效")
            return {}
        try:
            data = parse_contract(path)
        except ValueError as exc:
            errors.append(f"{name}.yaml {exc}")
            return {}
        if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
            unknown.append(f"{name}.yaml 仅支持 schema_version: 1")
            return {}
        if data.get("project_id") != root.name or not ID.fullmatch(root.name):
            errors.append(f"{name}.yaml project_id 与目录不符或格式错误")
        if name == "style-contract" or any(key in data for key in ("status", "stale", "approved")):
            status(data, name)
        return data

    def index(data, key):
        rows = data.get(key)
        result = {}
        if not isinstance(rows, list) or not rows:
            unknown.append(f"{key} 缺少可核记录")
            return result
        for n, row in enumerate(rows):
            ident = row.get("id") if isinstance(row, dict) else None
            if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in result:
                errors.append(f"{key}[{n}] ID 非法或重复")
                continue
            result[ident] = row
        return result

    def reference(value, table, label):
        if not isinstance(value, str) or value not in table:
            errors.append(f"{label} 引用无效")

    def exists(row, key, label):
        if not file_in(root, row.get(key)):
            errors.append(f"{label}.{key} 文件缺失、为空或路径无效")

    # 只接受首个二级标题下的明确记录，不从示例或其他段落推断审批。
    for name in ("gdd", "prd", "interaction"):
        path = file_in(root, name + ".md")
        text = path.read_text(encoding="utf-8-sig") if path else ""
        sections = re.split(r"(?m)^##[ \t]+", text)
        section = sections[1] if len(sections) > 1 else ""
        # 仅收当前节的元数据。其他层级标题或横线后的示例不能充当审批。
        section = re.split(r"(?m)^ {0,3}(?:#{1,6}(?:[ \t]|$)|(?:=+|-+)[ \t]*$)", section, 1)[0]
        records = re.findall(r"(?m)^-[ \t]+status:[ \t]*(.*)$", section)
        if (len(records) != 1 or not section.startswith("文档状态\n")
                or re.search(r"\x60{3}|~{3}|<!--", sections[0] + section)
                or len(re.findall(r"(?m)^ {0,3}##[ \t]+文档状态[ \t]*$", text)) != 1):
            unknown.append(f"{name}.md 文档状态缺失或不明确")
        else:
            status({"status": records[0].strip()}, name + ".md")

    # 扩展契约仅核对已有的审批与过期记录，不复刻项目完整校验。
    for name in ("sprite-contract", "atlas-contract", "export-contract"):
        path = root / "contracts" / (name + ".yaml")
        if path.exists() or path.is_symlink():
            record = contract(name)
            if "status" not in record:
                unknown.append(f"{name} 缺 status")
            review = record.get("review")
            if not isinstance(review, dict) or review.get("complete") is not True:
                unknown.append(f"{name} 缺完成验收记录")
            elif name == "sprite-contract" and review.get("text_free") is not True:
                unknown.append(f"{name} 缺无字验收记录")

    contract("style-contract")
    screens = index(contract("screen-contract"), "screens")
    parts = contract("component-contract")
    components = index(parts, "components")
    assets = index(contract("asset-manifest"), "assets")
    report.update(screens=len(screens), components=len(components), assets=len(assets))
    source = parts.get("source_screen_id")
    reference(source, screens, "source_screen_id")
    status(parts, "component-contract", "source_screen_status")
    for key, row in components.items():
        if "status" in row or "stale" in row or "approved" in row:
            status(row, key)
        for field in ("prompt", "output"):
            exists(row, field, key)

    graph = TopologicalSorter()
    pages, referenced_screens = set(), set()
    for key, row in assets.items():
        status(row, key)
        if not isinstance(row.get("approved"), bool):
            unknown.append(f"{key} 缺布尔 approved")
        elif row["approved"] and row.get("status") != "approved":
            errors.append(f"{key} approved 与 status 冲突")
        kind = row.get("kind")
        if kind not in ("page", "component", "sprite-sheet", "package"):
            unknown.append(f"{key} kind 不支持")
        screen = row.get("screen_id")
        reference(screen, screens, key + ".screen_id")
        if isinstance(screen, str):
            referenced_screens.add(screen)
        if kind == "component" or row.get("component_id") is not None:
            reference(row.get("component_id"), components, key + ".component_id")
        if kind != "package" or row.get("prompt_path") is not None:
            exists(row, "prompt_path", key)
        if row.get("status") != "pending-generation":
            exists(row, "path", key)
        if kind == "page" and isinstance(screen, str) and isinstance(row.get("path"), str):
            pages.add((screen, row["path"]))
        link = row.get("source_asset")
        if link is not None:
            reference(link, assets, key + ".source_asset")
            if isinstance(link, str):
                graph.add(key, link)
    try:
        graph.prepare()
    except CycleError as exc:
        errors.append("source_asset 循环 " + " → ".join(exc.args[1]))

    for key, row in screens.items():
        # 规划页不等同于本次交付页。dependencies 也可能指业务系统。
        if (row.get("status") == "planned" and key != source and not row.get("stale")
                and not row.get("approved") and key not in referenced_screens):
            continue
        status(row, key)
        refs = row.get("components")
        if not isinstance(refs, list):
            unknown.append(f"{key} 缺 components 数组")
        else:
            for index, ref in enumerate(refs):
                reference(ref, components, f"{key}.components[{index}]")
        output = row.get("output")
        if isinstance(output, dict):
            for field in ("brief", "prompt"):
                exists(output, field, key + ".output")
        if not isinstance(output, dict) or not isinstance(output.get("image"), str):
            unknown.append(f"{key} 缺 output.image")
        elif assets and (key, output["image"]) not in pages:
            errors.append(f"{key} output.image 未匹配清单页面")


def main():
    """只输出计数与未通过项，不执行项目代码。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="v1 文档目录，以项目 ID 命名")
    root = parser.parse_args().project
    report = {"errors": [], "blocked": [], "unverified": []}
    try:
        if yaml is None or not root.is_dir():
            report["unverified"].append("需 PyYAML 和有效文档目录")
        else:
            check(root.resolve(), report)
    except (OSError, UnicodeError, RuntimeError) as exc:
        report["unverified"].append(f"无法读取输入 {type(exc).__name__}")
    report["ok"] = not any(report[key] for key in ("errors", "blocked", "unverified"))
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
