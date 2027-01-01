# flow_verify · 流程验证测试门禁模块

离线、通用、脱敏、仅依赖 Python 3.10+ 标准库的流程验证门禁。它读取项目根下的
`flow-verification/plan.json` 与 `results.json`（或单一文件 `flow-verification/flow-evidence.json`），
校验流程/步骤齐全、required 步骤全部 `pass`、无 `fail/blocked/skipped/not_run/模拟`、
证据真实有效、声明的 hash/结果与实际明细一致，并把失败/未测/阻塞/跳过/模拟分列。
退出码为 `0/1/2`。

> **边界声明：工具校验证据与步骤门禁；真实流程执行由 Ego / Playwright / computer use / API 脚本完成，本工具不执行目标项目代码。**

## 1. 定位与分工

- **本模块只做计划-结果-证据的一致性与门禁校验**：不启动浏览器、不调用目标系统 API、不运行目标项目代码、不联网。
- **真实流程执行**由 Ego / Playwright / computer use / API 脚本等执行器完成；执行器负责按 `plan.json` 操作真实或合成环境、采集 `actual` 与证据文件（日志、截图、响应体等），并写入 `results.json`。
- **与 O04（流程验证）的关系**：本模块是 O04 的可执行证据门禁，不等于 O04 的全部；流程设计是否覆盖业务、断言是否充分、证据内容是否真实反映业务，仍需人工审核与执行器保障。
- **失败/未测/阻塞/模拟不得整体放行**：任何 `fail`、`blocked`、`skipped`、`not_run`、模拟步骤、缺失步骤、证据问题、hash 不一致、声明矛盾都会使整体不通过；`required: false` 的流程/步骤未通过也会分列并阻止整体放行（不静默豁免）。
- **模拟/非真实对接必须显式标记**：步骤使用 `simulated: true`、`mock: true` 或 `status: "simulated"` 时，即使原状态为 `pass` 也归入模拟并阻止整体放行，不得当作真实通过。

## 2. 文件清单

```
module/flow_verify/
├── check.py                 # 可执行门禁（无第三方依赖）
├── README.md
├── test_check.py            # 50 个合成正反例测试（unittest）
└── examples/
    ├── pass-project/        # 正例：2 流程 4 步骤全部 pass、证据含 hash/size、声明一致，exit 0
    └── fail-project/        # 负例：失败/阻塞/跳过/未测/模拟/占位证据/缺证/hash 不一致/缺步骤/声明矛盾，exit 1
```

## 3. 数据格式（两种模式）

### 3.1 模式选择

按顺序判定：

1. `<root>/flow-verification/plan.json` 存在 → 使用 `plan+results` 模式，必须同时存在 `results.json`（缺失 exit 2）；若同时存在 `flow-evidence.json`，优先使用 `plan.json + results.json` 并在 `warnings` 中提示。
2. 否则 `<root>/flow-verification/flow-evidence.json` 存在 → 使用 `combined` 单一文件模式。
3. 都不存在 → exit 2（`plan_not_found`）。

两种模式语义一致：`combined` 模式下每个 step 同时包含计划字段与结果字段（`id`、`action`、`expected`、`actual`、`status`、`evidence`，可选 `required`/`simulated`/`mock`/hash 字段），工具内部拆成 plan+results 后执行同一套校验。`combined` 顶层也可带 `declared_result`，流程可带 `declared_status`（或 `status`）作为声明状态参与矛盾校验。

### 3.2 `plan.json`（计划）

```json
{
  "schema_version": 1,
  "project": "synthetic-flow-demo",
  "flows": [
    {
      "id": "login",
      "title": "登录后进入工作台",
      "required": true,
      "preconditions": ["测试服务已启动", "合成测试账号可用"],
      "steps": [
        { "id": "open-login", "action": "打开登录页", "expected": "显示登录表单" },
        { "id": "submit-login", "action": "输入合成凭据并提交", "expected": "跳转到工作台首页", "required": true }
      ]
    }
  ]
}
```

