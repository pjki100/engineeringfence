---
name: efe-swarm
description: "EFE 内置 /swarm 自动分工调度执行层（harness-neutral，支持 Capy 原生与非 Capy 环境）：仅在 solution-review 门禁通过且 human_approved=true、worker-plan 就绪时，读取 efe-output/worker-plan.json 生成 swarm-dispatch.md/json 与每个 worker 的自包含 brief efe-output/swarm-workers/<lane>.md（目标、独占文件范围、禁止修改项、验收命令、证据、report_path、波次/批次、停止条件、人工审批边界）；支持开发/测试/审核/集成编排，测试/审核独立于实现，汇合后交叉回归。三种执行模式：Capy 原生（用户明确确认且 Captain 有 crew/thread 权限时用 tools.thread.create + tools.message.agent 分波次创建/派发/回收）、通用 agent harness（Cursor / Claude Code / Codex 等把单个 brief 交给 fresh agent/会话并按 report_path 回收）、人工/单 agent 串行（按 dispatch_batches/run_order 如实标注）；提供 --harness auto|capy|generic|manual 与 --no-worker-briefs；无 Capy 权限绝不声称创建线程/worker，不依赖 Capy 工具。工具离线只读、不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度、不伪造 worker 或结果；不自动合并/发布/写生产。项目已激活 EFE 时后续无需再次 $efe；用户说 $efe-swarm、swarm 调度、派发 worker、并行分工、非 Capy 派发、人工串行执行 brief 时使用。"
---

# EFE · /swarm 自动分工调度（`$efe-swarm`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。`$efe-swarm` 是 `$efe` 在**技术方案门禁通过并获人类确认后的执行层**：把 `worker-plan.json` 转成可派发的 `swarm-dispatch.md/json` 与每个 worker 的自包含 brief 文件 `swarm-workers/<lane>.md`，并按执行环境选择 **Capy 原生 / 通用 agent harness / 人工（单 agent）串行** 三种 harness-neutral 模式之一推进。

> **核心边界**：`tools/efe_swarm.py` 离线、只读、不调用平台 API、不自动启动任何外部 CLI/agent、不创建线程、不消耗额度、不执行目标项目代码；默认只产出调度清单与 worker brief 文件。普通环境/非 Capy 环境不得伪造 worker 线程、派发记录或执行结果，也不依赖 Capy 专属工具名才能继续。swarm 不自动生成/批准技术方案，不自动合并、发布或写生产；人类负责方案确认、合并和发布审批。

## 适用场景 / 不适用

- 适用：技术方案已通过 `tools/efe_solution_review.py` 且 `human_approved=true`，并已运行 `tools/efe_plan.py` 生成 `efe-output/worker-plan.json`；现在要按波次自动分工开发、测试、审核与集成。
- 适用：用户要求“按 worker-plan 开 worker / 自动分工开发测试 / 用 Capy `/swarm` 派发”。
- 适用（非 Capy）：在 Cursor / Claude Code / Codex / 其他通用 agent harness 中把每个 worker brief 交给独立会话/子代理/任务；或没有并行能力时由人工/单 agent 按同一顺序串行执行并如实标注。
- 不适用：技术方案未通过、未获人类确认、worker-plan 未生成或结构不一致。此时**停在 `pending_human`/`BLOCKED`**，先回去补方案/确认/重跑门禁，不得跳过、不得手改 `solution-review.json` / `worker-plan.json` 伪造 `ready`。

## 严格门禁（缺任一条件停在 pending_human/BLOCKED）

进入 swarm 调度必须同时满足：

