#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-contained tests for check.py (profile=miniapp).

Run in this directory:
    python -m unittest -v test_check.py
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).with_name("check.py")
EXAMPLES = Path(__file__).with_name("examples")

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Z1ZkAAAAASUVORK5CYII="
)

BASE_PACKAGE = {
    "name": "demo-miniapp",
    "version": "1.0.0",
    "private": True,
    "scripts": {"dev:mp-weixin": "uni-build --watch", "build:mp-weixin": "uni-build"},
    "dependencies": {"@dcloudio/uni-app": "^2.0.0", "vue": "^2.6.14"},
}

BASE_PROJECT_CONFIG = {
    "appid": "wx0000000000000000",
    "compileType": "miniprogram",
    "setting": {"urlCheck": True},
}

BASE_MANIFEST = {
    "name": "demo-miniapp",
    "appid": "",
    "versionName": "1.0.0",
    "versionCode": "100",
    "vueVersion": "2",
    "mp-weixin": {
        "appid": "wx0000000000000000",
        "setting": {"urlCheck": True, "es6": True, "postcss": True, "minified": True},
        "usingComponents": True,
        "permission": {"scope.userLocation": {"desc": "用于展示附近门店"}},
        "requiredPrivateInfos": ["getLocation"],
    },
}

BASE_PAGES = {
    "pages": [
        {"path": "pages/index/index", "style": {"navigationBarTitleText": "首页"}},
        {"path": "pages/detail/detail", "style": {"navigationBarTitleText": "详情"}},
    ],
    "subPackages": [
        {
            "root": "pages/sub",
            "pages": [{"path": "list/list", "style": {"navigationBarTitleText": "列表"}}],
        }
    ],
    "preloadRule": {"pages/index/index": {"network": "all", "packages": ["pages/sub"]}},
    "globalStyle": {
        "navigationBarTitleText": "示例",
        "usingComponents": {"demo-button": "./wxcomponents/demo/button/button"},
    },
    "tabBar": {
        "color": "#666666",
        "selectedColor": "#1677ff",
        "backgroundColor": "#ffffff",
        "list": [
            {
                "pagePath": "pages/index/index",
                "text": "首页",
                "iconPath": "static/tabs/home.png",
                "selectedIconPath": "static/tabs/home.png",
            },
            {
                "pagePath": "pages/detail/detail",
                "text": "详情",
                "iconPath": "static/tabs/detail.png",
                "selectedIconPath": "static/tabs/detail.png",
            },
        ],
    },
}

BASE_FILES = {
    "package.json": json.dumps(BASE_PACKAGE, ensure_ascii=False, indent=2),
    "project.config.json": json.dumps(BASE_PROJECT_CONFIG, ensure_ascii=False, indent=2),
    "src/manifest.json": json.dumps(BASE_MANIFEST, ensure_ascii=False, indent=2),
    "src/pages.json": json.dumps(BASE_PAGES, ensure_ascii=False, indent=2),
    "src/App.vue": """<script>
export default {
  onLaunch() {},
  onShow() {}
};
</script>
<style>
page { background: #ffffff; }
</style>
""",
    "src/main.js": """import Vue from 'vue';
import App from './App';

Vue.config.productionTip = false;
App.mpType = 'app';
const app = new Vue({ ...App });
app.$mount();
""",
    "src/utils/request.js": """const BASE_URL = 'https://api.example.com';

export function request(options = {}) {
  return new Promise((resolve, reject) => {
    uni.request({
      url: BASE_URL + (options.url || ''),
      method: options.method || 'GET',
      data: options.data || {},
      header: { 'content-type': 'application/json', ...(options.header || {}) },
      timeout: 10000,
      success: (res) => resolve(res.data),
      fail: (err) => reject(err)
    });
  });
}
""",
    "src/api/user.js": """import { request } from '@/utils/request';

export function getUser(id) {
  return request({ url: '/user/' + id });
}
""",
    "src/utils/tip.js": """export default class Tip {
  static alert(title) {
    uni.showToast({ title, icon: 'none' });
  }
}
""",
    "src/utils/config.js": """export function readTitle(pageConfig) {
  return pageConfig.window && pageConfig.window.navigationBarTitleText;
}

export const devHost = 'http://localhost:8080';
""",
    "src/components/foo/foo.vue": """<template>
  <view class="foo">{{ label }}</view>
</template>
<script>
export default {
  name: 'Foo',
  props: { label: { type: String, default: '' } }
};
</script>
""",
    "src/wxcomponents/demo/button/button.json": '{"component": true}\n',
    "src/wxcomponents/demo/button/button.js": "Component({ properties: { text: { type: String, value: '' } } });\n",
    "src/wxcomponents/demo/button/button.wxml": "<button>{{text}}</button>\n",
    "src/wxcomponents/demo/button/button.wxss": ".demo-button { color: #333; }\n",
    "src/pages/index/index.vue": """<template>
  <view class="page">
    <demo-button text="demo" />
    <view v-for="item in list" :key="item.id" class="row">{{ item.name }}</view>
    <!-- // wx.request({ url: 'http://legacy.example.com' }) -->
  </view>
</template>
<script>
import { getUser } from '@/api/user';

export default {
  data() {
    return { list: [{ id: 1, name: 'A' }] };
  },
  onLoad() {
    getUser(1).then(() => {});
  }
};
</script>
<style>
.page { padding: 24rpx; }
</style>
""",
    "src/pages/detail/detail.vue": """<template>
  <view class="page">
    <text>{{ title }}</text>
  </view>
</template>
<script>
export default {
  data() {
    return { title: '详情' };
  },
  onLoad() {
    uni.getLocation({
      type: 'gcj02',
      success: () => {}
    });
    // #ifdef H5
    window.location.href = 'https://example.com';
    // #endif
    // #ifndef MP-WEIXIN
    document.title = 'detail';
    // #endif
  }
};
</script>
""",
    "src/pages/sub/list/list.vue": """<template>
  <view>
    <view v-for="row in rows" :key="row.id">{{ row.name }}</view>
  </view>
</template>
<script>
export default {
  data() {
    return { rows: [] };
  }
};
</script>
""",
    "src/static/tabs/home.png": TINY_PNG,
    "src/static/tabs/detail.png": TINY_PNG,
    "src/pages/sub/static/icon.png": TINY_PNG,
}