| 字段 | 必需 | 规则 |
| --- | --- | --- |
| `flows` | 是 | 非空数组；为空 → `no_flows`，不通过 |
| `flows[].id` | 是 | 非空字符串，全计划唯一；缺失/重复不得通过 |
| `flows[].title` | 是 | 非空、非占位文本 |
| `flows[].required` | 是 | 显式布尔值 |
| `flows[].preconditions` | 是 | 数组（可为空数组表示“无前提”）；每项非空、非占位文本 |
| `flows[].steps` | 是 | 非空数组 |
| `steps[].id` | 是 | 非空字符串，流程内唯一 |
| `steps[].action` | 是 | 非空、非占位文本 |
| `steps[].expected` | 是 | 非空、非占位文本 |
| `steps[].required` | 否 | 布尔值，默认 `true` |

### 3.3 `results.json`（结果与证据）

```json
{
  "schema_version": 1,
  "declared_result": "pass",
  "flows": [
    {
      "id": "login",
      "declared_status": "pass",
      "steps": [
        {
          "id": "open-login",
          "actual": "登录页正常显示表单，无异常弹窗",
          "status": "pass",
          "evidence": "flow-verification/evidence/login-open.txt"
        },
        {
          "id": "submit-login",
          "actual": "提交后跳转到工作台首页",
          "status": "pass",
          "evidence": {
            "path": "flow-verification/evidence/login-submit.txt",
            "sha256": "64位十六进制SHA-256",
            "size_bytes": 58
          }
        }
      ]
    }
  ]
}
```

| 字段 | 必需 | 规则 |
| --- | --- | --- |
| `flows` | 是 | 数组；每个计划流程都必须出现且只出现一次；计划外流程 → `unexpected_flow` |
| `flows[].id` | 是 | 非空字符串；重复 → `duplicate_result_flow_id` |
| `flows[].title` | 否 | 提供时必须与 plan 一致，否则 `flow_title_mismatch` |
| `flows[].declared_status`（别名 `status`） | 否 | 声明流程结果（`pass`/`fail` 等）；与实际校验结果矛盾 → `flow_declared_status_mismatch` |
| `flows[].steps` | 是 | 数组；计划步骤必须齐全，缺失 → `missing_step`（按未测分列）；计划外步骤 → `unexpected_step` |
| `steps[].id` | 是 | 非空字符串，流程内唯一；重复 → `duplicate_step_id` |
| `steps[].actual` | 是 | 非空、非占位文本 |
| `steps[].status` | 是 | `pass` / `fail` / `blocked` / `skipped` / `not_run` / `simulated`（允许 `not-run`、`not run` 归一化）；其他值 → `invalid_status` |
| `steps[].action` / `expected` | 否 | 两文件模式下可省略（以 plan 为准）；若提供必须与 plan 完全一致，否则 `step_contradiction` |
| `steps[].evidence` | 是（键必须存在） | 路径字符串、证据对象、或数组；`pass` 步骤必须至少有一个有效证据路径；非 `pass` 步骤允许 `null`/空串/空数组；缺失键 → `missing_evidence_field` |
| `steps[].simulated` / `mock` | 否 | 布尔值；为 `true` 时归入模拟并阻止放行；非布尔 → `invalid_simulated_flag` |
| `steps[].evidence_sha256`（或 `sha256`） | 否 | 单证据步骤的声明 hash；必须为 64 位十六进制且与实际文件一致 |
| `declared_result`（顶层） | 否 | `"pass"`/`"fail"`；与实际整体结果矛盾 → `declared_result_mismatch` |

### 3.4 证据对象

`evidence` 可为：

- 字符串：`"flow-verification/evidence/login-open.txt"`
- 对象：`{ "path": "...", "sha256": "...", "size_bytes": 58 }`（`sha256`/`size_bytes` 可选，声明了就必须匹配）
- 数组：上述字符串/对象混合；每个条目独立校验，全部必须有效

## 4. 校验规则

### 4.1 齐全性与 ID

- 计划流程必须全部在结果中出现；缺失流程 → `missing_flow`，其计划步骤逐项记为 `missing_step` 并归入 `not_run`。
- 计划步骤必须全部在结果中出现；缺失 → `missing_step`（未测）。
- 结果中出现计划外流程/步骤 → `unexpected_flow` / `unexpected_step`。
- 计划/结果中重复的流程 id 或步骤 id → `duplicate_flow_id` / `duplicate_step_id` / `duplicate_result_flow_id`；缺失 id → `missing_*_id`。

