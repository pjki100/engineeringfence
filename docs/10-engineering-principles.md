# 10 工程原则与规则强制（EFE 版）

> 本文把 pstack / brainmaxxing / noodle 的工程原则（MIT，见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)）与 EFE 现有门禁、约束分层、RSI 体系对齐，形成 worker 可引用的**判断依据**。原则不是自动门禁：能结构化的必须落到 ①代码库结构 / ②CI 硬约束（见 [`docs/01-constraint-layers.md`](./01-constraint-layers.md) 与 [`docs/04-self-loop.md`](./04-self-loop.md)）；不能自动强制的判断类内容才留在原则/规则层，并必须写清触发场景与反例。
>
> 使用方式：在 S0/S6 自检、方案评审、代码/架构审查、`$efe-playbooks` 各 playbook、`$efe-review-rsi` 的批判与固化中引用本文编号（如 `P07`）；不要只背口号，说明它改变了哪个具体决定。

## 1. 规则 → 强制对照表

每个项目应在 `AGENTS.md` / `CREW.md` 或项目规则文档维护自己的规则表：**规则 → 由什么强制 → 落点**。没有强制手段的规则是软约束，必须在纠正时优先升级到更高层；已不可能发生的规则删除。

| 规则（示例） | 由什么强制 | 落点 |
| --- | --- | --- |
| 严格 MVC；单表 CRUD/查询/分页/批量/逻辑删除用脚手架 MyBatis-Plus 封装；手写/自定义 SQL 只在 Mapper XML；新业务表八字段 | 静态检查 + CI | `profiles/backend/check.py`；`docs/standards/backend.md`、`database.md` |
| PC Vue 3 + TS 规范、禁止新增违规被 baseline 掩盖 | 静态检查 + `vue-tsc`/ESLint/构建 + 人工复核 | `profiles/pc/check.py`；`docs/standards/pc.md` |
| 小程序 uni-app → mp-weixin 规范与包体 | 静态检查 + 项目构建 + 真机/开发者工具 | `profiles/miniapp/check.py`；`docs/standards/miniapp.md` |
| 接口单次端到端 ≤3000ms（方案/逐接口授权优先） | 离线证据门禁 + 真实接口测试 | `profiles/api_latency/check.py`；`docs/performance-testing.md` |
| 性能预算/结果、`baseline_established` 不是验收 | 离线证据门禁 | `profiles/performance/check.py` |
| UI 同状态截图/像素差异/显式阈值/签认区域 | 离线像素门禁 + 人工视觉复审 | `profiles/ui_compare/check.py`（O03） |
| 流程验证计划/结果/证据/hash 一致，失败缺测模拟分列 | 离线证据门禁 + 人工审核 | `profiles/flow_verify/check.py`（O04） |
| O01–O10 交付输出齐全、状态分列、独立审核、O10 回馈 | 离线清单门禁 + 人工验收 | `profiles/delivery/check.py`；`docs/09-delivery-outputs.md` |
| 纠正固化：`verified` 必须落 ①/② 且有验证人与证据；同一根因复发未硬化则拒绝 | 材料门校验 | `tools/fence_gate.py`；`lessons-ledger.tsv` |
| 证据匹配/布局/时效/编号/判定/覆盖/脱敏 | 材料门校验 + 8 条清单 + 独立视觉复审 | `tools/fence_gate.py`；`docs/03-three-gates.md` §4 |
| 不伪造 PASS、不自动合并/发布/写生产、人工审批 | 门禁脚本 + 平台权限 + 人工审批 | `docs/03-three-gates.md`；`skills/efe*/SKILL.md` |
| 项目验证 skill 的 Launch/Doctor/Drive/Evidence/Cleanup 与行为级 feature map | 项目验证 skill 实跑 + `$efe-verify` 维护 + 人工审核 | `templates/verify-*.md`；`$efe-verify` |
| 规则表维护与复发升级 | 园丁巡检 + 机制评审 + `lessons-ledger.tsv` | `docs/04-self-loop.md`；`$efe-review-rsi` |

