# 09 O01–O10 通用工程交付输出契约与上游回馈

> 本文定义任何接入 Engineering Fence 的项目默认要执行的 **O01–O10 交付输出清单**，以及把项目发现脱敏回馈到上游通用仓的可复用流程。O01–O10 是任何接入项目默认执行的通用工程交付契约，也是各项目对上游围栏的可复用改进回馈通道：它不是给某一个项目重做验收报告，而是让围栏随不同项目不断增强；通用仓是交付主体。
>
> **O01–O10 是交付输出清单，不是 D16，不修改、不替代 D1–D15。** S0–S8、D1–D15、材料门与人工红线继续独立执行；O01–O10 不新增 D16，也不重复跑 G 表；与 S0–S8 快照、D1–D15 自检同轮执行。
>
> 机器入口：`profiles/delivery/`（`profile=delivery`）与统一入口 `tools/fence_profiles.py`。机器只核对索引结构、状态分列、证据路径存在性与内部一致性；**材料校验通过不等于真实业务验收、UI 人工审核、流程实测、可用性走查、风险评估、模型评估或公开 PR 审核通过**。

## 1. 新接入项目最小流程

1. **读 README 与约定范围**：从 [`README.md`](../README.md) 找到 profile 入口、`docs/08-profile-entry.md` 与本文；在 `fence-profiles.json` 显式声明适用 profile（`backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery`）与可选 `profile_roots`。
2. **按 O01–O10 实施**：每项都留下项目内证据与索引；不能用“只写说明”“空模板”“漏文件”“自填 pass”代替。确实不存在的对象仍保留该行，写可复核理由与证据，不能随意整组 N/A。
3. **可复跑验收**：预检运行 `tools/fence_profiles.py --root <项目根> --json`；正式验收必须显式开启：manifest 设 `require_acceptance: true` 或命令行传 `--require-acceptance`（推荐正式验收命令带 `--require-acceptance`，不能靠省略字段降级）。正式验收必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`。预检可退出 `0` 并保留单 profile 的 `acceptance_ok` / `acceptance_status`，但顶层 `acceptance_satisfied=false`，未要求的 `api_latency_satisfied` / `delivery_satisfied=false`；`backend` 预检会明确警告“非接口验收”。
4. **脱敏回馈上游**：按 O10 把本项目发现整理为最小反例/回归用例，修改可复用规则/模板/检查器，复验后生成 patch 并向 `pjki100/engineeringfence` 发公开 PR（无主仓写权限时走 fork）；项目内保留原证据与索引，**绝不把私有实现、报告或原始数据放入 PR**。可用 `$efe-feedback` / `tools/efe_feedback.py` 生成脱敏回馈包与待人工清单（见 §4.3）。最小可复跑示例见 [`examples/all-profiles/`](../examples/all-profiles/README.md) 与 [`profiles/delivery/examples/`](../profiles/delivery/examples/README.md)，模板见 [`templates/delivery-outputs.json`](../templates/delivery-outputs.json) 与 [`templates/delivery-outputs.md`](../templates/delivery-outputs.md)。
5. **记录审核状态与吸收**：PR 发出即可记录为 `open`，不需要假装已合并；PR 编号无须预先写进待开 PR 的代码；后续项目按新版本/模板吸收。

最小模板：

- manifest：[`templates/fence-profiles.json`](../templates/fence-profiles.json)
- 交付索引 JSON：[`templates/delivery-outputs.json`](../templates/delivery-outputs.json)
- 人读报告/索引：[`templates/delivery-outputs.md`](../templates/delivery-outputs.md)
- 质量门报告：[`templates/quality-gate-report.md`](../templates/quality-gate-report.md)
- 验收合同：[`templates/acceptance-contract.md`](../templates/acceptance-contract.md)
- 人类可读报告约定：[`templates/REPORT-CONVENTIONS.md`](../templates/REPORT-CONVENTIONS.md)（截图显性渲染、状态分列、自包含 HTML；见 [`docs/12-human-readable-reports.md`](./12-human-readable-reports.md)）

> **人类可读入口**：`delivery-outputs.json` 等机器 JSON 保持不变；给人看的版本由 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`（截图 base64 内联、图注、状态分列、缺失明确占位），`--check-report` 校验没有裸路径/坏链接。禁止把相对路径或截图路径当成展示。UI 对比（`ui_compare`）证据直接读 `ui-compare/manifest.json` 并排渲染；内置输入之外的自定义章节用 `report-manifest.json` + `--manifest` 汇总。