### 4.2 状态与有效状态（`effective_status`）

- 步骤声明状态 `pass` 只有在**无任何步骤错误**（字段缺失、证据无效、hash 不一致、矛盾、plan 结构错误等）时才记为有效 `pass`；否则有效状态为 `fail`（`fail` 原因写入 `errors` 与 `breakdown`）。
- `fail`、`blocked`、`skipped`、`not_run` 保持原分类；`simulated`（或 `simulated`/`mock` 标记）归入模拟分类，即使原状态为 `pass`。
- 流程 `status` 只有在流程无错误、步骤齐全、无计划外步骤、且所有步骤 `effective_status == "pass"` 时才为 `pass`，否则为 `fail`。
- 整体 `passed` 只有在：计划非空、无全局错误、无 gate failure、全部流程 `pass`、声明与实际一致时才为 `true`。
- `required` 语义：`required` 流程失败会给出 `required_flow_failed`；非 required 流程失败会给出 `non_required_flow_not_passed`，**两者都阻止整体放行**；非 required 步骤失败同样阻止整体放行（严格模式，不静默忽略未测/失败项）。

### 4.3 证据校验

对每个声明的证据路径：

1. 必须是相对 `--root` 的路径；绝对路径、`..` 越界、符号链接越界 → `path_outside_root`。
2. 必须存在且是普通文件 → 否则 `missing_evidence` / `invalid_evidence`。
3. 文件字节数必须 > 0 → 否则 `empty_evidence`。
4. 不得是模板/占位：
   - 文件名包含 `placeholder`、`template`、`占位`、`模板`、`.gitkeep` → `placeholder_evidence`。
   - 文本内容为空/仅空白；整段或所有非空行均为 `TODO`/`TBD`/`placeholder`/`占位`/`占位符`/`模板`/`待补`/`待补充` 等占位文本；或包含 `占位证据`、`占位符`、`模板证据`、`待补充证据`、`evidence_placeholder`、`template_evidence`、`todo_evidence`、`<placeholder>`、`placeholder` 等标记 → `placeholder_evidence`。
   - 二进制内容包含 `EVIDENCE_PLACEHOLDER`、`TEMPLATE_EVIDENCE`、`TODO_EVIDENCE` → `placeholder_evidence`。
5. 声明 hash：`sha256` 必须为 64 位十六进制，否则 `invalid_evidence_hash`；与实际文件 SHA-256 不一致 → `evidence_hash_mismatch`。
6. 声明大小：`size_bytes` 必须为非负整数且与实际字节数一致，否则 `invalid_evidence_size` / `evidence_size_mismatch`。
7. 每个证据记录输出 `path`、`exists`、`size_bytes`、`sha256`（计算值）、`declared_sha256`、`hash_ok`、`placeholder`、`valid`、`errors`。

### 4.4 声明与实际一致

- `declared_result`（顶层）与实际整体结果矛盾 → `declared_result_mismatch`（无论声明 `pass` 还是 `fail` 与实际不符）。
- 流程 `declared_status`（或 `status`）与实际流程结果矛盾 → `flow_declared_status_mismatch`。
- 结果步骤的 `action`/`expected` 与 plan 不一致 → `step_contradiction`；流程 `title` 不一致 → `flow_title_mismatch`。

### 4.5 分列统计（`breakdown`）

顶层 `breakdown` 分列以下桶（每项含 `flow_id`、`step_id`、错误码/说明等）：

- 状态桶：`passed`、`failed`、`blocked`、`skipped`、`not_run`、`simulated`
- 证据桶：`missing_evidence`、`invalid_evidence`、`placeholder_evidence`、`hash_mismatch`
- 结构桶：`missing_steps`、`unexpected_steps`、`missing_flows`、`unexpected_flows`
- 矛盾桶：`contradictions`

另有 `gate_failures`（逐条阻断原因，含 `code`/`flow_id`/`step_id`/`message`）与 `global_errors`（顶层/全局问题，如 `unexpected_flow`、`duplicate_result_flow_id`、`no_flows`、`invalid_declared_result`）。