def make_project(root, overrides=None, remove=None):
    root = Path(root)
    files = dict(BASE_FILES)
    if overrides:
        files.update(overrides)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    for rel in remove or []:
        path = root / rel
        if path.exists():
            path.unlink()
    return root


def read_json(root, rel):
    return json.loads((Path(root) / rel).read_text(encoding="utf-8"))


def write_json(root, rel, data):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")


def run_check(root, *args, json_mode=True):
    cmd = [sys.executable, str(CHECK), "--root", str(root)]
    if json_mode:
        cmd.append("--json")
    cmd.extend(args)
    proc = subprocess.run(cmd, capture_output=True, timeout=90)
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    data = None
    if json_mode and stdout.strip():
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            data = None
    return proc.returncode, data, stdout, stderr


def rule_ids(data):
    return {f["rule"] for f in (data or {}).get("findings", [])}


def findings_for(data, rule):
    return [f for f in (data or {}).get("findings", []) if f["rule"] == rule]


class GateTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="miniapp-gate-")
        self.root = Path(self._tmp.name) / "project"
        make_project(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def run_ok(self, *args):
        rc, data, stdout, stderr = run_check(self.root, *args)
        self.assertEqual(rc, 0, msg=f"expected pass, got rc={rc}, stdout={stdout[:500]}, stderr={stderr[:500]}")
        self.assertIsNotNone(data, msg=f"stdout is not JSON: {stdout[:500]}")
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["findings"], [])
        return data

    def run_fail(self, *args):
        rc, data, stdout, stderr = run_check(self.root, *args)
        self.assertEqual(rc, 1, msg=f"expected findings, got rc={rc}, stdout={stdout[:500]}, stderr={stderr[:500]}")
        self.assertIsNotNone(data, msg=f"stdout is not JSON: {stdout[:500]}")
        self.assertEqual(data["status"], "fail")
        self.assertTrue(data["findings"])
        return data

    def run_error(self, *args):
        rc, data, stdout, stderr = run_check(self.root, *args)
        self.assertEqual(rc, 2, msg=f"expected error, got rc={rc}, stdout={stdout[:500]}, stderr={stderr[:500]}")
        self.assertIsNotNone(data, msg=f"stdout is not JSON: {stdout[:500]}")
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["findings"], [])
        self.assertTrue(data["errors"])
        return data

    def run_not_applicable(self, *args):
        rc, data, stdout, stderr = run_check(self.root, *args)
        self.assertEqual(rc, 3, msg=f"expected not_applicable, got rc={rc}, stdout={stdout[:500]}, stderr={stderr[:500]}")
        self.assertIsNotNone(data, msg=f"stdout is not JSON: {stdout[:500]}")
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["checked"], 0)
        self.assertEqual(data["findings"], [])
        return data


