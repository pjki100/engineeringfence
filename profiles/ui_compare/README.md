# ui_compare · UI 对比测试门禁模块

离线、通用、脱敏、仅依赖 Python 3.10+ 标准库的 UI 视觉对比门禁。它读取项目根下的
`ui-compare/manifest.json`，真实解码 PNG 并逐像素比较 `reference` 与 `actual`，
按项目**显式阈值**判定，逐用例输出中文摘要与 JSON，并以 `0/1/2` 退出码给出可执行结论。

## 1. 定位与边界（与 O03、Ego / computer use 的分工）

- **本模块只做像素级视觉对比与门禁判定**：验证参考图与实装图是否一致或差异是否在显式阈值/人工签认范围内。
- **O03（原型/设计与实装 UI 对比）是交付契约**：要求每个页面/状态都有可复核的同状态对比证据；本模块是 O03 的可执行检查器之一，不是 O03 的全部。O03 仍需人工核对布局、列序、面板位置、文案与业务流程。
- **截图取证由 Ego / computer use 完成**：在同一页签、同一状态、同一视口、正常业务流（无异常弹窗）下分别采集 reference 与 actual 截图，并把路径、state、viewport 写入 manifest。本模块不启动浏览器、不点击页面、不生成截图。
- **图片相同 ≠ 业务流程通过**：像素一致只能证明视觉呈现一致，不能证明交互、接口、权限、数据正确或流程可用；这些由流程验证（`flow_verify`）与人工验收覆盖。模块输出中的 `disclaimer_zh` 与中文摘要会明确提示这一点。
- **人工签认的允许差异必须可追溯**：`approved_differences` 必须带 `id`、`region`、`reason`、`approved_by`、`approved_at`（可选 `ticket`、`evidence`），且只能豁免矩形区域内的差异；禁止整图豁免或伪造签认字段。

## 2. 文件清单

```
module/ui_compare/
├── check.py                 # 可执行门禁（无第三方依赖）
├── README.md
├── test_check.py            # 45 个合成正反例测试（unittest）
└── examples/
    ├── pass-project/        # 正例：完全相同 + 已签认差异，exit 0
    └── fail-project/        # 负例：尺寸不同/超阈值/缺 state/缺图/伪批准/声明矛盾/缺阈值，exit 1
```

## 3. CLI 契约

```bash
python check.py --root <项目根> [--json]
```

- `--root <项目根>`：项目根目录，默认 `.`；清单固定读取 `<root>/ui-compare/manifest.json`。
- `--json`：仅向 stdout 输出纯 JSON（含逐用例 `summary_zh`）；不加时输出逐用例中文摘要。
- `--version`：打印工具版本。
- 所有图片、签认证据路径必须是**相对 `--root` 的路径**，禁止绝对路径与越出 `--root` 的 `..`/符号链接。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 清单可评估，且全部用例 `pass`（无全局错误） |
| `1` | 门禁未通过：任一用例 `fail`/`blocked`，或存在全局错误（如用例 id 重复、cases 为空） |
| `2` | 无法评估：`--root` 不存在、清单缺失/不可读/JSON 非法/顶层 schema 非法、参数错误 |

### 样例命令

```bash
# 正例（exit 0）
python ui_compare/check.py --root ui_compare/examples/pass-project

# 负例（exit 1）
python ui_compare/check.py --root ui_compare/examples/fail-project

# JSON 输出（便于 CI/统一入口集成）
python ui_compare/check.py --root ui_compare/examples/pass-project --json

# 自测
python ui_compare/test_check.py
```

## 4. 清单格式（`ui-compare/manifest.json`）

