"""离线比对 Pandoc Markdown 副本与 DOCX 正文，返回结构差异，不验证版面。"""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


def parse(path, fmt):
    """只交给 Pandoc 输入字节，禁用外部资源访问，不将文件名当作 URL。"""
    label = "DOCX" if fmt == "docx" else "Markdown"
    if not path.is_file():
        raise ValueError(f"{label} 文件不存在或不是普通文件")
    try:
        result = subprocess.run(
            ["pandoc", "--sandbox", "--fail-if-warnings", "-f", fmt, "-t", "json"],
            input=path.read_bytes(), capture_output=True, timeout=30, check=True)
        return json.loads(result.stdout)["blocks"]
    except FileNotFoundError:
        raise ValueError("缺少 Pandoc，未验") from None
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        raise ValueError(f"{label} 回读失败、超时或有警告，请核对文件与 Pandoc 版本") from None


def nodes(value):
    """按出现顺序遍历含列表、表格和脚注的 Pandoc 正文。"""
    if isinstance(value, list):
        for part in value:
            yield from nodes(part)
    elif isinstance(value, dict):
        # Cite 的书目属性也用字典表示，仅处理带类型的正文节点。
        if "t" in value:
            yield value
        yield from nodes(value.get("c"))


def text(value):
    """忽略排版空白，保留正文和 Pandoc 排印引号。"""
    def inline(v):
        if isinstance(v, list):
            return "".join(map(inline, v))
        if not isinstance(v, dict):
            return ""
        kind, data = v.get("t"), v.get("c")
        if kind == "Str":
            return data
        if kind in ("Space", "LineBreak", "SoftBreak"):
            return " "
        if kind in ("Code", "Math"):
            return data[1]
        if kind in ("Plain", "Para", "Header", "CodeBlock"):
            return (data[1] if kind == "CodeBlock" else inline(data)) + " "
        if kind == "Quoted":
            pair = "“”" if data[0]["t"] == "DoubleQuote" else "‘’"
            return pair[0] + inline(data[1]) + pair[1]
        return inline(data)
    return " ".join(inline(value).split())


def table(data):
    """Pandoc 2.10+ 表头、表体和表尾统一按行检查，保留单元格跨度与文字。"""
    _, _, columns, head, bodies, foot = data
    rows = head[1] + [row for body in bodies for group in body[2:] for row in group] + foot[1]
    return len(columns), [[(cell[2], cell[3], text(cell[4])) for cell in row[1]] for row in rows]


def image_digest(target, source, archive, index):
    """逐次核对本地图与 DOCX 实际引用的嵌入文件，重复引用分别计数。"""
    url = urlsplit(target)
    path = unquote(url.path)
    # urlsplit 将盘符当作 scheme。只在 Windows 的源文档中识别本地盘符，
    # DOCX 内部仍须使用 media/ 相对条目，拒绝网络路径和盘符相对地址。
    drive = (archive is None and os.name == "nt" and
             re.match(r"^[A-Za-z]:[\\/](?![\\/])", target) is not None)
    if drive:
        path = target[:2] + path
    if ((url.scheme and not drive) or url.netloc or path.startswith(("//", "\\", "/\\")) or
            url.query or not path or "\x00" in path):
        raise ValueError(f"图片 {index} 需改为本地文件或在副本中显式降级")
    if archive is None:
        original = source.parent / path
        if not original.is_file():
            raise ValueError(f"图片 {index} 本地文件缺失")
        data = original.read_bytes()
    else:
        if not path.startswith("media/") or ".." in path.split("/"):
            raise ValueError(f"DOCX 图片 {index} 不是标准嵌入资源")
        try:
            data = archive.read("word/" + path)
        except KeyError:
            raise ValueError(f"DOCX 图片 {index} 缺少嵌入文件") from None
    if not data:
        raise ValueError(f"图片 {index} 内容为空")
    return sha256(data).digest()