class TestContractAndBasics(GateTestBase):
    def test_compliant_project_passes(self):
        data = self.run_ok()
        self.assertEqual(data["profile"], "miniapp")
        self.assertIsInstance(data["checked"], int)
        self.assertGreaterEqual(data["checked"], 18)
        self.assertGreater(data["files_scanned"], 0)
        self.assertIn("MINI-ROUTE-01", data["rules_run"])
        self.assertIn("MINI-VUE-01", data["rules_run"])
        self.assertTrue(data["manual_checks"])
        self.assertEqual(data["stack"]["framework"], "uni-app")
        self.assertEqual(data["stack"]["target"], "mp-weixin")
        self.assertEqual(data["stack"]["vue"], "2")

    def test_json_stdout_is_only_json_and_utf8(self):
        rc, data, stdout, stderr = run_check(self.root)
        self.assertEqual(rc, 0)
        self.assertIsNotNone(data)
        self.assertIn("小程序", stdout)
        self.assertEqual(stderr.strip(), "")

    def test_text_mode(self):
        rc, _, stdout, _ = run_check(self.root, json_mode=False)
        self.assertEqual(rc, 0)
        self.assertIn("[miniapp]", stdout)
        self.assertIn("status=pass", stdout)

    def test_examples_compliant_and_violating(self):
        if not (EXAMPLES / "compliant").is_dir() or not (EXAMPLES / "violating").is_dir():
            self.skipTest("examples directory not present")
        rc, data, stdout, _ = run_check(EXAMPLES / "compliant")
        self.assertEqual(rc, 0, msg=stdout[:500])
        self.assertEqual(data["status"], "pass")
        rc, data, stdout, _ = run_check(EXAMPLES / "violating")
        self.assertEqual(rc, 1, msg=stdout[:500])
        self.assertEqual(data["status"], "fail")
        expected = {
            "MINI-ROUTE-01",
            "MINI-ROUTE-02",
            "MINI-ROUTE-03",
            "MINI-ROUTE-04",
            "MINI-ROUTE-05",
            "MINI-ROUTE-06",
            "MINI-CONFIG-01",
            "MINI-PRIVACY-01",
            "MINI-PRIVACY-02",
            "MINI-PRIVACY-03",
            "MINI-API-01",
            "MINI-API-02",
            "MINI-REQ-01",
            "MINI-REQ-02",
            "MINI-SEC-01",
            "MINI-RES-02",
            "MINI-VUE-01",
        }
        self.assertTrue(expected.issubset(rule_ids(data)), msg=f"missing: {expected - rule_ids(data)}")

    def test_pages_json_comments_trailing_commas_and_lowercase_subpackages(self):
        raw = """{
  // 页面配置
  "pages": [
    {"path": "pages/index/index", "style": {"navigationBarTitleText": "首页"}},
    {"path": "pages/detail/detail", "style": {"navigationBarTitleText": "详情"}},
  ],
  /* 分包使用小写 subpackages（微信兼容写法） */
  "subpackages": [
    {"root": "pages/sub", "pages": [{"path": "list/list"}],},
  ],
  "preloadRule": {
    "pages/index/index": {"network": "all", "packages": ["pages/sub"]},
  },
  "globalStyle": {
    "usingComponents": {"demo-button": "./wxcomponents/demo/button/button"},
  },
  "tabBar": {
    "list": [
      {"pagePath": "pages/index/index", "text": "首页", "iconPath": "static/tabs/home.png", "selectedIconPath": "static/tabs/home.png"},
      {"pagePath": "pages/detail/detail", "text": "详情", "iconPath": "static/tabs/detail.png", "selectedIconPath": "static/tabs/detail.png"},
    ],
  },
}
"""
        (self.root / "src/pages.json").write_text(raw, encoding="utf-8", newline="\n")
        self.run_ok()

    def test_checked_is_positive_and_rules_run(self):
        data = self.run_ok()
        self.assertEqual(data["checked"], len(data["rules_run"]))
        self.assertNotIn("MINI-RES-03", data["rules_run"])
        self.assertTrue(any("MANUAL-11" in item for item in data["manual_checks"]))