最小合成示例：

- 八 profile 统一入口：[`examples/all-profiles/`](../examples/all-profiles/README.md)
- delivery 正反例：[`profiles/delivery/examples/`](../profiles/delivery/examples/README.md)
- api_latency 正反例：[`profiles/api_latency/examples/`](../profiles/api_latency/examples/README.md)

## 2. O01–O10 清单（按原顺序）

| ID | 交付输出 | 必须包含 | 机器最低核对（`delivery-outputs.json`） |
| --- | --- | --- | --- |
| O01 | 系统模块功能（系统自身） | 可运行系统模块本身；版本、入口、复现命令、功能范围；不得只交说明 | `details.module.name/version/entry/repro/scope`；证据路径存在；不得 N/A |
| O02 | 接口测试报告 | 按最新适用性能方案优先、3s 兜底；逐接口结果、缺测/失败/例外/待核实分列 | `details.api_latency.report_path/status/plan_priority/fallback_3s/per_interface`；O02 pass 要求 `api_latency.status=pass` |
| O03 | UI 原型/设计或旧版界面对比测试报告 | 以确认的原型/设计或约定旧版界面对比同状态实际界面；列图证与差异；未验证项分开；配套 `ui_compare` 做真实 PNG 像素差异/显式阈值/签认差异门禁（不替代人工布局与流程审核） | `details.ui_comparison.baseline/same_state/screenshots/differences/unverified`；pass 时 `same_state=true`、截图非空、`unverified` 为空、无 blocker 差异 |
| O04 | 流程验证测试报告 | 逐流程前提、关键步骤/分支、预期/实际、结果、证据与未验证环节；配套 `flow_verify` 校验计划/结果/证据/hash 与失败缺测模拟分列 | `details.flows[]` 含 `name/preconditions/steps/expected/actual/result/evidence/unverified`；pass 时全部 result=pass 且 `unverified` 为空 |
| O05 | 系统功能可用性评估报告 | 以用户任务能否完成评估功能可用性、阻塞与限制；不能用 HTTP 200、页面有元素或系统在线替代 | `details.usability.assessment_method` 不能只写 HTTP 200/页面有元素/系统在线；`user_tasks[]` 含 `task/completed/blockers/limits/evidence`；pass 时全部完成且无 blocker |
| O06 | 风险评估报告 | 风险依据、影响、应对、负责人/复验 | `details.risks[]` 含 `risk/basis/impact/mitigation/owner/retest`；或 `none_declared=true` + `rationale` |
| O07 | 模型信任曲线成长评估 | 分模型/任务/阶段；给可比较样本量、趋势与信任升级依据；缺数据直说；不捏造分数/增长、不自动升权 | `details.trust_curve.models[]` 含 `model/task/stage/sample_size/data_sufficient/trend/upgrade_basis/human_confirmed/auto_privilege_change=false`；数据不足必须写 `insufficient_data_note` 且不得填 `score/growth/confidence_score`；升级须 `human_confirmed=true` + `confirmed_by` |
| O08 | 工程围栏 RSI 自循环优化建议 | 从缺陷→根因→围栏改动→复验；区分建议/已落地/已验证 | `details.rsi[]` 含 `defect/root_cause/fence_change/retest/state/evidence`；`state` ∈ `proposed/landed/verified`；`verified` 须 `verified_by`；或 `none_declared=true` + `rationale` |
| O09 | 需要人类优化建议 | 写清原因、建议、待确认决定；不虚构人类意见 | `details.human_actions[]` 含 `reason/suggestion/decision_needed/owner`；如填 `human_opinion` 必须 `human_confirmed=true` + `confirmed_by`；或 `none_declared=true` + `rationale` |
| O10 | 工程围栏优化 patch 补丁与公开仓 PR | 本项目发现→脱敏最小反例/回归用例→修改可复用规则/模板/检查器→复验→patch+公开 PR（含 fork 路径）→审核状态/版本/后续吸收；私有内容绝不外传 | `details.patch` 含 `local_patch/public_repo/pr_url/merge_status/base/head/version/verification/local_patch_is_not_pr/pr_submitted/pr_url_backfill/sanitization/discovery/minimal_repro/regression_case/rule_change/retest/upstream_access/review_status/absorption` |

