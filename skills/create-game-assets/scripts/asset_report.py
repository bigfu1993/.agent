#!/usr/bin/env python3
"""Inspect raster game assets and enforce simple production constraints.

Requires Pillow 10+. The command exits 1 when an explicit constraint fails and
otherwise prints either a compact table or JSON suitable for build tooling.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image


def expand_paths(inputs: list[Path]) -> list[Path]:
    """展开未被 Shell 展开的文件名，保留显式重复项和未命中的错误。"""
    paths = []
    for path in inputs:
        if ("*" in path.name or "?" in path.name) and not path.is_file():
            matches = sorted(p for p in path.parent.glob(path.name) if p.is_file())
            paths.extend(matches or [path])
        else:
            paths.append(path)
    return paths


def parse_size(value: str) -> tuple[int, int]:
    """把宽×高约束解析为两个正整数。"""
    try:
        width_text, height_text = value.lower().split("x", 1)
        width, height = int(width_text), int(height_text)
    except (ValueError, AttributeError) as exc:
        raise argparse.ArgumentTypeError("size must look like WIDTHxHEIGHT") from exc
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("size dimensions must be positive")
    return width, height


def alpha_stats(image: Image.Image) -> dict[str, Any]:
    """按像素统计透明度和可见边界，兼容调色板透明色。"""
    has_alpha = "A" in image.getbands() or "transparency" in image.info
    if not has_alpha:
        return {
            "has_alpha": False,
            "alpha_min": 255,
            "alpha_max": 255,
            "transparent_pixels": 0,
            "content_bounds": [0, 0, image.width, image.height],
        }

    alpha = image.convert("RGBA").getchannel("A")
    extrema = alpha.getextrema()
    histogram = alpha.histogram()
    return {
        "has_alpha": True,
        "alpha_min": extrema[0],
        "alpha_max": extrema[1],
        "transparent_pixels": histogram[0],
        "content_bounds": list(alpha.getbbox() or (0, 0, 0, 0)),
    }


def inspect(path: Path, max_colors: int | None) -> dict[str, Any]:
    """读取单张素材的尺寸、色数及 Alpha 指标，不修改源图。"""
    with Image.open(path) as image:
        image.load()
        # getcolors() returns None only when the count EXCEEDS maxcolors, so asking for
        # max_colors + 1 lets an over-limit image come back as a list one entry too long.
        limit = max_colors or 65535
        colors = image.convert("RGBA").getcolors(maxcolors=limit + 1)
        if colors is not None and len(colors) > limit:
            colors = None
        result: dict[str, Any] = {
            "path": path.as_posix(),
            "format": image.format,
            "mode": image.mode,
            "width": image.width,
            "height": image.height,
            "bytes": path.stat().st_size,
            "color_count": len(colors) if colors is not None else f">{limit}",
        }
        result.update(alpha_stats(image))
        return result


def main() -> int:
    """逐文件汇总所有不满足的约束，任一失败返回 1。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Raster image files to inspect")
    parser.add_argument("--expect-size", type=parse_size, metavar="WIDTHxHEIGHT")
    parser.add_argument(
        "--require-alpha",
        action="store_true",
        help="要求存在 Alpha 小于 255 的像素，允许全透明图",
    )
    parser.add_argument("--require-content", action="store_true",
                        help="要求至少一个可见像素且可见区域非空，允许无 Alpha 的图片")
    parser.add_argument("--require-transparent-pixel", action="store_true",
                        help="要求至少一个 Alpha 为 0 的像素，不保证背景完整")
    parser.add_argument("--max-colors", type=int)
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--summary", action="store_true", help="仅输出 JSON 总数和逐项失败原因，优先于 --json")
    args = parser.parse_args()

    if args.max_colors is not None and args.max_colors <= 0:
        parser.error("--max-colors must be positive")

    reports: list[dict[str, Any]] = []
    failed = False
    for path in expand_paths(args.paths):
        problems: list[str] = []
        if not path.is_file():
            reports.append({"path": path.as_posix(), "problems": ["file does not exist"]})
            failed = True
            continue
        try:
            report = inspect(path, args.max_colors)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            reports.append({"path": path.as_posix(), "problems": [f"cannot read image: {exc}"]})
            failed = True
            continue

        if args.expect_size and (report["width"], report["height"]) != args.expect_size:
            problems.append(
                f"size is {report['width']}x{report['height']}; expected "
                f"{args.expect_size[0]}x{args.expect_size[1]}"
            )
        if args.require_alpha and not report["has_alpha"]:
            problems.append("image has no alpha channel")
        elif args.require_alpha and report["alpha_min"] == 255:
            # An RGBA file with every pixel opaque usually means a baked background
            # (often a fake checkerboard) rather than real transparency.
            problems.append("alpha channel is fully opaque; no pixel is transparent")
        if args.require_content:
            left, top, right, bottom = report["content_bounds"]
            if report["alpha_max"] == 0 or right <= left or bottom <= top:
                problems.append("素材没有可见内容")
        if args.require_transparent_pixel and report["transparent_pixels"] == 0:
            problems.append("素材缺少完全透明的像素")
        if args.max_colors is not None and isinstance(report["color_count"], str):
            problems.append(f"image has more than {args.max_colors} colors")
        report["problems"] = problems
        reports.append(report)
        failed = failed or bool(problems)

    if args.summary:
        # 按出现顺序保留全部失败，重复路径不能合并。
        errors = [{"path": r["path"], "problems": r["problems"]} for r in reports if r["problems"]]
        summary = dict(ok=not failed, checked=len(reports), failed=len(errors), errors=errors)
        print(json.dumps(summary, ensure_ascii=False, separators=(",", ":")))
    elif args.as_json:
        print(json.dumps({"ok": not failed, "assets": reports}, indent=2))
    else:
        for report in reports:
            if "width" not in report:
                print(f"FAIL {report['path']}: {', '.join(report['problems'])}")
                continue
            state = "PASS" if not report["problems"] else "FAIL"
            print(
                f"{state} {report['path']} {report['width']}x{report['height']} "
                f"{report['mode']} colors={report['color_count']} alpha={report['has_alpha']}"
            )
            for problem in report["problems"]:
                print(f"  - {problem}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
