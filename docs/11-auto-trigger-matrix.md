# 11 EFE 生命周期自动触发矩阵与后续自动接续

> 文件：`docs/11-auto-trigger-matrix.md`。用户第一次用 `$efe` 开始开发后，后续对话可能只说“继续做前端”“修一下这个 bug”“跑测试/验收/审查/提交 PR/重构”，不再输入 `efe` 指令。本文定义 EFE 如何根据**激活信号 + 真实产物状态**自动推进到当前生命周期节点并加载正确技能，同时区分“可自动执行的可逆步骤”与“必须停下等人类确认的真正门禁”。配套实现：`tools/efe_activate.py`（激活/规则/阶段检测）、`hooks/efe-auto-trigger.js` + `hooks/efe-auto-trigger-core.js`（Capy 原生 hooks）、`plugin.json`（v1.6.0 引入 `extensions["ai.capy"].hooks`，v1.7.0 更新技能路由）。

## 1. 激活信号（只在 EFE 项目生效）

- **显式标记**：`efe-output/efe-active.json`（`schema_version=1`、`kind="efe-activation"`、`active=true`、`tool_version`、`activated_at`、`notes`；**不含凭据、绝对路径或业务数据**）。
- **已有产物复用**（无需额外步骤即可识别）：`efe-output/` 目录或其中 EFE 产物（`preflight.json`、`solution-review.json`、`worker-plan.json`、`swarm-dispatch.json`、`efe-summary.md`、`efe-results.json`、`delivery-outputs.draft.json`、`QUALITY_GATE_DECISION.draft.json`），以及根目录 `fence-profiles.json`、`efe-input.json`、`solution-approval.json`。
- **不干扰**：无标记且无 EFE 产物的项目（如普通 `package.json`/`src/` 工程）判定为未激活，hooks/规则不注入 EFE 指令；一次性闲聊（“你好/谢谢/ok”等）与显式 `$efe`/`$skill` 请求不重复注入路由。
- **停用**：把 `efe-output/efe-active.json` 的 `active` 设为 `false` 即停用 Capy hooks 与 `--status` 的阶段检测（即使仍有历史产物；`tools/efe_activate.py` 不再写入规则）；非 Capy 规则文件不会被自动删除，需同时删除 `.capy`/`.cursor` 受管规则与 `AGENTS.md`/`CLAUDE.md` 标记块，或保留规则中的 `active=false` 忽略条款。删除标记或把 `active` 改回 `true` 可恢复（历史产物仍在时会按产物检测）。
- **幂等与安全**：首次 `$efe` 运行 `tools/efe_run.py` 自动写标记（已存在有效标记不重写；已存在非 EFE 内容/畸形 JSON/符号链接时拒绝覆盖并报告冲突，不影响流水线退出码）。`tools/efe_activate.py` 只写项目内固定安全路径，拒绝 `..`/绝对路径/盘符/符号链接逃逸与工具仓根目录。

```bash
# 首次激活 / 安装常驻规则（幂等；--targets 可选 all|capy,cursor,agents,claude）
python3 tools/efe_activate.py --root <项目根> --json
python3 tools/efe_activate.py --root <项目根> --no-rules --json
python3 tools/efe_activate.py --root <项目根> --install-rules --targets cursor,agents --json

# 只读：查看激活状态、当前阶段、下一步、缺失证据、人工门禁
python3 tools/efe_activate.py --root <项目根> --status --json
```

## 2. 生命周期自动触发矩阵（阶段检测）

`tools/efe_activate.py --status` 与 Capy hooks 读取同一组固定产物（只取枚举/布尔/计数，不读凭据/业务正文），按下列顺序确定**最靠前未完成节点**并给出下一步；已完成的节点不会反复触发，不盲目重跑完整 `$efe` 流水线。