class TestRoutes(GateTestBase):
    def test_missing_page_file(self):
        (self.root / "src/pages/detail/detail.vue").unlink()
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-01", rule_ids(data))
        f = findings_for(data, "MINI-ROUTE-01")[0]
        self.assertEqual(f["path"], "src/pages.json")
        self.assertIsInstance(f["line"], int)
        self.assertGreaterEqual(f["line"], 1)

    def test_missing_subpackage_page_file(self):
        (self.root / "src/pages/sub/list/list.vue").unlink()
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-01", rule_ids(data))

    def test_tabbar_page_in_subpackage(self):
        pages = read_json(self.root, "src/pages.json")
        pages["tabBar"]["list"][0]["pagePath"] = "pages/sub/list/list"
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-02", rule_ids(data))

    def test_tabbar_count_and_missing_list(self):
        pages = read_json(self.root, "src/pages.json")
        pages["tabBar"]["list"] = pages["tabBar"]["list"][:1]
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-02", rule_ids(data))
        pages = read_json(self.root, "src/pages.json")
        del pages["tabBar"]["list"]
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-02", rule_ids(data))

    def test_tabbar_icons(self):
        pages = read_json(self.root, "src/pages.json")
        pages["tabBar"]["list"][0]["iconPath"] = "static/tabs/missing.png"
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-06", rule_ids(data))

        pages = read_json(self.root, "src/pages.json")
        pages["tabBar"]["list"][0]["iconPath"] = "https://cdn.example.com/icon.png"
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-06", rule_ids(data))

        big = self.root / "src/static/tabs/big.png"
        big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (41 * 1024))
        pages = read_json(self.root, "src/pages.json")
        pages["tabBar"]["list"][0]["iconPath"] = "static/tabs/big.png"
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-06", rule_ids(data))

    def test_preload_rule_invalid_and_valid_alias(self):
        pages = read_json(self.root, "src/pages.json")
        pages["preloadRule"] = {
            "pages/unknown/index": {"network": "3g", "packages": ["pages/unknown"]}
        }
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertGreaterEqual(len(findings_for(data, "MINI-ROUTE-03")), 3)

        pages = read_json(self.root, "src/pages.json")
        pages["subPackages"][0]["name"] = "subpkg"
        pages["preloadRule"] = {
            "pages/index/index": {"network": "wifi", "packages": ["subpkg", "__APP__"]}
        }
        write_json(self.root, "src/pages.json", pages)
        self.run_ok()

    def test_subpackage_structure(self):
        pages = read_json(self.root, "src/pages.json")
        pages["pages"].append({"path": "pages/detail/detail"})
        pages["pages"].append({"path": "pages/sub/inside"})
        pages["subPackages"].append(
            {"root": "pages/sub/nested", "pages": [{"path": "deep/page"}]}
        )
        write_json(self.root, "src/pages.json", pages)
        (self.root / "src/pages/sub/inside.vue").write_text("<template><view/></template>\n", encoding="utf-8")
        deep = self.root / "src/pages/sub/nested/deep/page.vue"
        deep.parent.mkdir(parents=True, exist_ok=True)
        deep.write_text("<template><view/></template>\n", encoding="utf-8")
        data = self.run_fail()
        self.assertGreaterEqual(len(findings_for(data, "MINI-ROUTE-04")), 3)

    def test_invalid_subpackage_root(self):
        pages = read_json(self.root, "src/pages.json")
        pages["subPackages"].append({"root": "../evil", "pages": [{"path": "x"}]})
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        self.assertIn("MINI-ROUTE-04", rule_ids(data))

    def test_using_components(self):
        pages = read_json(self.root, "src/pages.json")
        pages["globalStyle"]["usingComponents"]["demo-missing"] = "./wxcomponents/demo/missing/missing"
        pages["globalStyle"]["usingComponents"]["demo-plugin"] = "plugin://demo/comp"
        pages["globalStyle"]["usingComponents"]["demo-npm"] = "tdesign-miniprogram/button/button"
        pages["pages"][0]["style"]["usingComponents"] = {
            "demo-button": "/wxcomponents/demo/button/button",
            "demo-alias": "@/wxcomponents/demo/button/button",
            "demo-missing-page": "/wxcomponents/demo/nope/nope",
        }
        write_json(self.root, "src/pages.json", pages)
        data = self.run_fail()
        fs = findings_for(data, "MINI-ROUTE-05")
        self.assertEqual(len(fs), 2)
        joined = " ".join(f["message"] for f in fs)
        self.assertIn("demo-missing", joined)
        self.assertIn("demo-missing-page", joined)
        self.assertNotIn("demo-plugin", joined)
        self.assertNotIn("demo-npm", joined)


