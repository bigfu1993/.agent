"""只读定位 STM32C5 工程、工具、Bundle 和 Pack。不会执行发现的程序。"""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import stat
import sys
from xml.etree import ElementTree as ET

# 锁只接受精确版本。保留 +st.N，避免将不同打包版本混为一个。
NAME = r"[a-zA-Z0-9][a-zA-Z0-9_.-]*"
VERSION = r"[0-9]+(?:\.[0-9]+){2}(?:-[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*)?(?:\+[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*)?"
OS = platform.system().lower()
ARCH = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
HOSTS = {"all", OS, f"{ARCH}-{OS}"}


def read_metadata(path):
    """只解析数据文件。错误中不回显配置内容。"""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"请指定实际元数据文件，不能是链接或特殊文件 {path}")
    # 锁文件中的后一个同名字段不能覆盖前面的依赖。
    def unique_fields(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError(f"JSON 字段重复 {path}")
        return values

    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".yml":
        try:
            import yaml
        except ImportError:
            raise ValueError(f"读取 {path} 需要带 PyYAML 的 Python") from None
        class LockLoader(yaml.SafeLoader):
            """在安全加载的基础上拒绝重复映射键。"""

            def construct_mapping(self, node, deep=False):
                values = super().construct_mapping(node, deep=deep)
                if len(values) != len(node.value):
                    raise ValueError(f"YAML 字段重复 {path}")
                return values

        try:
            data = yaml.load(text, Loader=LockLoader)
        except yaml.YAMLError:
            raise ValueError(f"YAML 无效 {path}") from None
    else:
        try:
            data = json.loads(text, object_pairs_hook=unique_fields)
        except json.JSONDecodeError:
            raise ValueError(f"JSON 无效 {path}") from None
    if not isinstance(data, dict):
        raise ValueError(f"元数据结构错误 {path}")
    return data


def records(data, field, path):
    """防止缺字段的锁文件被当成空依赖列表。"""
    rows = data.get(field) if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{path} 的 {field} 应为对象数组")
    return rows


def split_id(value, pack=False):
    """限制文件路径中使用的标识，拒绝路径分隔符和非精确约束。"""
    pattern = f"{NAME}::{NAME}" if pack else NAME
    if not isinstance(value, str) or not re.fullmatch(f"{pattern}@{VERSION}", value):
        raise ValueError("依赖格式须为 Vendor::Name@精确版本" if pack else "依赖格式须为 Name@精确版本")
    return value.split("@")


def inspect_preset(item, kind, source):
    """只报告显式声明，不解析继承、条件或宏，不推断实际工具版本。"""
    name = item.get("name")
    hidden = item.get("hidden", False)
    direct = item.get("toolchainFile")
    if not isinstance(name, str) or not name.strip() or not isinstance(hidden, bool):
        raise ValueError(f"{source} 预设名或 hidden 无效")
    if direct is not None and not isinstance(direct, str):
        raise ValueError(f"{source} 的 toolchainFile 应为路径")
    result = dict(source=source, kind=kind, name=name, hidden=hidden, toolchainFile=direct)
    if kind == "configurePresets":
        cache = item.get("cacheVariables", {})
        if not isinstance(cache, dict):
            raise ValueError(f"{source} 的 cacheVariables 应为对象")
        # 只提取标准变量与 ST 工程使用的别名，避免输出无关配置。
        hints = {}
        for key in ("CMAKE_TOOLCHAIN_FILE", "TOOLCHAIN_FILE"):
            value = cache.get(key)
            if isinstance(value, dict):
                value = value.get("value")
            if isinstance(value, str) and value.strip():
                hints[key] = value
        if hints:
            result["toolchainHints"] = hints
    return result


def project_files(root, report, args):
    """在工程内发现配置，保留嵌套导出目录和相对来源。"""
    def unreadable(exc):
        raise exc

    for directory, dirs, files in os.walk(root, onerror=unreadable):
        if ".settings" in dirs and (Path(directory) / ".settings").is_symlink():
            raise ValueError(f"工程设置目录是符号链接 {Path(directory) / '.settings'}")
        dirs[:] = sorted(d for d in dirs if (not d.startswith(".") or d == ".settings")
                         and d not in {"node_modules", "CMakeFiles", "__pycache__"})
        if os.name == "nt":
            # os.walk 的默认链接策略不能保证所有 Python 版本都跳过 NTFS 目录联接。
            for name in dirs.copy():
                subdir = Path(directory) / name
                if subdir.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT:
                    if name == ".settings":
                        raise ValueError(f"工程设置目录是目录联接 {subdir}")
                    dirs.remove(name)
                    report["unknown"].append(f"未展开目录联接 {subdir.relative_to(root).as_posix()}")
        for name in sorted(files):
            path = Path(directory) / name
            source = path.relative_to(root).as_posix()
            if name in ("CMakePresets.json", "CMakeUserPresets.json"):
                data = read_metadata(path)
                if data.get("include"):
                    report["unknown"].append(f"{source} 未展开 include")
                for kind in ("configurePresets", "buildPresets"):
                    if kind in data:
                        for item in records(data, kind, source):
                            report["presets"].append(inspect_preset(item, kind, source))
            elif name.endswith(".cbuild-pack.yml"):
                lock = read_metadata(path).get("cbuild-pack")
                for item in records(lock, "resolved-packs", source):
                    args.pack.append(item.get("resolved-pack"))
            elif path.parent.name == ".settings" and name in ("bundles.store.json", "bundles-lock.store.json"):
                locked = name == "bundles-lock.store.json"
                for item in records(read_metadata(path), "resolved" if locked else "bundles", source):
                    if locked and (not isinstance(item.get("platform"), str) or not item["platform"].strip()):
                        raise ValueError(f"{source} 缺少平台")
                    if locked and item["platform"] not in HOSTS:
                        continue
                    bundle = item.get("name")
                    version = item.get("version")
                    if (not isinstance(bundle, str) or not re.fullmatch(NAME, bundle)
                            or not isinstance(version, str) or not version.strip()):
                        raise ValueError(f"{source} 缺少 Bundle 名称或版本")
                    if not locked and version.startswith(("^", "~", ">", "<", "*")):
                        report["unknown"].append(f"{source} 未解算范围 {bundle}@{version}")
                        report["requirements"].setdefault(bundle, [])
                    else:
                        args.bundle.append(f"{bundle}@{version}")
            elif name != "cube-dcm.json" and not name.endswith((".ioc2", ".csolution.yml", ".cmake")):
                continue
            elif path.is_symlink() or not path.is_file():
                report["unknown"].append(f"未核实链接或特殊文件 {source}")
                continue
            report["files"].append(source)
    if args.require_ioc2 and not any(f.endswith(".ioc2") for f in report["files"]):
        report["errors"].append("缺少 .ioc2")
    for name in args.preset:
        matches = [p for p in report["presets"] if p["name"] == name]
        if not matches:
            report["errors"].append(f"未在已读取的预设中找到 {name}")
        elif all(p["hidden"] for p in matches):
            report["errors"].append(f"{name} 只匹配隐藏预设，不能直接选择")


def inspect_tools(args, report):
    """只查指定位置和常见 Bundle 层级，绝不根据目录名推定版本或选第一套。"""
    roots = args.tool_root or [Path(p) for p in os.getenv("CUBE_BUNDLE_PATH", "").split(os.pathsep) if p]
    folders = [] if args.tool_root else [Path(p) for p in os.get_exec_path() if p]
    for root in roots:
        if not (root / "CubeBundle.json").exists():
            folders.extend([root, root / "bin"])
        for pattern in ("CubeBundle.json", "*/CubeBundle.json", "*/*/CubeBundle.json"):
            for file in sorted(root.glob(pattern)):
                data = read_metadata(file)
                if not isinstance(data.get("platform"), str) or not data["platform"].strip():
                    raise ValueError(f"{file} 缺少平台")
                if data["platform"] not in HOSTS:
                    continue
                name, version = data.get("name"), data.get("version")
                if not isinstance(name, str) or not isinstance(version, str):
                    raise ValueError(f"Bundle 名称或版本缺失 {file}")
                split_id(f"{name}@{version}")
                report["bundles"].append(dict(name=name, version=version, path=str(file.parent)))
                folders.extend([file.parent / "bin", file.parent / "CMake.app/Contents/bin"])
    for constraint in args.bundle:
        name, version = split_id(constraint)
        required = report["requirements"].setdefault(name, [])
        if version not in required:
            required.append(version)
    for name, required in report["requirements"].items():
        versions = [b["version"] for b in report["bundles"] if b["name"] == name]
        if len(required) > 1 or (versions and required and required[0] not in versions):
            report["errors"].append(f"Bundle 版本冲突 {name} 要求 {required}，已发现 {versions}")
        elif not versions:
            report["errors"].append(f"检查范围内缺少 Bundle {name} {required}")
    for tool in dict.fromkeys(["cube", "arm-none-eabi-gcc", "cmake", "ninja", *args.require_tool]):
        if not re.fullmatch(NAME, tool):
            raise ValueError("工具名格式错误")
        filename = tool + ".exe" if os.name == "nt" and not tool.lower().endswith(".exe") else tool
        paths = []
        for folder in dict.fromkeys(folders):
            candidate = folder / filename
            if candidate.is_file() and os.access(candidate, os.X_OK):
                real = str(candidate.resolve())
                if real not in paths:
                    paths.append(real)
        report["tools"][tool] = paths
        if paths:
            report["unknown"].append(f"{tool} 的生效路径与运行版本待核实")
        elif tool in args.require_tool:
            report["errors"].append(f"检查范围内缺少工具 {tool}")
        else:
            report["missing"].append(tool)


def has_payload(target, meta):
    """需看到 PDSC 引用的实际文件，不能只认版本目录或任意同名旁文件。"""
    base = target.resolve()
    for tag, attr in (("file", "name"), ("compile", "header"), ("debug", "svd"), ("algorithm", "name")):
        for entry in meta.iter(tag):
            value = entry.get(attr)
            if not value or entry.get("category") == "doc":
                continue
            relative = Path(value.replace("\\", "/"))
            if relative.anchor or ".." in relative.parts:
                continue
            path = target / relative
            if not path.resolve().is_relative_to(base):
                continue
            if entry.get("category") == "include" and path.is_dir():
                if any(p.is_file() and not p.is_symlink() and p.suffix.lower() in (".h", ".hpp")
                       and p.stat().st_size for p in path.rglob("*")):
                    return True
            elif path.is_file() and path.suffix.lower() != ".pdsc" and path.stat().st_size:
                return True
    return False


def inspect_packs(args, report):
    """检查展开树中的 PDSC 身份和内容证据。只把核验通过的条目计入 packs。"""
    root = args.pack_root
    if root is None and os.getenv("CMSIS_PACK_ROOT"):
        root = Path(os.environ["CMSIS_PACK_ROOT"])
    report["packRoot"] = str(root) if root else None
    required = {}
    for spec in args.pack:
        name, version = split_id(spec, pack=True)
        if required.setdefault(name, version) != version:
            raise ValueError(f"Pack 锁版本冲突 {name} 要求 {required[name]} 与 {version}")
    for name, version in required.items():
        vendor, pack = name.split("::")
        spec = f"{name}@{version}"
        if root is None:
            report["errors"].append(f"无法核实 {spec}，请提供 --pack-root")
            continue
        folder = root / vendor / pack
        target = folder / version
        pdsc = target / f"{vendor}.{pack}.pdsc"
        if not pdsc.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Pack 路径越界 {spec}")
        if not pdsc.is_file():
            others = sorted(p.name for p in folder.glob("*") if p != target and (p / pdsc.name).is_file())
            report["errors"].append(f"Pack 版本冲突 {spec}，发现 {others}" if others else f"缺少 Pack {spec}")
            continue
        try:
            meta = ET.parse(pdsc).getroot()
        except (ET.ParseError, LookupError):
            raise ValueError(f"PDSC 无效 {pdsc}") from None
        releases = meta.findall("releases/release")
        if (meta.tag != "package" or meta.findtext("vendor") != vendor or meta.findtext("name") != pack
                or not releases or releases[0].get("version") != version):
            report["errors"].append(f"Pack 描述冲突 {spec}，请核实 {pdsc}")
        elif not has_payload(target, meta):
            report["errors"].append(f"缺少 Pack 内容证据 {spec}，请核对 PDSC 引用的文件")
        else:
            report["packs"][spec] = str(target)


def summarize(report, presets):
    """省略逐项清单，保留明确请求的预设、依赖约束及所有诊断。"""
    result = {k: report[k] for k in ("ok", "host", "errors", "missing", "unknown", "requirements")}
    result["counts"] = {k: len(report[k]) for k in ("files", "presets", "bundles")}
    result["toolCounts"] = {name: len(paths) for name, paths in report["tools"].items()}
    result["verifiedPacks"] = sorted(report["packs"])
    result["requestedPresets"] = [p for p in report["presets"] if p["name"] in presets]
    return result


def main():
    """检查失败返回 1，参数用法错误返回 2。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="工程根目录")
    parser.add_argument("--tool-root", action="append", type=Path, default=[], help="限定工具或 Bundle 根，可重复")
    parser.add_argument("--pack-root", type=Path, help="已展开的 CMSIS Pack 根，默认 CMSIS_PACK_ROOT")
    parser.add_argument("--require-tool", action="append", default=[], help="必需的程序文件名，可重复")
    parser.add_argument("--bundle", action="append", default=[], help="必需的 Name@Version，可重复")
    parser.add_argument("--pack", action="append", default=[], help="必需的 Vendor::Name@Version，可重复")
    parser.add_argument("--preset", action="append", default=[], help="必需的非隐藏配置或构建预设名，可重复")
    parser.add_argument("--require-ioc2", action="store_true", help="必须找到 .ioc2")
    parser.add_argument("--summary", action="store_true", help="简明 JSON，含指定预设和全部诊断，省略路径清单")
    args = parser.parse_args()
    report = dict(host=f"{ARCH}-{OS}", files=[], presets=[], requirements={}, tools={}, bundles=[],
                  packs={}, missing=[], errors=[], unknown=[])
    try:
        for directory in [args.project, *args.tool_root, args.pack_root]:
            if directory is not None and not directory.is_dir():
                raise ValueError(f"目录不存在 {directory}")
        project_files(args.project, report, args)
        inspect_tools(args, report)
        inspect_packs(args, report)
    except (OSError, ValueError, RuntimeError) as exc:
        report["errors"].append(str(exc))
    report["ok"] = not report["errors"]
    if args.summary:
        print(json.dumps(summarize(report, set(args.preset)), ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