1. `solution-review.json` 存在、由 `tools/efe_solution_review.py` 生成，`gate_status=pass`、`can_proceed_to_plan=true`。
2. `human_approved=true`，且确认未过期：`approval_stale=false`；若记录 `solution_sha256`，当前方案文件/目录哈希必须与之一致（不一致即确认过期，重新审核确认）。
3. `worker-plan.json` 已生成、由 `tools/efe_plan.py` 生成，`status=ready`、`solution_gate_satisfied=true`，且计划记录的 `inputs.solution_review` 也是 `pass + human_approved=true`。
4. `worker-plan.json` 结构合法：lanes 非空、group 属于 implementation/verification/integrate/review、波次与依赖一致（依赖位于更早波次、无环、汇合依赖全部开发/测试、审核依赖汇合、测试依赖开发）、文件所有权唯一（一个文件一个 owner）、实现与测试/审核文件范围分离、存在独立测试/审核/集成 lane、并行上限有效。

缺条件时：`status=pending_human`（仅缺人工确认）或 `status=blocked`（门禁未过、产物缺失/无效/不一致），`dispatch_ready=false`，退出码 `1`，**`workers=[]`，不生成 worker brief、不写出 `swarm-workers/*.md`**（写出模式下会清理此前由本工具生成的过期 brief）。本工具不会自动生成或批准方案，也不会自动生成 worker-plan。

## 执行模式（harness-neutral：Capy 原生 / 通用 agent harness / 人工串行）

输出（JSON `portable` 与 Markdown「执行模式与能力选择」「非 Capy 执行手册」）始终列出三种模式；任何模式都不伪造 worker/线程/执行结果，且非 Capy 模式不依赖 Capy 专属工具名：

| 模式 | 适用环境 | 是否依赖 Capy 工具 | 派发 / 回收 |
| --- | --- | --- | --- |
| `capy_native`（Capy 原生） | Captain 具备 Capy crew/thread 权限且用户明确确认创建 worker | 是：`tools.thread.create` 创建线程、`tools.message.agent` 派发/回收、`wait`/`subscribe`/`tools.thread.get` 观察 | 按 `dispatch_batches` 分波次/批次创建线程并发送对应 `worker.brief`；worker 按 `report_path` 写报告并回报 Captain；核对证据后再放行下一批 |
| `generic_harness`（通用 agent harness） | Cursor / Claude Code / Codex / 其他可并行或可新开会话/子任务的 agent 工具，或外部 orchestrator | 否（`requires_capy_tools=false`，无需任何 Capy 工具） | 按 `dispatch_batches` 把单个 `swarm-workers/<lane>.md`（或 `worker.brief`）交给一个 fresh agent/会话/任务；worker 按 `report_path` 落盘报告与证据；orchestrator/人读取核对后再放行下一批 |
| `manual_serial`（人工 / 单 agent 串行） | 无并行能力，或用户选择串行 | 否 | 按 `dispatch_batches` 与 `workers[].run_order` 一次只执行一个 brief，每个完成后先核对报告与证据再进入下一个；**必须如实标注“串行执行（无并行）”**，不得声称创建了多个 worker 或并行运行 |

**能力探测 / 显式选择**：

- `--harness auto|capy|generic|manual`（默认 `auto`；支持别名 `capy-native` / `generic-harness` / `manual-serial`）。显式 `--harness` 优先于一切探测。
- 环境变量 `EFE_HARNESS=capy|generic|manual` 可显式选择；`auto` 时按顺序：显式 CLI → `EFE_HARNESS` → 检测到的环境变量名（只读取变量名，不读取/不打印值）→ 默认推荐 `generic_harness`（不依赖 Capy）。
  - Capy 环境变量名提示：`CAPY_THREAD_ID` / `CAPY_JAM_ID` / `CAPY_AGENT_ID` / `CAPY_MACHINE_ID` / `CAPY_APP` / `CAPY_GIT_CO_AUTHOR` → 推荐 `capy_native`，但 `capability_confirmed=false`（不确认 crew/thread 权限，也不代表已创建线程/worker）。
  - 通用 harness 环境变量名提示：`CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT` / `CLAUDE_CODE_SSE_PORT` / `CURSOR_TRACE_ID` / `CURSOR_SESSION_ID` / `CURSOR_AGENT` / `CODEX_SANDBOX` / `CODEX_HOME` / `CODEX_SESSION_ID` → 推荐 `generic_harness`（具体并行能力由该 harness 决定，未确认）。
