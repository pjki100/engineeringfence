---
name: efe
description: "Engineering Fence（EFE）总入口与默认全自动流水线：调用 $efe 后先做工具前置检查（输出可用/不可用表格并提醒缺失工具），再审核人类提供的技术方案或根据需求自动起草 technical-solution.draft.md 并输出 solution-review 门禁结论（须通过门禁且 human_approved 确认后才继续），随后自动生成多 worker 分工调度方案（lanes/文件所有权/波次/验证/集成/人工审批，不自动开线程/不消耗额度），门禁通过并人工确认后可用 $efe-swarm 生成 swarm-dispatch 调度清单与 swarm-workers/<lane>.md 自包含 brief（harness-neutral：Capy 原生 / 通用 agent harness / 人工串行，默认只产出清单与 brief、不自动开线程/不消耗额度），再识别项目根/技术栈与适用 profiles、生成或校验 fence-profiles.json、运行静态/行为/API-3S/performance/UI 对比/流程验证检查，生成 O01–O10 交付输出与证据索引、质量门草稿和 efe-output/ 汇总；覆盖后端 Java/RuoYi、PC Vue3+TS、小程序、性能、UI 对比、流程验证、审核/信任曲线/RSI、PC/小程序并行与工具执行层约束。用户说 EFE、$efe、工程围栏、三道闸、交付前检查或接入工程围栏时使用。"
---

# EFE · Engineering Fence 总入口（默认全自动流水线）

> **默认模式：调用 `$efe` 后自动执行完整流程，无需额外参数。** 用户只需准备需求/业务流程/环境（以及可选的人类技术方案）；worker 分工调度方案由 `$efe` 自动生成。

EFE（Engineering Fence，工程围栏）覆盖后端接口、PC 前端、小程序端、性能/API-3S、UI 对比、流程验证、O01–O10 交付输出、审核/RSI 与人工审批的完整开发测试流程；PC 与小程序并行只是其中两个专题。仓库：https://github.com/pjki100/engineeringfence

## 默认自动步骤（`$efe` 无参数即执行）

**新项目基线**：先按工具仓 `scaffold/README.md` 核对本地 `scaffold/ruoyi-tdesign-main.zip` 和 `scaffold/unibest.zip`。仅在明确准备新工程时用 `python tools/efe_init.py --root <仓外空目录> [--archives <原包目录>]` 离线初始化，清理敏感项后再解除 Git 隔离。默认从 `ruoyi-tdesign/`、`ruoyi-tdesign/ruoyi-ui/`、`unibest/` 开始；实施前读 `docs/standards/{backend,database,pc,miniapp}.md`：后端严格 MVC、单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装、手写/自定义 SQL 只在 Mapper XML（禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除）、新业务表八字段（含 `del_flag`、`tenant_id varchar(20) NOT NULL`）；原包现状不是合规模板。不以示例、PoC 或在线最新版代替，不覆盖已有工程，不执行包内脚本，不代替下列方案审批。若只收到需求，先把这套基线写入待人审方案，不自动写目标项目。

0. **工具前置检查（preflight）**：先运行 `tools/efe_preflight.py`，输出 `efe-output/preflight.md`（Markdown 表格）与 `preflight.json`：工具/类别/必要性（必需/按栈需要/可选/平台确认）/检测方式/状态（可用/不可用/未检测到/可选或平台限制/需平台/人工确认）/版本/说明/缺失时影响/安装或替代建议。检查离线只读、不执行目标项目代码、不联网、不自动安装、不打印凭据。在 `efe-summary.md` 与控制台提醒缺失工具；必需或按栈需要工具缺失时明确 `BLOCKED_TOOL`/降级说明与回退建议，**不把工具缺失当业务失败，不伪造 PASS**，继续可执行的离线步骤。
1. **技术方案审核 / AI 草案（solution-review 门禁）**：
   - 项目已有或用户提供 `technical-solution.md` / `solution/` 目录 / `efe-input.json` 指定方案：直接读取并按可核对清单审核，**不重写人类方案**。
   - 只有需求（`requirements.md`、`business-flows.md`、`environment.md`、`efe-input.json`）而没有技术方案：自动起草 `efe-output/technical-solution.draft.md`（明确标记“AI 草案，需人类审核”，包含范围/非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境要求、迁移/回滚、人工审批点、待确认问题），不得把草案当已批准。
   - 运行 `tools/efe_solution_review.py` 输出 `efe-output/solution-review.md` + `solution-review.json`（结论：通过/不通过/待补）。清单：范围、非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境要求、迁移/回滚、人工审批点；并检查与现有代码/约束冲突（profiles 覆盖、绕过门禁/人工审批/自动合并等）。
   - **缺方案、方案不完整、与现有代码/约束冲突、未通过门禁或未获得人类确认（`human_approved=true`）时停在 `BLOCKED`/待人工，不生成 worker-plan、不开始开发实现。** 只有门禁通过且 `human_approved=true` 后才继续。
