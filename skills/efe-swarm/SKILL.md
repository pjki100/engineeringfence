---
name: efe-swarm
description: "EFE 内置 /swarm 自动分工调度执行层：仅在技术方案通过 solution-review 门禁且 human_approved=true、worker-plan 已生成时，读取 efe-output/worker-plan.json 生成 swarm-dispatch.md/json（每个 worker 的 brief、独占文件范围、验收命令、报告路径、依赖波次、并行上限），支持开发/测试/审核/集成四类 worker 编排；测试 worker 独立于实现 worker，汇合后跑交叉回归；在 Capy 中由 Captain 在用户明确确认且有 crew/thread 权限时用 tools.thread.create 分波次创建 worker、用 tools.message.agent 派发/回收，并处理排队并发、失败重试与证据汇总；工具本身离线只读、不调用平台 API、不创建线程、不消耗额度、不伪造 worker 或执行结果；人类仍负责方案确认、合并和发布审批。用户说 $efe-swarm、swarm 调度、自动分工开发测试、派发 worker、按 worker-plan 开线程时使用。"
---

# EFE · /swarm 自动分工调度（`$efe-swarm`）

仓库：https://github.com/pjki100/engineeringfence 。`$efe-swarm` 是 `$efe` 在**技术方案门禁通过并获人类确认后的执行层**：把 `worker-plan.json` 转成可派发的 `swarm-dispatch.md/json`，并说明如何对接 Capy `/swarm`（Captain 分波次创建 worker、派发 brief、回收报告、汇总证据）。

> **核心边界**：`tools/efe_swarm.py` 离线、只读、不调用平台 API、不创建线程、不消耗额度、不执行目标项目代码；默认只产出调度清单。普通环境不得伪造 worker 线程、派发记录或执行结果。swarm 不自动生成/批准技术方案，不自动合并、发布或写生产；人类负责方案确认、合并和发布审批。

## 适用场景 / 不适用

- 适用：技术方案已通过 `tools/efe_solution_review.py` 且 `human_approved=true`，并已运行 `tools/efe_plan.py` 生成 `efe-output/worker-plan.json`；现在要按波次自动分工开发、测试、审核与集成。
- 适用：用户要求“按 worker-plan 开 worker / 自动分工开发测试 / 用 Capy `/swarm` 派发”。
- 不适用：技术方案未通过、未获人类确认、worker-plan 未生成或结构不一致。此时**停在 `pending_human`/`BLOCKED`**，先回去补方案/确认/重跑门禁，不得跳过、不得手改 `solution-review.json` / `worker-plan.json` 伪造 `ready`。

## 严格门禁（缺任一条件停在 pending_human/BLOCKED）

进入 swarm 调度必须同时满足：

1. `solution-review.json` 存在、由 `tools/efe_solution_review.py` 生成，`gate_status=pass`、`can_proceed_to_plan=true`。
2. `human_approved=true`，且确认未过期：`approval_stale=false`；若记录 `solution_sha256`，当前方案文件/目录哈希必须与之一致（不一致即确认过期，重新审核确认）。
3. `worker-plan.json` 已生成、由 `tools/efe_plan.py` 生成，`status=ready`、`solution_gate_satisfied=true`，且计划记录的 `inputs.solution_review` 也是 `pass + human_approved=true`。
4. `worker-plan.json` 结构合法：lanes 非空、group 属于 implementation/verification/integrate/review、波次与依赖一致（依赖位于更早波次、无环、汇合依赖全部开发/测试、审核依赖汇合、测试依赖开发）、文件所有权唯一（一个文件一个 owner）、实现与测试/审核文件范围分离、存在独立测试/审核/集成 lane、并行上限有效。

缺条件时：`status=pending_human`（仅缺人工确认）或 `status=blocked`（门禁未过、产物缺失/无效/不一致），`dispatch_ready=false`，退出码 `1`，**`workers=[]`，不生成 worker brief**。本工具不会自动生成或批准方案，也不会自动生成 worker-plan。

## 确定性命令与输出

```bash
python3 tools/efe_swarm.py --root <项目根> --out efe-output [--json]
```

- 默认读取：`<out>/solution-review.json`、`<out>/worker-plan.json`（可用 `--review` / `--plan` 指定 `--root` 内相对路径）。
- 默认输出（仅写 `<root>/<out>/` 内）：`swarm-dispatch.md`、`swarm-dispatch.json`；`--no-write` 只打印不写文件。
- 退出码：`0` 调度就绪（`status=ready`）；`1` 未就绪（`pending_human` / `blocked`，仍写出清单与阻塞项，但不含 worker brief）；`2` 用法/路径/IO 错误。
- 不执行目标项目命令、不联网、不打印凭据、不修改 `solution-review.json` / `worker-plan.json` / 技术方案 / 审批记录。

### 调度清单包含

- 门禁检查表（G1–G4：门禁通过、人工确认未过期、worker-plan 就绪、结构校验）与 `blockers` / `pending_human` / `next_action`。
- 每个 worker：`brief`（可直接作为线程任务/派发消息）、`worker_type`（`dev` / `test` / `review` / `integration`）、独占文件范围 `owns` / `exclusive_files`、禁止修改项、`acceptance_commands`（profile / fence_profiles / fence_gate / 项目授权命令）、必须证据、`report_path`、依赖与 `wave`、审核 owner、分支/worktree 建议、建议线程标题。
- 波次与派发批次：`waves`、`dispatch_batches`、`active_limit`；并行上限 `parallelism`（`suggested_max_parallel` / `cap` / `max_active_workers` / `trust_stage`）。
- 文件所有权表 + swarm 附加报告目录所有权（`workers/<lane>/**` 归属该 lane，一个文件一个 owner；优先级 `most_specific_pattern_wins`）。
- 汇合与交叉回归：`convergence.owner`（integrator）、`cross_regression`、`cross_regression_commands`、审核 owner、人类审批边界。
- 证据汇总要求、Capy `/swarm` 派发协议、人工审批点、工具前置检查（preflight）提醒、风险与未确定项。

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

