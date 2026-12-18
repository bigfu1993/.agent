"""在隔离目录验证切图包检查器的 CLI、只读边界及失败诊断。"""

import hashlib
import json
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZIP_LZMA, ZipFile, ZipInfo

from PIL import Image
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_package.py"


class CheckPackageTests(unittest.TestCase):
    """以一致的商城按钮包为基准，每次只改变待测条件。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.items = self.root / "items"
        self.items.mkdir()
        self.mapping = self.root / "mapping.yaml"
        self.contract = self.root / "sprite-contract.yaml"
        self.manifest = self.root / "sprite-manifest.yaml"
        self.package = self.root / "buttons.zip"
        self.names = ["shop-buy-button-normal", "shop-buy-button-hover"]
        self.rows = []
        for i, name in enumerate(self.names):
            self.rows.append(dict(
                semantic_name=name, component_id="shop-buy-button", category="button",
                state=name.split("-")[-1], slice=dict(type="9-slice", margins=[1] * 4),
                element_id=f"buy-{i}", path=f"items/{name}.png", x=4 * i, y=0,
                width=4, height=4, transparent=True,
            ))
            self.image(name, i + 1)
        self.first = self.items / (self.names[0] + ".png")
        self.write(self.mapping, [{k: row[k] for k in list(row)[:5]} for row in self.rows])
        self.update_docs()
        self.pack()

    def image(self, name, value, alpha=0):
        im = Image.new("RGBA", (4, 4), (0, 0, 0, alpha))
        im.putpixel((1, 1), (value, 0, 0, 255))
        im.save(self.items / (name + ".png"))

    def write(self, path, rows):
        path.write_text(yaml.safe_dump({"items": rows}), encoding="utf-8")

    def update_docs(self):
        for path in (self.contract, self.manifest):
            self.write(path, self.rows)

    def pack(self, skip=()):
        with ZipFile(self.package, "w") as z:
            for path in (self.manifest, *self.items.iterdir()):
                if path not in skip:
                    z.write(path, path.relative_to(self.root))

    def snapshot(self):
        return {
            p: (p.lstat().st_mtime_ns, p.read_bytes() if p.is_file() and not p.is_symlink() else None)
            for p in self.root.rglob("*")
        }

    def check(self, problem=None, *flags):
        before = self.snapshot()
        result = subprocess.run([
            sys.executable, "-B", SCRIPT, "--mapping", self.mapping, "--contract", self.contract,
            "--manifest", self.manifest, "--items", self.items, "--zip", self.package, *flags,
        ], cwd=self.root, capture_output=True, text=True, timeout=10)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(result.returncode, int(problem is not None), result.stderr or result.stdout)
        report = json.loads(result.stdout)
        self.assertIs(report["ok"], problem is None)
        if problem:
            self.assertIn(problem, "\n".join(report["errors"]))
        else:
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["items"], 2)
        return report

    def test_invalid_asset_report(self):
        inspect = runpy.run_path(str(SCRIPT))["inspect_png"]
        for payload in (b"bad", b"{}", b'{"assets":[null]}', b'{"assets":[{"problems":[]}]}'):
            with self.subTest(payload=payload), patch.object(subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, stdout=payload)
                with self.assertRaisesRegex(ValueError, "JSON"):
                    inspect([self.first], {self.names[0]: self.rows[0]}, False, [])

    def test_valid_multi_state(self):
        self.check(None, "--require-transparent-pixel")

    def test_partial_transparency(self):
        self.image(self.names[0], 1, 128)
        self.pack()
        self.check()
        self.check("透明", "--require-transparent-pixel")

    def test_invalid_png(self):
        self.first.write_bytes(b"invalid")
        self.pack()
        self.check("无法读取")

    def test_empty_content(self):
        Image.new("RGBA", (4, 4)).save(self.first)
        self.pack()
        self.check("可见内容")

    def test_stale_image_and_manifest(self):
        self.image(self.names[0], 22)
        self.manifest.write_text(self.manifest.read_text() + "\n")
        report = self.check(self.first.name)
        self.assertIn(self.manifest.name, "\n".join(report["errors"]))

    def test_missing_entries(self):
        self.pack(skip=(self.first, self.manifest))
        self.check("ZIP 缺少")

    def test_extra_file(self):
        (self.items / "stale.png").write_bytes(b"old")
        self.check("stale.png")

    def test_missing_export_and_alias(self):
        self.first.unlink()
        self.check("导出目录 缺少")
        self.first.symlink_to(self.manifest)
        self.check("符号链接")

    def test_unsafe_duplicate_zip(self):
        link = ZipInfo("items/link.png")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with warnings.catch_warnings(), ZipFile(self.package, "a") as z:
            warnings.simplefilter("ignore", UserWarning)
            for name in ("../escape.png", "/abs.png", r"items\escape.png", self.manifest.name, link):
                z.writestr(name, b"unused")
        report = self.check("重复")
        self.assertIn("越界", "\n".join(report["errors"]))
        self.assertIn("符号链接", "\n".join(report["errors"]))

    def test_repeated_directory(self):
        with warnings.catch_warnings(), ZipFile(self.package, "a") as z:
            warnings.simplefilter("ignore", UserWarning)
            z.writestr("items/", b"")
            z.writestr("items/", b"")
        self.check("ZIP 重复 items/")

    def test_flat_zip_and_quoted_slice(self):
        for row in self.rows:
            row.update(path=Path(row["path"]).name, slice={"type": "1:1"})
        self.write(self.mapping, self.rows)
        self.update_docs()
        with ZipFile(self.package, "w") as z:
            for path in (self.manifest, *self.items.iterdir()):
                z.write(path, path.name)
        self.check()

    def test_broken_zip(self):
        self.package.write_bytes(b"invalid")
        self.check("ZIP")

    def test_damaged_compressed_member(self):
        try:
            import lzma
        except ImportError:
            self.skipTest("当前 Python 无 LZMA 支持")
        with ZipFile(self.package, "w", compression=ZIP_LZMA) as archive:
            for path in (self.manifest, *self.items.iterdir()):
                archive.write(path, path.relative_to(self.root))
        self.check()
        # 保留目录和文件名，单独破坏第一个成员的压缩数据。
        data = bytearray(self.package.read_bytes())
        start = 30 + int.from_bytes(data[26:28], "little") + int.from_bytes(data[28:30], "little")
        data[start + 20] ^= 1
        self.package.write_bytes(data)
        self.check("ZIP")

    def test_inconsistent_fields(self):
        for key, changed in (("state", "pressed"), ("category", "icon"), ("x", 7), ("width", 5),
                             ("element_id", "other"), ("path", "../bad.png"), ("transparent", False)):
            with self.subTest(field=key):
                self.write(self.contract, [dict(self.rows[0], **{key: changed}), self.rows[1]])
                self.check(key)

    def test_wrong_actual_size(self):
        self.rows[0]["width"] = 5
        self.update_docs()
        self.pack()
        self.check("尺寸")

    def test_checksum_mismatch(self):
        self.rows[0]["sha256"] = hashlib.sha256(b"old").hexdigest()
        self.update_docs()
        self.pack()
        self.check("sha256")

    def test_invalid_margins(self):
        self.rows[0]["slice"]["margins"][0] = 3
        self.write(self.mapping, self.rows)
        self.update_docs()
        self.pack()
        self.check("边距")

    def test_invalid_name(self):
        self.rows[0]["semantic_name"] = "shop-001"
        self.write(self.mapping, self.rows)
        self.check("semantic_name")

    def test_duplicate_and_missing_item(self):
        self.write(self.mapping, self.rows[:1] * 2)
        report = self.check("重复")
        self.assertIn(self.names[1], "\n".join(report["errors"]))

    def test_invalid_yaml(self):
        for malformed in ["items: []", "items: [null]", "items: [", "items: []\nitems: [{}]"]:
            with self.subTest(text=malformed):
                self.mapping.write_text(malformed)
                self.check("mapping")


if __name__ == "__main__":
    unittest.main()
