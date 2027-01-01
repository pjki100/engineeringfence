---
name: efe-playbooks
description: "EFE 场景 playbooks：把 pstack/noodle 的任务型工作流映射到 EFE 现有门禁、命令与 worker 分工——feature、bug-fix（复现→二分→根因→失败测试先行→同面验证）、investigation（只读）、refactor（先钉行为契约/等价性证明）、perf（先基线+测量+性能口诀）、visual parity（基线即规格、图像差异为零）、multi-phase plan、opening-a-PR、shipping/PR 跟进、overnight/autonomous（只到 verified+CI 绿+待人工，不自动合并/发布）、session pickup/pause safely、authoring-a-skill 与 no-comments 注释审计。用户要按任务类型选择 EFE 工作流或问“这类任务 EFE 怎么走”时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“继续做前端”“修一下这个 bug”“排查/重构/性能/验收/提交 PR/继续上次进度”时使用。"
---

# EFE · 场景 playbooks（`$efe-playbooks`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。依据：`docs/03-three-gates.md`、`docs/04-self-loop.md`、`docs/05-agent-invocation.md`、`docs/10-engineering-principles.md`、`skills/efe/SKILL.md`；详细步骤见 [`references/playbooks.md`](references/playbooks.md)。

> **定位**：按任务类型选工作流，把 pstack/noodle 的 playbook 纪律映射到 EFE 的现有门禁、命令与 worker 分工。**不新增绕过人工审批的自动合并、自动发布或夜间自动部署**；所有 playbook 仍受 S0–S8、D1–D15、solution-review、独立审核与人类审批约束。

## 通用纪律（所有 playbook 适用）

1. **先复述目标与最小改动**：开工第一条消息/子代理 brief/PR 的 `Why` 都先写目标与最小改动。
2. **先定完成谓词（falsifiable predicate）**：什么可检查结果算完成（测试绿、复现消失、差异为零、CI 绿等）；写进验收合同（S7）或任务说明；不放松谓词来宣布胜利。
3. **Prove it works**：完成后对真实产物验证（运行功能、读实际值、看 diff），不用代理指标/自述/“能编译”。
4. **小单元可验证**：一次一个单元，以可验证状态结束再前进；失败测试先于修复、先删后加、先基线后改造；一个提交只做一件事。
5. **先质疑前提**：两个以上共享同一前提的修复在同一道门失败时，先写下前提并直接测试它，再写下一个修复。
6. **记录决策**：长程/多步/无人值守工作维护 `decision-log.tsv`（what / why / evidence / result）；结论标实测 / 代码引用 / 推断。
7. **守住边界**：可逆工作直接做；不可逆/凭据/全局变量/临床/设备/范围变更/合并/发布才问人类；工具失败记 `BLOCKED_TOOL`；不伪造 PASS；失败/缺测/模拟/待人工分列。
8. **匹配 rigor**：高风险、单向门、大影响面多设门与证据；低风险可逆小步少设门；rigor 是门禁与产物，不是“更努力”。

## 路由表

