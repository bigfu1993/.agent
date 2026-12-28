"""只读核对一批语义命名的 PNG、切图文档与 ZIP。适用格式见 references/slice-rules.md。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from zipfile import BadZipFile, ZipFile
import zlib

# 部分 Python 未编入 LZMA，对此类压缩方式由 zipfile 报不支持。
ZIP_ERRORS = (OSError, BadZipFile, RuntimeError, ValueError, EOFError, zlib.error)
try:
    from lzma import LZMAError
except ImportError:
    pass
else:
    ZIP_ERRORS += (LZMAError,)

try:
    import yaml
except ImportError:
    yaml = None

# 共用素材检查器的 CLI 契约，避免复制透明度、非空内容与尺寸算法。
ASSET_REPORT = Path(__file__).resolve().parents[2] / "create-game-assets/scripts/asset_report.py"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAPPING = ("semantic_name", "component_id", "category", "state", "slice")
DETAIL = ("element_id", "path", "x", "y", "width", "height", "transparent")


def read_items(path):
    """拒绝会静默覆盖前值的 YAML 重键。清单中的路径只参与比较。"""
    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            values = super().construct_mapping(node, deep=deep)
            if len(node.value) != len(values):
                raise ValueError("YAML 字段重复")
            return values

    try:
        data = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=Loader)
    except yaml.YAMLError as exc:
        raise ValueError("YAML 格式错误") from exc
    rows = data.get("items") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("items 须为非空数组")
    return rows


def validate_row(row, details):
    """仅支持明确的语义文件名和相对路径，不猜测项目私有字段。"""
    for key in ("semantic_name", "component_id", "category", "state"):
        if not isinstance(row.get(key), str) or not NAME.fullmatch(row[key]):
            raise ValueError(f"{key} 须用小写 kebab-case")
    name, component, state = (row[k] for k in ("semantic_name", "component_id", "state"))
    if "-" not in component or not name.endswith("-" + state):
        raise ValueError("semantic_name 需含作用域、组件与 state")
    stem = name[:-(len(state) + 1)]
    if stem != component and not stem.startswith(component + "-"):
        raise ValueError("semantic_name 与 component_id 不符")
    spec = row.get("slice")
    if not isinstance(spec, dict) or spec.get("type") not in ("full", "1:1", "tile", "9-slice"):
        raise ValueError("slice.type 缺失或不支持")
    if spec["type"] == "9-slice":
        margins = spec.get("margins")
        if not isinstance(margins, list) or len(margins) != 4 or any(type(n) is not int or n < 0 for n in margins):
            raise ValueError("9-slice 边距须为四个非负整数")
    if not details:
        return
    if not isinstance(row.get("element_id"), str) or not row["element_id"].strip():
        raise ValueError("缺少 element_id")
    if row.get("path") not in (name + ".png", "items/" + name + ".png"):
        raise ValueError("path 越界或与语义名称不符")
    for key in ("x", "y", "width", "height"):
        if type(row.get(key)) is not int or row[key] < (1 if key in ("width", "height") else 0):
            raise ValueError(f"{key} 缺失或取值无效")
    if row.get("transparent") is not True:
        raise ValueError("透明 PNG 须记录 transparent: true")
    if spec["type"] == "9-slice":
        if sum(margins[:2]) >= row["width"] or sum(margins[2:]) >= row["height"]:
            raise ValueError("9-slice 边距未保留中心区域")


def index_rows(path, label, errors):
    """按语义名逐项对照，状态不同的切片可以共用组件 ID。"""
    result, ids = {}, set()
    try:
        rows = read_items(path)
    except (OSError, ValueError, RecursionError) as exc:
        errors.append(f"{label} 读取失败 {exc}")
        return result
    for index, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("须为对象")
            validate_row(row, label != "mapping")
            name = row["semantic_name"]
            if name in result:
                raise ValueError(f"重复名称 {name}")
            if label != "mapping":
                if row["element_id"] in ids:
                    raise ValueError(f"{name} 的 element_id 重复")
                ids.add(row["element_id"])
            result[name] = row
        except ValueError as exc:
            errors.append(f"{label} 第 {index} 项 {exc}")
    return result


def compare_names(label, expected, actual, errors):
    """集合只在单个来源完成去重检查后比较。"""
    errors.extend(f"{label} 缺少 {s}" for s in sorted(expected - actual))
    errors.extend(f"{label} 多出 {s}" for s in sorted(actual - expected))


def inspect_png(paths, manifest, strict, errors):
    """分批调用可信的相邻技能脚本，不执行项目内的程序。"""
    if not ASSET_REPORT.is_file():
        raise ValueError("缺少 create-game-assets/scripts/asset_report.py")
    command = [sys.executable, "-B", ASSET_REPORT, "--json", "--require-content", "--require-alpha"]
    if strict:
        command.append("--require-transparent-pixel")
    for start in range(0, len(paths), 64):
        group = paths[start:start + 64]
        result = subprocess.run([*command, "--", *group], capture_output=True, timeout=90)
        if result.returncode not in (0, 1) or not result.stdout:
            raise ValueError("素材检查器不可用，请核对脚本版本及 Pillow")
        try:
            payload = json.loads(result.stdout)
        except ValueError as exc:
            raise ValueError("素材检查器未返回有效 JSON") from exc
        reports = payload.get("assets") if isinstance(payload, dict) else None
        if not isinstance(reports, list) or len(reports) != len(group):
            raise ValueError("素材检查器 JSON 缺少完整的 assets")
        found_error = False
        for path, item in zip(group, reports):
            row = manifest[path.stem]
            problems = item.get("problems") if isinstance(item, dict) else None
            if (not isinstance(problems, list) or not all(isinstance(p, str) for p in problems)
                    or item.get("path") != path.as_posix()):
                raise ValueError(f"素材检查器 JSON 的路径或 problems 异常 {path.name}")
            if problems:
                found_error = True
                for problem in problems:
                    if problem.startswith("cannot read image"):
                        problem = "无法读取图像"
                    elif "alpha" in problem:
                        problem = "缺少 Alpha 或全部不透明"
                    errors.append(f"{path.name} {problem}")
            elif not all(k in item for k in ("format", "width", "height")):
                raise ValueError(f"素材检查器 JSON 缺少格式或尺寸 {path.name}")
            elif item["format"] != "PNG":
                errors.append(f"{path.name} 格式不是 PNG")
            elif (row["width"], row["height"]) != (item["width"], item["height"]):
                errors.append(f"{path.name} 尺寸与清单不符")
        if payload.get("ok") is not (not found_error) or result.returncode != int(found_error):
            raise ValueError("素材检查器 JSON 与退出状态冲突")


def digest(stream):
    """逐块计算摘要，不把整包载入内存。"""
    value = hashlib.sha256()
    for chunk in iter(lambda: stream.read(65536), b""):
        value.update(chunk)
    return value.hexdigest()


def check_zip(package, files, errors):
    """只读取与本地文件同名同尺寸的普通条目，不解压到磁盘。"""
    seen = set()
    with ZipFile(package) as archive:
        for info in archive.infolist():
            name = info.orig_filename
            mode = stat.S_IFMT(info.external_attr >> 16)
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                errors.append(f"ZIP 含符号链接或特殊条目 {name}")
                continue
            if name in seen:
                errors.append(f"ZIP 重复 {name}")
                continue
            seen.add(name)
            if name == "items/" and not info.file_size and mode in (0, stat.S_IFDIR):
                continue
            if ("\\" in name or ":" in name or "\x00" in name or
                    any(part in ("", ".", "..") for part in name.split("/"))):
                errors.append(f"ZIP 路径越界或无效 {name}")
                continue
            if name not in files or files[name] is None:
                continue
            size, expected = files[name]
            if mode == stat.S_IFDIR or info.file_size != size:
                errors.append(f"ZIP 内容冲突 {name}")
                continue
            with archive.open(info) as member:
                if digest(member) != expected:
                    errors.append(f"ZIP 内容冲突 {name}")
    compare_names("ZIP", files.keys(), seen - {"items/"}, errors)


def check(args, report):
    """以 mapping 核对切图语义，以清单核对导出文件，再逐件比对 ZIP。"""
    errors = report["errors"]
    mapping = index_rows(args.mapping, "mapping", errors)
    contract = index_rows(args.contract, "契约", errors)
    manifest = index_rows(args.manifest, "清单", errors)
    report["items"] = len(manifest)
    for label, rows in (("契约", contract), ("清单", manifest)):
        compare_names(label, mapping.keys(), rows.keys(), errors)
    for name in sorted(mapping.keys() & contract.keys() & manifest.keys()):
        for key in MAPPING + DETAIL:
            if contract[name][key] != manifest[name][key] or (key in MAPPING and mapping[name][key] != manifest[name][key]):
                errors.append(f"{name} 的 {key} 不一致")
    if not manifest:
        return
    if args.manifest.suffix.lower() not in (".yaml", ".yml"):
        raise ValueError("清单须为 YAML 文件")
    if (args.items.is_symlink() or not args.items.is_dir() or
            (os.name == "nt" and args.items.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT)):
        raise ValueError("须指定实际导出目录，不接受符号链接或目录联接")
    actual = {}
    for path in args.items.iterdir():
        if path.is_symlink() or not path.is_file():
            errors.append(f"导出目录含符号链接或非普通文件 {path.name}")
        else:
            actual[path.name] = path
    expected = {name + ".png" for name in manifest}
    compare_names("导出目录", expected, actual.keys(), errors)
    paths = [actual[key] for key in sorted(expected & actual.keys())]
    inspect_png(paths, manifest, args.require_transparent_pixel, errors)
    files = {row["path"]: None for row in manifest.values()}
    for path in [args.manifest, *paths]:
        with path.open("rb") as stream:
            value = digest(stream)
        key = path.name
        if path != args.manifest:
            row = manifest[path.stem]
            key = row["path"]
            for label, record in (("契约", contract.get(path.stem, {})), ("清单", row)):
                if record.get("sha256", value) != value:
                    errors.append(f"{label} {key} 的 sha256 不符")
        files[key] = (path.stat().st_size, value)
    try:
        check_zip(args.zip, files, errors)
    except ZIP_ERRORS as exc:
        errors.append(f"ZIP 无法校验 {exc}")


def main():
    """通过返回 0，校验失败返回 1，命令行用法错误返回 2。"""
    parser = argparse.ArgumentParser(description=__doc__)
    for key, description in (("mapping", "语义映射"), ("contract", "切图契约"), ("manifest", "切图清单"),
                             ("items", "单层 PNG 目录"), ("zip", "待验 ZIP")):
        parser.add_argument("--" + key, required=True, type=Path, help=description)
    parser.add_argument("--require-transparent-pixel", action="store_true", help="每张图至少有一个全透明像素")
    report = {"items": 0, "errors": []}
    args = parser.parse_args()
    try:
        if yaml is None:
            raise ValueError("缺少 PyYAML")
        check(args, report)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        report["errors"].append(f"校验失败 {exc}")
    report["ok"] = not report["errors"]
    print(json.dumps(report, ensure_ascii=False))
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())