- **没有 Capy 权限时**：绝不声称已创建线程/worker/派发消息；改用 `generic_harness` 或 `manual_serial`，按 `report_path` 回收；不依赖 Capy 专属工具名才能继续。

## 确定性命令与输出

```bash
# 默认：生成调度清单 + 每个 worker 的自包含 brief 文件
python3 tools/efe_swarm.py --root <项目根> --out efe-output [--json]

# 显式选择非 Capy 通用 harness 模式（只影响输出中的推荐/协议；不自动调用任何外部 agent/CLI）
python3 tools/efe_swarm.py --root <项目根> --out efe-output --harness generic --json

# 人工/单 agent 串行模式
python3 tools/efe_swarm.py --root <项目根> --out efe-output --harness manual --json

# 只生成调度清单，不写出 swarm-workers/*.md（仍清理此前生成的过期 brief）
python3 tools/efe_swarm.py --root <项目根> --out efe-output --no-worker-briefs --json
```

- 默认读取：`<out>/solution-review.json`、`<out>/worker-plan.json`（可用 `--review` / `--plan` 指定 `--root` 内相对路径）。
- 默认输出（仅写 `<root>/<out>/` 内）：`swarm-dispatch.md`、`swarm-dispatch.json`，以及 `status=ready` 时每个 worker 一个 `swarm-workers/<lane>.md`；`--no-write` 不写任何文件（包括 brief）。
- 退出码：`0` 调度就绪（`status=ready`）；`1` 未就绪（`pending_human` / `blocked`，仍写出清单与阻塞项，但不含 worker brief、不写 brief 文件）；`2` 用法/路径/IO 错误（含非法 `--harness`）。
- 不执行目标项目命令、不联网、不调用平台 API、不自动启动外部 CLI/agent、不打印凭据、不修改 `solution-review.json` / `worker-plan.json` / 技术方案 / 审批记录。

### 调度清单包含

- 门禁检查表（G1–G4：门禁通过、人工确认未过期、worker-plan 就绪、结构校验）与 `blockers` / `pending_human` / `next_action`。
- 每个 worker：`brief`（可直接作为线程任务/派发消息）、`worker_type`（`dev` / `test` / `review` / `integration`）、独占文件范围 `owns` / `exclusive_files`、禁止修改项、`acceptance_commands`（profile / fence_profiles / fence_gate / 项目授权命令）、必须证据、`report_path`、依赖与 `wave`、审核 owner、分支/worktree 建议、建议线程标题；以及 `brief_path` / `brief_file` / `brief_sha256` / `brief_written`、`dispatch_batch`、`run_order`、`run_total`、`dispatch_via_modes`、`stop_conditions`。
- 波次与派发批次：`waves`、`dispatch_batches`、`active_limit`；并行上限 `parallelism`（`suggested_max_parallel` / `cap` / `max_active_workers` / `trust_stage`）。
- 文件所有权表 + swarm 附加报告目录所有权（`workers/<lane>/**` 归属该 lane，一个文件一个 owner；优先级 `most_specific_pattern_wins`）。
- 汇合与交叉回归：`convergence.owner`（integrator）、`cross_regression`、`cross_regression_commands`、审核 owner、人类审批边界。
- 证据汇总要求、`capy_swarm` 派发协议、`portable`（三种执行模式、能力选择、worker brief 包、非 Capy 运行手册、无 Capy 权限声明）、人工审批点、工具前置检查（preflight）提醒、风险与未确定项。

## 可移植 worker 派发包