2. **自动生成 worker 分工调度方案（worker-plan）**：技术方案门禁通过并人工确认后，运行 `tools/efe_plan.py` 自动产出 `efe-output/worker-plan.md` + `worker-plan.json`：按实际栈裁剪 lane/worker 角色（backend、pc、miniapp、performance/API、测试验证、集成、独立审核）、负责范围与文件所有权（一个文件一个 owner、实现与审核分离）、依赖与可并行波次、分支/worktree 建议、必须运行的 gate/profile/证据、汇合交叉回归 owner、人工审批点、风险与未确定项、建议并行上限；写入 `efe-summary.md` 与 `pending-human.md`。用户无需提前手写调度方案。**默认不自动批量开线程/不消耗额度**；仅当具备 Capy crew/thread 权限且用户明确确认后，才可按方案创建 worker。
2.5 **`/swarm` 自动分工调度（`$efe-swarm`，执行层，harness-neutral）**：仅当技术方案门禁通过且 `human_approved=true`、`worker-plan.json` 已生成且 `status=ready` 时，运行 `tools/efe_swarm.py` 生成 `efe-output/swarm-dispatch.md` + `swarm-dispatch.json` + 每个 worker 的自包含 brief `efe-output/swarm-workers/<lane>.md`：目标/独占文件范围/禁止修改项/验收命令/必须证据/报告路径/依赖波次/停止条件/人工审批边界、并行上限；支持开发/测试/审核/集成编排，测试 worker 独立于实现 worker，汇合后由 integrator 跑交叉回归、independent-reviewer 独立审核。缺门禁/人工确认/worker-plan 时停在 `pending_human`/`BLOCKED`，不生成 worker brief、不自动生成或批准方案。**默认只产出调度清单与 brief 文件，不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度**；执行模式三选一并始终输出：Capy 原生（仅当 `status=ready`、用户明确确认且 Captain 具备 Capy crew/thread 权限时，Captain 按波次/批次用 `tools.thread.create` 创建 worker、`tools.message.agent` 派发/回收）、通用 agent harness（把单个 brief 交给 Cursor/Claude Code/Codex 等任一 harness 的 fresh agent/会话/任务，按 `report_path` 回收）、人工/单 agent 串行（按 `dispatch_batches`/`run_order` 执行并如实标注）；`--harness auto|capy|generic|manual` 显式选择，`--no-worker-briefs` 可跳过写出 brief；非 Capy 不依赖 Capy 工具名，无 Capy 权限绝不声称已创建线程/worker；不自动合并/发布/写生产。
3. **识别项目**：确定项目根、技术栈与适用 profiles（`backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`），并记录非目标与边界。
4. **生成/校验 manifest**：项目已有 `fence-profiles.json` 则校验；没有则按探测结果生成（放 `efe-output/fence-profiles.json`，需复核；不覆盖项目原有文件）。
5. **运行检查**：运行 `tools/efe_run.py`（只调工具仓可信脚本，不执行目标项目命令）及必要的 `tools/fence_profiles.py` / `tools/fence_gate.py`；覆盖当前可用的静态、行为、API-3S、performance、ui_compare、flow_verify、delivery 检查。
6. **生成 O01–O10 与证据索引**：在 `efe-output/` 生成 `delivery-outputs.draft.json`（全部 `not_run`，不填 pass）、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`（恒 `pass=false`）、`pending-human.md`。
7. **项目测试命令**：仅在项目已有且授权范围内运行可安全只读/本地的测试命令（如 typecheck / lint / 单测 / build / 浏览器回归），保留命令、版本、SHA 与输出；不执行未知脚本、不联网业务、不写生产库。
8. **自动修复可逆静态问题并重跑**：仅修复静态 findings/格式/配置类可逆问题，重跑相关检查；不得改测试来制造通过。
9. **汇总最终输出物**：写入 `efe-output/`（或用户指定目录）：
   - `preflight.md`、`preflight.json`（工具前置检查表）
   - `solution-review.md`、`solution-review.json`；按需 `technical-solution.draft.md`（AI 草案，需人类审核）
   - `worker-plan.md`、`worker-plan.json`（仅在技术方案门禁通过且 `human_approved=true` 后生成）
   - `swarm-dispatch.md`、`swarm-dispatch.json`（仅在门禁通过、human_approved=true 且 worker-plan 就绪后生成；默认不自动创建线程）
   - `swarm-workers/<lane>.md`（就绪后每个 worker 的自包含 brief；非 Capy 通用 harness/人工串行派发与回收用；`--no-worker-briefs` 可跳过）
   - `efe-summary.md`、`efe-results.json`
   - `profiles/<name>.json`（各 profile 原始结果）
   - `delivery-outputs.draft.json`、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`
   - `pending-human.md`（未完成/待人工清单；含缺失工具、技术方案确认、worker 调度待补输入、UI/flow 证据、项目测试、凭据、审批）