```json
{
  "schema_version": 1,
  "project": "synthetic-ui-demo",
  "defaults": { "max_diff_ratio": 0.0 },
  "cases": [
    {
      "id": "home-default",
      "title": "首页默认态",
      "reference": "ui-compare/reference/home.png",
      "actual": "ui-compare/actual/home.png",
      "state": "登录后首页 / 默认页签",
      "viewport": "1440x900",
      "max_diff_ratio": 0.001,
      "declared_result": "pass",
      "declared_diff_ratio": 0.0,
      "approved_differences": [
        {
          "id": "AD-01",
          "region": [24, 16, 8, 8],
          "reason": "字体抗锯齿差异，人工核对布局一致",
          "approved_by": "审核人甲",
          "approved_at": "2026-12-28",
          "ticket": "SYN-UI-01",
          "evidence": "ui-compare/approvals/AD-01.txt"
        }
      ]
    }
  ]
}
```

### 字段规则

| 字段 | 必需 | 规则 |
| --- | --- | --- |
| `cases` | 是 | 非空数组；为空直接 `no_cases` 不通过 |
| `cases[].id` | 是 | 非空字符串，全清单唯一；缺失/重复不得通过 |
| `cases[].title` | 否 | 非空字符串时用于中文摘要 |
| `cases[].reference` | 是 | 相对 `--root` 的 PNG 路径；缺失/空文件/无法解码 → `blocked` |
| `cases[].actual` | 是 | 同上 |
| `cases[].state` | 是 | 非空字符串，禁止占位文本；用于声明同页签/同状态/同弹窗 |
| `cases[].viewport` | 是 | 非空字符串（如 `1440x900`），禁止占位文本 |
| `max_diff_ratio` | 显式必需 | 用例级优先，其次 `defaults.max_diff_ratio`；必须为 `0..1` 的有限数字；两者都无 → `missing_threshold`；**无任何隐式默认阈值** |
| `declared_result` | 否 | 仅 `"pass"`/`"fail"`；与工具实际结果矛盾 → `declared_result_mismatch` |
| `declared_diff_ratio` | 否 | 声明“未豁免差异比例”；与计算值误差 > `0.0001` → `declared_diff_ratio_mismatch`；图片不可比较 → `declared_diff_ratio_unverifiable` |
| `approved_differences` | 否 | 签认差异数组，见下 |

### 判定逻辑

1. 校验必需字段、阈值、路径、文件存在且非空。
2. 解码 PNG（校验 PNG 签名、chunk CRC、IHDR、IDAT、IEND、解压长度、反滤波）；失败 → `blocked`，**绝不假绿**。
3. 比较尺寸；不一致 → `dimension_mismatch`（不计算比例）。
4. 统一转为 RGBA（RGB/灰度补 `A=255`；RGBA 保留 Alpha），逐像素比较 R/G/B/A 任一通道不同即差异像素。
5. 计算：
   - `raw_diff_ratio = raw_diff_pixels / total_pixels`
   - `approved_diff_ratio = approved_diff_pixels / total_pixels`（仅合法签认区域内的差异）
   - `unapproved_diff_ratio = (raw_diff_pixels - approved_diff_pixels) / total_pixels`
6. 门禁条件：`unapproved_diff_ratio <= max_diff_ratio`（相等通过）。
7. 声明字段（`declared_result` / `declared_diff_ratio`）与实际矛盾 → 不通过。
8. 最终状态：存在图片缺失/空/无法解码 → `blocked`；否则任一错误 → `fail`；否则 `pass`。

## 5. 人工签认差异（`approved_differences[]`）

| 字段 | 必需 | 规则 |
| --- | --- | --- |
| `id` | 是 | 非空字符串，用例内唯一 |
| `region` | 是 | `[x, y, w, h]` 或 `{ "x", "y", "width"/"w", "height"/"h" }`，整数、`w>0`、`h>0`、`x>=0`、`y>=0`、不越界 |
| `reason` | 是 | 非空、非模板/占位文本 |
| `approved_by` | 是 | 非空、非模板/占位文本（如 `TODO`/`TBD`/`占位` 会被拒） |
| `approved_at` | 是 | `YYYY-MM-DD` 有效日历日期 |
| `ticket` | 否 | 提供时必须非空且非占位文本 |
| `evidence` | 否 | 相对 `--root` 的签认证据文件；提供时必须存在且非空 |

防绕过规则：