> 判断：一条规则如果写进了文档却没有任何检查、测试、模板或人工门禁会因违反它而失败，它就是待结构化的候选，不是已完成固化。

## 2. 核心原则（Core）

- **P01 Foundational Thinking（基础先行）**：写逻辑前先定核心类型/数据结构、脚手架与功能的顺序、并发参与者共享什么。先有验证 harness 与基线，再加功能；否则后续每一步都在流沙上。**EFE 落点**：S0/S2、验收合同、`$efe-verify`、`$efe-playbooks` figure-it-out Phase B。**来源**：pstack / brainmaxxing。
- **P02 Redesign from First Principles（从零设计）**：把新需求放进既有设计时，先问“如果一开始就按这个需求建，会长成什么样”，不要只往旧结构上贴补丁。**EFE 落点**：`$efe-how` 批判、refactor playbook、机制评审。**来源**：pstack / brainmaxxing。
- **P03 Subtract Before You Add（先删后加）**：加东西、重构或重写前先移除死代码、单调用包装、冗余校验、孤儿引用；在更简单的基础上再建。**EFE 落点**：refactor playbook、no-comments、`$efe-how`。**来源**：pstack / brainmaxxing。
- **P04 Laziness Protocol（最小改动）**：同一决定不要散落多处；放在单一真相源后传简单标志；最少行数解决问题，不为了“优雅”加样板/间接层。**EFE 落点**：D1/D2、feature/bug-fix/refactor、review。**来源**：pstack。
- **P05 Outcome-Oriented Execution（以目标收敛）**：计划好的重写/迁移明确阶段边界，向目标架构收敛；不保留一次性的兼容状态或双轨路径。**EFE 落点**：refactor、multi-phase-plan、`docs/03` 质量门。**来源**：pstack / brainmaxxing。
- **P06 Experience First（体验优先）**：产品/UX/功能范围取舍以用户真实任务能否完成为先，而不是实现方便；但受 EFE 规范、可访问性、性能预算与人工审批约束。**EFE 落点**：O05 可用性、`$efe-review-rsi`、UI quality checklist。**来源**：pstack / brainmaxxing。
- **P07 Exhaust the Design Space（穷尽设计空间）**：无先例的新交互或架构决策，先用 2–3 个可丢弃原型/探针并排比较再定；不要第一个想法就写生产代码。**EFE 落点**：prototype/multi-phase-plan、`$efe-how` 批判、O06。**来源**：pstack / brainmaxxing。
- **P08 Model the Domain（领域建模）**：有状态逻辑/分支多/形状假设重复时，用状态机、类型模型、表/registry、reducer、正确的集合结构表达领域，代替散落布尔与 if/else；简单局部代码不要硬套抽象。**EFE 落点**：feature/refactor、`$efe-how` 数据模型镜头。**来源**：pstack。
- **P09 Boundary Discipline（边界纪律）**：校验、错误处理、框架适配集中在系统边界（CLI、配置、网络、外部 API）；内部信任类型；业务逻辑保持纯函数。**EFE 落点**：后端/PC 规范、`$efe-how` 边界镜头、`$efe-adversarial`。**来源**：pstack / brainmaxxing。
- **P10 Type System Discipline（类型系统纪律）**：让非法状态不可表示；语义不同的原始类型分别建模；外部数据（JSON/RPC/CLI/配置/环境/DB 行）在边界解析为类型；从权威 schema 派生类型；穷尽变体。**EFE 落点**：backend/pc/miniapp 规范、`$efe-adversarial` 属性、review。**来源**：pstack。
- **P11 Make Operations Idempotent（操作幂等）**：命令、生命周期步骤、崩溃/重试中的循环必须收敛到同一终态；重试不能重复副作用。**EFE 落点**：backend/数据库规范、bug-fix、SRE 有界重试。**来源**：pstack / brainmaxxing。
- **P12 Migrate Callers Then Delete Legacy APIs（同波迁移并删旧 API）**：引入新内部 API 时，同一波迁移所有调用方并删除旧 API；不写兼容垫片、不留新旧双路。**EFE 落点**：refactor、`$efe-how` 演进准备。**来源**：pstack / brainmaxxing。
- **P13 Separate Before Serializing Shared State（先消除共享，再串行）**：并发参与者可能写同一文件/分支/key/对象时，先给各自独立副本/目录/字段并在读取处合并；只有“单一共享写目标”是真实不变量时才用锁/单写端/顺序阶段结构串行。**EFE 落点**：`$efe-pc-parallel`、`$efe-miniapp-parallel`、`$efe-swarm`、`ownership.tsv`。**来源**：pstack / brainmaxxing。
- **P14 Build the Lever（造杠杆）**：非平凡工作先造能完成或证明它的工具（codemod、脚本、生成器、检查器、验证 skill），而不是手工重复；工具是审核者可重跑的产物。**EFE 落点**：验证 CLI/verify skill、硬约束检查、`$efe-verify`。**来源**：pstack。

