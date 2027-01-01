# 07 如何使用这套围栏

> 面向三类读者：团队负责人 / Captain、Worker（实现 / 验证）、审核者 / 独立验证。先读 [`docs/02-trust-curve.md`](./02-trust-curve.md) 判断团队所处阶段，再按角色取用。

## 0. 默认一键用法：`$efe` 自动流水线

新项目先按 [本地脚手架说明](../scaffold/README.md) 在工具仓执行 `python tools/efe_init.py --root ../my-app`，只读固定的两个 ZIP，目标必须在工具仓外。清理敏感配置后准备需求或已有方案，`--root` 指向 `../my-app`。实施前按范围阅读 [PC](standards/pc.md)、[Java](standards/backend.md)、[数据库](standards/database.md)、[小程序](standards/miniapp.md) 四份规范。已有项目直接识别，不重建。初始化不是方案签认，也不自动安装或运行应用。

安装插件（Capy 安装后输入 `$efe`；或 `npx skills add pjki100/engineeringfence`）后，直接调用 `$efe` 即按默认模式自动执行完整流程，无需额外参数。用户只需准备需求/业务流程/环境（以及可选的人类技术方案）；worker 分工调度方案由 `$efe` 自动生成。

0. **工具前置检查（preflight）**：先运行 `tools/efe_preflight.py`，输出 `efe-output/preflight.md`（表格）与 `preflight.json`：逐项列出工具/类别/必要性（必需/按栈需要/可选/平台确认）/检测方式/状态（可用/不可用/未检测到/可选或平台限制/需平台/人工确认）/版本/说明/缺失时影响/安装或替代建议。在 `efe-summary.md` 与控制台提醒缺失工具；必需或按栈需要工具缺失时明确 `BLOCKED_TOOL`/降级说明与回退建议（工具缺失不是业务失败，不伪造 PASS），继续可执行的离线步骤。**需要补齐环境时加载 `$efe-env-setup`**：读取 `preflight.md/json` 列出缺失/不可用/待人工确认工具、必要性与影响；先向用户说明将安装什么、用什么包管理器/版本管理器、影响范围并取得确认（用户明确授权“帮我装好”可视为同意；未确认不得静默安装或改全局环境），优先官方/受信任包管理器与用户级/项目级安装，安装后重新运行 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，不伪造 PASS。
0.5 **激活与后续自动接续（无需再次输入 `$efe`）**：`tools/efe_run.py` 首次运行自动写 `efe-output/efe-active.json`（幂等、无凭据/敏感数据）并安装常驻规则；单独运行子脚本时执行 `python3 tools/efe_activate.py --root <项目根> --install-rules --json`。后续请求按真实产物状态自动接续生命周期节点与技能（详见 §0.2 与 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md)），可逆步骤自动推进，方案确认/创建 worker/合并发布/生产写入等必须停下等人工；不得跳过门禁或伪造 PASS。
1. **技术方案审核 / 自动草案（solution-review 门禁）**：
   - 项目已有或用户提供 `technical-solution.md` / `solution/` / `efe-input.json` 指定方案：直接读取并按清单审核，**不重写人类方案**。
   - 只有需求（`requirements.md`、`business-flows.md`、`environment.md`、`efe-input.json`）而没有技术方案：自动起草 `efe-output/technical-solution.draft.md`（明确标记“AI 草案，需人类审核”，包含范围/非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境要求、迁移/回滚、人工审批点、待确认问题），不得把草案当已批准。
   - 运行 `tools/efe_solution_review.py` 输出 `efe-output/solution-review.md` + `solution-review.json`（结论：通过/不通过/待补）；清单：范围、非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境要求、迁移/回滚、人工审批点；并检查与现有代码/约束冲突（profiles 覆盖、绕过门禁/人工审批/自动合并等）。
   - 缺方案、方案不完整、与现有代码/约束冲突、未通过门禁或未获得人类确认（`human_approved=true`）时停在 `BLOCKED`/待人工，不生成 worker-plan、不开始开发；门禁通过且 `human_approved=true` 后才继续。
2. **自动生成 worker 分工调度方案**：技术方案门禁通过并人工确认后运行 `tools/efe_plan.py`，自动产出 `efe-output/worker-plan.md` + `worker-plan.json`：按实际栈裁剪 lane/worker 角色（backend、pc、miniapp、performance/API、测试验证、集成、独立审核）、负责范围与文件所有权（一个文件一个 owner、实现与审核分离）、依赖与可并行波次、分支/worktree 建议、必须运行的 gate/profile/证据、汇合交叉回归 owner、人工审批点、风险与未确定项、建议并行上限。默认不自动批量开线程/不消耗额度；仅当具备 Capy crew/thread 权限且用户明确确认后，才可按方案创建 worker。
2.5 **`/swarm` 自动分工调度（`$efe-swarm`，harness-neutral）**：门禁通过且 `human_approved=true`、`worker-plan.json` 就绪后，运行 `tools/efe_swarm.py` 产出 `efe-output/swarm-dispatch.md/json` 与每个 worker 的自包含 brief `efe-output/swarm-workers/<lane>.md`（目标、独占文件范围、禁止修改项、验收命令、必须证据、报告路径、依赖/波次、停止条件、人工审批边界、并行上限）。缺任一条件停在 `pending_human`/`BLOCKED`，不生成 worker brief、不写出 brief 文件；默认只产出调度清单与 brief，不调用平台 API、不自动启动外部 CLI/agent、不自动创建线程/不消耗额度。执行模式三选一并始终输出：Capy 原生 / 通用 agent harness（Cursor、Claude Code、Codex 等）/ 人工或单 agent 串行（如实标注）。
3. 识别项目根、技术栈与适用 profiles（八项：`backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`）。
4. 生成或校验 `fence-profiles.json`（已有则校验、不覆盖；没有则生成到 `efe-output/fence-profiles.json` 待复核）。
5. 运行可用检查（静态/行为/API-3S/performance/ui_compare/flow_verify/delivery 与材料门）；确定性部分可用：

   ```bash
   python3 tools/efe_activate.py --root <项目根> [--status] [--install-rules] [--no-rules] [--targets all|capy,cursor,agents,claude] [--json]
python3 tools/efe_preflight.py --root <项目根> --out efe-output [--stack backend,pc] [--json]
   python3 tools/efe_solution_review.py --root <项目根> --out efe-output [--human-approved --approved-by <确认人>] [--json]
   python3 tools/efe_plan.py --root <项目根> --out efe-output [--json]
   python3 tools/efe_swarm.py --root <项目根> --out efe-output [--harness auto|capy|generic|manual] [--no-worker-briefs] [--json]
   python3 tools/efe_run.py --root <项目根> --out efe-output [--human-approved --approved-by <确认人>] [--require-acceptance] [--json]
   # O10 上游回馈（按需）：脱敏包与待人工清单；默认不 push/开 PR/合并/改 main
   python3 tools/efe_feedback.py --root <项目根> --json
   ```