10. **停在 BLOCKED**：遇到失败、缺测、缺证、缺技术方案/未人工确认、缺失关键工具、需要凭据、真实外部系统/设备、不可逆动作或合并/发布时停止推进，输出明确原因、已尝试步骤与需要人做什么。

确定性命令（可复跑）：

```bash
python3 tools/efe_preflight.py --root <项目根> --out efe-output [--stack backend,pc] [--json]
python3 tools/efe_solution_review.py --root <项目根> --out efe-output [--solution technical-solution.md] [--human-approved --approved-by <确认人>] [--json]
python3 tools/efe_plan.py --root <项目根> --out efe-output [--json]
python3 tools/efe_swarm.py --root <项目根> --out efe-output [--harness auto|capy|generic|manual] [--no-worker-briefs] [--json]
python3 tools/efe_run.py --root <项目根> --out efe-output [--human-approved --approved-by <确认人>] [--require-acceptance] [--json]
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <JSON> --expected-head <sha> --json
python3 tools/fence_gate.py --root . --decision <JSON> --expected-head <sha> --json

# 上游回馈（O10，按需）：脱敏包与待人工清单；默认不 push/开 PR/合并/改 main
python3 tools/efe_feedback.py --root <项目根> --json
```

## 子技能（按需调用）

| 阶段 | 做什么 | 调用 |
| --- | --- | --- |
| 验证 skill 与 feature map | 项目本地 verify-<app> 的生成/维护/驱动/取证/清理 + 行为级 feature map（四问），对接 `flow_verify`（O04）、`ui_compare`（O03）与 O03–O05 证据 | `$efe-verify` |
| 代码理解与批判 | 解释“X 怎么工作”、简单单代理/复杂 2–4 并行只读探索、架构批判 rubric 与裁决、blast-radius 安全事实证明 | `$efe-how` |
| 对抗与属性验证 | 不变量/属性测试、随机/组合探索、失败 trace 复现/收缩/台账分诊、独立对抗审查；Bombadil/Hegel 等为可选工具 | `$efe-adversarial` |
| 场景 playbooks | feature / bug-fix / investigation / refactor / perf / visual parity / multi-phase-plan / opening-a-PR / shipping / overnight / session pickup / pause / authoring-a-skill / no-comments / figure-it-out，映射现有门禁与 worker 分工 | `$efe-playbooks` |
| 静态 profiles | backend / pc / miniapp / performance / api_latency / delivery / ui_compare / flow_verify | `$efe-profiles` |
| 测试三件套 | UI 对比（`ui_compare` + O03）、流程验证（`flow_verify` + O04）、性能（`performance` + `api_latency` + O02） | `$efe-testing` |
| 接口与性能 | 方案优先 > 逐接口授权 > 3s 兜底；原始样本与逐接口报告 | `$efe-api-performance` |
| 交付闸门 | S0–S8、D1–D15、质量门、O01–O10、上游回馈 | `$efe-delivery` |
| 审核与 RSI | 8 条清单+视觉复审、UI 对照、流程/可用性/风险、信任曲线、RSI、人类优化建议 | `$efe-review-rsi` |
| 上游回馈 | O10 脱敏 RSI 回馈包、私有内容/越界拒绝、`no_upstream_change`、待人工与授权公开 PR（direct/fork） | `$efe-feedback` |
| 自动分工调度（`/swarm`） | 门禁通过+人工确认+worker-plan 就绪后生成 swarm-dispatch 与 swarm-workers/<lane>.md（worker brief/独占文件/禁止修改/验收命令/证据/报告/波次/停止条件/审批边界/并行上限）；harness-neutral：Capy 原生 / 通用 agent harness / 人工串行（非 Capy 不依赖 Capy 工具），排队/重试、证据汇总；不自动合并/发布 | `$efe-swarm` |
| PC 并行 | 独立 worktree/端口/缓存/浏览器会话，共享文件单写端，汇合交叉回归 | `$efe-pc-parallel` |
| 小程序并行 | 多 agent 隔离、并行构建/自测、汇合交叉回归、PoC 复跑 | `$efe-miniapp-parallel` |
| 工具/执行层 | computer use、Ego Lite、Orca CLI、OpenSkyDrive、automation/webhook、飞书、模型路由 | `$efe-tools` |