## 3. 验证与调试（Verification）

- **P15 Prove It Works（用真实产物证明）**：完成后、宣称完成前，对真实产物验证（运行功能、读实际值、检查 diff），不用代理指标/自述/“能编译”/缓存输出；检查失败时先怀疑观测方法；能脚本化就脚本化。**EFE 落点**：D9/D13、`$efe-verify`、所有 playbook。**来源**：pstack / brainmaxxing。
- **P16 Fix Root Causes（修根因）**：把每个症状追到系统第一次出错的地方并在那里修；只有被处理的状态合法时 guard 才是修复；同一错误重复出现先质疑前提。**EFE 落点**：bug-fix、`lessons-ledger.tsv`、审核/机制评审。**来源**：pstack / brainmaxxing。
- **P17 Attack the Premise（质疑前提）**：两个或更多共享同一前提的修复在同一道门失败时，写下那个前提并直接测试它，再写下一个修复；不要继续加补丁。**EFE 落点**：bug-fix、复审 ping-pong 升级、BLOCKED 排查。**来源**：pstack。
- **P18 Sequence Verifiable Units（可验证单元）**：多步工作拆成小单元，每个以可验证状态结束，检查通过再前进；交付顺序让审核者能逐步验证：失败测试先于修复、先删后改、先基线后处理；一个提交一件事。**EFE 落点**：S5、D7、feature/refactor/perf、提交规范。**来源**：pstack。
- **P19 Test Behavior Not Implementation（测行为不测实现）**：测试断言用户/调用方可观察的行为：行为坏时失败、只改内部时仍通过；同时覆盖失败/拒绝方向。**EFE 落点**：`$efe-testing`、`$efe-adversarial`、测试规范。**来源**：pstack。
- **P20 Explain the Number（解释数字）**：测量前、信任/报告/行动前，找限制因素并排除它测的是别的东西（错误、跳过/缓存、没跑的代码、噪声、太小不重要的部分）；记录运行次数、波动、limiter 与测量方法。**EFE 落点**：`$efe-api-performance`、performance/api_latency、perf playbook、O02。**来源**：pstack。
- **P21 Independent Verification（独立验证）**：实现者不审核自己的交付；审核/视觉复审/对抗审查由独立者（不同 lane/模型/底座或 fresh agent）从零开始；对抗审查者不看你的测试。**EFE 落点**：8 条清单、视觉复审、`$efe-adversarial`、`$efe-swarm`。**来源**：pstack / noodle / EFE。

## 4. 委派、上下文与学习（Delegation & Meta）