6. 生成 O01–O10 交付输出与证据索引、质量门报告/决策草稿（恒 `pass=false`）与 `pending-human.md`；O10 上游回馈可用 `$efe-feedback` / `tools/efe_feedback.py` 生成脱敏回馈包（`feedback.md`、`feedback.json`、可选 patch 与待人工清单，默认停在待人工，只有人类确认并授权才发公开 PR，见 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) §4.3）。
7. 在授权范围内运行项目已有、可安全只读/本地的测试命令（typecheck/lint/单测/build/浏览器回归等）；`efe_run.py` 本身**不执行目标项目命令**。
8. 对可逆静态问题自动修复并重跑；遇到失败/缺测/缺证/缺方案/未人工确认/缺失关键工具/凭据/真实外部系统/不可逆动作/合并发布时停在 `BLOCKED`，输出明确原因、已尝试步骤与需要人做什么。
9. 汇总输出物到 `efe-output/`：`efe-active.json`（激活标记）、`preflight.md/json`、`solution-review.md/json`、按需 `technical-solution.draft.md`、门禁通过后 `worker-plan.md/json`、`swarm-dispatch.md/json`（worker 调度清单；默认不自动开线程）、`swarm-workers/<lane>.md`（就绪后每个 worker 的自包含 brief；`--no-worker-briefs` 可跳过）、`efe-summary.md`、`efe-results.json`、`profiles/<name>.json`、`delivery-outputs.draft.json`、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`、`pending-human.md`。

边界：自动完成 ≠ 自动审批；不得伪造 `pass`，不得自动合并/发布/改生产/写库/绕过人类签认；最终输出分列已通过、失败、未测、模拟、待人工；`production_acceptance` 固定 `not_determined`；AI 草案不得当已批准；未通过 solution-review 门禁或未 `human_approved` 不生成 worker-plan、不开始实现；工具缺失记 `BLOCKED_TOOL`/降级，不是业务失败；补装须经 `$efe-env-setup` 先取得用户确认并复检，不静默安装/不改全局环境；worker-plan 默认不自动开线程/不消耗额度；swarm 调度默认只产出 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`，不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度；Capy 原生创建 worker 需用户明确确认与 Captain 权限；非 Capy 用通用 agent harness 或人工串行、不依赖 Capy 工具、如实标注串行；不自动合并/发布/写生产。手动步骤见 §4 与 §5。

## 0.1 门禁通过后的 `/swarm` 自动分工调度（`$efe-swarm`，harness-neutral）

- 调用：`$efe-swarm`，或 `python3 tools/efe_swarm.py --root <项目根> --out efe-output [--harness auto|capy|generic|manual] [--no-worker-briefs] --json`。
- 严格门禁：`solution-review.json` 通过（`gate_status=pass`）且 `human_approved=true`（确认未过期/方案哈希一致），并且 `worker-plan.json` 已生成（`status=ready`、`solution_gate_satisfied=true`、结构合法）。缺任一条件输出 `pending_human`/`blocked`（退出码 `1`），不生成 worker brief、不写出 `swarm-workers/*.md`；不自动生成/批准方案。
- 三种执行模式（输出 JSON `portable.modes` 与 Markdown 始终列出）：
  1. **Capy 原生**（`capy_native`）：Captain 具备 Capy crew/thread 权限且用户明确确认后，按波次/批次用 `tools.thread.create` 创建 worker、用 `tools.message.agent` 派发 `worker.brief`；用 `wait`/`subscribe`/`tools.thread.get` 回收。
  2. **通用 agent harness**（`generic_harness`）：把单个 `efe-output/swarm-workers/<lane>.md` 交给 Cursor / Claude Code / Codex / 其他 harness 的 fresh agent/会话/任务；worker 按 `report_path` 写报告与证据即可回收，不依赖 Capy 工具。
  3. **人工/单 agent 串行**（`manual_serial`）：无并行能力时按同一 `dispatch_batches` 与 `workers[].run_order` 一次执行一个 brief，并如实标注“串行执行（无并行）”，不得声称多个 worker 或并行运行。
- 选择策略：`--harness auto|capy|generic|manual` 显式选择优先；`EFE_HARNESS` 可显式选择；`auto` 只按环境变量名提示（Capy / Claude Code / Cursor / Codex）推荐模式，不确认权限、不创建 worker；无 Capy 权限绝不声称已创建线程/worker，也不依赖 Capy 专属工具名继续。`--no-worker-briefs` 跳过写出 brief；`--no-write` 不写任何文件。
- 可移植 worker brief：`efe-output/swarm-workers/<lane>.md` 自包含目标与范围、独占文件范围、禁止修改项、依赖/波次/批次/顺序、验收命令、必须证据、`report_path`、报告字段与状态、停止条件、人工审批边界、硬边界；`swarm-dispatch.json` 记录 `brief_path`/`brief_sha256`/`brief_written`、`dispatch_batch`/`run_order` 与 `portable.runbook`。
- 非 Capy 运行手册：按 `dispatch_batches` 顺序推进，同批同时运行不超过 `parallelism.max_active_workers`；超过上限的 lane 拆批排队，等任一 active worker 完成并核对报告释放槽位后补位；回收时核对报告必填字段、`changed_files` 是否在 `owns` + `report_path` 内、命令/退出码/证据路径/被测 head，失败/未测/partial/BLOCKED_TOOL/证据不足不得当作完成或 PASS；无并行能力时同顺序串行并如实标注；同一 lane 最多重试 2 次，仍失败 `BLOCKED` 上报人类；实现/测试/审核分离、共享文件单写端、汇合交叉回归与独立审核全部保留。
- 编排：`dev`（实现）、`test`（独立测试，不改实现文件）、`review`（独立审核，不审自己实现）、`integration`（汇合/单写端/交叉回归）；测试必须依赖开发、审核依赖汇合、汇合依赖全部开发/测试；一个文件一个 owner；超过并行上限的 lane 拆批排队；同一 lane 最多重试 2 次，仍失败 `BLOCKED` 上报人类。
- 证据汇总：dev/test 写 `workers/<lane>/report.md`；集成写 `verification/integration/report.md`；审核写 `verification/review/review-report.md`；integrator 汇合重建同一版本跑交叉回归并汇总 O01–O10；审核零缺陷后提交人类验收。
- 边界：工具离线只读、不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度、不执行目标项目代码、不打印凭据；普通环境/非 Capy 不得伪造 worker/结果；不自动合并、不自动发布、不自动写生产/写库；人类负责方案确认、派发确认、合并与发布审批。

## 0.2 已激活项目的生命周期自动触发与后续接续（无需再次 `$efe`）

用户第一次用 `$efe` 开始开发后，后续可能只说“继续做前端”“修一下这个 bug”“跑测试/验收/审查/提交 PR/重构”。EFE 按**激活信号 + 真实产物阶段检测**自动接续整个生命周期的节点，而不是只做单一 `$efe` 关键词路由；只在已激活的 EFE 项目生效，不干扰非 EFE 项目或一次性闲聊。完整 12 节点矩阵见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md)。

### 0.2.1 激活与状态查看

```bash
# 首次 $efe 运行 tools/efe_run.py 会自动执行；也可手动显式运行（幂等）
python3 tools/efe_activate.py --root <项目根> --json                 # 写 efe-output/efe-active.json + 安装常驻规则
python3 tools/efe_activate.py --root <项目根> --no-rules --json      # 只写激活标记
python3 tools/efe_activate.py --root <项目根> --status --json        # 只读：当前阶段/下一步/缺失证据/人工门禁
```

- 激活标记：`efe-output/efe-active.json`（`kind=efe-activation`、`active=true`；不含凭据/绝对路径/业务数据；把 `active` 设为 `false` 停用 Capy hooks 与 `--status` 检测；非 Capy 规则需同时移除受管规则/标记块，或保留规则内 `active=false` 忽略条款）。
- 复用现有产物检测：`efe-output/`、`fence-profiles.json`、`efe-input.json`、`solution-approval.json`；无标记/无产物的普通项目不激活。
- 幂等与不覆盖：已存在有效标记不重写；受管路径已有无标记文件、畸形标记、不完整标记或符号链接时拒绝覆盖（退出码 2），保留用户内容；只写项目内固定安全路径，拒绝 `..`/绝对路径/盘符/符号链接逃逸与工具仓根目录。