| # | 节点 / 阶段 ID | 触发信号（真实产物/状态） | 自动可逆动作（可直接做） | 必须停下等人工 / 门禁 | 加载技能 / 命令 |
| --- | --- | --- | --- | --- | --- |
| 1 | preflight：`preflight_pending` / `preflight_blocked` | 已激活但无 `efe-output/preflight.json`；或 `preflight.json` 的 `status=blocked`（无后续阶段产物时作为当前阶段） | 运行 `tools/efe_preflight.py --root . --out efe-output --json`；缺失工具记 `BLOCKED_TOOL`/降级说明，继续可执行的离线步骤；缺必需/按栈工具时加载 `$efe-env-setup`，说明将安装什么/包管理器/影响范围并取得用户确认后安装并复检 | 缺必需/按栈需要工具由人类决定安装、替代或降级；**未确认不得静默安装或改全局环境**；**工具缺失 ≠ 业务失败，不伪造 PASS** | `$efe`、`$efe-tools`、`$efe-env-setup`、`$efe-profiles` |
| 2 | 技术方案：`solution_input_missing` / `solution_draft_pending` / `solution_review_pending` / `solution_review_failed` / `awaiting_solution_approval` | 无 `solution-review.json`；或 `gate_status=fail/missing/pending_human`；或 `pass` 但 `human_approved=false`；或 `approval_stale=true` | 审核人类方案（不重写）或起草 `efe-output/technical-solution.draft.md`（AI 草案，需人类审核）；运行 `tools/efe_solution_review.py --root . --out efe-output --json`；修正 findings/conflicts 后重跑 | **`gate_status=pass` 且 `human_approved=true` 前不生成 worker-plan、不开始实现**；人类确认写 `efe-input.json`/`solution-approval.json`（建议含 `approved_by`/`solution_sha256`）或 `--human-approved` 后重跑 review | `$efe`、`$efe-delivery` |
| 3 | worker-plan：`worker_plan_pending` / `worker_plan_needs_input` | 方案门禁通过+已确认但 `worker-plan.json` 缺失；或 `status!=ready`/`solution_gate_satisfied!=true` | 运行 `tools/efe_plan.py --root . --out efe-output --json`；按 `pending_inputs` 补齐需求/业务流程/环境/方案/预检 | 默认不自动开线程/不消耗额度；`ready` 前不派发、不开始实现 | `$efe`、`$efe-swarm` |
| 4 | swarm 派发：`swarm_dispatch_pending` / `swarm_blocked` / `awaiting_swarm_approval` / `awaiting_dispatch_confirmation` | `swarm-dispatch.json` 缺失（且尚无开发/验证产物）；或 `status=blocked`；或 `status=pending_human`；或 `status=ready` 但尚无 worker 报告 | 运行 `tools/efe_swarm.py --root . --out efe-output --harness auto --json` 生成 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`；非 Capy 按 `dispatch_batches` 把单个 brief 交给 fresh agent 或人工串行；单 agent 可按 worker-plan/所有权继续 | **`ready` 后创建 worker 线程/启动并行派发需人类明确确认**（Capy 原生还需 Captain 具备 crew/thread 权限）；不自动开线程/不消耗额度/不伪造 worker | `$efe-swarm`、`$efe-playbooks` |
| 5 | 开发与并行汇合：`parallel_development` / `parallel_convergence` | 部分 worker 报告存在（`workers/<lane>/report.md`）；或全部报告存在但缺 `verification/integration/report.md` | 按 `dispatch_batches`/`run_order` 继续/回收报告，核对必填字段、`changed_files` 在 `owns + report_path`、被测 head、命令退出码与证据路径；integrator 汇合重建同版本跑交叉回归并汇总到 `verification/integration/report.md` 与 O01–O10 | 缺失/失败/未测/partial/`BLOCKED_TOOL` 不得当作完成；不覆盖 worker 原始报告；一个文件一个 owner；实现与测试/审核分离 | `$efe-swarm`、`$efe-playbooks`、`$efe-testing`、`$efe-delivery` |
| 6 | 验证 skill 与 feature map：`verification_setup` | 开发/验证已开始（worker 报告、集成/审核报告或验证产物存在）但缺项目验证 skill（`.agents/skills/verify-<app>/SKILL.md` 等）或行为级 feature map（`features/`、`feature-map.tsv`） | 加载 `$efe-verify` 生成/维护 `verify-<app>`（Launch/Doctor/Drive/Evidence/Cleanup）与 `features/<feature>.md`（四问：存在什么/用户如何到达/如何驱动/哪里容易骗人），并端到端实跑一次 | 不改产品代码让验证变绿；清理不删证据；未实跑只是草稿 | `$efe-verify`、`$efe-playbooks` |
| 7 | 测试证据（UI 对比/视觉复审、流程验证、API-3S、性能）：`verification_evidence_pending` | `fence-profiles.json`（根或 `efe-output/`）选了 `ui_compare`/`flow_verify`/`performance`/`api_latency`，但缺对应证据：`ui-compare/manifest.json`、`flow-verification/plan.json+results.json`（或 `flow-evidence.json`）、`performance/plan.json+result.json`、`api-inventory.csv+api-samples.csv` | 按缺失项补真实证据：同页签/同状态/同弹窗真实截图与布局实测→`ui_compare`（O03）+ 独立视觉复审；真实流程驱动→`flow_verification`（O04）；逐接口原始样本与报告→`api_latency`（O02，适用方案优先 > 人类逐接口授权 > ≤3000ms 兜底，不用均值/P95/重跑抵消超限）；性能预算+原始样本+结果（O02，不发流量、不靠均值掩盖） | 缺测/模拟/`BLOCKED_TOOL` 不得判 PASS；UI 视觉复审与业务流程仍需独立审核/人工；不放宽阈值或改基线让差异通过 | `$efe-testing`、`$efe-verify`、`$efe-api-performance`、`$efe-profiles`、`$efe-review`、`$efe-adversarial`（可选） |
| 8 | 交付 O01–O10：`delivery_outputs_pending` / `delivery_outputs_incomplete` | 缺 `delivery-outputs.json`（按 manifest `profile_roots.delivery` 或根）；或 `report_stage!=acceptance` / `review_status!=approved` / 存在非 `pass`/`not_applicable` 的 O 项（O10 单独走节点 9） | 加载 `$efe-delivery` 生成真实 O01–O10、真实证据与独立 reviewer；`efe-output/delivery-outputs.draft.json` 只是全 `not_run` 草稿；O10 用 `feedback.json` 的 `o10_patch` 回填 | 不得把草稿、模拟、未测或本地 patch 当验收/已提 PR；不伪造 PASS/证据 | `$efe-delivery`、`$efe-testing`、`$efe-review`、`$efe-rsi`、`$efe-feedback` |
| 9 | 上游回馈 O10：`upstream_feedback_pending` / `awaiting_feedback_authorization` / `feedback_blocked` | O01–O09 已 pass/NA 但 O10 非 pass/NA：缺 `efe-output/feedback/feedback.json`；或 `status=sanitized_pending_human/dry_run`；或 `rejected.json`/`submission_blocked`；或 `pr_opened` 未回填 | 运行 `tools/efe_feedback.py --root . --json` / `$efe-feedback` 生成脱敏包（`feedback.md/json`、`pr-body.md`、可选 `patch.diff`、待人工清单）；无通用改动设 `no_upstream_change=true`+rationale；`pr_opened` 时回填 O10 再重跑 delivery | **默认停在待人工；提交公开 PR 前必须人类复核脱敏并授权 `--authorized-submit --human-confirmed`**（无权限走 fork）；不自动 push/开 PR/合并/改 main；拒绝私有路径/内部代号/人员/凭据/原始数据 | `$efe-feedback`、`$efe-delivery` |
| 10 | 质量门：`quality_gate_pending` / `quality_gate_failed` | 缺 `QUALITY_GATE_REPORT.md` 或 `QUALITY_GATE_DECISION.json`（manifest `decision`、根或 `verification/**`）；或 `pass!=true` / `blocker_count>0` / `major_count>0` | 完成 D1–D15 自检、验收合同、三路审查、8 条清单+独立视觉复审，写报告与决策 JSON；运行 `tools/fence_gate.py` 与 `tools/fence_profiles.py --require-acceptance`；修复缺陷/补齐材料后重跑 | 草稿 `efe-output/QUALITY_GATE_*.draft.*` 恒 `pass=false`；退出码 0 只表示材料/必跑项通过，不等于业务验收；未通过不提交人类验收 | `$efe-delivery`、`$efe-review` |
| 11 | 独立审核与 RSI：`independent_review_pending` / `rsi_learning_loop_pending` | 质量门通过但缺 `verification/review/review-report.md`（或 `reports/review-report.md`）；或审核报告存在但缺 `lessons-ledger.tsv` | 独立审核者（非实现者、优先不同模型/底座）加载 `$efe-review` 从零审核最新 head、8 条清单+视觉复审并写缺陷单；加载 `$efe-rsi` 把缺陷/纠正登记 `lessons-ledger.tsv`，按 reflect/ruminate/meditate/correct 固化到最高可强制层（架构→类型/静态/CI→行为测试→文档/规则）并证明检查在旧错误上变红 | 有缺陷打回修复复审，零缺陷才提交人类验收；不另起重复台账；`verified` 须有验证人/证据；不自动升权 | `$efe-review`、`$efe-rsi`、`$efe-delivery`、`$efe-feedback` |
| 12 | 人类验收：`awaiting_human_acceptance` | 交付 O01–O10 验收态、质量门 `pass=true`、报告齐全、独立审核报告存在、`lessons-ledger.tsv` 存在、O10 已处理（pass/not_applicable 或 PR open 已记录） | 汇总报告、门控 JSON、O01–O10、证据索引、已知缺口、模拟/未测/待人工清单提交人类 | **合并、发布、生产写入、凭据/TLS、真实全局变量/范围变更、真实外部对接/设备、临床/财务签认、不可逆动作、信任阶段升级必须人类审批**；PR open ≠ merged；不自动合并/发布/写生产 | `$efe-delivery`、`$efe-review`、`$efe-rsi` |

**单 agent 开发（未使用 swarm）**：`worker-plan.json` 就绪后可按 worker-plan 的 lane/所有权直接开发；检测到 worker 报告、项目验证 skill、feature map 或测试证据等落盘产物后自动进入 `verification_setup` / `verification_evidence_pending` / 后续节点。

**代码变更如何触发**：hooks 不读取源码/git，也不执行目标项目代码；代码变更通过落盘产物体现（worker 报告、验证 skill 与 feature map、UI/流程/API/性能证据、O01–O10、门禁结果等）。下一轮 `sessionStart` 按最新产物自动更新阶段与下一步，`userPrompt` 在当前阶段基础上按自然语言场景追加路由。

**自动 vs 人工总原则**：可逆、离线、可复核的动作（读取/核对产物、preflight、solution-review 草案与审核、worker-plan、swarm 清单/brief 生成、静态检查、修可逆静态问题、写草稿/证据、更新台账/规则、生成脱敏回馈包）可直接推进；真正门禁（方案 `human_approved=true`、创建 worker/并行派发、凭据/真实外部系统/不可逆动作、合并/发布/生产写入、公开 PR 提交授权、信任升级）必须停下等人类确认，**不能为自动触发绕过审批或伪造执行**。

## 3. Capy 原生自动触发（hooks）

`plugin.json`：

```json
"extensions": {
  "ai.capy": {
    "displayName": "EFE · Engineering Fence",
    "hooks": "./hooks/efe-auto-trigger.js"
  }
}
```

`hooks/efe-auto-trigger.js` 遵守 Capy hooks 契约：

- **静态字面量声明**：仅 `sessionStart`、`userPrompt`、`beforeCompact` 三个事件，每个 handler 的 `id`、`description`、`timeoutSeconds: 10` 均为字面量，无 spread；`timeoutSeconds` ≤ 事件上限 60s。
- **导入限制**：入口只 import `@capy/plugin-sdk` 与相对文件 `./efe-auto-trigger-core.js`；纯逻辑 core 只 import `node:fs`、`node:path`，无 npm 依赖、无网络、无 `child_process`、无目标项目代码执行。
- **失败开放（fail-open）**：不设置 `onFailure: "block"`；handler 与 core 均 try/catch，出错/超时/无权限时返回空，不 block 用户消息；从不返回 `block`。
- **行为**：
  - `sessionStart`（每次 run 开始及压缩后 `source=compact`）：检测激活与真实阶段，注入简短上下文：当前阶段、下一步、阶段建议技能、人工门禁提醒、preflight 等提醒；≤1200 字符。
  - `userPrompt`：先做激活与显式请求/闲聊过滤（显式 `$efe`/`/efe`/`$skill` 跳过；`/skill` 仅在消息开头作为命令时跳过，正文中的 `/api/users`、`/login` 等路径不算显式技能；问候/感谢/ok 等跳过；未命中自然语言场景时跳过，由 `sessionStart` 提供状态）。命中时返回“本轮场景 → 优先加载技能 + 当前阶段/下一步/门禁/缺失证据”，≤1100 字符；不 block。
  - `beforeCompact`：返回 ≤600 字符的阶段/下一步保留摘要，使压缩摘要保留 EFE 接续上下文；压缩后 `sessionStart` 会再次注入最新阶段。
- **只读安全**：只检查固定相对路径（标记、`efe-output/` 产物、manifest、delivery、质量门决策、feedback、worker 报告、验证/测试证据等）的 stat 与小型 JSON 中的枚举/布尔/计数；拒绝符号链接路径；不回显文件内容、绝对路径、用户输入、环境变量或凭据；不调用外部 API；不执行目标项目命令。
- **插件版本与配对设备**：v1.6.0 新增 hooks，v1.7.0 更新技能拆分与环境补齐路由；云端机器自动运行；**配对设备需在 Settings → Devices → Plugin hooks 重新批准**（审批绑定整包 SHA-256 摘要，任何文件变更都需重新批准）。未批准或未安装 hooks 时，Capy 仍读取 `.capy/rules/efe-guard.md`（`alwaysApply: true`）与 `AGENTS.md`/`CLAUDE.md` 标记块作为回退。

## 4. 非 Capy 自动接续（可移植常驻规则）

`tools/efe_activate.py --install-rules`（默认激活时自动执行；`efe_run.py --no-rules` 可跳过规则）幂等写入：

| 目标 | 文件 | 机制 | 说明 / 限制 |
| --- | --- | --- | --- |
| Capy（规则回退） | `.capy/rules/efe-guard.md` | Capy 读取 `.capy/rules/*.{md,mdc}`；`alwaysApply: true` 在 thread 启动时注入 | hooks 未批准/不可用时的回退；规则是软指引 |
| Cursor | `.cursor/rules/efe-guard.mdc` | Cursor Project Rules：`description`、`globs`、`alwaysApply: true` | 需安装 EFE 技能（如 `npx skills add pjki100/engineeringfence` 或复制到 Cursor 技能目录）；不保证所有 Cursor 版本读 `AGENTS.md` |
| Claude Code | `CLAUDE.md` 标记块；已有 `AGENTS.md` 时默认创建 `@AGENTS.md` 导入 | Claude Code 读取 `CLAUDE.md`（支持 `@AGENTS.md` 导入；新版本无 `CLAUDE.md` 时也可读 `AGENTS.md`） | 本仓库**不写** `.claude/settings.json` hooks；需安装技能；规则不强制门禁 |
| Codex / 通用 AGENTS.md | `AGENTS.md` 标记块 | Codex、Amp、Devin、Capy 等读取根 `AGENTS.md`（及嵌套） | 需安装技能；规则不强制门禁 |
| 手动/其他 harness | 复制 `templates/efe-guard.md` 标记块 | 任意常驻规则/指令文件 | 手工步骤；不夸大为自动 hook |

- **幂等与不覆盖**：规则文件与 `AGENTS.md`/`CLAUDE.md` 使用 `<!-- efe-guard:start -->` / `<!-- efe-guard:end -->` 标记；重复运行只更新标记块，内容相同不重写（mtime 不变）；保留用户标记外内容；受管路径已存在无标记文件、只有不完整标记或符号链接时拒绝写入（退出码 2，不覆盖）。`all` 目标在仅有 `CLAUDE.md` 时不会新建 `AGENTS.md`（避免遮蔽 Capy 对 `CLAUDE.md` 的读取）；仅有 `AGENTS.md` 时创建只含 `@AGENTS.md` 导入的 `CLAUDE.md`（单真相源）。
- **规则内容**：激活标记/产物、12 节点矩阵、场景路由、自动可逆 vs 人工门禁、不自动合并/发布/写生产、不伪造 PASS、停用方式；自包含，不依赖工具仓相对链接。
- **技能 description 与交叉引用**：17 个 `efe*` 技能 description 均 ≤1024 字符，加入自然语言触发词与“项目已激活时后续无需再次 `$efe`”说明；各技能正文顶部加入已激活自动接续提示并链接本文；`skills/efe/SKILL.md` 提供完整路由与命令；审核与 RSI 已拆分为 `$efe-review` / `$efe-rsi`，环境补齐为 `$efe-env-setup`（缺工具先向用户说明并取得确认后安装、复检，不静默安装）。
- **实际生效边界**：非 Capy harness 没有本仓库原生 hook；只有 harness 真正读取 `AGENTS.md`/`CLAUDE.md`/rules 且已安装/加载 EFE 技能时才会自动接续；技能是流程指引，门禁由脚本退出码、CI 与人工审批执行。不承诺“安装后任何 harness 必然自动调用技能”。

## 5. 自然语言场景路由（userPrompt）

在已激活项目中，`userPrompt` 按以下场景追加路由（最多 2 个场景、最多 4 个技能；显式 `$efe`/`$skill`、闲聊、空消息跳过；不回显用户原文）：

| 用户说法示例 | 场景 | 优先加载技能 |
| --- | --- | --- |
| 继续 / 接着 / 下一步 / 继续做前端 | session pickup / 前端/PC | `$efe-playbooks`、`$efe-profiles`、`$efe-pc-parallel` |
| 修一下这个 bug / 修复 / 报错 / 崩溃 | bug 修复 | `$efe-playbooks`、`$efe-verify` |
| 排查 / 定位 / 根因 / 为什么 / 怎么工作 | 排查/定位 | `$efe-playbooks`、`$efe-how` |
| 重构 / 拆分 / 等价性 | 重构 | `$efe-playbooks`、`$efe-adversarial` |
| 跑测试 / 单测 / 回归 / UI 对比 / 流程验证 / 属性测试 | 测试/验证 | `$efe-testing`、`$efe-verify`、`$efe-adversarial` |
| 验收 / 交付 / 质量门 / O01–O10 | 交付/验收 | `$efe-delivery`、`$efe-testing`、`$efe-review` |
| 审查 / 复审 / 8 条清单 / 视觉复审 / 可用性 / 风险评估 | 审核/验收 | `$efe-review`、`$efe-delivery` |
| RSI / 复盘 / 学习循环 / 纠正固化 / 信任曲线 / 人类优化建议 | RSI/学习循环 | `$efe-rsi`、`$efe-feedback` |
| 环境补齐 / 缺失工具 / 缺工具 / 帮我装好 / preflight | 环境补齐 | `$efe-env-setup`、`$efe-tools` |
| 提交 PR / 提 PR / 合并 / commit / shipping | 提交 PR / 跟进 | `$efe-playbooks`、`$efe-delivery` |
| 前端 / 页面 / 界面 / 组件 / Vue / PC | 前端/PC | `$efe-playbooks`、`$efe-profiles`、`$efe-pc-parallel` |
| 后端 / 接口 / API / Java / SQL / Mapper | 后端/接口 | `$efe-profiles`、`$efe-api-performance`、`$efe-playbooks` |
| 小程序 / uni-app / mp-weixin | 小程序 | `$efe-profiles`、`$efe-miniapp-parallel`、`$efe-verify` |
| 性能 / 延迟 / 3 秒 / API-3S / 压测 / p95 | 接口/性能 | `$efe-api-performance`、`$efe-testing`、`$efe-profiles` |
| 并行 / 派发 / worker / swarm / 分工 | 并行/派发 | `$efe-swarm`、`$efe-playbooks` |
| 验证 skill / feature map / 功能地图 / 四问 | 验证 skill / feature map | `$efe-verify` |
| 技术方案 / 需求 / 方案评审 / 计划 | 方案/计划 | `$efe-delivery`、`$efe-playbooks` |
| 回馈 / 上游 / feedback / O10 / patch | 上游回馈 | `$efe-feedback` |
| 浏览器 / 截图 / computer use / 飞书 / automation | 工具/执行层 | `$efe-tools`、`$efe-verify` |
| profile / fence-profiles / 静态检查 / lint / typecheck | profiles/静态检查 | `$efe-profiles`、`$efe-testing` |

路由只是追加提示；当前阶段与人工门禁由真实产物状态决定（例如方案未确认时即使用户说“修一下这个 bug”，仍会提示先完成 `human_approved=true`，不开始实现）。

## 6. 验证方式（不漏触发 / 不误触发）

- `tests/test_efe_auto_trigger.py`：
  - **阶段覆盖**：为矩阵 1–12 每个节点构造真实产物夹具，断言 `tools/efe_activate.py --status --json` 与 `hooks/efe-auto-trigger-core.js` 返回相同阶段、技能、人工门禁与缺失证据；并断言每个节点上下文包含对应下一步关键词与技能。
  - **不误触发**：普通非 EFE 项目、空项目、仅标记 `active=false`、畸形/外来标记、符号链接、无权限/不存在目录 → 未激活/不抛错/不注入；显式 `$efe`/`$efe-playbooks`/`$skill` 及消息开头的 `/skill`、闲聊“你好/谢谢/ok”、无场景普通消息 → `userPrompt` 不注入；正文含 `/api/users`、`/login` 等路径的普通请求仍正常路由；未命中场景但已激活时 `sessionStart` 仍提供阶段。
  - **不漏触发**：激活项目仅凭现有产物（无标记）也被识别；阶段随产物推进（方案确认→worker-plan→swarm→报告→验证→证据→交付→质量门→审核→RSI→回馈→人类验收）；压缩后 `sessionStart`/`beforeCompact` 仍带阶段。
  - **安全与边界**：上下文不含绝对路径/用户输入/标记内容/凭据；长度受控；hook 入口静态字面量校验（事件、id、timeout、无 spread、无 `onFailure: block`、无 `block` 返回、导入仅允许 SDK/相对/node:*）；实际执行入口 stub 验证 handler 不抛错、不 block、只返回 `{context}` 或 `undefined`。
  - **激活/规则工具**：标记幂等（二次运行字节与 mtime 不变）、冲突不覆盖、路径/符号链接/工具仓拒绝、`--status` 只读、规则安装幂等、保留用户内容、部分标记冲突、`all/agents/claude/capy/cursor` 行为、frontmatter `alwaysApply: true`、模板一致性、`efe_run.py` 写入标记且不改变既有退出码/门禁语义。
  - **描述与文档一致性**：17 个技能 description ≤1024 字符、frontmatter 合法、含自然语言触发词与已激活接续说明；`plugin.json` v1.7.0、hooks 路径存在、描述/关键词含自动接续且保留旧契约关键词；审核/RSI 职责分离、旧合并技能名无残留、`$efe-env-setup` 先确认再安装/复检/失败不伪造契约、preflight 输出提示；README/docs/05/07/08/11 覆盖 Capy/Cursor/Claude Code/Codex/AGENTS.md 机制、限制、人工步骤与不自动合并/发布/写生产边界；相对链接可解析。
- 既有全量 unittest、八个 profile `test_check.py`、`examples/all-profiles` 正式验收正例全部继续运行；不新增外部依赖、不联网、不执行目标项目代码、不改变门禁/退出码/人工审批边界。

## 7. 边界与未完成项

- hooks 与常驻规则是**软约束/上下文注入**，不是强制门禁；真正拦截靠 `fence_gate.py`、`fence_profiles.py`、profile `check.py`、CI 与人工审批；退出码 0 仍不等于业务验收/合并批准。
- Capy hooks 只在已安装插件且设备/组织允许时运行；配对设备升级插件版本后必须重新批准 hooks；未批准时回退到规则文件，自动路由能力取决于规则文件是否被 harness 读取。
- 非 Capy 没有原生 hook：Cursor/Claude Code/Codex/其他 harness 的规则文件注入时机、是否自动加载 skills 由各 harness 决定；不夸大“全自动”。
- 阶段检测只依据固定产物路径与小型 JSON 的枚举字段，不解析任意 markdown/TSV 正文；对自定义输出目录、非标准路径、手写但未落盘到约定位置的产物可能保守地判为较早阶段，此时按 `--status` 提示补齐标准产物即可。
- 不自动合并、不自动发布、不自动写生产/数据库、不自动创建 worker 线程、不自动提交公开 PR、不伪造 PASS/证据/命令输出；所有真正门禁仍需人类审批。
- `$efe-env-setup` 只补齐前置工具环境：安装或修改环境前必须说明安装内容/包管理器/版本管理器/影响范围并取得用户确认（用户明确授权“帮我装好”可视为同意；未确认不得静默安装或改全局环境），优先官方/受信任包管理器与用户级/项目级安装，避免未经批准的 sudo/admin/curl|sh/未知脚本，不打印凭据、不执行目标项目未知脚本；安装后重新运行 preflight 与相关 profile 复检并记录证据，失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，不伪造 PASS，不改变现有门禁/退出码/人工审批边界。
- 审核与 RSI 职责分离：审核是交付验收执行（清单/证据/视觉/缺陷裁决），RSI 是事后学习与固化（台账/信任曲线/规则与原则），输入输出与触发阶段不同，因此拆为两个独立技能；`$efe-review` 只做审核/验收执行、视觉复审、UI 质量清单与注释审计，`$efe-rsi` 只做自循环、学习循环、信任曲线与 `lessons-ledger.tsv` 固化；两者不互相替代，也不替代人工验收。