def inventory(blocks, source, archive=None):
    """记录可比较的证据，避免在报告中输出原文或完整路径。"""
    result = {"headings": [], "tables": [], "images": [], "code": []}
    for node in nodes(blocks):
        kind, data = node["t"], node.get("c")
        if kind == "Header":
            result["headings"].append((data[0], text(data[2])))
        elif kind == "Table":
            result["tables"].append(table(data))
        elif kind == "Image":
            images = result["images"]
            images.append(image_digest(data[2][0], source, archive, len(images) + 1))
        elif kind in ("CodeBlock", "Div"):
            if "mermaid" in (s.lower() for s in data[0][1]):
                raise ValueError("Mermaid 尚未渲染为图片")
            if kind == "CodeBlock":
                result["code"].append(data[1])
        elif kind in ("RawInline", "RawBlock") and re.search(r"<(?:img|svg)\b", data[1], re.I):
            raise ValueError("HTML 图片未验，副本请改用 Markdown 本地图")
    return result


def check_han(archive, pdf):
    """从同一次导出的 PDF 核对正文汉字频次，不能证明字形或位置正确。"""
    if not pdf.is_file():
        raise ValueError("渲染 PDF 不存在，未验")
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("缺少 pypdf，渲染 PDF 未验") from None
    try:
        doc = ElementTree.fromstring(archive.read("word/document.xml"))
        tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
        han = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002fa1f\U00030000-\U000323af]")
        expected = Counter(c for node in doc.iter(tag) for c in han.findall(node.text or ""))
        with pdf.open("rb") as stream:
            reader = PdfReader(stream)
            if not reader.pages:
                raise ValueError("空 PDF")
            found = Counter(c for page in reader.pages for c in han.findall(page.extract_text()))
    except Exception:
        # 不输出第三方解析器异常中可能带有的文档片段。
        raise ValueError("DOCX 或渲染 PDF 文本层无法读取，未验") from None
    missing = expected - found
    return {"distinct": len(expected), "shortfall": sum(missing.values())}


def compare(source, output, pdf=None):
    """按类别仅报告首处不同与总数，正文另作整体核对。"""
    before = parse(source, "markdown")
    if not before:
        raise ValueError("Markdown 正文为空")
    expected = inventory(before, source)
    after = parse(output, "docx")
    with ZipFile(output) as archive:
        actual = inventory(after, source, archive)
        han = check_han(archive, pdf) if pdf is not None else None
    errors = []
    for key, label in (("headings", "标题"), ("tables", "表格"), ("images", "DOCX 图片"), ("code", "代码块")):
        left, right = expected[key], actual[key]
        if left != right:
            first = next((i for i, pair in enumerate(zip(left, right), 1) if pair[0] != pair[1]),
                         min(len(left), len(right)) + 1)
            errors.append(f"{label}第 {first} 项起不符，预期 {len(left)} 项，实际 {len(right)} 项")
    if text(before) != text(after):
        errors.append("正文文本不符，核对转换丢失或排版差异")
    counts = {k: len(v) for k, v in actual.items()}
    if han is not None:
        counts["han"] = han
        if han["shortfall"]:
            errors.append("PDF 正文汉字频次不足，检查字体、文本层和渲染画面")
    return {"ok": not errors, "counts": counts, "errors": errors}


def main():
    """只读检查，成功返回 0，内容差异或不能完成检查返回 1。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("markdown", type=Path, help="实际转换的 Markdown 副本")
    parser.add_argument("docx", type=Path, help="待验 DOCX")
    parser.add_argument("--pdf", type=Path, help="同份 DOCX 导出的 PDF，另查正文汉字频次，需 pypdf")
    args = parser.parse_args()
    try:
        report = compare(args.markdown, args.docx, args.pdf)
    except ValueError as exc:
        report = {"ok": False, "errors": [str(exc)]}
    except (BadZipFile, OSError, RuntimeError, TypeError, KeyError, IndexError):
        report = {"ok": False, "errors": ["文件、DOCX 资源或解析结构异常，未验"]}
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