### 0.2.2 Capy 原生自动触发（插件 hooks）

- `plugin.json` 的 `extensions["ai.capy"].hooks` 指向 `hooks/efe-auto-trigger.js`；静态字面量声明 `sessionStart`、`userPrompt`、`beforeCompact`（`timeoutSeconds=10`，默认 fail-open，不 block 用户）。入口只 import `@capy/plugin-sdk` 与相对模块 `./efe-auto-trigger-core.js`；core 只 import `node:fs`、`node:path`。
- `sessionStart`（每次 run 开始及压缩后）：按真实 `efe-output/` 状态注入当前阶段、下一步、阶段技能与人工门禁；`userPrompt`：按自然语言场景追加路由（显式 `$efe`/`$skill`、闲聊与未命中场景跳过，避免重复）；`beforeCompact`：保留阶段/下一步摘要。
- 只读固定产物（只取枚举/布尔/计数）、拒绝符号链接路径、不回显文件内容/绝对路径/用户输入/凭据、不联网、不执行目标项目代码；输出长度受控（session ≤1200、prompt ≤1100、compact ≤600 字符）。
- **配对设备需重新批准**：插件 v1.7.0 更新 hooks/技能路由，审批绑定整包 SHA-256 摘要；在 Settings → Devices → Plugin hooks 重新批准后才会在设备上运行，云机器自动运行。未批准时 `.capy/rules/efe-guard.md` / `AGENTS.md` / `CLAUDE.md` 规则可作为回退。

### 0.2.3 非 Capy 自动接续（Cursor / Claude Code / Codex / 通用 AGENTS.md）

```bash
# 默认 all = capy,cursor,agents,claude；也可只选部分
python3 tools/efe_activate.py --root <项目根> --install-rules --targets all --json
python3 tools/efe_activate.py --root <项目根> --install-rules --targets cursor,agents --json
```

| Harness | 实际生效机制 | 安装文件 | 人工步骤 / 限制 |
| --- | --- | --- | --- |
| Capy | 原生 hooks；规则回退读 `AGENTS.md`（fallback `CLAUDE.md`）、`.capy/rules/*.md`、`.cursor/rules/*.mdc`（`alwaysApply: true`） | `.capy/rules/efe-guard.md`、`AGENTS.md`/`CLAUDE.md` 标记块 | 安装插件并批准 hooks；规则是软指引，不强制门禁 |
| Cursor | `.cursor/rules/efe-guard.mdc`（`alwaysApply: true`）；部分版本也读 `AGENTS.md` | `.cursor/rules/efe-guard.mdc`、`AGENTS.md` | 用 `npx skills add pjki100/engineeringfence` 或技能目录安装 EFE 技能；规则不强制门禁 |
| Claude Code | `CLAUDE.md` 标记块；已有 `AGENTS.md` 时默认创建 `@AGENTS.md` 导入（单真相源） | `CLAUDE.md`（+ `AGENTS.md`） | 本仓库不写 `.claude/settings.json` hooks；需安装技能；规则不强制门禁 |
| Codex / 通用 | 根 `AGENTS.md` 标记块 | `AGENTS.md` | 需安装技能；规则不强制门禁 |
| 手动 / 其他 | 复制 [`templates/efe-guard.md`](../templates/efe-guard.md) 标记块到任意常驻规则文件 | 任意规则文件 | 手工维护；不夸大为自动 hook |

- 规则写入带 `<!-- efe-guard:start -->` / `<!-- efe-guard:end -->` 标记；重复运行只更新标记块，内容相同不重写（mtime 不变），保留用户标记外内容；`all` 在仅有 `CLAUDE.md` 时不新建 `AGENTS.md`（避免遮蔽 Capy 对 `CLAUDE.md` 的读取）。
- 技能 description 已加入自然语言触发词（继续做前端、修一下这个 bug、排查、重构、跑测试、验收、审查、提交 PR、小程序、后端接口、性能等）与“已激活项目后续无需再次 `$efe`”说明，全部 ≤1024 字符；实际是否自动加载技能取决于 harness 是否支持 skills 且已安装本插件技能。
- **不夸大**：非 Capy harness 没有本仓库原生 hook；只有 harness 真正读取 `AGENTS.md`/`CLAUDE.md`/rules 且已加载 EFE 技能时才会自动接续；门禁仍由脚本退出码、CI 与人工审批执行。

### 0.2.4 自动可做 vs 必须停下等人工

- **可直接推进（可逆、离线、可复核）**：读取/核对产物、preflight、solution-review 审核与 AI 草案、worker-plan、swarm 清单/brief 生成、静态检查、修可逆静态问题、写草稿/证据、更新台账/规则、生成脱敏回馈包（不提交）；读取 preflight 并生成补齐计划/向用户询问（**安装前必须取得用户确认**）。
- **必须停下等人类**：技术方案 `human_approved=true` 确认；创建 worker 线程/并行派发确认；缺失工具安装/修改环境前的确认（系统级/管理员/sudo/全局配置需再次确认）；凭据/TLS、真实外部系统/设备、不可逆动作；合并/发布/生产写入/写库；公开 PR 提交授权；信任阶段升级。
- **边界**：不自动合并、不自动发布、不自动写生产、不自动创建 worker、不自动提交公开 PR、不伪造 PASS/证据/命令输出；规则与 hooks 是软约束，不替代 `fence_gate.py`/`fence_profiles.py`/profile 检查/CI/人工审批。


## 1. 给团队负责人 / Captain

### 1.1 你的职责

- 定范围、定验收合同、定并行规模与信任阶段。
- 派发 worker（带 S0–S8 要求、验收合同、`feature_id`、允许路径、只读输入、禁止项、模型路由）。
- 加载 `$efe-review` 按 8 条清单 + 独立视觉复审全量审核交付物；有缺陷打回，零缺陷才提交人类验收；缺陷与纠正交给 `$efe-rsi` 固化。
- 决定是否升级 / 降级信任阶梯；维护机制评审节奏。
- 不代替实现者补证据、不修改验证结论；只做审核、打回、升级。

### 1.2 每波开始前

1. 确认基线 head、`ownership.tsv` 与文件所有权；公共文件由协调者独占；被测 head 与报告提交分离。
2. 确认本波范围、`feature-map.tsv` 覆盖、验收合同模板（含目标+信号源+阈值+频率、非目标与必要边界）。
3. 确认当前信任阶段与并行上限：Stage 1–2 起步 2–3 个 worker；Stage 3 才可扩到 4–8；Stage 4 / 5 需人类批准。
4. 确认硬约束检查（HC 清单，若项目定义）与 `tools/fence_gate.py` 可运行、基线全绿；项目声明必跑 profile 时确认 `fence-profiles.json` 与 `tools/fence_profiles.py` 可运行。
5. 确认园丁已指定，`lessons-ledger.tsv` 已初始化。

### 1.3 每波进行中