> 逐项字段与正反例见 [`profiles/delivery/README.md`](../profiles/delivery/README.md)；接口性能细则见 [`docs/performance-testing.md`](./performance-testing.md) 与 [`profiles/api_latency/README.md`](../profiles/api_latency/README.md)。

**证据来源衔接（不改变上表机器契约）**：
- O03/O04/O05：真实驱动、同状态截图、流程步骤与副作用证据由项目本地验证 skill + 行为级 feature map 提供（`$efe-verify`，`templates/verify-*.md`），再交给 `ui_compare`（O03）/`flow_verify`（O04）做证据门禁；O03 布局与流程业务含义、O04 覆盖与 O05 可用性由 `$efe-review` 按 8 条清单/独立视觉复审/可用性评估审核，仍须人工/独立审核。
- O06 风险：可引用 `$efe-how` 的 blast-radius（安全事实 + 运行证明或 `unproven`）与 `$efe-adversarial` 的属性/对抗发现；未证明项标 unproven/未验证，不写成实测。
- O08 建议：由 `$efe-rsi` 学习循环（reflect / ruminate / meditate / correct）产生，状态严格区分 `proposed / landed / verified`；`verified` 须有验证人与证据并落 ①/②；O09 人类优化建议由 `$efe-rsi` 整理（不虚构人类意见）；规则表见 [`docs/10-engineering-principles.md`](./10-engineering-principles.md)。
- O10 回馈：通用改进脱敏后走 `$efe-feedback`；私有会话、项目细节与原始数据绝不进入公开包；任何 playbook/overnight 都不自动合并/发布/写生产。
- 任务型工作流按 `$efe-playbooks` 执行（feature / bug-fix / investigation / refactor / perf / visual parity / opening-a-PR / shipping / overnight 等）；overnight 只推进到 verified + CI 绿 + 待人工审批。

## 3. 状态分列与不可绕过规则

`delivery-outputs.json` 中每项 `status` 只能是：

| status | 含义 | 对整体结论的影响 |
| --- | --- | --- |
| `pass` | 该项已按契约完成并有证据 | 可计入通过 |
| `fail` | 已执行但失败 | 整体 `fail`，不得宣称验收通过 |
| `blocked` | 被外部依赖/授权/工具阻塞；必须写 `reason` + `owner` | 整体 `fail` |
| `not_run` | 未测/未执行；必须写 `reason` | 整体 `fail` |
| `simulated` | 模拟结果；必须写 `reason` | 整体 `fail`（模拟不能算真实验收） |
| `not_applicable` | 确实不存在的对象；必须写可复核 `reason` 与证据 | 仅该项可接受；O01 不得 N/A；O10 N/A 仅允许 `no_upstream_change=true` + `rationale` |

- 顶层 `review_status` 必须为 `approved` 才能 `pass`；`reviewer` 不能与 `owner` 相同；`reviewed_at` 不能早于 `generated_at`。机器不能证明审核人身份，但拒绝空模板、自审、漏项与自填 pass 的明显绕过。
- `report_stage=stage` 表示阶段报告：即使材料自洽，`actual_conclusion=stage_only`，**不是验收通过**；统一入口正式验收（`require_acceptance=true` 或 `--require-acceptance`）会拒绝。
- `report_stage=acceptance` 时 O10 必须已提交公开 PR（`merge_status=open/merged/closed`）；`not_submitted` 只能作为待提交状态，不能为 `pass`。
- 未测、模拟、不适用（说明理由）、失败与通过必须分开；有 `fail`/`blocked`/`not_run`/`simulated` 或 `review_status != approved` 时不得宣称验收通过；可以出如实的阶段报告，但必须标明缺口。

## 4. O10 上游回馈流程（可操作）

```text
本项目发现
  → 脱敏成最小反例 / 回归用例（项目内保留原证据与索引）
  → 修改可复用规则 / 模板 / 检查器
  → 复验（正例 + 负例 + 回归）
  → 生成 patch
  → 向上游发公开 PR（有主仓写权限 direct；无权限 fork；未授权 not_authorized）
  → 记录审核状态 / 版本 / 后续项目如何吸收
```

