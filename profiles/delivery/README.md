# O01–O10 交付输出清单离线门禁（profile=delivery）

> 定位：把“任何接入项目默认要执行的通用工程交付契约 + 对上游的可复用改进回馈”变成可离线复核的索引与证据链。  
> 不做什么：不替代真实业务验收、UI 人工审核、流程实测、可用性走查、风险评估、模型评估或公开 PR 审核；不执行被扫文件中的任何命令；不联网。  
> 与 D1–D15 的关系：O01–O10 是**交付输出清单**，不是 D16，不修改、不替代 D1–D15；S0–S8、D1–D15 与人工红线继续独立执行。  
> 已集成到通用仓 `profiles/delivery/`；统一入口 `tools/fence_profiles.py` 与 manifest 见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)，完整交付契约见 [`docs/09-delivery-outputs.md`](../../docs/09-delivery-outputs.md)。

## 1. 快速开始

```bash
# 合规验收示例：十项齐全、独立审核 approved、O10 已提交公开 PR（open，不假装已合并）
python check.py --root examples/pass-acceptance --json

# 负例：仅本地 patch、未授权公开，O10 标 blocked；不是完成
python check.py --root examples/fail-pending-pr --json

# 负例：漏 O10 / 把本地 patch 冒充已提 PR / 数据不足却填分数 / 用 HTTP 200 代替可用性 / owner 自审
python check.py --root examples/fail-missing-output --json
python check.py --root examples/fail-o10-local-patch-as-pr --json
python check.py --root examples/fail-o07-fabricated-score --json
python check.py --root examples/fail-o05-http-only --json
python check.py --root examples/fail-self-review --json

# 不适用示例：退出码 3（不是通过）
python check.py --root examples/not-applicable --json

# 中文 Markdown 报告
python check.py --root examples/pass-acceptance --markdown report.md

# 自测
python -m unittest -v
```

退出码：

| 退出码 | 含义 |
| --- | --- |
| `0` | 十项齐全、状态分列、证据存在、审核 approved、O10 满足当前阶段要求（`status=pass`） |
| `1` | 漏项/顺序错误/字段缺失/证据缺失/状态不是 pass 或 not_applicable/自审/O10 未提交或把本地 patch 当 PR 等（`status=fail`） |
| `2` | 参数/路径/JSON 解析错误（`status=error`） |
| `3` | 未发现 `delivery-outputs.json`（`status=not_applicable`，不是通过） |

`actual_conclusion` / `expected_conclusion` 供统一入口 `require_acceptance` 判断：`report_stage=stage` 且材料自洽时为 `stage_only`（不是验收通过）；`report_stage=acceptance` 且十项通过时为 `pass`。

## 2. 输入契约

```text
<root>/
  delivery-outputs.json       # 必填：O01–O10 交付索引（结构见下）
  evidence/...                # 证据文件/目录（路径相对 root，必须存在且非空/非占位）
  patch.diff                  # O10 本地 patch（必须含 diff --git 或 git format-patch 头）
```

`delivery-outputs.json` 顶层字段：

| 字段 | 要求 |
| --- | --- |
| `schema_version` | 整数 `1` |
| `version` | 非占位版本号 |
| `head` | 7–64 位十六进制 commit SHA |
| `generated_at` | 带时区 ISO8601 |
| `owner` | 非占位 owner |
| `reviewer` | 非占位独立审核者，不能与 `owner` 相同 |
| `reviewed_at` | 带时区 ISO8601，不能早于 `generated_at` |
| `review_status` | `pending` / `approved` / `rejected`；`pass` 必须为 `approved` |
| `scope` | 非占位交付范围 |
| `report_stage` | `stage`（阶段报告）或 `acceptance`（正式验收） |
| `outputs` | 必须按 O01–O10 顺序包含 10 项 |
| `notes` | 可选字符串 |

每个 output 项：

```json
{
  "id": "O01",
  "title": "系统模块功能（系统自身）",
  "status": "pass",
  "summary": "可运行模块版本、入口、复现与功能范围",
  "evidence": ["evidence/o01.md"],
  "details": {}
}
```

