#!/usr/bin/env python3
"""Self-contained tests for check.py (profile: pc).

Run from this directory:
    python -m unittest -v

All fixtures are original synthetic files created in temporary directories.
No network, no third-party packages, no private project data.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).with_name("check.py")


def run_check(root: Path, *args: str, json_mode: bool = True) -> tuple[subprocess.CompletedProcess[str], dict | None]:
    cmd = [sys.executable, str(CHECK), "--root", str(root)]
    if json_mode:
        cmd.append("--json")
    cmd.extend(args)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    data = None
    if json_mode:
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            data = None
    return proc, data


def write(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def make_base(root: Path) -> None:
    write(
        root,
        "package.json",
        json.dumps(
            {
                "name": "demo-pc-admin",
                "private": True,
                "scripts": {"dev": "vite", "build": "vite build", "lint": "eslint ."},
                "dependencies": {
                    "vue": "^3.4.0",
                    "vue-router": "^4.3.0",
                    "pinia": "^2.1.0",
                    "tdesign-vue-next": "^1.0.0",
                },
                "devDependencies": {"vite": "^5.0.0", "typescript": "^5.3.0"},
            },
            ensure_ascii=False,
            indent=2,
        ),
    )
    write(
        root,
        "src/main.ts",
        "import { createApp } from 'vue';\nimport App from './App.vue';\ncreateApp(App).mount('#app');\n",
    )
    write(
        root,
        "src/App.vue",
        "<template><router-view /></template>\n"
        '<script setup lang="ts">\nconst appName = "demo";\n</script>\n'
        "<style>\n/* global entry style is allowed */\n</style>\n",
    )
    write(
        root,
        "src/router/index.ts",
        "import { createRouter, createWebHistory } from 'vue-router';\n"
        "const routes = [\n"
        "  { path: '/orders', component: () => import('@/pages/orders/index.vue') },\n"
        "];\n"
        "export default createRouter({ history: createWebHistory(), routes });\n",
    )
    write(
        root,
        "src/store/modules/permission.ts",
        "const modules = import.meta.glob('./../../pages/**/*.vue');\n"
        "export function loadView(name: string) {\n"
        "  return modules[name];\n"
        "}\n",
    )
    write(
        root,
        "src/utils/request/index.ts",
        "import axios from 'axios';\n"
        "export const request = axios.create({ baseURL: '/api' });\n",
    )
    write(
        root,
        "src/api/orders.ts",
        "import { request } from '@/utils/request';\n"
        "export function listOrders(query: Record<string, unknown>) {\n"
        "  return request.get({ url: '/orders/list', params: query });\n"
        "}\n",
    )
    write(
        root,
        "src/pages/orders/index.vue",
        "<template>\n"
        "  <div>\n"
        "    <button v-hasPermi=\"['orders:add']\" @click=\"add\">新增</button>\n"
        "    <ul>\n"
        "      <li v-for=\"item in list\" :key=\"item.id\">{{ item.name }}</li>\n"
        "    </ul>\n"
        "    <p v-if=\"loading\">加载中</p>\n"
        "  </div>\n"
        "</template>\n"
        '<script setup lang="ts">\n'
        "import { ref } from 'vue';\n"
        "import { listOrders } from '@/api/orders';\n"
        "const list = ref<Array<{ id: string; name: string }>>([]);\n"
        "const loading = ref(false);\n"
        "async function load() {\n"
        "  loading.value = true;\n"
        "  try {\n"
        "    await listOrders({ pageNum: 1, pageSize: 20 });\n"
        "  } finally {\n"
        "    loading.value = false;\n"
        "  }\n"
        "}\n"
        "function add() {}\n"
        "load();\n"
        "</script>\n"
        '<style scoped lang="less">\n'
        ".list { color: #333; }\n"
        "</style>\n",
    )
    write(
        root,
        "src/pages/orders/detail.vue",
        "<template>\n"
        "  <div>\n"
        "    <button v-hasRole=\"['admin']\">Admin</button>\n"
        "    <button v-hasPermi=\"[item.hasPermi]\">Dynamic</button>\n"
        "  </div>\n"
        "</template>\n"
        '<script setup lang="ts">\n'
        "const item = { hasPermi: 'orders:edit' };\n"
        "</script>\n"
        "<style scoped></style>\n",
    )
    write(
        root,
        "src/components/DataTable.vue",
        "<template>\n"
        "  <table>\n"
        "    <tr v-for=\"row in rows\" :key=\"row.id\"><td>{{ row.name }}</td></tr>\n"
        "  </table>\n"
        "</template>\n"
        '<script setup lang="ts">\n'
        "defineProps<{ rows: Array<{ id: string; name: string }> }>();\n"
        "</script>\n"
        "<style scoped>\n"
        "table { width: 100%; }\n"
        "</style>\n",
    )
    write(
        root,
        "src/components/PlainText.vue",
        "<template><span>label</span></template>\n",
    )
    write(
        root,
        "src/layouts/Header.vue",
        "<template><header>Header</header></template>\n"
        '<script setup lang="ts">\nconst title = "demo";\n</script>\n'
        "<style>\n.header { color: #333; }\n</style>\n",
    )
    write(
        root,
        "src/hooks/useTimer.ts",
        "import { onUnmounted } from 'vue';\n"
        "export function useTimer() {\n"
        "  const timer = setInterval(() => {}, 1000);\n"
        "  onUnmounted(() => clearInterval(timer));\n"
        "  return timer;\n"
        "}\n",
    )
    write(
        root,
        "src/hooks/useResize.ts",
        "export function useResize(handler: () => void) {\n"
        "  window.addEventListener('resize', handler);\n"
        "  return () => window.removeEventListener('resize', handler);\n"
        "}\n",
    )
    write(
        root,
        "src/utils/format.ts",
        "import merge from 'lodash/merge';\n"
        "import type { EChartsOption } from 'echarts';\n"
        "export function format(a: Record<string, unknown>, b: Record<string, unknown>) {\n"
        "  return merge(a, b);\n"
        "}\n"
        "export type ChartOption = EChartsOption;\n",
    )


class CheckTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="pc-gate-test-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def base(self) -> Path:
        make_base(self.root)
        return self.root

    def assert_finding(
        self,
        data: dict | None,
        rule: str,
        path: str | None = None,
        line: int | None = None,
    ) -> None:
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["profile"], "pc")
        self.assertEqual(data["status"], "fail")
        matches = [f for f in data["findings"] if f["rule"] == rule]
        self.assertTrue(matches, f"expected {rule}, got {data['findings']}")
        if path is not None:
            self.assertTrue(
                any(f["path"] == path for f in matches),
                f"expected path {path}, got {matches}",
            )
        if line is not None:
            self.assertTrue(
                any(f["line"] == line for f in matches),
                f"expected line {line}, got {matches}",
            )
        for f in matches:
            self.assertTrue(f["message"])
            self.assertGreaterEqual(f["line"], 1)

    # ---- CLI contract ----

    def test_compliant_project_passes(self) -> None:
        root = self.base()
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "pass")
        self.assertGreater(data["checked"], 0)
        self.assertEqual(data["findings"], [])
        self.assertEqual(data["rules_checked"], 14)
        self.assertEqual(data["projects"][0]["framework"], "vue3")
        self.assertEqual(data["projects"][0]["bundler"], "vite")
        self.assertTrue(data["projects"][0]["typescript"])
        self.assertNotIn(str(root), proc.stdout)

    def test_json_stdout_is_single_object(self) -> None:
        root = self.base()
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0)
        self.assertIsNotNone(data)
        self.assertTrue(proc.stdout.lstrip().startswith("{"))
        self.assertEqual(proc.stdout.count("\n{"), 0)

    def test_human_output_without_json(self) -> None:
        root = self.base()
        proc, _ = run_check(root, json_mode=False)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("profile: pc", proc.stdout)
        self.assertIn("status: pass", proc.stdout)
        self.assertIn("checked:", proc.stdout)

    def test_missing_root_is_error_json(self) -> None:
        proc, data = run_check(self.root / "does-not-exist")
        self.assertEqual(proc.returncode, 2)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["checked"], 0)
        self.assertEqual(data["findings"], [])

    def test_missing_root_argument_is_error_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(CHECK), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "error")

    def test_empty_directory_not_applicable(self) -> None:
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 3)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["checked"], 0)
        self.assertEqual(data["findings"], [])

    def test_miniapp_not_applicable(self) -> None:
        write(
            self.root,
            "package.json",
            json.dumps(
                {
                    "name": "demo-miniapp",
                    "dependencies": {"@dcloudio/uni-app": "^2.0.0", "vue": "^2.6.14"},
                    "scripts": {"build:mp-weixin": "uni-build"},
                }
            ),
        )
        write(self.root, "src/pages.json", "{}")
        write(self.root, "src/manifest.json", "{}")
        write(self.root, "src/pages/index/index.vue", "<template><view /></template>\n")
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 3)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "not_applicable")
        self.assertIn("uni-app", data["message"])

    def test_vue2_not_applicable(self) -> None:
        write(
            self.root,
            "package.json",
            json.dumps(
                {
                    "name": "demo-vue2",
                    "dependencies": {"vue": "^2.6.14"},
                    "devDependencies": {"vite": "^5.0.0"},
                }
            ),
        )
        write(self.root, "src/App.vue", "<template><div /></template>\n")
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 3)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "not_applicable")
        self.assertIn("Vue 2", data["message"])

    def test_malformed_package_json_is_error(self) -> None:
        write(self.root, "package.json", "{ not valid json")
        write(self.root, "src/App.vue", "<template><div /></template>\n")
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 2)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "error")

    def test_parent_discovers_pc_and_ignores_miniapp(self) -> None:
        pc = self.root / "pc-admin"
        pc.mkdir()
        make_base(pc)
        mini = self.root / "mini-app"
        mini.mkdir()
        write(
            mini,
            "package.json",
            json.dumps({"dependencies": {"@dcloudio/uni-app": "^2.0.0", "vue": "^2.6.14"}}),
        )
        write(mini, "src/pages.json", "{}")
        write(mini, "src/manifest.json", "{}")
        write(mini, "src/pages/index/index.vue", "<template><view /></template>\n")
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "pass")
        self.assertEqual([p["path"] for p in data["projects"]], ["pc-admin"])
        self.assertGreater(data["checked"], 0)

    def test_monorepo_depth_two_discovery(self) -> None:
        pc = self.root / "apps" / "pc-admin"
        pc.mkdir(parents=True)
        make_base(pc)
        write(
            self.root,
            "package.json",
            json.dumps({"name": "monorepo", "private": True, "workspaces": ["apps/*"]}),
        )
        proc, data = run_check(self.root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "pass")
        self.assertEqual([p["path"] for p in data["projects"]], ["apps/pc-admin"])

    def test_skips_node_modules_and_dist(self) -> None:
        root = self.base()
        write(
            root,
            "node_modules/pkg/bad.vue",
            "<template><div v-for=\"x in xs\">{{ x }}</div></template>\n",
        )
        write(
            root,
            "dist/bad.vue",
            "<template><div v-for=\"x in xs\">{{ x }}</div></template>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["findings"], [])

    # ---- Rule tests ----

    def test_pc_api_001_direct_http_in_page(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/bad.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import axios from 'axios';\n"
            "axios.get('/x');\n"
            "fetch('/y');\n"
            "new XMLHttpRequest();\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-001", "src/pages/orders/bad.vue", 3)
        assert data is not None
        lines = sorted(f["line"] for f in data["findings"] if f["rule"] == "PC-API-001")
        self.assertEqual(lines, [3, 4, 5, 6])

    def test_pc_api_001_type_only_axios_allowed(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/typeonly.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import type { AxiosRequestConfig } from 'axios';\n"
            "const cfg: AxiosRequestConfig = {};\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_pc_api_002_api_module_must_use_request(self) -> None:
        root = self.base()
        write(
            root,
            "src/api/bad.ts",
            "import axios from 'axios';\n"
            "export const x = () => axios.get('/x');\n",
        )
        write(
            root,
            "src/api/bad2.ts",
            "export const y = () => request.get({ url: '/y' });\n",
        )
        write(
            root,
            "src/api/good.ts",
            "import { request } from '@/utils/request';\n"
            "export const z = () => request.get({ url: '/z' });\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-002", "src/api/bad.ts", 1)
        self.assert_finding(data, "PC-API-002", "src/api/bad2.ts", 1)
        assert data is not None
        self.assertFalse(
            any(f["path"] == "src/api/good.ts" for f in data["findings"])
        )

    def test_pc_api_003_direct_request_import_in_page(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/direct.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import { request } from '@/utils/request';\n"
            "request.get({ url: '/x' });\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        write(
            root,
            "src/pages/orders/download.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import { download } from '@/utils/request';\n"
            "void download;\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-003", "src/pages/orders/direct.vue", 3)
        assert data is not None
        self.assertFalse(
            any(f["path"] == "src/pages/orders/download.vue" for f in data["findings"])
        )

    def test_pc_vue_001_script_lang(self) -> None:
        root = self.base()
        write(
            root,
            "src/components/NoLang.vue",
            "<template><div /></template>\n<script setup>\nconst x = 1;\n</script>\n",
        )
        write(
            root,
            "src/components/Jsx.vue",
            "<template><div /></template>\n<script lang=\"jsx\" setup>\nconst x = 1;\n</script>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-001", "src/components/NoLang.vue", 2)
        self.assert_finding(data, "PC-VUE-001", "src/components/Jsx.vue", 2)

    def test_pc_vue_002_scoped_style(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/Unscoped.vue",
            "<template><div /></template>\n<style>\n.x { color: red; }\n</style>\n",
        )
        write(
            root,
            "src/pages/orders/Scoped.vue",
            "<template><div /></template>\n<style scoped>\n.x { color: red; }\n</style>\n",
        )
        write(
            root,
            "src/pages/orders/Module.vue",
            "<template><div /></template>\n<style module>\n.x { color: red; }\n</style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-002", "src/pages/orders/Unscoped.vue", 2)
        assert data is not None
        self.assertFalse(
            any(f["path"] == "src/pages/orders/Scoped.vue" for f in data["findings"])
        )
        self.assertFalse(
            any(f["path"] == "src/pages/orders/Module.vue" for f in data["findings"])
        )

    def test_pc_vue_003_v_for_key(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/NoKey.vue",
            "<template>\n"
            "  <div>\n"
            "    <span v-for=\"item in list\">{{ item }}</span>\n"
            "    <span v-for=\"item in list\" :key=\"item.id\">{{ item }}</span>\n"
            "    <template v-for=\"item in list\"><b>{{ item }}</b></template>\n"
            "  </div>\n"
            "</template>\n"
            '<script setup lang="ts">\nconst list = [1, 2];\n</script>\n'
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-003", "src/pages/orders/NoKey.vue", 3)
        assert data is not None
        self.assertEqual(
            len([f for f in data["findings"] if f["rule"] == "PC-VUE-003"]), 1
        )

    def test_pc_vue_003_multiline_key_passes(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/MultiKey.vue",
            "<template>\n"
            "  <div\n"
            "    v-for=\"item in list\"\n"
            "    :key=\"item.id\"\n"
            "  >{{ item }}</div>\n"
            "</template>\n"
            '<script setup lang="ts">\nconst list = [1, 2];\n</script>\n'
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_pc_vue_004_v_if_with_v_for(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/Both.vue",
            "<template>\n"
            "  <div v-for=\"item in list\" v-if=\"show\" :key=\"item.id\">{{ item }}</div>\n"
            "</template>\n"
            '<script setup lang="ts">\nconst list = [1];\nconst show = true;\n</script>\n'
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-004", "src/pages/orders/Both.vue", 2)

    def test_pc_perf_001_lazy_routes(self) -> None:
        root = self.base()
        write(
            root,
            "src/router/bad.ts",
            "import Orders from '@/pages/orders/index.vue';\n"
            "export const routes = [{ path: '/x', component: Orders }];\n",
        )
        write(
            root,
            "src/store/modules/bad.ts",
            "const pages = import.meta.glob('./../../pages/**/*.vue', { eager: true });\n"
            "export { pages };\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-001", "src/router/bad.ts", 1)
        self.assert_finding(data, "PC-PERF-001", "src/store/modules/bad.ts", 1)

    def test_pc_perf_002_cleanup(self) -> None:
        root = self.base()
        write(
            root,
            "src/hooks/badTimer.ts",
            "export function badTimer() {\n  setInterval(() => {}, 1000);\n}\n",
        )
        write(
            root,
            "src/hooks/badListener.ts",
            "export function badListener() {\n  window.addEventListener('resize', () => {});\n}\n",
        )
        write(
            root,
            "src/hooks/good.ts",
            "export function good() {\n"
            "  const t = setInterval(() => {}, 1000);\n"
            "  clearInterval(t);\n"
            "  const h = () => {};\n"
            "  document.addEventListener('click', h);\n"
            "  document.removeEventListener('click', h);\n"
            "}\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-002", "src/hooks/badTimer.ts", 2)
        self.assert_finding(data, "PC-PERF-002", "src/hooks/badListener.ts", 2)
        assert data is not None
        self.assertFalse(any(f["path"] == "src/hooks/good.ts" for f in data["findings"]))

    def test_pc_perf_003_echarts_full_import(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/badChart.ts",
            "import * as echarts from 'echarts';\n"
            "export const chart = echarts;\n",
        )
        write(
            root,
            "src/utils/goodChart.ts",
            "import * as echarts from 'echarts/core';\n"
            "import type { EChartsOption } from 'echarts';\n"
            "export const chart = echarts;\n"
            "export type Option = EChartsOption;\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-003", "src/utils/badChart.ts", 1)
        assert data is not None
        self.assertFalse(
            any(f["path"] == "src/utils/goodChart.ts" for f in data["findings"])
        )

    def test_pc_perf_004_lodash_full_import(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/badLodash.ts",
            "import { merge } from 'lodash';\n"
            "export const x = merge({}, {});\n",
        )
        write(
            root,
            "src/utils/goodLodash.ts",
            "import merge from 'lodash/merge';\n"
            "import { cloneDeep } from 'lodash-es';\n"
            "import type { Dictionary } from 'lodash';\n"
            "export const x = merge({}, {});\n"
            "export const y = cloneDeep({});\n"
            "export type D = Dictionary<number>;\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-004", "src/utils/badLodash.ts", 1)
        assert data is not None
        self.assertFalse(
            any(f["path"] == "src/utils/goodLodash.ts" for f in data["findings"])
        )

    def test_pc_sec_001_dynamic_execution_and_html(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/badSec.ts",
            "export function bad(el: HTMLElement, x: string) {\n"
            "  eval('1');\n"
            "  new Function('return 1');\n"
            "  document.write('x');\n"
            "  el.innerHTML = x;\n"
            "  el.insertAdjacentHTML('beforeend', x);\n"
            "  const read = el.innerHTML;\n"
            "  const s = \"eval('1')\";\n"
            "  // eval('1')\n"
            "  return read + s;\n"
            "}\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-SEC-001", "src/utils/badSec.ts", 2)
        assert data is not None
        lines = sorted(f["line"] for f in data["findings"] if f["rule"] == "PC-SEC-001")
        self.assertEqual(lines, [2, 3, 4, 5, 6])

    def test_pc_ts_001_ts_nocheck(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/badTs.ts",
            "// @ts-nocheck\n"
            "export const x = 1;\n",
        )
        write(
            root,
            "src/utils/okTs.ts",
            "// @ts-ignore\n"
            "export const y = 2;\n"
            "export const s = '@ts-nocheck';\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-TS-001", "src/utils/badTs.ts", 1)
        assert data is not None
        self.assertFalse(any(f["path"] == "src/utils/okTs.ts" for f in data["findings"]))

    def test_pc_perm_001_permission_directive(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/Perm.vue",
            "<template>\n"
            "  <div>\n"
            "    <button v-hasPermi=\"[]\">Empty</button>\n"
            "    <button v-hasRole=\"'admin'\">String</button>\n"
            "    <button v-hasPermi=\"['orders:add']\">Ok</button>\n"
            "    <button v-hasRole=\"['admin']\">OkRole</button>\n"
            "    <button v-hasPermi=\"[item.hasPermi]\">Dynamic</button>\n"
            "  </div>\n"
            "</template>\n"
            '<script setup lang="ts">\nconst item = { hasPermi: "orders:edit" };\n</script>\n'
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERM-001", "src/pages/orders/Perm.vue", 3)
        assert data is not None
        lines = sorted(f["line"] for f in data["findings"] if f["rule"] == "PC-PERM-001")
        self.assertEqual(lines, [3, 4])

    def test_comments_and_strings_do_not_trigger(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/Comments.vue",
            "<template>\n"
            "  <!-- <div v-for=\"x in xs\">{{ x }}</div> -->\n"
            "  <!-- <div v-for=\"x in xs\" v-if=\"show\">{{ x }}</div> -->\n"
            "  <div>{{ \"v-for='x in xs'\" }}</div>\n"
            "</template>\n"
            '<script setup lang="ts">\n'
            "// import axios from 'axios';\n"
            "// fetch('/x');\n"
            "// eval('x');\n"
            "// setInterval(() => {}, 1000);\n"
            "// import { merge } from 'lodash';\n"
            "// import * as echarts from 'echarts';\n"
            "const s = \"import axios from 'axios'; fetch('/x'); eval('x');\";\n"
            "const t = `setInterval(() => {}, 1000);`;\n"
            "void s; void t;\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_baseline_suppresses_known_findings(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/Legacy.vue",
            "<template><div /></template>\n<style>\n.x { color: red; }\n</style>\n",
        )
        baseline = root / "baseline.json"
        baseline.write_text(
            json.dumps(
                {
                    "suppress": [
                        {
                            "rule": "PC-VUE-002",
                            "path": "src/pages/orders/Legacy.vue",
                            "count": 1,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        proc, data = run_check(root, "--baseline", str(baseline))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["suppressed"], 1)
        self.assertEqual(data["findings"], [])

        write(
            root,
            "src/pages/orders/Legacy.vue",
            "<template><div /></template>\n<style>\n.x { color: red; }\n</style>\n<style>\n.y { color: blue; }\n</style>\n",
        )
        proc, data = run_check(root, "--baseline", str(baseline))
        self.assertEqual(proc.returncode, 1)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["suppressed"], 1)
        self.assertEqual(len(data["findings"]), 1)

    def test_rules_subset(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/bad.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import axios from 'axios';\n"
            "axios.get('/x');\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root, "--rules", "PC-VUE-001")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["rules_checked"], 1)
        self.assertEqual(data["findings"], [])

        proc, data = run_check(root, "--rules", "PC-API-001")
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-001", "src/pages/orders/bad.vue", 3)

    def test_unknown_rule_is_error(self) -> None:
        root = self.base()
        proc, data = run_check(root, "--rules", "PC-NOPE")
        self.assertEqual(proc.returncode, 2)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "error")

    def test_crlf_line_numbers(self) -> None:
        root = self.base()
        content = (
            "<template>\r\n"
            "  <div>\r\n"
            "    <span v-for=\"item in list\">{{ item }}</span>\r\n"
            "  </div>\r\n"
            "</template>\r\n"
            '<script setup lang="ts">\r\nconst list = [1];\r\n</script>\r\n'
            "<style scoped></style>\r\n"
        )
        p = root / "src/pages/orders/Crlf.vue"
        p.write_bytes(content.encode("utf-8"))
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-003", "src/pages/orders/Crlf.vue", 3)

    def test_pc_perf_001_glob_array_and_glob_eager(self) -> None:
        root = self.base()
        write(
            root,
            "src/router/array.ts",
            "const pages = import.meta.glob(['./pages/a.vue', './pages/b.vue'], { eager: true });\n"
            "export { pages };\n",
        )
        write(
            root,
            "src/router/eager.ts",
            "const pages = import.meta.globEager('./pages/**/*.vue');\n"
            "export { pages };\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-001", "src/router/array.ts", 1)
        self.assert_finding(data, "PC-PERF-001", "src/router/eager.ts", 1)

    def test_pc_perf_002_window_set_interval(self) -> None:
        root = self.base()
        write(
            root,
            "src/hooks/windowTimer.ts",
            "export function windowTimer() {\n  window.setInterval(() => {}, 1000);\n}\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-002", "src/hooks/windowTimer.ts", 2)

    def test_pc_perm_001_missing_value(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/MissingPerm.vue",
            "<template>\n"
            "  <button v-hasPermi>NoValue</button>\n"
            "  <button v-hasPermi=\"[ ]\">SpacedEmpty</button>\n"
            "</template>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERM-001", "src/pages/orders/MissingPerm.vue", 2)
        assert data is not None
        lines = sorted(f["line"] for f in data["findings"] if f["rule"] == "PC-PERM-001")
        self.assertEqual(lines, [2, 3])

    def test_baseline_invalid_is_error(self) -> None:
        root = self.base()
        bad = root / "bad-baseline.json"
        bad.write_text("{ not json", encoding="utf-8")
        proc, data = run_check(root, "--baseline", str(bad))
        self.assertEqual(proc.returncode, 2)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["status"], "error")

    def test_pc_api_002_default_request_import_ok(self) -> None:
        root = self.base()
        write(
            root,
            "src/api/defaultRequest.ts",
            "import request from '@/utils/request';\n"
            "export const x = () => request.get({ url: '/x' });\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_pc_api_003_default_request_import(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/defaultRequest.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "import request from '@/utils/request';\n"
            "request.get({ url: '/x' });\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-003", "src/pages/orders/defaultRequest.vue", 3)

    def test_pc_api_001_window_fetch(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/windowFetch.vue",
            "<template><div /></template>\n"
            '<script setup lang="ts">\n'
            "window.fetch('/x');\n"
            "</script>\n"
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-API-001", "src/pages/orders/windowFetch.vue", 3)

    def test_pc_vue_004_template_v_if_v_for(self) -> None:
        root = self.base()
        write(
            root,
            "src/pages/orders/TemplateBoth.vue",
            "<template>\n"
            "  <template v-for=\"item in list\" v-if=\"show\">\n"
            "    <span :key=\"item.id\">{{ item }}</span>\n"
            "  </template>\n"
            "</template>\n"
            '<script setup lang="ts">\nconst list = [1];\nconst show = true;\n</script>\n'
            "<style scoped></style>\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-VUE-004", "src/pages/orders/TemplateBoth.vue", 2)

    def test_pc_perf_003_default_echarts_import(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/defaultChart.ts",
            "import echarts from 'echarts';\n"
            "export const chart = echarts;\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-003", "src/utils/defaultChart.ts", 1)

    def test_pc_perf_004_default_lodash_import(self) -> None:
        root = self.base()
        write(
            root,
            "src/utils/defaultLodash.ts",
            "import _ from 'lodash';\n"
            "export const x = _.merge({}, {});\n",
        )
        proc, data = run_check(root)
        self.assertEqual(proc.returncode, 1)
        self.assert_finding(data, "PC-PERF-004", "src/utils/defaultLodash.ts", 1)


if __name__ == "__main__":
    unittest.main()