### 4.1 字段要求

- `discovery`：本项目发现的问题（脱敏描述）。
- `minimal_repro` / `regression_case`：脱敏后的最小反例与回归用例路径（必须存在、非占位）。
- `rule_change`：修改的可复用规则/模板/检查器；`retest`：复验结果；`absorption`：后续项目如何吸收。
- `local_patch`：本地 patch 文件路径（必须存在且含 `diff --git` 或 git format-patch 头）。
- `upstream_access`：`direct` / `fork` / `not_authorized`；`fork` 时必须填 `fork_repo`（`owner/repo`）。
- `merge_status`：`not_submitted`（待提交）/ `open`（已提 PR、审核中或待审核）/ `merged`（已合并）/ `closed`（已关闭）；`open` 表示已提交 PR 但未合并；`merged` 必须填 `merge_commit`。更细的审核状态可写在 `review_status`（如 `not_submitted` / `open` / `changes_requested` / `approved` / `merged`）。
- `pr_url`：公开 GitHub PR 链接 `https://github.com/<owner>/<repo>/pull/<n>`；`not_submitted` 时必须为空。
- `local_patch_is_not_pr=true`：本地 patch 不是已提 PR；`not_submitted` 时 `pr_submitted=false`，O10 不能为 `pass`。
- `pr_url_backfill`：`not_needed` / `pending` / `done`；PR 发出后记录 `pr_url` 并置 `done`。
- `sanitization.checked=true` + `notes`：确认 PR 只含脱敏通用内容，不含私有实现、报告、原始数据、路径、凭据或人员信息。
- `review_status`：PR 审核状态（如 `not_submitted` / `open` / `changes_requested` / `approved` / `merged`）；`version`：上游版本/补丁版本；`absorption`：后续项目如何吸收。

### 4.2 边界

- **未授权公开**：只制本地 patch，`upstream_access=not_authorized`、`merge_status=not_submitted`、`pr_url=""`、`pr_submitted=false`、`pr_url_backfill=pending`，O10 必须标 `blocked`/`not_run`，整体不通过；**不是完成**。
- **PR 发出即可记录**：`merge_status=open` 即已提交 PR，不需要假装已合并；`merged` 才需要 `merge_commit`。
- **公开 PR 回填避免自指**：无须把 PR 编号预先写进待开 PR 的代码；待开 PR 的提交里可以只写本地 patch 与待提交状态，PR 创建后在 PR 描述/后续记录中回填链接。`report_stage=acceptance` 的最终索引才要求已提交 PR 链接。
- **不得硬造无意义 PR 或自动对外发送**：确实没有可回馈上游的通用改进时，O10 可标 `not_applicable`，但必须 `no_upstream_change=true` + `rationale` + 证据；不得伪造 PR 或自动发送。
- **项目证据与公开通用资料严格隔离**：项目内保留原证据与索引；PR 只含脱敏最小反例/回归用例、通用规则/模板/检查器改动与验证说明，绝不放入私有实现、报告、原始数据、内部路径、客户/人员信息或凭据。

### 4.3 脱敏回馈工具：`$efe-feedback` / `tools/efe_feedback.py`