class TestConfigAndPrivacy(GateTestBase):
    def test_appid_missing_and_present(self):
        manifest = read_json(self.root, "src/manifest.json")
        manifest["mp-weixin"]["appid"] = ""
        write_json(self.root, "src/manifest.json", manifest)
        pc = read_json(self.root, "project.config.json")
        pc["appid"] = ""
        write_json(self.root, "project.config.json", pc)
        data = self.run_fail()
        self.assertIn("MINI-CONFIG-01", rule_ids(data))

        pc["appid"] = "wx1111111111111111"
        write_json(self.root, "project.config.json", pc)
        self.run_ok()

        pc["appid"] = ""
        write_json(self.root, "project.config.json", pc)
        manifest["mp-weixin"]["appid"] = "wx2222222222222222"
        write_json(self.root, "src/manifest.json", manifest)
        self.run_ok()

    def test_privacy_required_private_infos(self):
        manifest = read_json(self.root, "src/manifest.json")
        del manifest["mp-weixin"]["requiredPrivateInfos"]
        write_json(self.root, "src/manifest.json", manifest)
        data = self.run_fail()
        self.assertIn("MINI-PRIVACY-01", rule_ids(data))

        manifest["mp-weixin"]["requiredPrivateInfos"] = ["getLocation"]
        write_json(self.root, "src/manifest.json", manifest)
        self.run_ok()

    def test_privacy_comments_and_conditional_ignored(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "// wx.getLocation({});\n    // #ifdef H5\n    wx.getLocation({});\n    // #endif\n    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        self.run_ok()

    def test_privacy_fuzzy_location_scope(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace("uni.getLocation({", "uni.getFuzzyLocation({")
        detail.write_text(text, encoding="utf-8")
        manifest = read_json(self.root, "src/manifest.json")
        manifest["mp-weixin"]["requiredPrivateInfos"] = ["getFuzzyLocation"]
        write_json(self.root, "src/manifest.json", manifest)
        data = self.run_fail()
        self.assertIn("MINI-PRIVACY-02", rule_ids(data))
        manifest["mp-weixin"]["permission"]["scope.userFuzzyLocation"] = {"desc": "用于展示附近门店"}
        write_json(self.root, "src/manifest.json", manifest)
        self.run_ok()

    def test_privacy_desc_length(self):
        manifest = read_json(self.root, "src/manifest.json")
        manifest["mp-weixin"]["permission"]["scope.userLocation"]["desc"] = "位" * 31
        write_json(self.root, "src/manifest.json", manifest)
        data = self.run_fail()
        self.assertIn("MINI-PRIVACY-02", rule_ids(data))
        manifest["mp-weixin"]["permission"]["scope.userLocation"]["desc"] = "位" * 30
        write_json(self.root, "src/manifest.json", manifest)
        self.run_ok()

    def test_privacy_background_modes(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "uni.startLocationUpdateBackground({});\n    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        manifest = read_json(self.root, "src/manifest.json")
        manifest["mp-weixin"]["requiredPrivateInfos"] = ["getLocation", "startLocationUpdateBackground"]
        manifest["mp-weixin"]["permission"]["scope.userLocationBackground"] = {"desc": "用于后台定位"}
        write_json(self.root, "src/manifest.json", manifest)
        data = self.run_fail()
        self.assertIn("MINI-PRIVACY-03", rule_ids(data))
        manifest["mp-weixin"]["requiredBackgroundModes"] = ["location"]
        write_json(self.root, "src/manifest.json", manifest)
        self.run_ok()


class TestPlatformApis(GateTestBase):
    def test_dom_bom_flagged(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "document.getElementById('x');\n"
            "    window.location.href = 'https://example.com';\n"
            "    localStorage.getItem('k');\n"
            "    sessionStorage.setItem('k', 'v');\n"
            "    navigator.userAgent;\n"
            "    alert('x');\n"
            "    new XMLHttpRequest();\n"
            "    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        data = self.run_fail()
        self.assertEqual(len(findings_for(data, "MINI-API-01")), 7)

    def test_dom_bom_false_positive_controls(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "const w = pageConfig.window.title;\n"
            "    const t = typeof window !== 'undefined';\n"
            "    if (typeof window !== 'undefined') {\n"
            "      window.location.href = 'https://example.com';\n"
            "    }\n"
            "    if (platform === 'H5') {\n"
            "      window.location.href = 'https://example.com';\n"
            "    }\n"
            "    // document.getElementById('x');\n"
            "    const s = 'document.getElementById';\n"
            "    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        self.run_ok()

    def test_dom_bom_conditional_compilation(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "// #ifdef H5\n"
            "    document.getElementById('h5');\n"
            "    // #endif\n"
            "    // #ifndef MP-WEIXIN\n"
            "    document.getElementById('not-mp');\n"
            "    // #endif\n"
            "    // #ifdef H5 || MP-WEIXIN\n"
            "    document.getElementById('h5-or-mp');\n"
            "    // #endif\n"
            "    // #ifdef MP-WEIXIN\n"
            "    document.getElementById('mp');\n"
            "    // #endif\n"
            "    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-API-01")
        self.assertEqual(len(fs), 2)

    def test_dom_bom_nested_conditional(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "// #ifdef H5\n"
            "    // #ifdef MP-WEIXIN\n"
            "    document.getElementById('inactive-nested');\n"
            "    // #endif\n"
            "    // #endif\n"
            "    // #ifdef MP-WEIXIN\n"
            "    // #ifndef H5\n"
            "    document.getElementById('active-nested');\n"
            "    // #endif\n"
            "    // #endif\n"
            "    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-API-01")
        self.assertEqual(len(fs), 1)
        lines = detail.read_text(encoding="utf-8").splitlines()
        expected_line = next(i + 1 for i, line in enumerate(lines) if "getElementById('active-nested')" in line)
        self.assertEqual(fs[0]["line"], expected_line)

    def test_dom_bom_renderjs_skipped(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text += '\n<script module="render" lang="renderjs">\nwindow.location.href = "https://example.com";\n</script>\n'
        detail.write_text(text, encoding="utf-8")
        self.run_ok()

    def test_eval_and_new_function(self):
        detail = self.root / "src/pages/detail/detail.vue"
        text = detail.read_text(encoding="utf-8")
        text = text.replace(
            "uni.getLocation({",
            "eval('1 + 1');\n"
            "    new Function('a', 'return a');\n"
            "    obj.eval('x');\n"
            "    new Function('return this');\n"
            "    // eval('ignored');\n"
            "    const s = \"eval('ignored')\";\n"
            "    uni.getLocation({",
        )
        detail.write_text(text, encoding="utf-8")
        data = self.run_fail()
        self.assertEqual(len(findings_for(data, "MINI-API-02")), 2)

    def test_request_boundary(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        text = text.replace(
            "getUser(1).then(() => {});",
            "getUser(1).then(() => {});\n"
            "    wx.request({ url: 'https://api.example.com/a' });\n"
            "    uni.uploadFile({ url: 'https://api.example.com/u' });\n"
            "    uni.downloadFile({ url: 'https://api.example.com/d' });\n"
            "    fetch('/x');\n"
            "    axios.get('/x');\n"
            "    new XMLHttpRequest();\n"
            "    uni.requestPayment({});\n"
            "    // wx.request({});\n"
            "    // #ifdef H5\n"
            "    wx.request({});\n"
            "    // #endif",
        )
        index.write_text(text, encoding="utf-8")
        data = self.run_fail()
        self.assertEqual(len(findings_for(data, "MINI-REQ-01")), 6)

    def test_request_boundary_allowed_dirs_and_method_definition(self):
        api_dir = self.root / "src/pages/foo"
        api_dir.mkdir(parents=True, exist_ok=True)
        (api_dir / "api.js").write_text("export const f = () => uni.request({ url: 'https://api.example.com' });\n", encoding="utf-8")
        (api_dir / "helper.js").write_text("export const f = () => uni.request({ url: 'https://api.example.com' });\n", encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-REQ-01")
        self.assertEqual(len(fs), 1)
        self.assertEqual(fs[0]["path"], "src/pages/foo/helper.js")

    def test_request_boundary_fetch_method_definition(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        text = text.replace(
            "getUser(1).then(() => {});",
            "getUser(1).then(() => {});\n"
            "    const obj = { fetch(url) { return url; } };",
        )
        index.write_text(text, encoding="utf-8")
        self.run_ok()

    def test_regex_with_quotes_does_not_hide_network_call(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        text = text.replace(
            "getUser(1).then(() => {});",
            "getUser(1).then(() => {});\n"
            "    const re = /['\"]/;\n"
            "    wx.request({ url: 'https://api.example.com' });",
        )
        index.write_text(text, encoding="utf-8")
        data = self.run_fail()
        self.assertIn("MINI-REQ-01", rule_ids(data))


class TestHttpAndSecrets(GateTestBase):
    def test_http_urls_flagged_and_allowed(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        text = text.replace(
            '<view class="page">',
            '<view class="page">\n    <image src="http://cdn.example.com/a.png" />\n'
            '    <image src="https://cdn.example.com/b.png" />\n'
            '    <image src="http://localhost:8080/c.png" />\n'
            '    <image src="http://127.0.0.1:8080/d.png" />\n'
            '    <image src="http://www.w3.org/2000/svg" />\n'
            '    <image src="http://cdn.example.com/f.png" />',
        )
        text = text.replace(
            "getUser(1).then(() => {});",
            "getUser(1).then(() => {});\n"
            "    const u = 'http://cdn.example.com/g.png';\n"
            "    const re = /http:\\/\\//;\n"
            "    // const c = 'http://cdn.example.com/comment.png';\n"
            "    // #ifdef H5\n"
            "    const h5 = 'http://cdn.example.com/h5.png';\n"
            "    // #endif",
        )
        text = text.replace(
            ".page { padding: 24rpx; }",
            ".page { padding: 24rpx; background: url(http://cdn.example.com/style.png); }",
        )
        index.write_text(text, encoding="utf-8")
        scss = self.root / "src/styles/demo.scss"
        scss.parent.mkdir(parents=True, exist_ok=True)
        scss.write_text(
            "$a: 'http://cdn.example.com/scss.png';\n"
            "// $b: 'http://cdn.example.com/comment.scss';\n"
            ".x { background: url(http://cdn.example.com/active.scss); }\n",
            encoding="utf-8",
        )
        data = self.run_fail()
        fs = findings_for(data, "MINI-REQ-02")
        self.assertEqual(len(fs), 6)
        for f in fs:
            self.assertNotIn("cdn.example.com", f["message"])

    def test_secrets_flagged_and_not_leaked(self):
        secret_b64 = "A" * 120
        config = self.root / "src/config/index.js"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(
            "export default {\n"
            f"  privateKey: {{ development: '{secret_b64}' }},\n"
            "  privateKeyGetter: () => global.privateKeys[env]\n"
            "};\n",
            encoding="utf-8",
        )
        pem = self.root / "src/utils/pem.js"
        pem.write_text("export const pem = '-----BEGIN RSA PRIVATE KEY-----';\n", encoding="utf-8")
        app = self.root / "src/utils/app.js"
        app.write_text("export const appSecret = 'abcdefghijklmnop';\n", encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-SEC-01")
        self.assertGreaterEqual(len(fs), 3)
        _, _, stdout, _ = run_check(self.root)
        self.assertNotIn(secret_b64, stdout)
        self.assertNotIn("abcdefghijklmnop", stdout)

    def test_secret_false_positive_controls(self):
        config = self.root / "src/config/index.js"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(
            "export default {\n"
            "  privateKey: () => global.privateKeys[env],\n"
            "  other: 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',\n"
            "  // privateKey: 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',\n"
            "  label: 'privateKey'\n"
            "};\n",
            encoding="utf-8",
        )
        self.run_ok()


class TestResourcesAndVue(GateTestBase):
    def test_inline_base64_threshold(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        payload = "A" * 11000
        text = text.replace(
            '<view class="page">',
            f'<view class="page">\n    <view style="background-image: url(data:image/png;base64,{payload})"></view>',
        )
        index.write_text(text, encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-RES-02")
        self.assertEqual(len(fs), 1)
        self.assertNotIn(payload[:100], fs[0]["message"])

        small = "A" * 5000
        index.write_text(
            index.read_text(encoding="utf-8").replace(payload, small),
            encoding="utf-8",
        )
        self.run_ok()
        data = self.run_fail("--max-inline-base64-kb", "4")
        self.assertIn("MINI-RES-02", rule_ids(data))

    def test_source_asset_size(self):
        big = self.root / "src/static/big.png"
        big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024 + 4096))
        data = self.run_fail()
        fs = findings_for(data, "MINI-RES-01")
        self.assertEqual(len(fs), 1)
        self.assertIn("主包", fs[0]["message"])
        big.unlink()

        sub_big = self.root / "src/pages/sub/static/big.png"
        sub_big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024 + 4096))
        data = self.run_fail()
        fs = findings_for(data, "MINI-RES-01")
        self.assertEqual(len(fs), 1)
        self.assertIn("pages/sub", fs[0]["message"])
        self.run_ok("--max-package-mb", "3")

        sub_big.unlink()
        vendor_big = self.root / "src/wxcomponents/demo/big.png"
        vendor_big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024 + 4096))
        self.run_ok()

    def test_dist_size(self):
        dist = self.root / "dist/mp-weixin"
        dist.mkdir(parents=True, exist_ok=True)
        app = {
            "pages": ["pages/index/index", "pages/detail/detail"],
            "subPackages": [{"root": "pages/sub", "pages": ["list/list"]}],
        }
        (dist / "app.json").write_text(json.dumps(app), encoding="utf-8")
        (dist / "app.js").write_text("App({});\n", encoding="utf-8")
        (dist / "big.bin").write_bytes(b"\x00" * (2 * 1024 * 1024 + 4096))
        data = self.run_fail("--dist", "dist/mp-weixin")
        self.assertIn("MINI-RES-03", rule_ids(data))
        self.assertIn("MINI-RES-03", data["rules_run"])
        self.run_ok("--dist", "dist/mp-weixin", "--max-package-mb", "3")

        (dist / "big.bin").unlink()
        sub = dist / "pages/sub"
        sub.mkdir(parents=True, exist_ok=True)
        (sub / "big.bin").write_bytes(b"\x00" * (2 * 1024 * 1024 + 4096))
        data = self.run_fail("--dist", "dist/mp-weixin")
        fs = findings_for(data, "MINI-RES-03")
        self.assertEqual(len(fs), 1)
        self.assertIn("pages/sub", fs[0]["message"])

    def test_v_for_key(self):
        index = self.root / "src/pages/index/index.vue"
        text = index.read_text(encoding="utf-8")
        text = text.replace(
            '<view class="page">',
            '<view class="page">\n'
            '    <view v-for="x in xs">{{ x }}</view>\n'
            '    <view v-for="x in xs" :key="x.id">{{ x }}</view>\n'
            '    <view v-for="x in xs" v-bind:key="x.id">{{ x }}</view>\n'
            '    <view v-for="x in xs" key="x">{{ x }}</view>\n'
            '    <template v-for="x in xs"><view :key="x.id">{{ x }}</view></template>\n'
            '    <!-- <view v-for="x in xs">{{ x }}</view> -->\n'
            '    <view\n'
            '      v-for="x in xs"\n'
            '      :title="a > b"\n'
            '    >{{ x }}</view>\n'
            '    <!-- #ifdef H5 -->\n'
            '    <view v-for="x in xs">{{ x }}</view>\n'
            '    <!-- #endif -->\n'
            '    <!-- #ifdef MP-WEIXIN -->\n'
            '    <view v-for="x in xs">{{ x }}</view>\n'
            '    <!-- #endif -->',
        )
        index.write_text(text, encoding="utf-8")
        data = self.run_fail()
        fs = findings_for(data, "MINI-VUE-01")
        self.assertEqual(len(fs), 3)


class TestNotApplicableAndErrors(GateTestBase):
    def test_native_wechat_not_applicable(self):
        shutil.rmtree(self.root)
        self.root.mkdir(parents=True)
        (self.root / "app.json").write_text('{"pages": ["pages/index/index"]}', encoding="utf-8")
        (self.root / "app.js").write_text("App({});\n", encoding="utf-8")
        self.run_not_applicable()

    def test_unknown_directory_not_applicable(self):
        shutil.rmtree(self.root)
        self.root.mkdir(parents=True)
        self.run_not_applicable()

    def test_non_weixin_uni_app_not_applicable(self):
        manifest = read_json(self.root, "src/manifest.json")
        del manifest["mp-weixin"]
        write_json(self.root, "src/manifest.json", manifest)
        pkg = read_json(self.root, "package.json")
        pkg["scripts"] = {"dev:h5": "uni-serve", "build:h5": "uni-build"}
        write_json(self.root, "package.json", pkg)
        (self.root / "project.config.json").unlink()
        self.run_not_applicable()

    def test_missing_root(self):
        rc, data, stdout, _ = run_check(self.root / "does-not-exist")
        self.assertEqual(rc, 2)
        self.assertEqual(data["status"], "error")
        self.assertTrue(data["errors"])

    def test_missing_manifest(self):
        (self.root / "src/manifest.json").unlink()
        self.run_error()

    def test_invalid_pages_json(self):
        (self.root / "src/pages.json").write_text('{"pages": [}', encoding="utf-8")
        self.run_error()

    def test_empty_pages_array(self):
        pages = read_json(self.root, "src/pages.json")
        pages["pages"] = []
        write_json(self.root, "src/pages.json", pages)
        self.run_error()

    def test_src_escape(self):
        self.run_error("--src", "../outside")

    def test_dist_escape(self):
        self.run_error("--dist", "../outside")

    def test_invalid_thresholds(self):
        self.run_error("--max-package-mb", "0")
        self.run_error("--max-inline-base64-kb", "0")

    def test_missing_root_argument(self):
        proc = subprocess.run(
            [sys.executable, str(CHECK), "--json"],
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(data["status"], "error")

    def test_help(self):
        proc = subprocess.run(
            [sys.executable, str(CHECK), "--help"],
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(b"--root", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
