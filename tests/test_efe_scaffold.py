import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools import efe_init, efe_plan, efe_preflight, efe_run, efe_solution_review, efe_swarm


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archives = Path(tmp.name)
        self.root = self.archives / "new project"
        self.mini = self.root / "unibest"
        self.java = self.root / "ruoyi-tdesign"
        self.pc = self.java / "ruoyi-ui"
        self.package = {
            "name": "unibest",
            "dependencies": {"vue": "^3.4", "@dcloudio/uni-app": "3", "@dcloudio/uni-mp-weixin": "3"},
            "scripts": {"build:mp": "uni build -p mp-weixin"},
        }
        self.pins = []
        for (name, prefix, folder, _), files in zip(efe_init.ARCHIVES, (
            {
                "pom.xml": "<project/>",
                "ruoyi-modules/pom.xml": "<project/>",
                "ruoyi-ui/package.json": '{"dependencies":{"vue":"~3.5","tdesign-vue-next":"1.19.1"}}',
                "ruoyi-ui/src/App.vue": "<template><t-button /></template>",
                "ruoyi-ui/yarn.lock": "",
            },
            {
                "package.json": json.dumps(self.package),
                "pages.config.ts": "throw new Error('never evaluate')",
                "manifest.config.ts": "throw new Error('never evaluate')",
                "src/App.vue": "<template><view /></template>",
                "pnpm-lock.yaml": "",
                "package-lock.json": "{}",
            },
        )):
            path = self.archives / name
            with zipfile.ZipFile(path, "w") as archive:
                for rel, text in files.items():
                    archive.writestr(prefix + "/" + rel, text)
            self.pins.append((name, prefix, folder, hashlib.sha256(path.read_bytes()).hexdigest()))
        pins = patch.object(efe_init, "ARCHIVES", self.pins)
        pins.start()
        self.addCleanup(pins.stop)

    def test_bootstrap_matches_every_detector_and_template(self):
        self.root.mkdir()
        efe_init.initialize(self.root, self.archives)
        self.assertIn("/unibest/", (self.root / ".gitignore").read_text(encoding="utf-8"))
        manifest = json.loads((self.root / "fence-profiles.json").read_text(encoding="utf-8"))
        expected = {
            "backend": "ruoyi-tdesign", "pc": "ruoyi-tdesign/ruoyi-ui",
            "miniapp": "unibest", "api_latency": "ruoyi-tdesign",
        }
        self.assertEqual(manifest["profile_roots"], {**expected, "delivery": "."})
        self.assertEqual(set(manifest["profiles"]), set(manifest["profile_roots"]))
        roots, _ = efe_run.detect_project(self.root)
        self.assertEqual(efe_run.build_generated_manifest(roots, True)["profile_roots"], manifest["profile_roots"])
        for tool in (efe_plan, efe_solution_review, efe_preflight):
            stack, signals = tool.detect_stack(self.root)
            self.assertEqual(signals["profile_roots"], expected)
        with patch.object(efe_preflight, "which_any", return_value=None):
            tools = efe_preflight.build_tools(self.root, stack, signals, 1)
        required = {t["id"] for t in tools if t["required_now"]}
        self.assertTrue({"yarn", "pnpm", "mvn", "node", "java"} <= required)
        self.assertNotIn("npm", required)
        draft = efe_solution_review.generate_draft(self.root, stack, signals, {})
        self.assertIn("TDesign", draft)
        self.assertIn("unibest", draft)
        self.assertFalse((self.root / "solution-approval.json").exists())

    def test_ownership_has_no_backend_pc_or_api_overlap(self):
        efe_init.initialize(self.root, self.archives)
        plan = efe_plan.build_plan(self.root, "efe-output", None, None, None)
        for rel, owner in (
            ("ruoyi-tdesign/ruoyi-modules/system/src/A.java", "backend-dev"),
            ("ruoyi-tdesign/ruoyi-modules/pom.xml", "integrator"),
            ("ruoyi-tdesign/script/sql/mysql/new.sql", "backend-dev"),
            ("ruoyi-tdesign/ruoyi-ui/src/pages/index.vue", "pc-dev"),
            ("ruoyi-tdesign/ruoyi-ui/yarn.lock", "integrator"),
            ("unibest/pages.config.ts", "miniapp-dev"),
            ("ruoyi-tdesign/api-samples.csv", "api-performance-verifier"),
        ):
            self.assertEqual(efe_plan.resolve_owner(rel, plan["ownership"]), owner)
        _, conflicts = efe_swarm.validate_plan(plan)
        self.assertFalse(conflicts, conflicts)

    def test_single_archive_and_non_wechat_targets(self):
        efe_init.initialize(self.root, self.archives)
        self.assertEqual(efe_run.detect_project(self.java)[0]["pc"], "ruoyi-ui")
        self.assertEqual(efe_plan.detect_stack(self.pc)[0], ["pc"])
        self.assertEqual(efe_plan.detect_stack(self.mini)[0], ["miniapp"])
        self.package["scripts"] = {"build": "uni build -p h5"}
        (self.mini / "package.json").write_text(json.dumps(self.package), encoding="utf-8")
        self.assertEqual(efe_plan.detect_stack(self.mini)[0], [])
        self.assertEqual(self.check("miniapp", self.mini)["status"], "not_applicable")

    def check(self, profile, folder):
        proc = subprocess.run(
            [sys.executable, str(efe_init.TOOL_ROOT / "profiles" / profile / "check.py"),
             "--root", str(folder), "--json"], capture_output=True, encoding="utf-8",
        )
        self.assertIn(proc.returncode, (0, 1, 2, 3), proc.stderr)
        return json.loads(proc.stdout)

    def test_unibest_checks_source_without_claiming_generated_evidence(self):
        efe_init.initialize(self.root, self.archives)
        src = self.mini / "src"
        (src / "http").mkdir()
        (src / "http/http.ts").write_text("uni.request({})", encoding="utf-8")
        (src / "pages").mkdir()
        page = src / "pages/index.vue"
        page.write_text('<script setup lang="ts">uni.request<T>({})</script>', encoding="utf-8")
        result = self.check("miniapp", self.mini)
        self.assertEqual(result["status"], "fail")
        self.assertEqual({(f["rule"], f["path"]) for f in result["findings"]}, {
            ("MINI-GEN-01", "pages.config.ts"), ("MINI-REQ-01", "src/pages/index.vue"),
        })
        self.assertEqual(self.check("pc", self.mini)["status"], "not_applicable")
        (src / "pages.json").write_text('{"pages":[{"path":"pages/missing"}]}', encoding="utf-8")
        self.assertEqual(self.check("miniapp", self.mini)["status"], "error")
        (src / "manifest.json").write_text('{"mp-weixin":{}}', encoding="utf-8")
        result = self.check("miniapp", self.mini)
        self.assertEqual({f["rule"] for f in result["findings"]}, {"MINI-CONFIG-01", "MINI-ROUTE-01", "MINI-REQ-01"})
        page.write_text("<template><view /></template>", encoding="utf-8")
        (src / "pages.json").write_text('{"pages":[{"path":"pages/index"}]}', encoding="utf-8")
        (src / "manifest.json").write_text('{"mp-weixin":{"appid":"synthetic"}}', encoding="utf-8")
        self.assertEqual(self.check("miniapp", self.mini)["status"], "pass")

    def test_missing_or_modified_archives_do_not_publish_partial_project(self):
        second = self.archives / self.pins[1][0]
        second.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            efe_init.initialize(self.root, self.archives)
        self.assertFalse(self.root.exists())
        second.unlink()
        with self.assertRaisesRegex(ValueError, "unibest.zip"):
            efe_init.initialize(self.root, self.archives)
        self.assertFalse(self.root.exists())

    def test_existing_project_and_traversal_are_rejected(self):
        efe_init.initialize(self.root, self.archives)
        with self.assertRaisesRegex(ValueError, "覆盖"):
            efe_init.initialize(self.root, self.archives)
        with self.assertRaisesRegex(ValueError, "分离"):
            efe_init.initialize(efe_init.TOOL_ROOT / "examples", self.archives)
        bad = self.archives / "bad.zip"
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("prefix/../outside", "invalid")
        with self.assertRaisesRegex(ValueError, "不安全"):
            efe_init.unpack(bad, "prefix", self.root, hashlib.sha256(bad.read_bytes()).hexdigest())
        self.assertFalse((self.archives / "outside").exists())