- `status` ∈ `pass` / `fail` / `blocked` / `not_run` / `simulated` / `not_applicable`；未测、模拟、不适用（说明理由）、失败与通过必须分开。
- `evidence` 必须是非空相对路径数组；路径必须存在、非空、非占位，禁止绝对路径、盘符、UNC、`..`。
- `fail` / `blocked` / `not_run` / `simulated` / `not_applicable` 必须写 `reason`；`blocked` 还必须写 `owner`。
- `not_applicable` 不是“整组跳过”：必须写可复核 `reason` 与证据；O01 系统模块不能 N/A；O10 N/A 仅允许 `no_upstream_change=true` + `rationale`（确实没有可回馈上游的通用改进），否则不得用 N/A 绕过。
- 任何 `fail` / `blocked` / `not_run` / `simulated` 或 `review_status != approved` 都会使整体 `status=fail`，不得宣称验收通过。

## 3. O01–O10 逐项要求

| ID | 交付物 | 机器可核对的最低字段（`details`） |
| --- | --- | --- |
| O01 | 系统模块功能（系统自身） | `module.name`、`module.version`、`module.entry`、`module.repro`、`module.scope`；不得只交说明，不得 N/A |
| O02 | 接口测试报告 | `api_latency.report_path`（存在）、`status`、`plan_priority=true`、`fallback_3s=true`、`per_interface=true`；O02 pass 要求 `api_latency.status=pass`；按最新适用性能方案优先、3s 兜底 |
| O03 | UI 原型/设计或旧版界面对比测试报告 | `ui_comparison.baseline`（确认的原型/设计或约定旧版界面）、`same_state=true`、`screenshots` 非空路径、`differences` 数组、`unverified` 数组；pass 时 `unverified` 为空且无 blocker 差异 |
| O04 | 流程验证测试报告 | `flows` 非空；每条含 `name`、`preconditions`、`steps`、`expected`、`actual`、`result`、`evidence`、`unverified`；pass 时所有 flow result=pass 且 `unverified` 为空 |
| O05 | 系统功能可用性评估报告 | `usability.assessment_method`（不能只用 HTTP 200 / 页面有元素 / 系统在线）、`user_tasks` 非空；每条含 `task`、`completed`、`blockers`、`limits`、`evidence`；pass 时所有任务 completed=true 且 blockers 为空 |
| O06 | 风险评估报告 | `risks` 非空（或 `none_declared=true` + `rationale`）；每条含 `risk`、`basis`、`impact`、`mitigation`、`owner`、`retest` |
| O07 | 模型信任曲线成长评估 | `trust_curve.models` 非空；每条含 `model`、`task`、`stage`、`sample_size`、`data_sufficient`、`trend`、`upgrade_basis`、`human_confirmed`、`auto_privilege_change=false`；数据不足必须写 `insufficient_data_note` 且不得填 `score`/`growth`/`confidence_score`；`upgrade_applied=true` 必须有 `human_confirmed=true` 与 `confirmed_by`；禁止自动升权 |
| O08 | 工程围栏 RSI 自循环优化建议 | `rsi` 非空（或 `none_declared=true` + `rationale`）；每条含 `defect`、`root_cause`、`fence_change`、`retest`、`state`（`proposed`/`landed`/`verified`）、`evidence`；`verified` 必须有 `verified_by`；区分建议/已落地/已验证 |
| O09 | 需要人类优化建议 | `human_actions` 非空（或 `none_declared=true` + `rationale`）；每条含 `reason`、`suggestion`、`decision_needed`、`owner`；如填写 `human_opinion` 必须 `human_confirmed=true` + `confirmed_by`，不得虚构人类意见 |
| O10 | 工程围栏优化 patch 补丁与公开仓 PR | `patch` 含 `local_patch`（存在且为 patch）、`public_repo`、`pr_url`、`merge_status`、`base`、`head`、`version`、`verification`、`local_patch_is_not_pr=true`、`pr_submitted`、`pr_url_backfill`、`sanitization.checked=true` + `notes`、`discovery`、`minimal_repro`（存在）、`regression_case`（存在）、`rule_change`、`retest`、`upstream_access`（`direct`/`fork`/`not_authorized`）、`fork_repo`（fork 时必填）、`review_status`、`absorption` |

### 3.1 O10 上游回馈流程（本项目发现 → 脱敏 → 最小反例/回归用例 → 改可复用规则/模板/检查器 → 复验 → patch + 向上游发 PR → 记录审核状态/版本/吸收）