| Playbook | 何时用 | 关键动作（摘要） | EFE 门禁 / 命令 | 默认 owner / worker | 停止 / 人工审批 |
| --- | --- | --- | --- | --- | --- |
| **feature** | 加新行为 | 追踪受影响子系统（`$efe-how`）→ 定数据形状/状态机 → S0–S8 + 验收合同 → 技术方案门禁 → 小单元实现 → 真实面验证 → D1–D15 | `efe_solution_review.py` + `human_approved` → `efe_plan.py` / `$efe-swarm`；`fence_profiles.py`；项目 verify skill | 方案确认后 dev + 独立 test/review + integrator | 方案未过/未确认停在待人工；合并/发布需人类；不自动合并 |
| **bug-fix** | 修缺陷 | 在匹配表面复现（必要时合成触发/加日志）→ 二分/假设排除 → 运行时证据确认机制 → 计划修复 → 失败测试先行（本地测试便宜时）→ 修复 → 同面验证 | 复现输出 + 失败→通过记录；`$efe-verify`；`$efe-adversarial`（可选）；D1–D15 | 修复 owner；独立验证者；不自我审核 | 只交证据支持的最小修复；“可能有用”的防御代码不带入；同错误连续两次无新信息转 BLOCKED |
| **investigation** | 只读解释/建议 | 只读追踪（`$efe-how`）→ 输出解释或带权衡表的建议 → 不写代码 | 解释/建议 + 证据引用；无 PR | 单代理或 2–4 只读 explorer | 只读；若转实现，先回 S0–S8 与 feature/bug-fix |
| **refactor** | 改结构不改行为 | 先钉行为契约（characterization test / snapshot / 等价性 harness）→ 目标形状 → 先删后加 → 小步保绿 → API reshape 同波迁移调用方并删旧 API → 等价性证明 → reader load 降低 | 等价性证据 + 测试绿；`$efe-how`（形状/边界）；D1–D15 | 重构 owner + 独立验证 | 发现新行为/真 bug 拆出去先交结构变更；无 reader load 降低则回退；不自动合并 |
| **perf** | 修性能问题 | 先测基线（可复现 harness，采样足够，记录方法）→ trace 定位 → 按性能口诀从便宜到贵 → 一改一测保留/回退 → 回归门禁 → PR 引用测量 | `$efe-api-performance`；`profiles/performance/check.py`、`profiles/api_latency/check.py`；`docs/performance-testing.md` | perf owner + 独立复测 | 不靠读源码代替测量；`inconclusive` 不是 pass；放宽阈值需人类审批 |
| **visual parity** | 视觉/交互对齐迁移 | 迁移前建立基线 harness（同状态截图）→ 基线是规格不得改 → 共享原语先迁 → 一次一个组件 → 图像差异/布局实测 → 非零差异即 fail → 人工审核 | `profiles/ui_compare/check.py`（O03）；`$efe-verify`；`$efe-review` 视觉复审；UI quality checklist | 组件 owner；独立视觉复审（不同模型/底座） | 无基线不声称 parity；不改基线/不改 harness 让差异通过；人工签认 |
| **multi-phase-plan** | 多文件/跨切面计划 | 1–2 文件明显方案跳过；开放问题先原型；写计划文件（变更、PR id/顺序、依赖图、每 PR 文件/单一变更/可见结果/验证 unit+live+perf）→ 仅计划不实现 | 计划文件；后续走 `efe_solution_review.py` / `efe_plan.py` / `$efe-swarm` | 计划 owner（lead） | 执行需人类明确 go；不在计划阶段实现 |
| **opening-a-PR** | 准备提交 PR | 独立 worktree off trunk；整理小 landable commits；清理 diff；标题 `type(scope): subject`；正文 ≤40 行：Why / What changed / Scope / Tradeoffs / Blast Radius / Verification；ready for review | `pr_create`（可覆盖时）或已登录 `gh`（不可达时按用户授权）；CI 检查 | 实现 owner；独立验证/审核 | 不自动合并；不把外部仓库内容/私有数据带入 PR；不绕过人工审批 |
| **shipping / babysit** | 跟进 PR 到可合并 | 声明模式（check / threads-only / drive 到 merge-ready）；顺序：冲突 → review threads → CI；只修 diff 自身失败；flake 一次新构建；不擅自 rebase/force-push 他人分支 | `pr.getChecks` / `pr.getComments` / `pr.getFindings` 或 `gh`；CI 日志 | PR owner + 独立审核 | 冲突/过期 base 报告并停；审查发现逐条按证据处置；**合并必须人类批准**；不启用 auto-merge |
| **overnight / autonomous** | 长程/无人值守推进 | 先定可检查 exit predicate；选 wake 机制（平台能力为准）；每轮最小改动 + 验证 + 记录 decision-log；可逆工作直接做；不可逆/发布/合并/凭据/范围变更停；不放松 predicate；同错误两次无新信息停 BLOCKED | decision-log；本地/CI 检查；D1–D15；`$efe` 默认流水线 | 自主 owner；必要时只读/独立验证 | **只推进到 verified + CI 绿 + 待人工**；不自动合并、不发布、不写生产、不夜间自动部署；dead end 如实上报 |
| **session pickup / pause safely** | 接续/暂停长程工作 | pickup：读 prior trail/decision-log → 重建分支/worktree/已完成/待办 → diff done vs pending → 验证继承声明 → 路由到对应 playbook；pause：停在安全边界、不新建 PR/push（除非已有）、wip commit、写 resume note | prior trail、`git log/diff`、decision-log | 接续者/暂停者 | 不重做已完成工作；继承结论仍需真实产物验证；不把暂停当最终报告 |
| **authoring-a-skill** | 新建/修改 skill | frontmatter `name`/`description` 规范；可执行步骤 + 输入输出 + 反例/验收；相对链接与引用文件真实存在；删掉不改变决策的文字；结构优先；eval 与回归 | `templates/skill-eval-rubric.md`；`tests/`；README/plugin.json/docs 同步 | skill owner + 独立 eval | 不复制第三方受限文本；不照搬平台专属工具假设；改动需验证链接/测试/版本 |
| **no-comments（注释审计）** | 清理注释/约束 | 扫描死代码、过时/解释性注释、被注释代码、为绕过辩护的注释、`do not remove/change` 约束；能由架构/类型/测试/CI 强制的先固化再删；不能强制的保留并写原因/到期/批准人 | 检查/测试/类型；`$efe-review`；`$efe-rsi`；`lessons-ledger.tsv` | 实现 owner + 独立审核 | 不删除安全/正确性抑制注释而无等价保障；不改出范围；不把约束悄悄丢掉 |