## 5. CLI 契约

```bash
python check.py --root <项目根> [--json]
```

- `--root <项目根>`：项目根目录，默认 `.`；读取 `<root>/flow-verification/plan.json` + `results.json`，或 `<root>/flow-verification/flow-evidence.json`。
- `--json`：仅向 stdout 输出纯 JSON（含中文摘要 `summary_zh`）；不加时输出逐流程/逐步骤中文摘要、分类统计与最终结论。
- `--version`：打印工具版本。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全流程/步骤通过，证据有效，无模拟/未测/阻塞/跳过/失败，无声明矛盾 |
| `1` | 门禁未通过：任一流程/步骤未通过、缺失步骤、证据问题、hash 不一致、矛盾、重复/缺失 ID、空流程等 |
| `2` | 无法评估：`--root` 不存在、plan/results/combined 缺失、JSON 非法、顶层 schema 非法、参数错误 |

### 样例命令

```bash
# 正例（exit 0）
python flow_verify/check.py --root flow_verify/examples/pass-project

# 负例（exit 1）
python flow_verify/check.py --root flow_verify/examples/fail-project

# JSON 输出（便于 CI/统一入口集成）
python flow_verify/check.py --root flow_verify/examples/pass-project --json

# 自测
python flow_verify/test_check.py
```

## 6. JSON 输出契约

顶层字段：

```json
{
  "tool": "flow_verify",
  "version": "1.0.0",
  "root": "flow_verify/examples/pass-project",
  "mode": "plan+results",
  "plan": "flow-verification/plan.json",
  "results": "flow-verification/results.json",
  "warnings": [],
  "evidence_policy_zh": "证据必须为 --root 内真实存在的非空文件，不得为模板/占位；声明 sha256/size_bytes 必须与实际一致。",
  "disclaimer_zh": "工具校验证据与步骤门禁；真实流程执行由 Ego/Playwright/computer use/API 脚本完成，本工具不执行目标项目代码。",
  "passed": true,
  "summary": {
    "flows_total": 2, "flows_required": 2, "flows_passed": 2, "flows_failed": 0,
    "steps_total": 4, "steps_required": 4, "steps_passed": 4,
    "steps_failed": 0, "steps_blocked": 0, "steps_skipped": 0, "steps_not_run": 0, "steps_simulated": 0
  },
  "summary_zh": "通过：流程 2/2 全部 pass，步骤 4/4 全部 pass，证据有效，无失败/阻塞/跳过/未测/模拟。",
  "breakdown": {
    "passed": [], "failed": [], "blocked": [], "skipped": [], "not_run": [], "simulated": [],
    "missing_evidence": [], "invalid_evidence": [], "placeholder_evidence": [], "hash_mismatch": [],
    "contradictions": [], "missing_steps": [], "unexpected_steps": [], "missing_flows": [], "unexpected_flows": []
  },
  "flows": [
    {
      "id": "login", "title": "登录后进入工作台", "required": true,
      "preconditions": ["测试服务已启动", "合成测试账号可用"],
      "status": "pass", "declared_status": "pass",
      "steps": [
        {
          "id": "open-login", "action": "打开登录页", "expected": "显示登录表单",
          "required": true, "actual": "登录页正常显示表单，无异常弹窗",
          "status": "pass", "effective_status": "pass", "simulated": false,
          "evidence": [
            { "path": "flow-verification/evidence/login-open.txt", "exists": true, "size_bytes": 60,
              "sha256": "...", "declared_sha256": null, "hash_ok": null,
              "placeholder": false, "valid": true, "errors": [] }
          ],
          "errors": [], "summary_zh": "[PASS] login/open-login：..."
        }
      ],
      "errors": [], "summary_zh": "[PASS] 流程 login（登录后进入工作台）：2/2 步骤通过。"
    }
  ],
  "gate_failures": [],
  "global_errors": []
}
```

- 致命错误（exit 2）输出 `fatal_error: { code, message }`：`root_not_found`、`plan_not_found`、`results_not_found`、`plan_invalid_json`、`results_invalid_json`、`combined_invalid_json`、`plan_invalid_schema`、`results_invalid_schema`、`combined_invalid_schema`、`file_unreadable`。