- 离线优先、Python 3.10+ 标准库；默认不联网、不调用 `gh`、不 push/开 PR/合并/改 main。
- **输入**：项目根 `feedback-input.json`（模板 [`templates/feedback-input.json`](../templates/feedback-input.json)）或 `lessons-ledger.tsv`（可用 `--input`/`--ledger`/`--lesson-id` 指定）。字段覆盖发现、根因、最小复现/回归用例（文本或项目内相对文件路径）、通用规则/模板/检查器改动、复验结果，以及可选 `change_files`、`patch_path`、`patch_summary`、`absorption`、`version`、`sanitization_notes`、`branch`。
- **输出**（默认 `efe-output/feedback/`）：`feedback.md`、`feedback.json`（含可直接填入 O10 `details.patch` 的 `o10_patch`）、`minimal-repro.md`、`regression-case.md`、`patch-summary.md`、可选 `patch.diff`、`pr-body.md`、`pending-human.md`。
- **脱敏/越界检查**：拒绝私有/绝对路径与路径穿越、内网地址、内部编号/代号、真实项目/客户/人员数据、凭据/令牌/私钥、原始业务数据、越界 patch 路径（仅允许通用公开仓 `tools/`、`profiles/`、`skills/`、`templates/`、`docs/`、`tests/`、`examples/`、`.github/` 与根清单文件，拒绝 `skills/workbuddy/`）、二进制/无效 patch。被拒绝/阻塞时只写 `rejected.json`（不回显敏感原值），清理旧可提交输出，不生成可提交内容。
- **无改动可回馈**：`no_upstream_change=true` + `rationale`（或台账无可通用化改动）→ `status=no_upstream_change`，不伪造 patch/PR；O10 可据此标 `not_applicable`。
- **授权提交**：默认停在 `sanitized_pending_human`；只有人类复核并显式传入 `--authorized-submit --human-confirmed`，才调用已登录 `gh` 向 `pjki100/engineeringfence` 发公开 PR；无主仓写权限自动走 fork；fork/推送/PR 失败保留本地 patch 并标待提交（`pr_submitted=false`、`merge_status=not_submitted`）；PR 已提记 `open`（已提≠已合并），不自动合并/不改 main。可用 `--dry-run` 演练提交而不调用 `gh`。
- **退出码**：`0` 包/演练/PR 已提（open）；`1` 拒绝/阻塞/提交未完成；`2` 用法/IO/JSON/路径/分支错误；`3` `no_upstream_change`。
- 命令：

  ```bash
  python3 tools/efe_feedback.py --root <项目根> --json
  python3 tools/efe_feedback.py --root <项目根> --authorized-submit --human-confirmed --dry-run --json
  ```

## 5. 离线门禁与运行说明

```bash
# delivery 模块正例（合成）
python profiles/delivery/check.py --root profiles/delivery/examples/pass-acceptance --json

# 负例：仅本地 patch、未授权公开，O10 blocked；不是完成
python profiles/delivery/check.py --root profiles/delivery/examples/fail-pending-pr --json

# 统一入口（先复制到工具仓之外）
cp -R examples/all-profiles /tmp/all-profiles
python tools/fence_profiles.py --root /tmp/all-profiles --require-acceptance --json
```

- `delivery` 模块退出码：`0` 通过；`1` 漏项/顺序/字段/证据/状态/自审/O10 未提交等失败；`2` 参数/路径/JSON 错误；`3` 未发现 `delivery-outputs.json`（不是通过）。
- 统一入口正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`；选择 `backend` 时还必须同时选择并通过 `api_latency`；否则 `E_DELIVERY_REQUIRED` / `E_API_LATENCY_REQUIRED`，整体非零。
- 预检（未开启正式验收）时 `backend` 仍可独立做代码静态预检，但统一入口明确警告“非接口验收”，`acceptance_satisfied=false` 且未要求的 `*_satisfied=false`；阶段报告/静态预检/历史示例不等于完整验收。
- 配套测试模块：`profiles/ui_compare/`（O03 像素对比门禁，读取 `ui-compare/manifest.json`，退出 `0/1/2`）与 `profiles/flow_verify/`（O04 流程证据门禁，读取 `flow-verification/plan.json`+`results.json` 或 `flow-evidence.json`，退出 `0/1/2`）；可在 `fence-profiles.json` 选择，选择后必须通过，但不替代人工 O03/O04 审核。
- 机器校验只核对材料自洽与证据路径存在性；真实模块运行、接口测试、UI 对比、流程实测、可用性走查、风险评估、模型评估、公开 PR 审核与人工签认仍由项目责任方独立完成。
- **自动接续阶段**：当 O01–O09 已 pass/not_applicable 但 O10 未完成时，生命周期阶段检测（`python3 tools/efe_activate.py --root . --status --json` 与 Capy hooks）会提示 `upstream_feedback_pending` → `awaiting_feedback_authorization` / `feedback_blocked`，引导用 `$efe-feedback` 生成脱敏包并停在待人工；公开 PR 提交仍需人类复核授权，不自动 push/开 PR/合并/改 main（详见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md) §2 节点 9）。preflight 缺必需/按栈工具时阶段检测提示加载 `$efe-env-setup`，先向用户说明并取得确认后安装、复检，不静默安装；审核与 RSI 阶段分别路由 `$efe-review` / `$efe-rsi`。