## 无匹配 playbook：figure-it-out

任务超大、跨切面、无人值守，或没有合适 playbook 时，先设计可审计的工作流再动手：

- **Phase A 框架**：写出可证伪的完成谓词；量化范围（粗略单元/工作量/阻塞）；定 rigor 级别（单向门/大影响面更高，可逆低风险更低）；先呈现框架与权衡（多小时的运行值得一个 checkpoint）。
- **Phase B 设计工作流**：拆成原子、可独立落地的单元；风险未知优先；脚手架与验证 harness 先于功能，并在改动前捕获基线（读数应为“旧值 vs 新值”）；把阶段清单写下来供人审；决定哪些阶段并行/串行与文件所有权（见 `$efe-swarm`）。
- **Phase C 运行循环**：每个单元是一个实验：陈述假设 → 最小改动 → 在真实产物上对照谓词测量 → 前进则保留、没前进则回退；每个单元验证后再下一个；判定只有 VERIFIED / NOT VERIFIED / INCONCLUSIVE，**INCONCLUSIVE 不是 pass**；发现 gate 本身有错时单独修 gate，不绕路。
- **Phase D 审计轨迹**：用 `templates/decision-log.tsv` 边做边记（每步落地即记，不攒到最后）；长程工作把轨迹放进可审位置。
- **Phase E 收尾**：对真实产品整体验证谓词；把重复纠正固化为门禁/lint/检查/脚本（`lessons-ledger.tsv`、`docs/04-self-loop.md`）。

## 与现有技能/命令的对应