- 单个签认区域覆盖整图 → `approval_covers_whole_image`。
- 多个签认区域合并后覆盖整图 → `approvals_cover_whole_image`。
- 任何签认字段无效/占位/越界/重复 id/证据缺失 → 该签认不生效且用例 `fail`（即使未豁免差异低于阈值）。
- 输出中每个签认记录包含 `diff_pixels_covered`（实际覆盖的差异像素数）与 `valid`；区域无差异时给出 `approval_unused` 警告，便于发现过期/错位签认。
- 签认只能豁免区域内的**像素差异**，不能豁免尺寸不一致、缺图、缺字段、阈值缺失或声明矛盾。

## 6. PNG 支持范围与限制

支持：

- 8-bit 非隔行 PNG，color type `2`（RGB）、`6`（RGBA），另兼容 `0`（灰度）、`4`（灰度+Alpha）。
- 过滤器类型 `0 None / 1 Sub / 2 Up / 3 Average / 4 Paeth`。
- 校验 chunk CRC、IHDR/IDAT/IEND 完整性、zlib 解压长度、IEND 后无多余字节。

明确拒绝并报错（`blocked`，不假绿）：

- 非 PNG（JPEG/WebP/GIF 等）、空文件、截断文件、CRC 错误、IEND 后多余数据。
- 索引色（color type 3）、16-bit、隔行 Adam7、非 0 压缩/过滤方法、未知 color type、解压长度不符。

已知限制：

- 仅逐像素严格比较（含 Alpha 通道），不做感知哈希/抗锯齿容差/结构相似度；微小抗锯齿差异会被计为差异像素，需通过显式阈值或矩形签认处理。
- 签认区域仅支持轴对齐矩形，不支持圆形/任意掩码。
- 不验证 `approved_by` 的真实身份（离线工具）；可追溯性依赖字段完整 + 可选 `evidence` 文件 + 人工审核流程。
- 不检查图片是否来自真实同状态截图（这由 Ego/computer use 取证规范与人工复核保证）。
- 纯 Python 逐像素/反滤波实现；大图（如 1080p/4K 大量差异）会比 PIL 慢，适合作为门禁而非高频批量工具。
- 不支持 APNG/动画帧；不读取 PNG 文本元数据作为判定依据。

## 7. JSON 输出契约

顶层字段：

```json
{
  "tool": "ui_compare",
  "version": "1.0.0",
  "root": "ui_compare/examples/pass-project",
  "manifest": "ui-compare/manifest.json",
  "passed": true,
  "summary": { "total": 2, "passed": 2, "failed": 0, "blocked": 0 },
  "summary_zh": "通过：2/2 个 UI 对比用例满足显式阈值与证据要求。注意：图片对比通过不等于业务流程通过。",
  "threshold_policy": "explicit_only_no_default_fallback",
  "disclaimer_zh": "图片对比仅验证视觉像素一致性与签认差异可追溯，不等于业务流程、交互或可用性通过。",
  "global_errors": [],
  "cases": [
    {
      "id": "orders-approved-diff",
      "title": "订单列表已签认差异",
      "status": "pass",
      "reference": "ui-compare/reference/orders.png",
      "actual": "ui-compare/actual/orders.png",
      "state": "订单列表 / 已加载 2 条合成数据",
      "viewport": "1440x900",
      "max_diff_ratio": 0.001,
      "threshold_source": "case.max_diff_ratio",
      "dimensions": { "reference": "64x48", "actual": "64x48" },
      "total_pixels": 3072,
      "raw_diff_pixels": 64,
      "approved_diff_pixels": 64,
      "unapproved_diff_pixels": 0,
      "raw_diff_ratio": 0.020833333333333332,
      "approved_diff_ratio": 0.020833333333333332,
      "unapproved_diff_ratio": 0.0,
      "approved_differences": [
        { "id": "AD-01", "region": [24, 16, 8, 8], "reason": "...", "approved_by": "合成审核人",
          "approved_at": "2026-12-28", "ticket": "SYN-UI-01", "evidence": "ui-compare/approvals/AD-01.txt",
          "valid": true, "errors": [], "diff_pixels_covered": 64 }
      ],
      "declared_result": null,
      "declared_diff_ratio": null,
      "errors": [],
      "warnings": [],
      "checks": [ { "code": "state_present", "ok": true, "message": "..." } ],
      "summary_zh": "[PASS] ..."
    }
  ]
}
```