- **P22 Guard the Context Window（守住上下文窗口）**：大输出、长文件、截图、扇出规划路由给子代理，主线程只留摘要；不读不用的内容；常用模板留在触手可及处。**EFE 落点**：`$efe-how` 探索、`$efe-verify` 维护、`$efe-swarm`、日志解析。**来源**：pstack / brainmaxxing。
- **P23 Cost-Aware Delegation（成本意识委派）**：委派前估预算（轮次/工具调用/写动作/并发槽）；前端加载上下文避免重复发现；硬上限范围（一个函数/类型 + 测试为一单元）；及时提交通过的工作。**EFE 落点**：S5、`$efe-swarm` 并行上限、信任阶梯。**来源**：pstack / brainmaxxing。
- **P24 Never Block on the Human（不无谓阻塞人类）**：可逆工作直接做并说明选择；只有不可逆、凭据/TLS、全局变量、临床/设备、范围/基线变更、合并/发布才问人类；与 EFE 人工红线冲突时以红线为准。**EFE 落点**：D4/D6/D15、`$efe-playbooks`、`$efe-swarm`。**来源**：pstack / brainmaxxing。
- **P25 Encode Lessons in Structure（把教训编码进结构）**：同一指令写第二次或收到重复纠正时，优先做成 lint、类型、元数据标记、运行时检查、脚本、测试或模板，而不是更多文字；不能结构化的判断类内容才写进规则/原则并附反例。**EFE 落点**：`docs/01`、`docs/04`、`$efe-review-rsi` 学习循环、`lessons-ledger.tsv`。**来源**：pstack / brainmaxxing。
- **P26 Minimize Reader Load（降低读者负担）**：减少从问题到答案之间要追踪的层数与要装在脑子里的隐藏/可变状态；折叠只转发的单调用包装；缩小可变作用域；推导而非同步；在边界命名一次不变量。**EFE 落点**：`$efe-how` 批判、refactor、review。**来源**：pstack。
- **P27 No Comments as Workaround（注释不是绕过手段）**：注释解释“为什么”而非“做什么”；死代码/过时注释/为绕过辩护的注释删掉；真实约束优先用架构/类型/测试/CI 强制，无法强制的保留并写原因、到期、批准人；不得删除安全/正确性抑制而无等价保障。**EFE 落点**：`$efe-playbooks` no-comments、review、`$efe-review-rsi`。**来源**：pstack（no-comments 理念）+ EFE 注释审计。
- **P28 High-Signal Memory（高信号记忆）**：只记高信号/高频/高影响且 6 个月后仍成立、会改变未来行为的内容；一次性事件与易漂移细节丢弃；定期审计修剪、合并重叠、提炼独立且多证据的原则。**EFE 落点**：`$efe-review-rsi` 学习循环（reflect/ruminate/meditate）、园丁巡检。**来源**：brainmaxxing / noodle。

## 5. 原则如何进入 EFE 门禁

1. **S0/S6**：读本文与项目规则表；检查方案/改动是否违反红线与原则；在快照中写明引用的原则编号与改变的决定。
2. **方案审核 / worker-plan / swarm**：`docs/10` 作为方案完整性/架构边界/风险审查依据；不替代 solution-review 门禁与 `human_approved`。
3. **实现/调试/重构/性能**：对应 `$efe-playbooks`；原则改变实现选择（如先删后加、先钉契约、先基线后处理）。
4. **验证/对抗**：`$efe-verify`、`$efe-adversarial` 把 P15/P18/P19/P20/P21 变成可执行证据；属性测试与对抗审查发现只保留有运行证据的。
5. **审核/RSI**：`$efe-review-rsi` 用原则做批判与固化路由；重复纠正走 `correct` 最高层修复并写 `lessons-ledger.tsv`；通用改进脱敏后走 `$efe-feedback`（O10）。
6. **规则表**：每次纠正若规则已在但无强制，视为重复缺陷，当次修到最高层；无法结构化的判断类原则保留在本文/项目副本，并附反例与验收。

## 6. 反模式

- 把原则当口号，不说明它改变了哪个决定；引用未读过的原则。
- 只写规则表不做强制；规则在而检查不在；用“历史遗留”跳过新增违规。
- 用“能编译/测试通过/页面能打开”代替真实产物证明。
- 未证明安全事实就写 blast-radius 结论；把推断写成实测。
- 只测样例不测属性/拒绝路径；失败后加宽容度或删测试。
- 无脑扇出/开很多 worker；不信任却规模化；委派无预算、无范围上限。
- 把一次性事件写进原则；台账只记不改；改了不验证就关闭。
- 自动合并、自动发布、夜间自动部署或绕过人工审批——任何 playbook/原则都不授权这些动作。