- `$efe`：默认流水线（preflight → solution-review → human_approved → worker-plan → profiles → 草稿）；本 skill 是任务型入口，不替代它。
- `$efe-how`：解释/批判/blast radius，供 investigation、feature、refactor、bug-fix 前置。
- `$efe-verify`：项目本地验证 skill + feature map，供 feature/bug-fix/visual parity/overnight 的真实面验证与 O03/O04 证据。
- `$efe-adversarial`：属性测试/随机探索/独立对抗审查，供 bug-fix/refactor/feature 的可选强化。
- `$efe-testing` / `$efe-delivery` / `$efe-review` / `$efe-rsi` / `$efe-env-setup` / `$efe-swarm` / `$efe-pc-parallel` / `$efe-miniapp-parallel` / `$efe-api-performance` / `$efe-feedback`：门禁、证据、并行、回馈。preflight 缺必需/按栈工具时用 `$efe-env-setup` 先向用户说明并取得确认后安装复检，不静默安装。`$efe-swarm` 在非 Capy 环境使用 `swarm-workers/<lane>.md` 自包含 brief，由通用 agent harness 或人工串行执行并按 `report_path` 回收，不依赖 Capy 工具、不伪造 worker。
- 详细步骤、输入输出与每类 playbook 的验收/反例见 [`references/playbooks.md`](references/playbooks.md)；原则依据见 [`docs/10-engineering-principles.md`](../../docs/10-engineering-principles.md)。

## 正例 / 反例与验收

**正例**：bug-fix 先在真实页面复现并保存失败输出，二分定位到缓存键缺少租户维度，先提交失败测试再修复，同面验证通过并把“跨租户缓存串扰”写入 `lessons-ledger.tsv` 落 ② 检查；overnight 运行把 exit predicate 定为“目标测试全绿 + CI 绿 + 独立审核通过”，每轮记 decision-log，遇到需要改生产配置时停下写清已尝试/缺什么/需要人做什么，不合并。

**反例**：feature 跳过 solution-review/human_approved 直接实现；bug-fix 凭读代码猜根因、加防御性 try/catch 了事；refactor 无 characterization 测试直接大改；perf 没基线就报“优化 30%”；visual parity 改基线让差异为零；overnight 自动合并 PR、夜间自动发布或自行扩大范围；PR 正文写成 300 行或夹带私有数据；pause 时留下不可恢复的未提交状态。

**验收清单**：
- [ ] 已明确选择 playbook（或说明为何走 figure-it-out）并写清完成谓词
- [ ] 对应 EFE 门禁/命令已跑：`fence_gate.py` / `fence_profiles.py` / 项目验证 / profiles（按适用）
- [ ] 失败→修复或基线→对比证据真实存在；未用代理指标/自述替代
- [ ] 决策日志/交接/报告齐全；失败、缺测、模拟、`BLOCKED_TOOL`、待人工分列
- [ ] 未自动合并/发布/写生产/夜间自动部署；合并与发布仍待人类审批
- [ ] worker 分工符合一个文件一个 owner、实现与测试/审核分离（若用了并行）；非 Capy 派发使用 `swarm-workers/<lane>.md` 并按 `dispatch_batches` 回收证据，无并行能力时如实标注串行、不伪造 worker

## 人类可读报告（交付给人看的必须显性）

- 任何交付人类的结果（报告 / 截图 / 验证证据）都用 `python3 tools/efe_report.py --root <项目根>` 生成自包含 HTML `efe-output/human-report.html`（截图内嵌渲染、状态分列、缺失明确占位），并用 `--check-report` 校验；禁止把相对路径/截图路径当成展示。约定见 `templates/REPORT-CONVENTIONS.md`。

## 必须运行脚本与人工审批

- 必须运行：按所选 playbook 与项目 manifest 运行 `tools/fence_gate.py`、`tools/fence_profiles.py`（正式验收显式 `--require-acceptance`）、对应 profile 的 `check.py`、项目验证 skill 与授权范围内的项目测试命令；`$efe` 默认流水线可用 `tools/efe_run.py`。
- 人工审批：技术方案确认（`human_approved`）、创建 worker/开始派发的确认、范围/基线变更、凭据/TLS、真实外部对接/设备、临床/财务签认、不可逆动作、**合并、发布、生产写入**、信任升级。**任何 playbook 都不自动合并、不自动发布、不夜间自动部署，也不自动启动外部 CLI/agent 派发 worker**。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。外部来源与许可见 [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md)。
