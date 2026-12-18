"""通过真实命令行和临时工程验证静态诊断，测试不依赖本机工具。"""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inspect_environment.py"


class EnvironmentTests(unittest.TestCase):
    """所有输入均在受控目录中，失败时核对具体原因。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "My project"
        self.settings = self.project / ".settings"
        self.settings.mkdir(parents=True)
        self.tools = self.root / "Tools"
        self.tools.mkdir()
        self.packs = self.root / "Packs"
        self.packs.mkdir()
        self.host = platform.system().lower()

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.root.rglob("*")}

    def check(self, *args, error=None):
        before = self.snapshot()
        process = subprocess.run(
            [sys.executable, "-B", SCRIPT, "--project", self.project, "--tool-root", self.tools,
             "--pack-root", self.packs, *args], cwd=self.root, capture_output=True, text=True, timeout=8)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(process.returncode, int(bool(error)), process.stderr + process.stdout)
        result = json.loads(process.stdout)
        self.assertEqual(result["ok"], not error)
        if error:
            self.assertIn(error, " ".join(result["errors"]))
        return result

    def tool(self, folder, name):
        folder.mkdir(exist_ok=True, parents=True)
        path = folder / (name + (".exe" if os.name == "nt" else ""))
        path.write_text("#!/bin/sh\ntouch ran-tool\n")
        path.chmod(0o755)
        return path

    def bundle(self, dirname, version, host=None):
        folder = self.tools / "cmake" / dirname
        self.tool(folder / "bin", "cmake")
        (folder / "CubeBundle.json").write_text(json.dumps({
            "name": "cmake", "version": version, "platform": host or self.host}))

    def pack(self, version="5.9.0", payload=True):
        folder = self.packs / "ARM" / "CMSIS" / version
        folder.mkdir(parents=True)
        (folder / "ARM.CMSIS.pdsc").write_text(
            f'<package><vendor>ARM</vendor><name>CMSIS</name><releases>'
            f'<release version="{version}"/></releases>'
            '<components><component><files><file name="data.h" category="header"/>'
            '</files></component></components></package>')
        if payload:
            (folder / "data.h").write_text("/* stub */")
        return folder

    def test_nested_project(self):
        (self.project / "Board.ioc2").touch()
        (self.project / "Board.csolution.yml").touch()
        (self.project / "cube-dcm.json").write_text("{}")
        export = self.project / "Export"
        export.mkdir()
        (export / "CMakePresets.json").write_text(json.dumps({
            "version": 3, "configurePresets": [{"name": "gcc", "toolchainFile": "gcc.cmake"}],
            "buildPresets": [{"name": "all", "configurePreset": "gcc"}]}))
        data = self.check("--require-ioc2", "--preset", "gcc")
        self.assertIn("Board.ioc2", data["files"])
        self.assertIn("Board.csolution.yml", data["files"])
        self.assertIn("cube-dcm.json", data["files"])
        self.assertIn("gcc.cmake", str(data["presets"]))
        self.assertIn("all", str(data["presets"]))

    def test_required_only_on_request(self):
        (self.project / "Board.ioc").touch()
        self.assertIn("cube", self.check()["missing"])
        self.check("--require-ioc2", error="缺少 .ioc2")
        self.check("--preset", "gcc", error="gcc")

    def test_summary_matches_full_diagnostics(self):
        self.bundle("installed", "3.29.0")
        self.pack()
        presets = [{"name": "base", "hidden": True}, {"name": "other"}, {"name": "debug",
                    "cacheVariables": {"TOOLCHAIN_FILE": "GCC.cmake"}}]
        (self.project / "CMakePresets.json").write_text(json.dumps({
            "version": 4, "include": ["other.json"], "configurePresets": presets}))
        args = ["--require-tool", "cmake", "--preset", "debug", "--pack", "ARM::CMSIS@5.9.0",
                "--bundle", "cmake@3.29.0"]
        full = self.check(*args)
        summary = self.check(*args, "--summary")
        for key in ("ok", "host", "errors", "unknown", "missing", "requirements"):
            self.assertEqual(summary[key], full[key])
        self.assertEqual(summary["counts"], dict(files=1, presets=3, bundles=1))
        self.assertEqual(summary["toolCounts"]["cmake"], 1)
        self.assertEqual(summary["verifiedPacks"], ["ARM::CMSIS@5.9.0"])
        self.assertEqual(summary["requestedPresets"], [full["presets"][-1]])
        self.assertNotIn(str(self.root), str(summary))

    def test_summary_keeps_all_errors(self):
        args = ["--require-ioc2", "--require-tool", "missing", "--preset", "absent"]
        full = self.check(*args, error="missing")
        short = self.check(*args, "--summary", error="missing")
        self.assertEqual(short["errors"], full["errors"])
        self.assertEqual(len(short["errors"]), 3)
        self.assertEqual(short["requestedPresets"], [])

    def test_summary_invalid_input(self):
        summary = self.check("--summary", "--bundle", "bad", error="依赖格式")
        self.assertFalse(summary["ok"])

    def test_hidden_presets_are_not_selectable(self):
        base = {"name": "default", "hidden": True}
        debug = {"name": "debug_GCC", "inherits": "default",
                 "cacheVariables": {"TOOLCHAIN_FILE": "GCC.14.3.1.cmake"}}
        (self.project / "CMakePresets.json").write_text(json.dumps({
            "version": 3, "configurePresets": [base, debug], "buildPresets": [base]}))
        rows = self.check("--preset", "debug_GCC")["presets"]
        self.assertEqual([row["hidden"] for row in rows], [True, False, True])
        self.assertIsNone(rows[1]["toolchainFile"])
        self.assertEqual(rows[1]["toolchainHints"], debug["cacheVariables"])
        self.check("--preset", "default", error="隐藏")

    def test_visible_name_in_other_kind(self):
        (self.project / "CMakeUserPresets.json").write_text(json.dumps({
            "version": 3, "configurePresets": [{"name": "common", "hidden": True}, {"name": "gcc"}],
            "buildPresets": [{"name": "common", "configurePreset": "gcc"}]}))
        self.check("--preset", "common")

    def test_typed_cache_hints_do_not_replace_toolchain(self):
        preset = {"name": "gcc", "toolchainFile": "direct.cmake", "cacheVariables": {
            "CMAKE_TOOLCHAIN_FILE": {"type": "FILEPATH", "value": "cache.cmake"},
            "TOOLCHAIN_FILE": None, "OTHER": "not-for-output"}}
        (self.project / "CMakePresets.json").write_text(json.dumps({"version": 3, "configurePresets": [preset]}))
        data = self.check("--preset", "gcc")
        row = data["presets"][0]
        self.assertEqual(row["toolchainFile"], "direct.cmake")
        self.assertEqual(row["toolchainHints"], {"CMAKE_TOOLCHAIN_FILE": "cache.cmake"})
        self.assertNotIn("not-for-output", str(data))

    def test_invalid_preset_fields(self):
        for fields in ({"hidden": "false"}, {"cacheVariables": []}, {"name": " "}):
            with self.subTest(fields=fields):
                (self.project / "CMakePresets.json").write_text(json.dumps({
                    "version": 3, "configurePresets": [{"name": "base", **fields}]}))
                self.check(error="CMakePresets.json")

    def test_two_tools_neither_executed(self):
        tool1 = self.tool(self.tools / "bin", "cube")
        tool2 = self.tool(self.root / "second", "cube")
        data = self.check("--require-tool", "cube", "--tool-root", tool2.parent)
        self.assertEqual(data["tools"]["cube"], [str(tool1), str(tool2)])
        self.assertIn("cube", str(data["unknown"]))

    def test_missing_tool(self):
        self.check("--require-tool", "arm-none-eabi-gcc", error="缺少工具")

    def test_host_lock(self):
        self.bundle("old", "3.2.0")
        self.bundle("another", "4.3.1+st.1")
        (self.settings / "bundles-lock.store.json").write_text(json.dumps({"resolved": [
            {"name": "cmake", "version": "4.3.1+st.1", "platform": self.host},
            {"name": "cmake", "version": "3.2.0", "platform": "other"}]}))
        data = self.check("--require-tool", "cmake")
        self.assertEqual(len(data["bundles"]), 2)
        self.assertEqual(len(data["tools"]["cmake"]), 2)
        self.check("--bundle", "cmake@3.2.0", error="冲突")

    def test_missing_or_incompatible_bundle(self):
        self.bundle("3.2.0", "3.1.0")
        self.bundle("backup", "3.2.0", "other")
        self.check("--bundle", "cmake@3.2.0", error="冲突")
        self.check("--bundle", "ninja@1.2.3", error="缺少 Bundle")

    def test_direct_requirement(self):
        (self.settings / "bundles.store.json").write_text(
            '{"bundles":[{"name":"cmake","version":"4.3.1+st.1"}]}')
        self.check(error="缺少 Bundle")
        self.bundle("4.3.1", "4.3.1+st.1")
        self.check()

    def test_range_unknown(self):
        self.bundle("current", "4.3.1+st.1")
        (self.settings / "bundles.store.json").write_text(
            '{"bundles":[{"name":"cmake","version":"^4.3.0"}]}')
        self.assertIn("^4.3.0", str(self.check()["unknown"]))

    def test_resolved_pack(self):
        (self.project / "Board.cbuild-pack.yml").write_text(
            "cbuild-pack:\n  resolved-packs:\n    - resolved-pack: ARM::CMSIS@5.9.0\n")
        self.check(error="缺少 Pack")
        self.pack("5.8.0")
        self.check(error="冲突")
        self.pack()
        self.assertIn("ARM::CMSIS@5.9.0", str(self.check()["packs"]))

    def test_pdsc_alone(self):
        folder = self.pack(payload=False)
        for junk in ("Include", "README", "data.h"):
            path = folder / junk
            if junk == "Include":
                path.mkdir()
            else:
                path.write_text("unrelated" if junk == "README" else "")
            data = self.check("--pack", "ARM::CMSIS@5.9.0", error="缺少 Pack")
            self.assertFalse(data["packs"])

    def test_lock_conflict(self):
        self.pack()
        self.pack("5.8.0")
        self.check("--pack", "ARM::CMSIS@5.9.0", "--pack", "ARM::CMSIS@5.8.0", error="锁版本冲突")

    def test_mislabelled_pack(self):
        pdsc = self.pack() / "ARM.CMSIS.pdsc"
        pdsc.write_text(pdsc.read_text().replace("5.9.0", "5.8.0"))
        data = self.check("--pack", "ARM::CMSIS@5.9.0", error="描述冲突")
        self.assertFalse(data["packs"])

    def test_declared_include_folder(self):
        folder = self.pack(payload=False)
        pdsc = folder / "ARM.CMSIS.pdsc"
        pdsc.write_text(pdsc.read_text().replace('name="data.h" category="header"',
                                               'name="Include/" category="include"'))
        include = folder / "Include"
        include.mkdir()
        self.check("--pack", "ARM::CMSIS@5.9.0", error="缺少 Pack")
        (include / "api.h").write_text("/* actual content */")
        self.check("--pack", "ARM::CMSIS@5.9.0")

    def test_malformed_lock(self):
        (self.project / "Board.cbuild-pack.yml").write_text("cbuild-pack: {}")
        self.check(error="resolved-packs")

    def test_linked_lock(self):
        external = self.root / "other.json"
        external.write_text('{"resolved": []}')
        lock = self.settings / "bundles-lock.store.json"
        lock.symlink_to(external)
        self.check(error=lock.name)

    def test_duplicate_lock_fields(self):
        locks = [
            (self.settings / "bundles-lock.store.json", '{"resolved": [{}], "resolved": []}'),
            (self.project / "Board.cbuild-pack.yml",
             "cbuild-pack:\n  resolved-packs: [{}]\n  resolved-packs: []\n"),
        ]
        for path, text in locks:
            with self.subTest(lock=path.name):
                path.write_text(text)
                try:
                    self.check(error=path.name)
                finally:
                    path.unlink()

    def test_broken_metadata(self):
        (self.project / "CMakePresets.json").write_text("{")
        self.check(error="CMakePresets.json")

    def test_invalid_dependency_id(self):
        self.check("--pack", "../::CMSIS@5.9.0", error="格式")
        self.check("--bundle", "ninja@>=1.2", error="格式")


if __name__ == "__main__":
    unittest.main()