## 明确边界

- **自动完成 ≠ 自动审批**：不得伪造 `pass`，不得自动合并/发布/改生产/写库/绕过人类签认；最终输出必须分列已通过、失败、未测、模拟、待人工。
- **技术方案门禁**：不替代人类技术决策；人类方案不重写；只有需求时自动生成的是“AI 草案，需人类审核”，未通过 solution-review 门禁或未 `human_approved` 前不生成 worker-plan、不开始实现。
- **工具缺失 ≠ 业务失败**：缺失必需/按栈需要工具时明确 `BLOCKED_TOOL`/降级说明并建议安装或回退，不判 PASS/FAIL、不伪造通过。
- **worker 调度**：`worker-plan` 自动生成；默认不自动创建线程/不消耗平台额度，Capy 原生创建 worker 需具备 Capy crew/thread 权限且用户明确确认；非 Capy 使用 `swarm-workers/<lane>.md` 通用 harness 或人工串行；一个文件一个 owner、实现与审核分离。
- **swarm 调度**：`$efe-swarm` 仅在 solution-review 通过且 `human_approved=true`、worker-plan 已生成/结构合法时输出 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`；缺任一停在 `pending_human`/`BLOCKED`、不生成 worker brief；离线只读、不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度；Capy 原生创建 worker 需用户明确确认与 Captain 权限；非 Capy 通用 harness / 人工串行不依赖 Capy 工具、如实标注串行、不伪造 worker；测试/审核独立于实现、一个文件一个 owner；不自动合并/发布/写生产。
- **新增工作流边界**：`$efe-verify`/`$efe-how`/`$efe-adversarial`/`$efe-playbooks` 与 `docs/10-engineering-principles.md` 只提供流程与判断依据，不替代 `fence_gate.py`/`fence_profiles.py`/profile 检查、8 条清单、独立审核与人工审批；Bombadil/Hegel 等外部工具为可选能力（缺失记 `BLOCKED_TOOL`/未运行，不设强制依赖、不全局安装）；任何 playbook/overnight 都不自动合并、不自动发布、不夜间自动部署；外部来源与许可见 `THIRD_PARTY_NOTICES.md`。
- 退出码 `0` 只表示材料/所跑检查通过，可进入人工审核；`production_acceptance` 固定 `not_determined`。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。
- 必须人工审批：技术方案/草案确认（human_approved）、凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任阶段升级。
- 细则：`README.md`、`docs/01`–`docs/10`、`docs/performance-testing.md`、`tools/`、`templates/`（含 `verify-skill.md` / `verify-feature.md` / `verify-features-index.md`）、`profiles/`、`examples/all-profiles/`、`examples/miniapp-parallel-poc/`、`THIRD_PARTY_NOTICES.md`。