- 目录：`efe-output/swarm-workers/`（`<root>/<out>/swarm-workers/`，由 `--out` 决定），每个 lane 一个 `<lane>.md`（非法文件名字符会安全替换并去重；文件首行带 `<!-- efe-swarm-worker-brief: v1 lane=<lane> -->` 生成标记，便于清理过期 brief 且不误删非本工具文件）。
- 每个 brief 自包含：目标与范围、独占文件范围（`owns`）、禁止修改项（`must_not_edit` + 不得改其他 lane/方案/门禁产物/审批记录）、依赖与波次/批次/顺序、验收命令、必须证据、`report_path`、报告字段与状态取值、停止条件、人工审批边界、硬边界与工具前置检查提醒。
- 外部 orchestrator 或人只需把**单个** brief 文件交给任意 harness 的 agent；worker 完成后按 `report_path` 写报告与证据即可回收，**不依赖 `tools.message.agent` 或任何 Capy 工具**。Capy 原生模式仍可同时用 `tools.message.agent` 回报 Captain。
- `--no-worker-briefs` 跳过写出 brief 文件（`worker.brief` 仍在 `swarm-dispatch.md/json` 中；此前生成的过期 brief 会被清理）；`--no-write` 完全不改动磁盘。`status!=ready` 时不生成任何 brief。
- `swarm-dispatch.json` 的 `portable.worker_briefs.files` 记录每个 brief 的路径、`sha256` 与 `written`；worker 对象也有 `brief_path` / `brief_sha256`。

## 非 Capy 波次/批次运行手册（通用 harness / 人工串行）

1. 运行 `tools/efe_swarm.py --root <项目根> --out efe-output --harness generic --json`（或 `--harness manual`），确认 `status=ready`（退出码 `0`）、`human_approved=true` 且人类确认开始派发；未就绪不派发。
2. 读取 `dispatch_batches`、`parallelism.max_active_workers` 与 `workers[].brief_path` / `run_order`；按波次/批次顺序推进，同批同时运行 worker 不超过并行上限；超过上限的 lane 在后续 batch 排队，等任一 active worker 完成并核对报告释放槽位后补位（不要求整批完成）。
3. 派发：把**单个** `swarm-workers/<lane>.md`（或 `worker.brief`）完整交给一个 fresh agent/会话/子任务（Cursor / Claude Code / Codex / 其他 harness），不混入其他 lane brief 或无关上下文；优先独立 worktree/分支。本工具不自动启动任何外部 CLI/agent，分发由人或外部 orchestrator 手工执行。
4. 回收：读取每个 worker 的 `report_path`（dev/test：`workers/<lane>/report.md`；integrator：`verification/integration/report.md`；review：`verification/review/review-report.md`）。必填字段：`lane`、`worker_type`、`status`、`tested_head`、`changed_files`、`commands`、`evidence_paths`、`unfinished`、`blocked`、`needs_human`。
5. 核对证据后再放行下一批：`changed_files` 是否都在 `owns` + `report_path` 内；命令/版本/退出码/原始输出是否真实；`evidence_paths` 是否真实存在；被测 head 是否与集成/审核对象一致；失败/未测/模拟/待人工是否分列。**报告缺失、失败、未测、partial、BLOCKED_TOOL、证据不足均不得当作完成或 PASS**；缺证记未测/待补。
6. 无并行能力时：按同一 `dispatch_batches` / `workers[].run_order` 串行执行，并**如实标注“串行执行（无并行）”**；不得伪造并行 worker 或结果；实现/测试/审核仍须分离（fresh 会话/独立 agent 或人工审核；无法独立审核时标 `needs_human`/`BLOCKED`，不伪造独立审核）。
7. 失败重试：同一 lane 最多重试 `2` 次（fresh worker 优先，记录失败原因、原始日志、重试次数与证据）；仍失败标 `BLOCKED` 上报人类，不跳过验收、不把下游依赖 lane 当作已完成。可重试仅限工具/环境暂时失败；方案/范围冲突、权限/凭据缺失、断言失败原因未定位不盲目重试。
8. 共享文件与所有权：同一时间一个文件只有一个写入者；实现/测试/审核范围分离；共享文件/跨 lane 改动向 integrator 提变更请求，由单写端处理；集成期间不并行重启服务或跑写用例。
9. 汇合与独立审核：integrator 收集全部 worker 报告，在集成分支重建同一版本并运行 `cross_regression_commands`（`tools/fence_profiles.py --require-acceptance`、`tools/fence_gate.py`、全量适用 profiles）；independent-reviewer 独立审核最新被测 head 与证据并写缺陷单；有缺陷打回 owner，零缺陷才提交人类验收。
10. 边界：不调用外部平台 API、不自动启动外部 CLI/agent、不自动合并/发布/写生产/写库；合并/发布/生产变更/凭据/真实外部系统/信任升级/最终验收须人类审批。