## 对接 Capy `/swarm`（由 Captain 执行，不由脚本执行）

### 何时由 Captain 用 `tools.thread.create` 创建 worker

1. `python3 tools/efe_swarm.py --root <项目根> --out efe-output --json` 返回 `status=ready`（退出码 `0`）。
2. 用户**明确确认**创建 worker（方案已确认 ≠ 已授权开线程；可回复确认按波次创建、指定并行数）。
3. Captain 具备 Capy crew/thread 权限（普通环境没有该权限时，只交付 `swarm-dispatch.md/json` 与手工派发说明，不假装已开线程）。
4. 满足以上条件后，Captain 按 `dispatch_batches` 顺序分波次、分批次创建：先 wave 1 第一批，等依赖完成并回收报告后再下一波/下一批；每批同时运行 worker 不超过 `parallelism.max_active_workers`。每个 worker 用 `tools.thread.create` 创建（建议标题取 `suggested_thread_title`），把对应 `worker.brief` 作为任务说明。

### 如何用 `tools.message.agent` 派发与回收

- 派发：创建线程后拿到 thread code/id，用 `tools.message.agent` 发送该 worker 的 `brief`（含独占文件范围、验收命令、必须证据、报告路径、依赖/波次、硬边界）。不把其他 lane 的 brief 或无关上下文混入。
- 回收：worker 完成后按 `report_path` 写报告并向 Captain 回报（`tools.message.agent`），至少包含：`status`（pass/fail/blocked/partial/未测）、被测 head、改动文件、命令与退出码、证据路径、未完成项、阻塞项、需人工事项。Captain 可用 `wait`/`subscribe` 等待，或用 `tools.thread.get` 只读查看线程状态；不要反复轮询刷屏。
- 回收后核对：文件改动是否都在该 lane 的 `owns` + 报告路径内；是否引用了真实命令输出/证据；失败/未测/模拟是否分列；证据不足不判通过。

### 排队并发

- 按波次串行推进；同一波次内最多 `max_active_workers` 个 worker 同时运行；超过上限的 lane 在 `dispatch_batches` 中拆批排队，等任一 active worker 完成并回收报告释放槽位后派发下一批（不要求整批完成）。
- Capy 线程排队、平台并发/额度限制时：等待或按重试策略重新派发；**不重复创建同一 lane 的线程**、不把排队当完成、不伪造执行结果。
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

### 普通环境不伪造

- 没有 Capy crew/thread 权限、用户未确认或离线时：只产出 `swarm-dispatch.md/json`，明确 `auto_create_workers=false`、`spawn_confirmation_required=true`；不得伪造 worker 线程、派发消息、执行日志、截图、命令输出或 PASS。
- 不得在普通环境声称“已创建 N 个 worker/已完成开发/已通过测试”；只说明调度清单已生成、哪些条件已满足、哪些待人工确认。

## 人类如何确认

1. **方案确认**（swarm 门禁必需）：人类审核技术方案/草案后，在 `efe-input.json` 或 `solution-approval.json` 显式写 `human_approved: true`（建议同时写 `approved_by` 与 `solution_sha256`），或运行 `tools/efe_solution_review.py` 时传 `--human-approved --approved-by <确认人>`；然后重跑 `tools/efe_solution_review.py` → `tools/efe_plan.py` → `tools/efe_swarm.py`。
2. **派发确认**（创建 worker 线程必需）：`swarm-dispatch` 为 `ready` 后，由人类明确确认是否创建 worker（例如确认按波次创建/并行上限）；Captain 才用 `tools.thread.create` 与 `tools.message.agent` 执行。
3. **合并/发布审批**：集成、交叉回归与独立审核完成后，合并、发布、生产变更、凭据/真实外部系统仍须人类审批；swarm 不自动合并/发布/写生产/写库。

## 明确边界

- 不自动生成或批准技术方案；不绕过 `solution-review` 门禁与 `human_approved`；不手改/伪造 `solution-review.json`、`worker-plan.json`、`swarm-dispatch.json`。
- 不自动创建线程/不消耗额度/不调用平台 API；不伪造 worker 或执行结果。
- 一个文件一个 owner；实现与测试/审核分离；测试 worker 独立于实现 worker；实现者不得审核自己的实现。
- 不自动合并、不自动发布、不自动改生产/写库；不处理未授权凭据、真实外部系统/设备；不伪造 PASS；失败/缺测/模拟/待人工分列；工具失败记 `BLOCKED_TOOL`。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由 `tools/efe_swarm.py` 退出码、门禁脚本、CI 与人工审批执行。
- 相关技能：`$efe`（默认流水线）、`$efe-playbooks`（任务型工作流）、`$efe-how`（理解/批判/blast radius）、`$efe-verify`（项目验证 skill + feature map）、`$efe-adversarial`（属性/对抗审查，可选工具）、`$efe-pc-parallel`、`$efe-miniapp-parallel`、`$efe-testing`、`$efe-delivery`、`$efe-review-rsi`、`$efe-tools`、`$efe-feedback`；原则见 `docs/10-engineering-principles.md`。