- 收到 worker 交付后，先跑/复核 `python3 tools/fence_gate.py --root . --decision <path>`（只看材料）；项目声明必跑 profile 时正式验收再跑 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <path> --json`；退出码非 0 直接打回；退出码 0 只表示材料/必跑项通过，仍按 8 条清单全量审核报告与证据。
- 不信任 owner 摘要；抽查原始截图 / JSON / 回读 / 构建日志。
- 有缺陷时写缺陷清单（`defect_id`、卡片 / 用例、清单项、级别、问题、期望、实际、所需证据、负责人、状态），打回协调者 / owner。
- 需要人类决策的事项按 [`docs/03-three-gates.md`](./03-three-gates.md) 第 4.5 节升级，写清已尝试 / 缺什么 / 需要人做什么。
- 发现同一问题重复出现（ping-pong）时，升级复核方案与 owner 能力，不无限循环。

### 1.4 每波收尾

1. 主持机制评审：重复缺陷？缺失检查？需要新 worker / skill / 模板 / 自动化？
2. 检查 `lessons-ledger.tsv` 闭环情况与固化落点。
3. 加载 `$efe-rsi` 评估信任阶梯是否升级 / 降级（不自动升权），并记录人类确认。
4. 更新围栏文档、模板、检查命令，下一波生效。

### 1.5 审核清单速查

| # | 清单项 | 一句话 |
| --- | --- | --- |
| 1 | 证据匹配 | 同页签 / 同状态 / 同弹窗的真实旧端 + 新端截图；缺证据标未取证，不判一致 |
| 2 | 正常业务流 | 截图无异常弹窗；旧端异常已排查 / 上报 |
| 3 | 布局 | 位置 / 对齐 / 列序 / 面板位置一致或有签认；基于实测数据，不只看元素存在 |
| 4 | 时效 | 与最新 head / 决定同步；摘要数字与正文逐卡一致 |
| 5 | 编号 | case ID 唯一；模拟卡用独立 `SIM-xx` |
| 6 | 判定 / 声称 | 每个「一致 / 通过」有证据；模拟通过标 `PASS（模拟）` |
| 7 | 覆盖 | 范围内功能可追溯到 `feature_id`；DELETE / 模拟 / 需人工分列 |
| 8 | 脱敏 | 无敏感数据、凭据、私有网络地址；截图已脱敏 |

## 2. 给 Worker（实现 / 验证）

### 2.1 开工前（S0–S8）

1. 读约束文档、代码规范、UI / 功能规范、并行围栏、信任曲线；查 `feature-map.tsv` 中本任务的 `feature_id` / `case_id`。
2. 在开工消息贴 S0–S8 快照（模板见 [`docs/03-three-gates.md`](./03-three-gates.md) 第 1 节）。
3. 写验收合同（[`templates/acceptance-contract.md`](../templates/acceptance-contract.md)）；无合同不开工。
4. 确认依赖、成本、红线冲突、上下游；有冲突先改方案或上报。

### 2.2 实现中

- 按任务类型选 `$efe-playbooks`（feature / bug-fix / investigation / refactor / perf / visual parity 等）；先复述目标与最小改动、写清可检查完成谓词、记录决策日志（`templates/decision-log.tsv`）；两个以上共享前提的修复失败时先质疑前提（attack-the-premise）；原则见 [`docs/10-engineering-principles.md`](./10-engineering-principles.md)。
- 复杂子系统先理解再改：用 `$efe-how` 做解释/架构批判/blast radius（安全事实需运行证明，未证明写 `unproven`）；只读结论不能替代验收。
- 真实驱动与取证用项目验证 skill + 行为级 feature map（`$efe-verify`，`templates/verify-*.md`）；需要属性/随机探索或独立对抗审查时用 `$efe-adversarial`（Bombadil/Hegel 可选，不设强制依赖）。
- 按小单元实现，每个单元以可验证状态结束；一次只做一件事。
- 只改自己 lane 所有权内的文件（`ownership.tsv` 唯一 owner）；公共文件向协调者提变更请求；改动文件由 `fence_gate.py` 对照 `ownership.tsv` 与真实 diff 校验。
- 写动作：确认写集 / 事务边界 / 单写端 / 写后回读 / 审计日志；后端严格 MVC、手写/自定义 SQL 只在 Mapper XML，单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery），禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；新业务表八字段（含 `del_flag`/`tenant_id NOT NULL`）；逻辑删除默认、物理 DELETE 仅限白名单；禁止应用/ Mapper XML 中 DDL（迁移放 `script/sql` 评审）。
- 模拟集成必须显式标记：配置开关默认模拟、API `simulated: true`、UI 标识、报告 SIM 清单 + 真实对接条件。
- 不伪造成功：HTTP 200 / 按钮点击 / 截图相似 / 接口 `success` 不等于业务成功；必须核对真实业务状态、写集 / 回读、外发回执。
- 发现更优解 / 根因 / 风险写进决策日志；不隐藏。

### 2.3 交付前（D1–D15 + 质量门）

1. 逐条自检 D1–D15，写入 `QUALITY_GATE_REPORT.md`；结论列用 `通过 / 不通过`，证据列写实际核对内容。
2. 跑交付质量门：验收合同（含目标+信号源+阈值+频率、非目标与必要边界）→ 交付物清单（RUN / RESULT / VISUAL / DOC / MODEL / PACKAGE）→ 三路审查 → 问题分级 → 修复-复审 → 门控结论。
3. 先提交被测代码得到被测 head；再产出并提交 `QUALITY_GATE_REPORT.md` + `QUALITY_GATE_DECISION.json` + `decision-log.tsv` + `handoff.md` + 证据，引用被测 head（不要填报告提交自身 SHA）。
4. 跑 D11 语言后门扫描、硬约束检查（若项目定义）与 `python3 tools/fence_gate.py --root . --decision <path>`；项目声明必跑 profile 时正式验收再跑 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <path> --json`；退出码非 0 先修复；退出码 0 只表示材料/必跑项通过，不等于业务验收。
5. 按 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) 完成 O01–O10 交付输出索引（`delivery-outputs.json` + 项目内证据）：O01 可运行模块、O02 接口测试报告（适用性能方案优先/3s 兜底）、O03 UI 对比、O04 流程验证、O05 可用性、O06 风险、O07 模型信任曲线、O08 RSI 建议、O09 需人类优化建议、O10 上游回馈 patch/PR；未测/模拟/不适用（说明理由）/失败/通过分列，不能漏项、空模板或自填 pass。正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`；预检 `acceptance_satisfied=false`、未要求的 `*_satisfied=false`。
6. 任一 BLOCKER、acceptance 下 MAJOR>0、handoff 下 MAJOR>2 或缺授权/owner+修复计划、必需项被阻断或 N/A → `pass=false`，不得提交人类验收。
7. 每个缺陷 / 重复纠正登记到 `lessons-ledger.tsv` 并选择固化落点；`verified` 须有验证人/证据且落 ①/②；报告 §7.1 给可复用 verify 正常+故意失败样例。

### 2.4 交接

使用 [`templates/worker-handoff.md`](../templates/worker-handoff.md)，写清：lane / slice / owner、基线 head / 被测 head / 分支、改动文件（`git diff --name-only --no-renames <baseline>..<被测 head>`）、验证证据、feature / case 映射、未完成项、阻塞 / 需人工、纠正固化、下游动作、决策日志路径。

## 3. 给审核者 / 独立验证

### 3.1 审核前

- 确认自己不是实现者（实现与审核分离）；优先使用不同模型 / 底座。
- 确认审核对象对应最新被测 head；旧 head 证据不算；先跑 `fence_gate.py` 核对材料自洽；项目声明必跑 profile 时再跑 `fence_profiles.py` 核对必跑项。
- 准备 8 条清单、门控产物、硬约束检查输出、feature map、`ownership.tsv`、`lessons-ledger.tsv`。

### 3.2 审核中

1. **全量审核**：读报告（MD + HTML）与证据目录，逐卡核对 8 条清单 + 门控产物 + 红线；不信任 owner 摘要。
2. **视觉复审**：对照截图与布局 JSON 检查布局、遮挡、截断、列序、面板位置、脱敏、可读性；输出缺陷单。
3. **写缺陷清单**：每个失败项写 `defect_id`、卡片 / 用例、清单项、级别、是否必需、位置 / 复现条件、问题、期望、实际、所需证据、修复计划、负责人、状态；复核意见写清位置与复现条件，重复问题回到对应检查项并登记固化。
4. **打回**：发给报告 owner / 协调者；不得只口头描述、不得省略所需证据。
5. **复审从零开始**：重新读报告与证据，核对修复项 + 回归 + 最新 head + 摘要数字；不沿用上一轮结论。
6. **缺陷关闭需验证**：open → fixed → verified → closed；未验证不得关闭。
7. **升级**：同一区域 / 同一问题第 2 次打回即升级负责人 / 协调者；需要人类决策的事项按升级条件上报。

### 3.3 审核后

- 保留审核轮次记录（轮次、时间、审核者、head、结论、缺陷清单）。
- 零缺陷后提交人类验收：报告链接、已知缺口、模拟清单、需人工清单、门控 JSON、eval 记录（如适用）。
- 推动缺陷 / 重复纠正进入 `lessons-ledger.tsv` 并固化。

## 4. 新项目 7 步接入

### 第 1 步：建团队规则与目录

- 建 `AGENTS.md`（负责人常驻规则）、`CREW.md`（所有线程共用规则）、`skills/`、门闸文档目录、`reference/`、`reports/`。
- 建 `ownership.tsv`（路径模式 → 唯一 owner，公共文件归协调者）；约定一个真相源：规则、模板、feature map、台账各保留一处，避免多副本漂移。

### 第 2 步：复制门闸文档与模板

- 把本仓库 `docs/` 作为门闸文档起点，按项目术语改写。
- 复制 `templates/` 模板到项目（含新增的 `verify-skill.md`、`verify-feature.md`、`verify-features-index.md`）；初始化 `feature-map.tsv`、`ownership.tsv` 与 `lessons-ledger.tsv`。
- 复制 `tools/fence_gate.py`（以及可选的 `tests/test_fence_gate.py`）到项目；需要项目规范 / 性能等必跑项时，按 [`docs/08-profile-entry.md`](./08-profile-entry.md) 配置 `fence-profiles.json` 与可信 `profiles/<name>/`（含 `check.py`、`test_check.py`、`README.md`），并复制 `tools/fence_profiles.py` 与 `tests/test_fence_profiles.py`；复制 `fence-diagram.html` 作为团队全景图（6 页签，含规范与门禁入口；可按项目改名）。

### 第 3 步：配硬约束 CI

- 按 [`docs/01-constraint-layers.md`](./01-constraint-layers.md) 的 HC 清单，替换成项目技术栈的命令。
- 先在现有代码上跑通并记录基线，再接入 CI 必红。
- 至少覆盖：构建、单测、严格 MVC 与手写/自定义 SQL 仅在 Mapper XML（单表使用脚手架 MyBatis-Plus 封装）、新业务表八字段（含 `del_flag`/`tenant_id NOT NULL`）、禁止 Mapper XML DDL、敏感信息扫描、文件所有权、门控 JSON 一致性（`python3 tools/fence_gate.py --root . --decision <path>`）、链接 / JSON / TSV 有效性、D11 语言后门扫描。
- `fence_gate.py` 退出码：`0` 材料自洽且声明 `pass=true`（仅可进入人工审核）；`1` 门禁拒绝；`2` 输入 / 用法 / 路径越界；`3` 声明 `pass=false` 且材料自洽。

### 第 4 步：配验证 CLI 契约 + feature map

- 按 [`templates/verification-cli-contract.md`](../templates/verification-cli-contract.md) 定义 `build / test / check / run / shot / layout / viewport / assert / report` 命令、输入、输出、退出码与证据路径。
- 用 `$efe-verify` 生成项目本地验证 skill（Launch / Doctor / Drive / Evidence / Cleanup / Helpers，模板 [`templates/verify-skill.md`](../templates/verify-skill.md)）与行为级 feature map（每个功能一个文件，固定四问：存在什么 / 用户如何到达 / 如何驱动 / 哪里容易骗人；索引与 sweep 顺序见 [`templates/verify-features-index.md`](../templates/verify-features-index.md)，功能文件见 [`templates/verify-feature.md`](../templates/verify-feature.md)）；生成后必须端到端实跑一次（launch → doctor → drive 1 个功能 → 取证 → cleanup → 证据仍在），清理不删证据，不修改产品代码来让验证变绿。
- 把现有一次性脚本收敛到 CLI；CLI 自身也要有 eval（正例 / 负例 / 工具阻塞 / 硬约束红 / 零断言 / 脱敏）；每个可复用 verify 步骤同时给正常样例与故意失败样例，记录实际运行 / 观察 / 失败输出。
- 用 `feature-map.tsv` 登记范围内功能、入口、源码、证据、用例、owner；新增功能先登记再写用例 / 代码 / 证据；行为级 `features/*.md` 与 TSV 同步维护（新增/修改功能与 UI 变更同一 PR 更新，或走 `$efe-verify` 维护通道：源码只读核对 + 单实例 live pass + clean/changed/blocked 结论）。
- 证据对接：`flow_verification/plan.json` + `results.json` 交给 `flow_verify`（O04）；同状态截图交给 `ui_compare`（O03）；UI 复审按 `skills/efe-review/references/ui-quality-checklist.md` 检查。
- 项目规范 / 性能 / 接口性能 / 交付输出清单等必跑项统一走 `tools/fence_profiles.py`：项目在 `fence-profiles.json` 显式声明适用清单，固定白名单 `profiles/{backend,pc,miniapp,performance,api_latency,delivery,ui_compare,flow_verify}/`，每个目录含 `check.py`、`test_check.py`、`README.md`；只读离线，不执行目标项目命令或脚本，工具仓与被扫根分离；多模块项目可用可选 `profile_roots` 为各 profile 指定 `--root` 内相对子目录（默认 `.`）；选中后缺包 / 未跑 / 空扫 / 失败 / 不适用 / 异常 / 声明与结果矛盾均非零；`performance` 是预算 + 结果，不是发流量，`baseline_established` 仅建立基线、不是验收；项目硬门要求验收时在 manifest 设 `require_acceptance: true`，只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`（明确 acceptance 预算 + 达标结果），且必须同时选择并通过 `delivery`（O01–O10），选择 `backend` 时还必须同时选择并通过 `api_latency`（API-3S）；`require_acceptance=false` 时 `backend` 仅代码静态预检，统一入口警告“非接口验收”。`api_latency` 按适用性能方案优先、3s 兜底、逐接口人类授权与中文报告；`delivery` 核对 O01–O10 状态分列、证据、独立审核与 O10 上游回馈。`miniapp` 只适用 uni-app → mp-weixin；默认不传 `--dist` 时开发目录估算不能当作真实发布包体积；并行模式见 [`profiles/miniapp/README.md`](../profiles/miniapp/README.md) 第 1.1 节。`backend` 要求严格 MVC、手写/自定义 SQL 只在 Mapper XML；单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery）；禁止注解/Provider/Java 字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；新业务表八字段（`id bigint NOT NULL` 主键、`tenant_id varchar(20) NOT NULL` 默认强制、审计五字段、`del_flag char(1) NOT NULL DEFAULT '0'`）；历史表/非 MySQL 方言不强行套新库 DDL 规则，但新增业务表不因历史表豁免；`pc` 支持 `--baseline` 冻结存量但不替代 `vue-tsc` / ESLint / 构建 / 浏览器实测。`ui_compare`（O03）做真实 PNG 像素差异/显式阈值/签认差异门禁，`flow_verify`（O04）做流程计划/结果/证据/hash 一致性与失败缺测模拟门禁；二者不启动浏览器、不执行目标项目代码。八个正式模块均已集成；八 profile 合成示例见 [`examples/all-profiles/`](../examples/all-profiles/README.md)。性能规范见 [`docs/performance-testing.md`](./performance-testing.md)，O01–O10 契约见 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md)。

### 第 5 步：配审核清单 + 视觉复审

- 把 [`docs/03-three-gates.md`](./03-three-gates.md) 的 8 条清单落成审核 skill 或清单文档（插件内对应 `$efe-review`；RSI 学习循环对应 `$efe-rsi`，二者职责分离）。
- 指定独立审核者 / 视觉复审模型；实现与审核分离。
- 建立缺陷单格式与打回 / 复审流程。

### 第 6 步：配自循环

- 指定园丁（协调者指定或轮值）。
- 初始化 `lessons-ledger.tsv`；约定每次缺陷 / 纠正必须登记并选固化落点；维护“规则 → 由什么强制”表（见 [`docs/10-engineering-principles.md`](./10-engineering-principles.md) §1）。
- 配学习循环（`$efe-rsi`）：每波收尾 reflect（先问能否结构化 → 台账/skill/规则/backlog）；周期 ruminate（按需挖掘历史、积极过滤、用户确认）；定期 meditate（修剪/合并/提炼原则/审查 skill）；同类错误 ≥2 次用 correct 修到最高层并证明检查在旧错误上变红；唯一台账 `lessons-ledger.tsv`，不另起重复台账。步骤见 [`docs/04-self-loop.md`](./04-self-loop.md) §1.1 与 [`skills/efe-rsi/references/learning-loop.md`](../skills/efe-rsi/references/learning-loop.md)。
- 配巡检自动化（定时或每波）：按指标 / 频率列证据（见 [`docs/04-self-loop.md`](./04-self-loop.md) 第 4 节）——台账未闭环项、证据存在性、feature map 覆盖、验证 skill 维护、硬约束状态、规则强制覆盖、镜像同步。
- 约定每波收尾做机制评审。

### 第 7 步：按信任阶梯放量

- 第一波只开 2–3 个 worker，跑通一轮三道闸。
- 收集证据：门控通过率、假阳性 / 假阴性、skill eval、feature map 覆盖率、硬约束红率、返工轮次、纠正固化率；Stage 3+ 交付需 `eval_paths` 非空且路径有效。
- 达到 Stage 2 / Stage 3 条件并经人类确认后再放量；禁止跳级；Stage 4/5 人类批准仍由人工审核，机器不代签。

## 5. 最小可用路径（MVP）

如果只想先跑起来，按下面 5 件事做，其余逐步补齐：

1. **验收合同**：每个任务开工前填 [`templates/acceptance-contract.md`](../templates/acceptance-contract.md)，写清指标 / 阈值 / 证据来源 / 判定规则。
2. **门控报告 + 决策 JSON**：交付前填 [`templates/quality-gate-report.md`](../templates/quality-gate-report.md) 与 [`templates/quality-gate-decision.json`](../templates/quality-gate-decision.json)，`pass` 与计数一致。
3. **决策日志**：用 [`templates/decision-log.tsv`](../templates/decision-log.tsv) 记录关键决策（范围取舍、模拟开关、BLOCKED 处置、修复方案、固化落点）。
4. **审核清单**：负责人按 8 条清单全量审核，有缺陷写缺陷单打回，复审从零开始。
5. **台账**：用 [`templates/lessons-ledger.tsv`](../templates/lessons-ledger.tsv) 记录每次缺陷 / 纠正与固化落点，园丁每周复核。
6. **机器校验**：交付前跑 `python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json`（只看材料）；项目声明必跑 profile 时正式验收再跑 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --json`；退出码 0 仅表示材料/必跑项通过，仍须人工审核；1/2/3 按输出修复或补齐。

跑通一轮后，再补：硬约束 CI、验证 CLI、feature map、skill eval、视觉复审、自动化巡检。

## 6. 常见问题（FAQ）

**Q1：团队很小，需要全套吗？**
不需要一步到位。先跑「最小可用路径」，再按信任阶梯逐步补硬约束、验证 CLI、feature map、eval 和自循环。关键是不要跳过验收合同和审核。

**Q2：S0–S8 / D1–D15 太长了，能不能简化？**
可以按项目裁剪检查项，但不能删掉「开工前定合同、交付前自检、审核从零开始」这三个动作。裁剪后的清单要写进项目规则，并说明裁剪理由。

**Q3：平台没有 skill 加载状态，S0 怎么过？**
用「实际读取文件 + 在消息贴快照」代替。快照要写清读了哪些文件、关键约束编号 / 行号 / 摘要，不能只写「已读」。

**Q4：为什么旧端没截图不能判「一致」？**
没有同状态证据就无法证明一致；判「未取证」并写补采负责人，是对事实的诚实描述。把未取证判成一致会制造假阳性，后续验收会翻车。

**Q5：模拟数据能不能算通过？**
只能判 `PASS（模拟）`，并同时列出真实对接条件与需人工事项；不得写成真实对接通过，不得把模拟结果计入真实对接通过率。

**Q6：BLOCKED 是不是可以随便写？**
不行。BLOCKED 前必须先主动排查：查库 / 表结构 / 源码分支 / 替代路径 / 安全验证；写清已尝试什么、缺什么、需要人做什么。伪阻断按 MAJOR / BLOCKER 处理。

**Q7：为什么实现者不能审核自己的交付？**
自我复核容易沿用同一盲区；独立审核（不同 lane / 模型 / 底座）才能发现假阳性、过期证据和布局偏差。审核记录要写审核者、时间、轮次、结论。

**Q8：同一个问题反复出现怎么办？**
第 2 次打回即升级负责人 / 协调者复核方案与 owner 能力；同时登记 `lessons-ledger.tsv`，优先落代码库结构或 CI 硬约束，不能只口头提醒。

**Q9：硬约束检查总是红，团队想绕过怎么办？**
先区分「检查误报」和「真实问题」：误报修检查并补负例；真实问题修复代码。不要用「历史遗留」跳过新增命中；历史问题单独建单排期。

**Q10：什么时候可以扩大并行规模？**
按信任阶梯：Stage 1–2 起步 2–3 个；Stage 3（关键 skill eval 10/10 + CI 硬约束必红 + 连续 2 轮零 BLOCKER / 零 MAJOR）才可扩到 4–8；Stage 4 / 5 需人类批准。不信任一个 agent 就不要开一百个。

**Q11：pstack / WorkBuddy / brainmaxxing / how / bombadil / noodle 技能要全部安装吗？**
不需要。按 [`docs/06-reference-tools.md`](./06-reference-tools.md) 的采用清单选择；本插件已把可迁移做法改写为 `$efe-verify`、`$efe-how`、`$efe-adversarial`、`$efe-playbooks` 与 `docs/10-engineering-principles.md`，无需安装外部技能即可使用。Bombadil / Hegel 等外部工具是可选能力（缺失记 `BLOCKED_TOOL`/未运行，不设强制依赖）；`verification-skill-example` 无 LICENSE，只学结构与做法，未复制原文。安装任何外部技能/工具前确认许可、版本与项目授权，不全局安装、不执行未知脚本。

**Q12：项目验证 skill / feature map 与 `flow_verify`、`ui_compare` 是什么关系？**
`$efe-verify` 生成/维护“怎么启动/doctor/驱动/取证/清理”的项目本地验证 skill 与行为级 feature map（四问：存在什么/用户如何到达/如何驱动/哪里容易骗人），负责真实驱动与证据；`flow_verify`（O04）只校验计划/结果/证据/hash 一致性，`ui_compare`（O03）只做 PNG 像素差异/显式阈值/签认区域门禁。二者不互相替代，也不替代 8 条清单、视觉复审与人工验收。

**Q13：Bombadil / 属性测试必须用吗？**
不是。`$efe-adversarial` 把属性/不变量、随机/组合探索、失败 trace 复现/收缩与独立对抗审查作为可选增强：项目已有测试栈优先；Bombadil/Hegel 可用则本地有界运行并保留 trace，不可用则记录未运行与替代方案（手写属性/边界枚举/现有 E2E），不把工具缺失当业务失败，也不伪造 PASS；不弱化/删除失败属性或加宽容度 hack。

**Q12：这套方案和敏捷 / Scrum 冲突吗？**
不冲突。围栏约束的是「agent 怎么开工、怎么交付、怎么审核、怎么固化」，可以嵌入现有迭代节奏；每波收尾的机制评审可以并入现有回顾会。

**Q13：文档里的示例命令是某个技术栈的，怎么迁移？**
保留「检查命令 / 变红条件 / 落点」三列，把命令替换成你的技术栈；先跑通基线，再接入 CI。模板字段尽量保留，便于跨项目对比与复用。

**Q14：如何判断围栏真的有效？**
看度量：门控通过率、假阳性 / 假阴性率、skill eval 分数、feature map 覆盖率、硬约束红率、返工轮次、纠正固化率、台账闭环率。指标恶化时先降级并行规模并固化检查 / skill，不靠加人解决。

**Q15：`fence_gate.py` 退出 0 是不是就可以验收 / 合并？**
不是。它只核对机器可判事实（字段、计数、证据存在性、head、阈值、所有权、台账）；人工验收 MAJOR=0、8 条清单、视觉复审、业务正确性、模拟/真实对接判断与人工签认仍由人 / 独立审核者完成。

**Q16：为什么结论列不用「是 / 否」？**
反模式行名（如「责任转嫁」「半途交付」）下「是 / 否」正反语义歧义；统一用 `通过 / 不通过`（`未命中` = 通过，`命中` = 不通过），校验器拒绝 `是 / 否`。

**Q17：多人同时改同一路径怎么办？**
`ownership.tsv` 每个路径模式登记唯一 owner，公共文件归协调者；`fence_gate.py` 校验改动文件恰好匹配一个 owner 且无多 owner 冲突；真正的写入权限由分支保护、凭证、DB 角色等执行端强制，不能只靠提示词或表格。

**Q18：报告为什么不能引用自身提交 SHA？**
先提交被测代码得到被测 head，再提交报告 / 证据并引用被测 head；`fence_gate.py` 校验被测 head 是当前 HEAD 的祖先、其后只有报告 / 证据改动、且被测 head 不等于当前提交，避免循环引用。

**Q19：N/A 和 100% 怎么判？**
默认 `strict` 下，必需项（BLOCKER、MAJOR、覆盖率、构建/单测、写集/事务/回读、DELETE 白名单、模拟标记、脱敏、硬约束、feature map 覆盖）不得以 `N/A` 作为通过；条件项 `N/A` 须在证据列写明范围/理由；`100%` / `10/10` 按数值解析，不能用字符串包含（如 `1100%` 或「未达 100%」不算通过）。例外：decision `applicability` 与验收合同 §2.4 显式一致声明 `no_database_frontend`（无数据库纯前端）时，写集/事务/回读、DELETE 白名单、模拟标记、硬约束 HC-01～HC-14 可填 `N/A`；声明 `generic`（通用模块）时，硬约束 HC-01～HC-14 可填 `N/A`；未声明或声明不一致仍拒绝。详见 [`docs/08-profile-entry.md`](./08-profile-entry.md) 第 5 节。

**Q20：`fence_gate.py` 和 `fence_profiles.py` 该跑哪个？**
`fence_gate.py` 只看材料，不执行必跑项；`fence_profiles.py` 读取项目显式 `fence-profiles.json`（可选 `profile_roots` 为各 profile 指定 `--root` 内相对子目录），只运行工具仓固定白名单 `profiles/{backend,pc,miniapp,performance,api_latency,delivery,ui_compare,flow_verify}/check.py`，配置了 `decision` 时同时运行材料门。两个入口都只读离线、不执行目标项目脚本；退出码 0 都不代表业务验收/生产通过，`production_acceptance` / `business_acceptance` 固定 `not_determined`。

**Q21：`profiles/` 现在有哪些模块？**
八个正式模块均已集成：`backend`（RuoYi 风格 Java / 严格 MVC / 手写与自定义 SQL 在 Mapper XML、单表使用脚手架 MyBatis-Plus 封装 / 新业务表八字段与迁移静态检查；默认强制 `tenant_id`、`del_flag`、`id bigint` 主键与审计字段；历史表/非 MySQL 方言不强行套新库 DDL 规则，但新增业务表不豁免）、`pc`（Vue 3 + TypeScript 静态检查，支持 `--baseline` 冻结存量）、`miniapp`（uni-app → mp-weixin 静态检查；并行模式见其 README）、`performance`（性能预算 + 结果离线门禁，不发流量）、`api_latency`（API-3S 后端接口性能硬门：适用性能方案优先、3s 兜底、逐接口人类授权、中文逐接口报告）、`delivery`（O01–O10 通用工程交付输出清单，非 D16，不改 D1–D15）、`ui_compare`（UI 对比像素门禁/O03，退出 0/1/2）、`flow_verify`（流程验证证据门禁/O04，退出 0/1/2）。多模块项目可用 manifest `profile_roots` 为各 profile 指定 `--root` 内相对子目录（默认 `.`）；八 profile 合成示例见 [`examples/all-profiles/`](../examples/all-profiles/README.md)。选中后缺包、未跑、空扫、失败、不适用、异常或声明与结果矛盾均非零；空 `profiles` 返回 `not_applicable`（退出 3），不能记为通过。正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`；预检（未开启正式验收）可退出 0 并保留单 profile 详情，但 `acceptance_satisfied=false`、未要求的 `*_satisfied=false`，`backend` 仅代码静态预检并警告“非接口验收”；正式验收不得靠省略字段降级。

**Q22：性能模块退出 0 / `status=pass` 是不是就验收通过了？**
不是。`baseline` 模式会返回 `status=pass`、`actual_conclusion=baseline_established`，这只是建立基线、可运行，不是验收。项目硬门要求验收时在 `fence-profiles.json` 设 `require_acceptance: true` 或命令行传 `--require-acceptance`；此时只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`（对应 `plan.mode=acceptance`、明确 acceptance 预算/阈值与达标结果），baseline 单独跑会被拒绝（`E_ACCEPTANCE_REQUIRED`）。同时正式验收还必须选择并通过 `delivery`（O01–O10）；选择 `backend` 时还必须选择并通过 `api_latency`（API-3S）。预检（未开启正式验收）时 baseline 可作可运行通过，但 `acceptance_satisfied=false`、未要求的 `*_satisfied=false` 并输出警告，仍不得当作验收；正式验收不得靠省略字段降级。详见 [`docs/performance-testing.md`](./performance-testing.md)、[`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) 与 [`docs/08-profile-entry.md`](./08-profile-entry.md) 第 4.2 节。

**Q23：工具前置检查提示缺失工具怎么办？会不会把工具缺失当业务失败？**
不会。`tools/efe_preflight.py` 输出 `efe-output/preflight.md/json` 表格，区分必需/按栈需要/可选/平台确认；缺失必需或按栈需要工具时状态为 `blocked`（退出码 `1`，`business_failure=false`），在摘要与控制台提醒安装或替代/回退，相关验证记 `BLOCKED_TOOL`/降级说明，不判 PASS/FAIL、不伪造通过；离线静态检查仍可继续。需要自动补齐环境时加载 `$efe-env-setup`：读取 `preflight.md/json` 列出缺口/必要性/影响与推荐安装方式，先向用户说明将安装什么、用什么包管理器/版本管理器、影响范围并取得确认（用户明确授权“帮我装好”可视为同意；未确认不得静默安装或改全局环境），优先官方/受信任包管理器与用户级/项目级安装，避免未经批准的 sudo/admin/curl|sh/未知脚本，不打印凭据、不执行目标项目未知脚本；安装后重新运行 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，继续可执行离线步骤，不伪造 PASS。`computer use`、`automation` 无法命令行探测，标为需平台/人工确认；OpenSkyDrive 标 macOS 实验性；可选工具缺失属正常情况。

**Q24：技术方案由谁出？只有需求没有技术方案时怎么办？**
技术方案由人类负责确认；已有 `technical-solution.md` / `solution/` / `efe-input.json` 指定方案时直接审核、不重写。只有需求/业务流程/环境输入时，`$efe` 自动起草 `efe-output/technical-solution.draft.md`（明确标记“AI 草案，需人类审核”），并由 `tools/efe_solution_review.py` 按清单输出 `solution-review.md/json`（通过/不通过/待补）。无论人类方案还是 AI 草案，都必须通过门禁且获得 `human_approved=true` 确认（`efe-input.json` / `solution-approval.json` 或 `--human-approved`）后才生成 worker-plan、进入开发；缺方案、方案不完整（缺非目标/验收/风险等）、与现有代码/约束冲突或未确认时停在待人工，不开始实现。

**Q25：调用 `$efe` 前需要先手工写 worker 分工调度方案吗？**
不需要。`$efe` 在技术方案门禁通过且 `human_approved=true` 后自动运行 `tools/efe_plan.py`，生成 `efe-output/worker-plan.md/json`：按实际栈裁剪 lane/角色、负责范围与文件所有权（一个文件一个 owner、实现与审核分离）、依赖与并行波次、分支/worktree 建议、必须运行的 gate/profile/证据、汇合交叉回归 owner、人工审批点、风险与建议并行上限，并写入 `efe-summary.md` 与 `pending-human.md`。默认不自动创建 worker 线程、不消耗平台额度；只有具备 Capy crew/thread 权限且用户明确确认后，才可按方案创建 worker。

**Q26：人类方案/AI 草案的人工确认写在哪里？**
两种方式任选：① 在项目根 `efe-input.json` 或 `solution-approval.json`（项目根或 `efe-output/`）中显式写 `human_approved: true`（建议同时写 `approved_by` 与 `solution_sha256`，哈希与当前方案/草案不一致时视为过期确认）；② 命令传 `--human-approved --approved-by <确认人>`。`technical-solution.draft.md` 自身始终标记“AI 草案，需人类审核 / human_approved: false”，不会被自动改成已批准；未确认前 `solution-review` 门禁结论为待补/待人工，不生成 worker-plan、不开始开发。

**Q27：`$efe-swarm` 会自动开 worker 线程或合并代码吗？在 Cursor / Claude Code / Codex 等非 Capy 环境怎么用？**
不会自动开线程或合并代码。`tools/efe_swarm.py` 离线只读，只生成 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md` 自包含 brief；缺 solution-review 通过 + `human_approved=true` + worker-plan 就绪任一条件时停在 `pending_human`/`BLOCKED` 且不生成 worker brief。即使 `status=ready`，Capy 原生创建 worker 线程仍需用户明确确认且 Captain 具备 Capy crew/thread 权限，由 Captain 按波次/批次用 `tools.thread.create` 创建、`tools.message.agent` 派发/回收。非 Capy 环境无需 Capy 工具：运行 `python3 tools/efe_swarm.py --root <项目根> --out efe-output --harness generic --json`（或 `--harness manual`），按 `dispatch_batches` / `workers[].run_order` 把单个 `swarm-workers/<lane>.md` 交给任一 harness 的 fresh agent/会话/任务，或人工串行执行（如实标注“串行执行（无并行）”）；worker 按 `report_path` 写报告与证据，核对后再放行下一批；报告缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成。不自动启动外部 CLI/agent、不调用平台 API、不伪造 worker 或执行结果；合并/发布/生产变更仍须人类审批。

**Q28：首次 `$efe` 之后用户不再输入 `efe` 指令，后续怎么自动触发相关技能？会干扰无关项目吗？**
不会干扰无关项目。EFE 用激活标记 `efe-output/efe-active.json`（`tools/efe_run.py` 首次运行自动写入，幂等、无凭据/敏感数据）与现有产物检测（`efe-output/`、`fence-profiles.json`、`efe-input.json`、`solution-approval.json`）判断项目是否已激活；无标记/无产物的普通项目与一次性闲聊不注入 EFE 指令。Capy 内由原生 hooks（`hooks/efe-auto-trigger.js` 的 `sessionStart`/`userPrompt`/`beforeCompact`）按真实 `efe-output` 状态注入当前生命周期阶段、下一步、阶段技能与人工门禁，并可按“继续做前端/修一下这个 bug/跑测试/验收/审查/提交 PR/重构”等自然语言追加路由；显式 `$efe`/`$skill` 与闲聊不重复注入。非 Capy（Cursor/Claude Code/Codex/通用 AGENTS.md）由 `python3 tools/efe_activate.py --root <项目根> --install-rules` 幂等安装带标记的常驻规则（`.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md`/`CLAUDE.md` 标记块，不覆盖用户内容），并配合技能 description 的自然语言触发词与交叉引用；实际自动能力取决于 harness 是否读取规则并加载已安装技能。配对设备升级插件版本（v1.7.0）后需重新批准 hooks；审核/RSI 已拆分为 `$efe-review`/`$efe-rsi`，环境补齐为 `$efe-env-setup`。可逆步骤自动推进，但方案 `human_approved=true`、创建 worker/并行派发、凭据/外部系统、合并/发布/生产写入、公开 PR 授权仍必须停下等人类确认；不伪造 PASS，不自动合并/发布。详见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md) 与 `python3 tools/efe_activate.py --root . --status --json`。