## 三类 worker 编排（+ 集成）

| 类型 | worker-plan group | 职责 | 关键约束 |
| --- | --- | --- | --- |
| 开发 worker（dev） | `implementation` | 按 lane 实现功能、自测、写交接/证据 | 只改自己 `owns`；不审核自己的实现；共享文件向 integrator 提变更请求 |
| 测试/验证 worker（test） | `verification` | 独立测试、API-3S/性能、UI 对比、流程验证、交付证据 | **独立于实现 worker**：不改实现文件；依赖开发 lane 完成后执行；不伪造截图/结果 |
| 独立审核 worker（review） | `review` | 独立审核最新被测 head、8 条清单+视觉复审、缺陷单 | 不修改实现/共享交付文件；只写 `verification/review/**` / `reports/**`；零缺陷才提交人类验收 |
| 集成/协调 worker（integration） | `integrate` | 单写端维护共享文件与交付汇总、汇合后重建同一版本跑交叉回归 | 依赖全部开发/测试 lane；集成期间不并行重启服务或跑写用例；不自动合并/发布 |

- 测试 worker 与实现 worker 文件范围必须分离；审核 worker 与实现分离；review_owner 不得指向自身或非审核 lane。
- 汇合后由 integrator 跑交叉回归（`tools/fence_profiles.py --require-acceptance`、`tools/fence_gate.py`、全量适用 profiles），再由 independent-reviewer 独立复核，零缺陷后提交人类验收。
- 人类仍负责：技术方案确认（`human_approved=true`）、创建 worker 的确认、范围/基线变更、凭据/真实外部系统、合并、发布与生产变更。

## 编排纪律（映射 pstack / noodle，不改变门禁）

- **Lead 编排、不替实现**：协调者/Captain 负责定目标、分工、审阅 diff 与汇总；实现由 worker 完成，审核由独立 worker 完成；不信任一个 agent 就不开一百个（受信任阶梯与 `parallelism` 上限约束）。
- **默认 fresh worker**：修复轮、后续任务、重试优先给全新 worker（原始 brief + 后续指令 + 前序报告与分支），只有工作需要其本地状态（未提交改动/运行中的进程/checkout）时才续用同一 worker；每个 brief 自包含目标、独占文件、验收命令、证据路径与停止条件。
- **一次一个计划收敛**：同一计划/目标的阶段按波次推进到可交付，不把工作摊到多个计划各推一点；阻塞时先解决或按 `pending_human`/`BLOCKED` 上报，不无意义上下文切换。
- **失败时间盒**：同一 lane 最多重试 2 次；连续失败先定位原因或拆分任务，同一错误连续两次无新信息转 `BLOCKED`/升级，不无限重试。
- **任务路由**：按任务类型选 `$efe-playbooks`（feature / bug-fix / investigation / refactor / perf / visual parity / PR 等）；只读理解与 blast radius 用 `$efe-how`；真实面验证用 `$efe-verify`；属性/对抗审查用 `$efe-adversarial`（可选）；原则见 `docs/10-engineering-principles.md`。
- **共享状态先隔离再串行**：独立 worktree/分支/端口/输出目录/浏览器会话优先；真实不变量才用单写端/锁/顺序阶段；一个文件一个 owner、实现与测试/审核分离。
- **上下文与成本**：大输出/日志解析放子代理，主线程留摘要；委派前估预算并设范围上限；按 `$efe-tools` 模型路由，不写死 slug；不改变红线与门禁。
- **Prove it works**：每个 worker 的完成声明必须有真实命令输出/证据路径；协调者核对改动是否在 `owns` 内、失败/未测/模拟是否分列；不伪造 PASS、不把排队当完成。
- **边界不变**：swarm 只编排到 verified + 证据汇总 + 独立审核 + 待人工；**不自动合并、不自动发布、不夜间自动部署、不写生产**；人类仍负责方案确认、创建 worker 确认、合并与发布审批。

