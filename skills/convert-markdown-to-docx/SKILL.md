---
name: convert-markdown-to-docx
description: 将 Markdown 转为可编辑 Word 并验收，默认 .docx，按需旧版 .doc。
---

# Markdown 转 Word

1. 核对来源、目标、模板与兼容性。保留原件与层级，副本按原目录核本地图。优先相对路径，Windows 也可用 `C:/目录/图.png`。远程图获准才下载，否则转前改为文字或链接，列明缺图。Mermaid 用 `mmdc` 等渲染为 PNG 或 SVG 后替换。
2. 优先 `pandoc input.md -o output.docx`，按需加 `--reference-doc=模板.docx`、`--toc`。未经授权不覆盖或安装。缺工具查等效方案，无则报阻塞。
3. 技能目录用 Python 3.9+ 和 Pandoc 3 [离线比对](scripts/check_docx.py) `python3 -B scripts/check_docx.py input.md output.docx`。用实际转换副本查正文、标题、表格跨度、代码块及嵌入图字节。非零按 JSON 复核，公式改写或图片重编码需人工判断。
4. 有同版渲染 PDF 和 pypdf 可加 `--pdf 文件` 查正文汉字频次。目检中文、分页、目录、脚注、图表与高亮，长文查首中尾和大小。仅旧版用 `soffice --headless --convert-to doc output.docx`，复验二进制格式与内容，不改后缀冒充。列路径、工具、模板、偏差及未验项。
