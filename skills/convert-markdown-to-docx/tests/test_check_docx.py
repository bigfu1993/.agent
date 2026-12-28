"""离线转换与故意损坏的文档均用真实 Pandoc 回读。"""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import importlib.util
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

CHECK = Path(__file__).resolve().parents[1] / "scripts/check_docx.py"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=")
SAMPLE = """# 中文 **标题**

| 名称 | 数值 |
| --- | --- |
| 示例 | 100 |

![图一](a%20b.png)

![图二](<a b.png>)

~~~python
print(123)
~~~
"""


class ConversionTests(unittest.TestCase):
    """对照处理过的 Markdown 副本，验证结构、正文和实际嵌入资源。"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "报告.md"
        self.output = self.root / "报告.docx"
        self.picture = self.root / "a b.png"
        self.source.write_text(SAMPLE, encoding="utf-8")
        self.picture.write_bytes(PNG)
        subprocess.run(["pandoc", self.source, "-o", self.output], cwd=self.root, check=True)

    def check(self, problem=None, *flags):
        """检查 JSON 与退出码一致，输入内容和修改时间不变。"""
        def snapshot():
            return [(p.name, p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(self.root.iterdir())]

        before = snapshot()
        run = subprocess.run([sys.executable, "-B", CHECK, self.source, self.output, *flags],
                             text=True, capture_output=True, timeout=20)
        self.assertEqual(before, snapshot())
        self.assertEqual(run.returncode, int(bool(problem)), run.stderr or run.stdout)
        data = json.loads(run.stdout)
        self.assertEqual(data["ok"], not problem)
        if problem:
            self.assertIn(problem, str(data["errors"]))
        return data

    def test_round_trip_counts_occurrences(self):
        data = self.check()
        self.assertEqual(data["counts"], {"headings": 1, "tables": 1, "images": 2, "code": 1})

    def test_citation_metadata(self):
        self.source.write_text("引文 [see @doe2023]。", encoding="utf-8")
        subprocess.run(["pandoc", self.source, "-o", self.output], check=True)
        self.check()
        self.source.write_text("引文 [see @doe2024]。", encoding="utf-8")
        self.check("正文")

    def test_heading_level_text_and_table_cells(self):
        for old, new, error in [("# ", "## ", "标题"), ("标题", "章节", "标题"),
                                ("100", "200", "表格"), ("示例 | 100 |", "示例 | 100 |\n| 二 | 2 |", "表格"),
                                ("123", "321", "代码"), ("# ", "独有正文\n\n# ", "正文")]:
            with self.subTest(new=new):
                self.source.write_text(SAMPLE.replace(old, new), encoding="utf-8")
                self.check(error)

    def test_merged_table(self):
        merged = """+-------+-------+
| hi    | there |
+=======+=======+
| word          |
+-------+-------+
"""
        self.source.write_text(merged, encoding="utf-8")
        subprocess.run(["pandoc", self.source, "-o", self.output], cwd=self.root, check=True)
        self.check()
        self.source.write_text(merged.replace("word          ", "word  |       "), encoding="utf-8")
        self.check("表格")

    def test_no_remote_fetch_or_unrendered_diagrams(self):
        for addition, expected in [("![](https://example.invalid/image.png)", "本地"),
                                    ("![](//example.invalid/a.png)", "本地"),
                                    ('<img src="x.png">', "HTML"),
                                    ("::: mermaid\nA-->B\n:::", "Mermaid"),
                                    ("~~~mermaid\ngraph LR\n~~~", "Mermaid")]:
            with self.subTest(expected=expected):
                self.source.write_text(SAMPLE + "\n" + addition, encoding="utf-8")
                self.check(expected)

    def test_wrong_or_missing_image(self):
        self.picture.write_bytes(PNG + b"x")
        self.check("图片")
        self.picture.unlink()
        self.check("图片")

    def test_local_absolute_image_paths(self):
        """绝对本地图和相对引用必须与 DOCX 中同一嵌入资源匹配。"""
        spec = importlib.util.spec_from_file_location("check_docx", CHECK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        digest = module.image_digest("a%20b.png", self.source, None, 1)
        for name in (str(self.picture), self.picture.as_posix().replace(" ", "%20")):
            self.assertEqual(module.image_digest(name, self.source, None, 1), digest)
        for name in ("C:relative.png", "//host/share/a.png", r"\\host\share\a.png",
                     "file:///C:/a.png", "https://example.invalid/a.png"):
            with self.assertRaisesRegex(ValueError, "本地"):
                module.image_digest(name, self.source, None, 1)
        self.source.write_text(SAMPLE.replace("a%20b.png", self.picture.as_posix().replace(" ", "%20")),
                               encoding="utf-8")
        self.check()

    def test_missing_embedded_media(self):
        with ZipFile(self.output) as doc:
            files = {n: doc.read(n) for n in doc.namelist() if not n.startswith("word/media/")}
        with ZipFile(self.output, "w") as doc:
            for name, data in files.items():
                doc.writestr(name, data)
        self.check("DOCX")

    def test_broken_docx(self):
        self.output.write_bytes(b"not a document")
        self.check("DOCX")

    def test_pdf_missing_or_invalid(self):
        self.check("PDF", "--pdf", self.root / "missing.pdf")
        self.check("PDF", "--pdf", self.picture)

    def test_pdf_counts_repeated_han(self):
        """不依赖机器上的导出工具，覆盖重复字缺失与跨页计数。"""
        spec = importlib.util.spec_from_file_location("check_docx", CHECK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.source.write_text("中文中文", encoding="utf-8")
        subprocess.run(["pandoc", self.source, "-o", self.output], check=True)
        pages = [SimpleNamespace(extract_text=lambda: "中文中")]
        mock = SimpleNamespace(PdfReader=lambda stream: SimpleNamespace(pages=pages))
        with patch.dict(sys.modules, {"pypdf": mock}):
            report = module.compare(self.source, self.output, self.picture)
            self.assertFalse(report["ok"])
            self.assertEqual(report["counts"]["han"], {"distinct": 2, "shortfall": 1})
            pages.append(SimpleNamespace(extract_text=lambda: "文"))
            self.assertTrue(module.compare(self.source, self.output, self.picture)["ok"])

    def test_no_files(self):
        self.source.unlink()
        self.check("Markdown")

    def test_missing_tool(self):
        with patch.dict(os.environ, {"PATH": ""}):
            self.check("Pandoc")


if __name__ == "__main__":
    unittest.main()
