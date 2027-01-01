# O01–O10 通用工程交付输出报告/索引模板

> 保存为项目内 `verification/<lane>/<slice>/delivery-outputs.md`，并同步生成机器可读的 `delivery-outputs.json`（模板见 [`delivery-outputs.json`](./delivery-outputs.json)）。
> O01–O10 是交付输出清单，**不是 D16，不修改 D1–D15**；S0–S8、D1–D15 与人工红线继续独立执行。
> 机器校验：`python profiles/delivery/check.py --root <项目根> --json`；统一入口正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`；预检不声称 `acceptance_satisfied=true`。
> 机器校验只核对索引结构、状态分列、证据路径与内部一致性，不等于真实业务验收、UI 人工审核、流程实测、可用性走查、风险评估、模型评估或公开 PR 审核通过。
> **人类可读入口**：本文件是给人看的版本，但**截图与证据不能只给路径**。交付前运行 `python3 tools/efe_report.py --root <项目根>` 生成自包含单文件 HTML（`efe-output/human-report.html`：截图 base64 内联、图注、状态徽标分列、缺失明确占位），并运行 `--check-report` 校验；消息里用附件内联展示主要截图。约定见 [`templates/REPORT-CONVENTIONS.md`](./REPORT-CONVENTIONS.md) 与 [`docs/12-human-readable-reports.md`](../docs/12-human-readable-reports.md)。

## 1. 基本信息

| 字段 | 值 |
| --- | --- |
| 项目 / 版本 | `<project>` / `<version>` |
| 被测 head | `<commit sha>` |
| 生成时间 | `<ISO8601 +08:00>` |
| owner | `<owner>` |
| 独立审核者 | `<reviewer，不得与 owner 相同>` |
| 审核时间 | `<ISO8601 +08:00>` |
| 审核状态 | `<pending/approved/rejected>` |
| 交付范围 | `<scope>` |
| 报告阶段 | `<stage/acceptance>` |
| 关联合同 / 门控 | `<acceptance-contract.md>` / `<QUALITY_GATE_DECISION.json>` |

## 2. O01–O10 逐项索引

> 状态只能填 `pass` / `fail` / `blocked` / `not_run` / `simulated` / `not_applicable`；未测、模拟、不适用（说明理由）、失败与通过必须分开。`fail`/`blocked`/`not_run`/`simulated`/`not_applicable` 必须写原因；`blocked` 还必须写 owner。O01 不得 N/A；O10 N/A 仅允许确实没有可回馈上游的通用改进（`no_upstream_change=true` + 理由 + 证据）。

| ID | 交付输出 | 状态 | 摘要 | 证据路径 | 原因 / 缺口 / owner |
| --- | --- | --- | --- | --- | --- |
| O01 | 系统模块功能（系统自身） |  | 版本 / 入口 / 复现 / 功能范围 |  |  |
| O02 | 接口测试报告 |  | 适用性能方案优先、3s 兜底；逐接口结果 |  |  |
| O03 | UI 原型/设计或旧版界面对比测试报告 |  | 同状态对比、图证与差异 |  |  |
| O04 | 流程验证测试报告 |  | 前提、步骤/分支、预期/实际、结果、未验证项 |  |  |
| O05 | 系统功能可用性评估报告 |  | 用户任务完成度、阻塞与限制 |  |  |
| O06 | 风险评估报告 |  | 依据、影响、应对、负责人/复验 |  |  |
| O07 | 模型信任曲线成长评估 |  | 分模型/任务/阶段样本量、趋势、升级依据；缺数据直说 |  |  |
| O08 | 工程围栏 RSI 自循环优化建议 |  | 缺陷→根因→围栏改动→复验；建议/已落地/已验证 |  |  |
| O09 | 需要人类优化建议 |  | 原因、建议、待确认决定；不虚构人类意见 |  |  |
| O10 | 工程围栏优化 patch 补丁与公开仓 PR |  | 发现→脱敏反例/回归→改规则/模板/检查器→复验→patch+PR→审核/版本/吸收 |  |  |

## 3. O01–O10 详细记录

### O01 系统模块功能（系统自身）

- 模块名称 / 版本：`<name>` / `<version>`
- 入口：`<entry>`
- 复现命令：`<repro command>`
- 功能范围：`<scope>`
- 证据：`<evidence path>`

### O02 接口测试报告

- 报告路径：`<evidence/o02-report.md>`
- 判定依据：适用性能方案优先（范围/阈值/比较符/统计口径/条件）；方案未规定响应时间且无人类逐接口授权时按单次端到端 ≤3000ms；逐接口结果、缺测/失败/例外/待核实分列。
- 证据：`<evidence path>`

### O03 UI 原型/设计或旧版界面对比测试报告

- 对比基线（确认的原型/设计或约定旧版界面）：`<baseline>`
- 是否同状态：`<true/false>`
- 截图证据：**必须显性渲染图片**（本 Markdown 用同目录真实存在、随附的 `![图注](相对路径)`；或由 `efe_report.py` 生成的 HTML 内嵌 base64）。**禁止只写相对/绝对路径或裸文件名**；缺失时写明确“缺失 / 未采集”占位与补采 owner：
  - 参考图（基线）：![转化前/参考图 图注](<相对路径，如 shots/home-default-reference.png>)
  - 实装图（新端）：![实装图 图注](<相对路径，如 shots/home-default-actual.png>)
- 图注要素：页面/页签、状态、视口（如 `首页 / 默认页签 / 1440x900`）。
- 差异清单：`<differences>`（含签认差异 id/区域/理由/签认人/时间）
- 未验证项：`<unverified>`
- 门禁结果：`python3 profiles/ui_compare/check.py --root <项目根> --json`（阈值、差异比例、签认）；`ui_compare` 通过不等于业务/布局审核通过。

### O04 流程验证测试报告

| 流程 | 前提 | 关键步骤/分支 | 预期 | 实际 | 结果 | 证据（渲染后的图/文本摘要，路径仅追溯） | 未验证环节 |
| --- | --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  | 例：`![订单列表已加载](shots/orders-loaded.png)`（图注：状态/视口）+ 追溯路径 |  |

> O04 每个流程的截图要在人类版本里可直接看到（HTML 由 `efe_report.py` 从 `flow-verification/` 内嵌渲染）；只给 `flow-verification/evidence/orders-open.png` 这种路径不算交付。

### O05 系统功能可用性评估报告

- 评估方法（用户任务完成度，不能只写 HTTP 200 / 页面有元素 / 系统在线）：`<method>`
- 用户任务：`<task>`；是否完成：`<true/false>`；阻塞：`<blockers>`；限制：`<limits>`；证据：`<evidence>`

### O06 风险评估报告

| 风险 | 依据 | 影响 | 应对 | 负责人 | 复验 |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

### O07 模型信任曲线成长评估

| 模型 | 任务 | 阶段 | 样本量 | 数据是否充分 | 趋势 | 信任升级依据 | 人类确认 | 是否自动升权 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  |  | 否 |

> 数据不足时写 `data_sufficient=false` 与 `insufficient_data_note`，不得填分数/增长；`upgrade_applied=true` 必须有 `human_confirmed=true` + `confirmed_by`；禁止自动升权。

### O08 工程围栏 RSI 自循环优化建议

| 缺陷 | 根因 | 围栏改动 | 复验 | 状态（proposed/landed/verified） | 验证人 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  |

### O09 需要人类优化建议

| 原因 | 建议 | 待确认决定 | owner | 人类意见（如已确认） | 确认人 |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

> 不得虚构人类意见；填写 `human_opinion` 必须 `human_confirmed=true` + `confirmed_by`。

### O10 工程围栏优化 patch 补丁与公开仓 PR

- 本项目发现：`<discovery>`
- 脱敏最小反例：`<minimal_repro path>`
- 回归用例：`<regression_case path>`
- 可复用规则/模板/检查器改动：`<rule_change>`
- 复验：`<retest>`
- 本地 patch：`<local_patch path>`
- 公开仓：`<owner/repo>`
- PR 链接：`<https://github.com/owner/repo/pull/n 或空>`
- 合并状态：`<not_submitted/open/merged/closed>`
- 上游访问路径：`<direct/fork/not_authorized>`；fork 仓库：`<fork_repo>`
- 审核状态：`<review_status>`
- 版本：`<version>`
- 后续项目如何吸收：`<absorption>`
- 脱敏核对：`<checked + notes>`

> 未授权公开：只制本地 patch，`upstream_access=not_authorized`、`merge_status=not_submitted`、`pr_url=""`、`pr_submitted=false`，O10 标 `blocked`/`not_run`，不是完成。PR 发出即可记录为 `open`，不需要假装已合并；无须把 PR 编号预先写进待开 PR 的代码；不得硬造无意义 PR 或自动对外发送。项目内保留原证据与索引；PR 只含脱敏通用内容，绝不放入私有实现、报告、原始数据、路径、凭据或人员信息。

## 4. 结论

- 交付结论：`<pass/fail/stage_only>`（有 `fail`/`blocked`/`not_run`/`simulated` 或 `review_status != approved` 时不得写验收通过）
- 已知缺口：`<gaps>`
- 需人工事项：`<human actions>`
- 人类可读入口：`efe-output/human-report.html`（`python3 tools/efe_report.py --root <项目根>` 生成；截图内嵌渲染、状态分列、缺失明确占位；`--check-report` 校验）
- 关联门控报告 / 决策：`<QUALITY_GATE_REPORT.md>` / `<QUALITY_GATE_DECISION.json>`