## 对接 Capy `/swarm`（仅 Capy 原生模式，由 Captain 执行，不由脚本执行）

### 何时由 Captain 用 `tools.thread.create` 创建 worker

1. `python3 tools/efe_swarm.py --root <项目根> --out efe-output --json` 返回 `status=ready`（退出码 `0`）。
2. 用户**明确确认**创建 worker（方案已确认 ≠ 已授权开线程；可回复确认按波次创建、指定并行数）。
3. Captain 具备 Capy crew/thread 权限（普通环境没有该权限时，只交付 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md` 手工派发说明，改用通用 agent harness 或人工串行，不假装已开线程）。
4. 满足以上条件后，Captain 按 `dispatch_batches` 顺序分波次、分批次创建：先 wave 1 第一批，等依赖完成并回收报告后再下一波/下一批；每批同时运行 worker 不超过 `parallelism.max_active_workers`。每个 worker 用 `tools.thread.create` 创建（建议标题取 `suggested_thread_title`），把对应 `worker.brief`（或 `brief_path` 文件）作为任务说明。

### 如何用 `tools.message.agent` 派发与回收

- 派发：创建线程后拿到 thread code/id，用 `tools.message.agent` 发送该 worker 的 `brief`（含独占文件范围、验收命令、必须证据、报告路径、依赖/波次、硬边界）。不把其他 lane 的 brief 或无关上下文混入。
- 回收：worker 完成后按 `report_path` 写报告并向 Captain 回报（`tools.message.agent`），至少包含：`status`（pass/fail/blocked/partial/未测）、被测 head、改动文件、命令与退出码、证据路径、未完成项、阻塞项、需人工事项。Captain 可用 `wait`/`subscribe` 等待，或用 `tools.thread.get` 只读查看线程状态；不要反复轮询刷屏。
- 回收后核对：文件改动是否都在该 lane 的 `owns` + 报告路径内；是否引用了真实命令输出/证据；失败/未测/模拟是否分列；证据不足不判通过。

### 排队并发

- 按波次串行推进；同一波次内最多 `max_active_workers` 个 worker 同时运行；超过上限的 lane 在 `dispatch_batches` 中拆批排队，等任一 active worker 完成并回收报告释放槽位后派发下一批（不要求整批完成）。
- Capy 线程排队、平台并发/额度限制时：等待或按重试策略重新派发；**不重复创建同一 lane 的线程**、不把排队当完成、不伪造执行结果。
- 非 Capy 环境按同一 `dispatch_batches` 顺序由外部 orchestrator/人分发，或按 `workers[].run_order` 串行执行并如实标注；报告缺失/失败/未测不得当作完成。
- 同一时间一个文件只有一个写入者；集成期间不并行重启服务或跑写用例；一个提交只做一件事。

### 失败重试

- 同一 lane 最多重试 `2` 次；重试前记录失败原因、原始日志、已尝试次数与证据。
- 可重试：工具/环境暂时失败（超时、构建缓存、服务未就绪）、平台排队/额度暂时不可用。
- 不可盲目重试：方案/范围冲突或需人类确认、权限/凭据/真实外部系统缺失、测试断言失败且原因未定位（先修复再重跑）。
- 仍失败标 `BLOCKED` 上报人类，写清已尝试什么/缺什么/需要人做什么；不伪造 PASS、不跳过验收、不把下游依赖 lane 当作已完成。工具缺失记 `BLOCKED_TOOL`/降级说明，不把工具缺失当业务失败。

### 证据汇总

- worker 报告：dev/test 写 `workers/<lane>/report.md`（swarm 附加独占所有权 `workers/<lane>/**`）；集成写 `verification/integration/report.md`；审核写 `verification/review/review-report.md`。
- 必填字段：`lane`、`worker_type`、`status`、`tested_head`、`changed_files`、`commands`、`evidence_paths`、`unfinished`、`blocked`、`needs_human`。
- integrator 汇合时重建同一版本、跑交叉回归并汇总到 `verification/**` 与 O01–O10 交付证据；不覆盖/篡改 worker 原始报告。independent-reviewer 独立审核最新 head 与证据并写缺陷单；有缺陷打回 owner，零缺陷才提交人类验收。
- 汇总输出必须分列已通过、失败、未测、模拟、待人工；截图/证据脱敏，不写凭据、敏感个人信息、内网地址。
- 人类可读报告：汇总给人类看时用 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`（截图内嵌渲染、状态分列、缺失明确占位），worker 报告里的截图不得只给路径；约定见 `templates/REPORT-CONVENTIONS.md`。

### 普通环境 / 非 Capy 环境不伪造

- 没有 Capy crew/thread 权限、用户未确认或离线时：只产出 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md` 自包含 brief，明确 `auto_create_workers=false`、`spawn_confirmation_required=true`、`requires_capy_tools=false`；不得伪造 worker 线程、派发消息、执行日志、截图、命令输出或 PASS。
- 不得声称“已创建 N 个 worker/已完成开发/已通过测试”；只说明调度清单与 brief 包已生成、当前推荐/选择的执行模式、哪些条件已满足、哪些待人工确认。
- 非 Capy 环境按 `portable.modes` 的 `generic_harness` 或 `manual_serial` 执行，按 `report_path` 回收；不依赖 Capy 专属工具名。

## 人类如何确认

1. **方案确认**（swarm 门禁必需）：人类审核技术方案/草案后，在 `efe-input.json` 或 `solution-approval.json` 显式写 `human_approved: true`（建议同时写 `approved_by` 与 `solution_sha256`），或运行 `tools/efe_solution_review.py` 时传 `--human-approved --approved-by <确认人>`；然后重跑 `tools/efe_solution_review.py` → `tools/efe_plan.py` → `tools/efe_swarm.py`。
2. **派发确认**：`swarm-dispatch` 为 `ready` 后，由人类明确确认是否开始派发以及执行模式（Capy 原生 / 通用 agent harness / 人工串行）；Capy 原生由 Captain 用 `tools.thread.create` 与 `tools.message.agent` 执行；非 Capy 由人或外部 orchestrator 按 brief 文件与波次/批次分发；串行执行须如实标注。
3. **合并/发布审批**：集成、交叉回归与独立审核完成后，合并、发布、生产变更、凭据/真实外部系统仍须人类审批；swarm 不自动合并/发布/写生产/写库。

## 明确边界

- 不自动生成或批准技术方案；不绕过 `solution-review` 门禁与 `human_approved`；不手改/伪造 `solution-review.json`、`worker-plan.json`、`swarm-dispatch.json`。
- 不自动创建线程/不消耗额度/不调用平台 API/不自动启动外部 CLI/agent；不伪造 worker 或执行结果；无 Capy 权限绝不声称已创建线程/worker。
- 一个文件一个 owner；实现与测试/审核分离；测试 worker 独立于实现 worker；实现者不得审核自己的实现。
- 不自动合并、不自动发布、不自动改生产/写库；不处理未授权凭据、真实外部系统/设备；不伪造 PASS；失败/缺测/模拟/待人工分列；工具失败记 `BLOCKED_TOOL`。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由 `tools/efe_swarm.py` 退出码、门禁脚本、CI 与人工审批执行。
- 相关技能：`$efe`（默认流水线）、`$efe-playbooks`（任务型工作流）、`$efe-how`（理解/批判/blast radius）、`$efe-verify`（项目验证 skill + feature map）、`$efe-adversarial`（属性/对抗审查，可选工具）、`$efe-pc-parallel`、`$efe-miniapp-parallel`、`$efe-testing`、`$efe-delivery`、`$efe-review`、`$efe-rsi`、`$efe-tools`、`$efe-feedback`；原则见 `docs/10-engineering-principles.md`。