- `discovery`：本项目发现的问题；`minimal_repro` / `regression_case`：脱敏后的最小反例与回归用例路径（必须存在）。
- `rule_change`：修改的可复用规则/模板/检查器；`retest`：复验结果；`absorption`：后续项目如何吸收。
- `upstream_access`：`direct`（有主仓写权限）、`fork`（无主仓写权限时走 fork，必须填 `fork_repo`）、`not_authorized`（未授权公开）。
- `merge_status`：`not_submitted` / `open` / `merged` / `closed`；`open` 表示已提交 PR 但未合并，**已提交 PR ≠ 已合并**；`merged` 必须填 `merge_commit`。
- `local_patch_is_not_pr=true`：本地 patch 不是已提 PR；`not_submitted` 时 `pr_url` 必须为空、`pr_submitted=false`、`pr_url_backfill` 为 `pending` 或 `not_needed`，且 O10 不能为 `pass`（未授权公开只制本地 patch 并诚实标待提交，不是完成）。
- `pr_url_backfill`：`not_needed` / `pending` / `done`；PR 发出后记录 `pr_url` 并置 `done`。**无须把 PR 编号预先写进待开 PR 的代码**；公开 PR 回填避免自指：待开 PR 的提交里可以只写本地 patch 与待提交状态，PR 创建后在 PR 描述/后续记录中回填链接，不要求代码在 PR 创建前包含自身 PR 编号。
- `sanitization.checked=true` + `notes`：确认 PR 只含脱敏通用内容，不含私有实现、报告、原始数据、路径、凭据或人员信息；机器只校验声明与结构，不能证明内容已脱敏，发布前仍需人工/独立审核。
- `report_stage=acceptance` 时 O10 必须为 `pass` 且 `merge_status` 为 `open`/`merged`/`closed`；`report_stage=stage` 允许 `blocked`/`not_run` 的待提交状态，但整体不通过，不能冒充完成。
- 不得硬造无意义 PR 或自动对外发送；确实没有可回馈上游的通用改进时，O10 可标 `not_applicable`，但必须 `no_upstream_change=true` + `rationale` + 证据，且不得伪造 PR。
- 可用 `$efe-feedback` / `tools/efe_feedback.py` 生成脱敏回馈包、可选 `patch.diff` 与 `pending-human.md`，并输出可直接填入 O10 `details.patch` 的 `o10_patch`（`feedback.json`）；工具默认停在待人工，不自动 push/开 PR/合并/改 main，只有人类确认并授权才调用已登录 `gh` 发公开 PR（无权限走 fork）；无改动输出 `no_upstream_change` + rationale，对应 O10 `not_applicable`。

## 4. 示例

`examples/` 全部为合成数据，仅用于验证离线判定逻辑：

| 示例 | 预期 | 说明 |
| --- | --- | --- |
| `pass-acceptance` | 退出 0 | 十项齐全、独立审核 approved、O10 已提交公开 PR（open，不假装已合并） |
| `fail-pending-pr` | 退出 1 | 仅本地 patch、未授权公开，O10 标 blocked；不是完成 |
| `fail-missing-output` | 退出 1 | 漏 O10 |
| `fail-o10-local-patch-as-pr` | 退出 1 | 把本地 patch 冒充已提 PR |
| `fail-o07-fabricated-score` | 退出 1 | 数据不足却填分数 |
| `fail-o05-http-only` | 退出 1 | 用 HTTP 200 代替用户任务完成评估 |
| `fail-self-review` | 退出 1 | owner 自审 |
| `not-applicable` | 退出 3 | 无交付索引 |

## 5. 与统一入口的关系

- `tools/fence_profiles.py` 白名单包含 `delivery`；manifest 中显式选择后运行 `check.py --root <profile-root> --json`。
- 正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`；漏项、空模板、自填 pass、自审、O10 未提交或把本地 patch 当 PR 均不得放行。
- 预检（未开启正式验收）时仍可运行 `delivery` 做材料预检，但阶段报告/静态预检不等于完整验收，`acceptance_satisfied=false`、未要求的 `*_satisfied=false`；统一入口会给出警告。
- 本模块只核对索引结构、状态分列、证据路径存在性与内部一致性；真实业务验收、UI 人工审核、流程实测、可用性走查、风险评估、模型评估、公开 PR 审核与人工签认仍需独立完成。
