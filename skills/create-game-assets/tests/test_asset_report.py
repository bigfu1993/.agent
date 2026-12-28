"""用临时 PNG 验证素材检查入口、旧参数兼容性及两项独立约束。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "asset_report.py"


class AssetReportTests(unittest.TestCase):
    """对实际 CLI 同时检查文件结果、汇总和退出码。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for label, opacity in (("empty", 0), ("partial", 128), ("solid", 255)):
            Image.new("RGBA", (2, 1), (5, 6, 7, opacity)).save(self.root / f"{label}.png")
        Image.new("RGB", (2, 1)).save(self.root / "rgb.png")
        mixed = Image.new("RGBA", (2, 1))
        mixed.putpixel((1, 0), (5, 6, 7, 1))
        mixed.save(self.root / "mixed.png")

    def test_glob_preview_and_unmatched_pattern(self):
        """通过参数列表传入原始星号，三个系统均覆盖 PowerShell 的行为。"""
        folder = self.root / "中文 素材[1]"
        folder.mkdir()
        for name in ("b", "a"):
            (folder / f"{name}.png").write_bytes((self.root / "mixed.png").read_bytes())
        pattern = folder / "*.png"
        result = subprocess.run([sys.executable, "-B", SCRIPT, pattern, folder / "a.png",
                                 folder / "*.jpg", "--json"], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stderr)
        rows = json.loads(result.stdout)["assets"]
        self.assertEqual([Path(row["path"]).name for row in rows], ["a.png", "b.png", "a.png", "*.jpg"])
        self.assertEqual([bool(row["problems"]) for row in rows], [False, False, False, True])
        output = self.root / "preview.png"
        subprocess.run([sys.executable, "-B", SCRIPT.with_name("build_preview_sheet.py"),
                        pattern, "--columns", "1", "--out", output], check=True, timeout=15)
        with Image.open(output) as preview:
            self.assertEqual(preview.size, (216, 480))

    def report(self, labels, expected, *flags):
        """按输入顺序验证每个文件，包含失败时的完整输出。"""
        files = [label + ".png" for label in labels]
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, *files, "--json", *flags],
            cwd=self.root, text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, int(not all(expected)), result.stderr or result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(set(data), {"ok", "assets"})
        self.assertIs(data["ok"], all(expected))
        rows = data["assets"]
        self.assertEqual([r["path"] for r in rows], files)
        self.assertEqual([not r["problems"] for r in rows], expected)
        self.assertEqual({p: p.read_bytes() for p in self.root.iterdir()}, before)
        return rows

    def test_alpha_compatibility(self):
        rows = self.report(["empty", "partial", "solid", "rgb"], [True, True, False, False], "--require-alpha")
        self.assertEqual(rows[0]["content_bounds"], [0, 0, 0, 0])
        self.assertEqual(rows[1]["transparent_pixels"], 0)

    def test_content(self):
        rows = self.report(["empty", "partial", "solid", "rgb", "mixed"],
                           [False, True, True, True, True], "--require-content")
        self.assertEqual(rows[-1]["content_bounds"], [1, 0, 2, 1])

    def test_transparent_pixel(self):
        self.report(["empty", "partial", "solid", "rgb", "mixed"],
                    [True, False, False, False, True], "--require-transparent-pixel")

    def test_cutout_and_legacy_constraints(self):
        rows = self.report(["empty", "partial", "missing", "mixed"], [False, False, False, True],
                           "--require-content", "--require-transparent-pixel",
                           "--expect-size", "2x1", "--max-colors", "2")
        self.assertEqual(rows[-1]["alpha_max"], 1)
        self.assertEqual(rows[-1]["transparent_pixels"], 1)
        self.assertNotEqual(rows[0]["problems"], rows[1]["problems"])

    def test_indexed_transparency(self):
        image = Image.new("P", (2, 1))
        image.putpalette([0, 0, 0, 255, 0, 0])
        image.putpixel((1, 0), 1)
        image.save(self.root / "palette.png", transparency=0)
        self.report(["palette"], [True], "--require-content", "--require-transparent-pixel")

    def test_multiple_problems(self):
        rows = self.report(["empty"], [False], "--require-content", "--expect-size", "1x1")
        self.assertEqual(len(rows[0]["problems"]), 2)

    def summary(self, *args):
        """摘要复用相同判据，逐次保留失败路径、顺序和全部原因。"""
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        cli = [sys.executable, "-B", SCRIPT, *args]
        full, short = [subprocess.run([*cli, flag], cwd=self.root, text=True, capture_output=True,
                                      timeout=10) for flag in ("--json", "--summary")]
        self.assertEqual(short.returncode, full.returncode)
        self.assertEqual(short.stderr, full.stderr)
        self.assertEqual({p: p.read_bytes() for p in self.root.iterdir()}, before)
        rows = json.loads(full.stdout)["assets"]
        errors = [{"path": r["path"], "problems": r["problems"]} for r in rows if r["problems"]]
        self.assertEqual(json.loads(short.stdout), dict(ok=not errors, checked=len(rows),
                                                        failed=len(errors), errors=errors))
        return errors

    def test_summary_pass(self):
        self.assertEqual(self.summary("mixed.png", "partial.png", "--require-content"), [])

    def test_summary_mixed_repeated_missing_and_corrupt(self):
        (self.root / "坏图.png").write_bytes(b"bad")
        errors = self.summary("mixed.png", "坏图.png", "solid.png", "missing.png", "solid.png",
                              "--require-alpha", "--require-content", "--json")
        self.assertEqual(len(errors), 4)
        self.assertEqual(errors[1], errors[3])

    def test_summary_multiple_reasons(self):
        errors = self.summary("empty.png", "--require-content", "--expect-size", "1x1")
        self.assertEqual(len(errors[0]["problems"]), 2)


if __name__ == "__main__":
    unittest.main()
