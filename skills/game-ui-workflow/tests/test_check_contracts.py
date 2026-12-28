"""以最小 v1 项目验证交付预检及失败定位。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_contracts.py"


class ContractTests(unittest.TestCase):
    """通过 CLI 核对退出状态、诊断类别及输入未被改动。"""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "shop"
        (self.root / "contracts").mkdir(parents=True)
        for name in ("gdd", "prd", "interaction"):
            (self.root / (name + ".md")).write_text("# 项目\n\n## 文档状态\n- status: approved\n", encoding="utf-8")
        for name in ("page.png", "page.md", "coin.png", "coin.md"):
            (self.root / name).write_text("仅验引用", encoding="utf-8")
        self.page = dict(id="home", status="approved", components=["coin"],
                         output={"image": "page.png", "brief": "page.md", "prompt": "page.md"})
        self.asset = dict(id="start", kind="page", screen_id="home", status="approved",
                          approved=True, path="page.png", prompt_path="page.md")
        self.rows = [self.asset]
        self.parts = dict(source_screen_id="home", source_screen_status="approved",
                          components=[dict(id="coin", prompt="coin.md", output="coin.png")])
        self.data = {
            "style-contract": dict(status="approved"),
            "screen-contract": dict(screens=[self.page]),
            "component-contract": self.parts,
            "asset-manifest": dict(assets=self.rows),
        }

    def check(self, category=None, reason="", suffix=""):
        for name, data in self.data.items():
            text = yaml.safe_dump({"schema_version": 1, "project_id": "shop", **data})
            (self.root / "contracts" / (name + ".yaml")).write_text(text + (suffix if name == "style-contract" else ""), encoding="utf-8")
        snapshot = lambda: {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if not p.is_symlink()}
        before = snapshot()
        r = subprocess.run([sys.executable, "-B", SCRIPT, self.root], text=True, capture_output=True)
        self.assertEqual(before, snapshot())
        self.assertEqual(r.returncode, int(category is not None), r.stderr or r.stdout)
        result = json.loads(r.stdout)
        self.assertIs(result["ok"], category is None)
        if category:
            self.assertIn(reason, str(result[category]))
        return result

    def test_approved(self):
        self.data["screen-contract"]["screens"].append(dict(id="later", status="planned"))
        self.assertEqual(self.check()["assets"], 1)

    def test_repeated_id(self):
        self.rows.append(self.asset)
        self.check("errors", "重复")

    def test_bad_reference(self):
        for key in ("component_id", "screen_id", "source_asset"):
            self.asset[key] = "missing"
            self.check("errors", key)
            del self.asset[key]

    def test_cyclic_reference(self):
        self.asset["source_asset"] = "start"
        self.check("errors", "循环")

    def test_unknown_screen_component(self):
        self.page["components"] = ["unknown"]
        self.check("errors", "home.components[0]")

    def test_missing_screen_documents(self):
        for key in ("prompt", "brief"):
            self.page["output"][key] = "missing.md"
            self.check("errors", "home.output." + key)
            del self.page["output"][key]
            self.check("errors", "home.output." + key)
            self.page["output"][key] = "page.md"

    def test_manifest_mismatch(self):
        self.page["output"]["image"] = "coin.png"
        self.check("errors", "output.image")

    def test_not_approved(self):
        self.asset.update(status="generated", approved=False)
        self.check("blocked", "generated")
        self.asset.update(status="stale")
        self.check("blocked", "stale")

    def test_approval_conflict(self):
        self.asset.update(approved=False)
        self.check("errors", "冲突")
        self.asset.update(status="stale", approved=True)
        self.check("errors", "冲突")

    def test_absent_approval(self):
        del self.asset["approved"]
        self.check("unverified", "approved")

    def test_invalid_approval(self):
        for text in ("yes", '"true"', "1"):
            self.check("errors", "YAML", "approved: " + text + "\n")

    def test_bad_yaml_tag(self):
        for value in ("!!bool bogus", "!!timestamp bogus"):
            self.check("errors", "YAML", "field: " + value + "\n")

    def test_planned_screen_with_asset(self):
        self.data["screen-contract"]["screens"].append(dict(id="later", status="planned"))
        self.rows.append(dict(self.asset, id="next", kind="component", component_id="coin", screen_id="later"))
        self.check("blocked", "planned")

    def test_duplicate_yaml_key(self):
        self.check("errors", "重键", "status: approved\n")

    def test_bad_project_id(self):
        self.data["style-contract"]["project_id"] = "other"
        self.check("errors", "project_id")

    def test_unknown_version(self):
        self.data["style-contract"]["schema_version"] = True
        self.check("unverified", "schema_version")

    def test_stale_marker(self):
        self.asset["stale"] = True
        self.check("blocked", "stale=true")

    def test_out_of_scope(self):
        for path in ("../file", "/etc/hosts", "coin.md/", "", "link"):
            if path == "link":
                (self.root / path).symlink_to(self.root / "page.md")
            self.asset["prompt_path"] = path
            self.check("errors", "prompt_path")

    def test_missing_component_file(self):
        (self.root / "coin.png").unlink()
        self.check("errors", "coin.output")

    def test_unsupported(self):
        del self.data["screen-contract"]
        self.check("unverified", "screen-contract")

    def test_ambiguous_approval(self):
        for text in ("## 其他\n- status: approved", "## 文档状态\n- status: draft\n- status: approved",
                     "## 文档状态\n~~~\n- status: approved\n~~~"):
            (self.root / "prd.md").write_text(text, encoding="utf-8")
            self.check("unverified", "prd.md")

    def test_skip_is_not_approval(self):
        (self.root / "quickstart.md").write_text("用户跳过", encoding="utf-8")
        (self.root / "gdd.md").write_text("## 文档状态\n- status: draft", encoding="utf-8")
        self.check("blocked", "draft")

    def test_example_is_not_approval(self):
        for heading in ("# 示例", "### 示例", "  #### 示例", "示例\n---"):
            (self.root / "prd.md").write_text(f"## 文档状态\n{heading}\n- status: approved\n", encoding="utf-8")
            self.check("unverified", "prd.md")

    def test_later_stage(self):
        self.data["sprite-contract"] = dict(status="approved", review={"complete": True})
        self.check("unverified", "无字")
        self.data["sprite-contract"] = dict(status="stale", review={"complete": True, "text_free": True})
        self.check("blocked", "stale")


if __name__ == "__main__":
    unittest.main()