## 7. 测试覆盖（`test_check.py`，50 项）

- 正例：两文件模式、`combined` 单一文件模式、声明 hash/size 与步骤级 hash、多证据条目、PNG 二进制证据、空前提列表、一致的 `declared_result`/`declared_status`、plan 与 combined 并存时优先 plan 并告警。
- 负例：缺步骤、多步骤、缺流程、多流程、重复计划流程/步骤 id、重复结果流程/步骤 id、`fail`/`blocked`/`skipped`/`not_run` 分列、模拟 `simulated: true`/`mock: true`/`status: simulated`、可选步骤失败仍阻断、非 required 流程失败仍阻断、非法状态、缺 actual/占位 actual、缺证据键、pass 无证据路径、缺证据文件、空证据、8 种占位证据（TODO/TBD/placeholder/中文占位/模板文件名/占位文件名/尖括号/空白）、二进制占位标记、路径越界/绝对路径、hash 不一致/非法 hash、size 不一致、非 pass 步骤空证据允许、流程声明矛盾、顶层声明矛盾、action/expected 矛盾、流程 title 矛盾、计划缺 title/required/preconditions/steps/expected/id、空流程、combined 缺 action。
- 配置/退出码：缺 plan、缺 results、非法 JSON、非法 schema、缺 root、非法 combined JSON、中文人类输出、JSON 契约键。

运行：

```bash
python test_check.py
# 本机实际结果：Ran 50 tests ... OK
```

## 8. 脱敏与统一入口集成

- 示例与测试全部使用合成流程、合成证据文本/合成 PNG；不得在仓库放入真实患者信息、真实账号、内网地址、凭据或客户截图。
- 已集成到 `profiles/flow_verify/{check.py,README.md,test_check.py,examples/}`，并在 `tools/fence_profiles.py` 白名单（`flow_verify`）、CI 测试与 `efe-testing` / `efe-profiles` 技能中登记。
- 典型命令：
  ```bash
  python profiles/flow_verify/check.py --root <project-root> --json
  python tools/fence_profiles.py --root <project-root> --manifest fence-profiles.json --json
  ```
- 统一入口契约：JSON 同时包含 `profile` / `status` / `checked`（步骤数）/ `findings`（失败步骤与全局问题），退出码保持 `0` pass / `1` fail / `2` error；统一入口正式验收不强制选择本 profile，但选择后必须通过，且不能替代人工 O04 审核。
- 在目标项目中：执行器（Ego / Playwright / computer use / API 脚本）按 `plan.json` 执行并产出 `results.json` 与证据文件 → 运行本模块 → 将 JSON/中文摘要纳入 O04 证据；人工仍需审核流程覆盖与证据业务含义。
- 人类可读：`python3 tools/efe_report.py --root <项目根>` 会把流程步骤与证据（截图内嵌、文本摘要）渲染进 `efe-output/human-report.html`，缺失证据显示明确占位；只给 `flow-verification/...` 路径不算交付。
- 边界声明：**本模块校验证据与步骤门禁，不执行目标项目代码，也不替代真实流程执行或人工验收**。

## 9. 已知限制

- 工具不执行任何目标项目代码或浏览器操作；`actual`、`status`、证据内容由执行器写入，工具只能校验结构、状态门禁、文件存在/非空/占位特征与声明 hash/大小，不能证明证据在业务上真实或充分。
- 占位/模板识别是启发式（文件名 + 文本标记 + 二进制标记），可能误拒包含 `placeholder` 等字样的真实证据，也可能无法识别高度伪装的内容；应结合人工审核。
- `evidence_sha256` 步骤级声明仅对单证据步骤生效；多证据步骤请在每个证据对象中声明 `sha256`。
- 未声明 hash 时只计算并输出 SHA-256，不做外部签名/时间戳/存证链验证。
- 证据路径限制在 `--root` 内；跨目录证据需先复制进项目根并脱敏。
- 不支持从截图 OCR/解析业务内容，不验证 UI 像素（由 `ui_compare` 负责）。
- 严格门禁策略：非 required 流程/步骤未通过也会阻止整体放行；若某项目需要“仅报告不阻断”的清单，应在计划中明确并单独实现，不应静默忽略。