- 错误码示例：`missing_id`、`missing_state`、`missing_viewport`、`missing_threshold`、`invalid_threshold`、`missing_reference`、`missing_actual`、`empty_actual`、`unsupported_actual_image`、`invalid_reference_path`、`dimension_mismatch`、`diff_exceeds_threshold`、`untraceable_approval`、`approval_region_out_of_bounds`、`approval_covers_whole_image`、`approvals_cover_whole_image`、`duplicate_approval_id`、`approval_evidence_missing`、`declared_result_mismatch`、`declared_diff_ratio_mismatch`、`duplicate_case_id`、`no_cases`。
- 致命错误（exit 2）输出 `fatal_error: { code, message }`，如 `root_not_found`、`manifest_not_found`、`manifest_invalid_json`、`manifest_invalid_schema`。

## 8. 测试覆盖（`test_check.py`，45 项）

- 正例：完全相同 RGB/RGBA、RGB vs RGBA 归一化一致、灰度 PNG、全部 5 种 PNG 过滤器、阈值内差异、等于阈值、合法签认差异（含区域字典形式与签认证据）、`defaults` 阈值与用例覆盖、一致声明。
- 负例：超阈值、仅 Alpha 差异、尺寸不同、缺 reference/actual、空图、绝对路径/越界路径、JPEG、索引色 PNG、16-bit、隔行、CRC 损坏、截断、IEND 后垃圾、缺 state/viewport、缺阈值、非法阈值、声明结果/差异比例矛盾、签认伪批准 16 种（缺签认人/占位签认人/缺理由/占位理由/缺日期/非法日期/非 ISO 日期/缺 id/零宽区域/负坐标/越界/类型错/整图/证据缺失/证据越界/占位 ticket）、拆分覆盖整图、重复签认 id、签认未覆盖差异、重复用例 id、缺用例 id、空 cases、清单缺失/非法 JSON/非法 schema、root 缺失。
- CLI：中文人类可读输出、JSON 契约与 `summary_zh`、退出码 `0/1/2`。

运行：

```bash
python test_check.py
# 本机实际结果：Ran 45 tests ... OK
```

## 9. 脱敏与统一入口集成

- 仓库内只放合成 PNG、合成 JSON、合成签认文本；不得提交真实患者/客户截图、内网地址、凭据或真实姓名。
- 已集成到 `profiles/ui_compare/{check.py,README.md,test_check.py,examples/}`，并在 `tools/fence_profiles.py` 白名单（`ui_compare`）、CI 测试与 `efe-testing` / `efe-profiles` 技能中登记。
- 典型命令：
  ```bash
  python profiles/ui_compare/check.py --root <project-root> --json
  python tools/fence_profiles.py --root <project-root> --manifest fence-profiles.json --json
  ```
- 统一入口契约：JSON 同时包含 `profile` / `status` / `checked`（用例数）/ `findings`（失败用例与全局问题），退出码保持 `0` pass / `1` fail / `2` error；统一入口正式验收不强制选择本 profile，但选择后必须通过，且不能替代人工 O03 审核。
- 在目标项目里：Ego / computer use 采集同状态截图 → 写 `ui-compare/manifest.json` → 运行本模块 → 将 JSON 与中文摘要纳入 O03 证据；人工仍需核对业务流程与布局并签认允许差异。
- 人类可读：`python3 tools/efe_report.py --root <项目根>` 会把参考图/实装图内嵌到 `efe-output/human-report.html`（图注、状态、阈值与签认差异），供人直接查看；只给 `ui-compare/...png` 路径不算交付。
- 本模块不执行目标项目代码、不启动浏览器、不联网；不得描述成完整 O03 验收。
