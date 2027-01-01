# 02 信任曲线与信任阶梯

> 来源：Lauren Tan（@poteto）的信任曲线 / 三根支柱 / 信任阶梯 / skill eval / 纠正→固化实践。中文整理参考：[演讲全文中文版](https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/)、[信任阶梯图解](http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html)。

## 1. 信任曲线

- 横轴是并行 agent 数量，纵轴是信任。
- **不信任一个 agent 的产出，就不要开一百个**——否则只会收到大量低质量 PR、性能退化和 bug。
- 信任不是感觉，是可验证的能力：验证、高质量 skills、agent 友好架构 + 硬约束三根支柱共同建立信任。
- 人的角色随信任上升变化：微观管理者 → 看证据 → 教练 / 后座司机 → 定标准看分数 → 主厨 → 事后抽检定方向。

## 2. 三根支柱

| 支柱 | 内容 | 落地物 |
| --- | --- | --- |
| ① Verification 验证 | 让 agent 像用户一样真实运行应用、收集证据；**项目验证 skill + CLI + 行为级 Feature Map**（skill/CLI 提供控制，feature map 提供四问上下文：存在什么/用户如何到达/如何驱动/哪里容易骗人） | 项目验证 skill（`$efe-verify`、`templates/verify-*.md`）、验证 CLI 契约、`feature-map.tsv` 与 `features/*.md`、截图 / 布局 JSON、数据库回读、受控测试数据 |
| ② 高质量 Skills + Evals | 把工程标准 / 失败模式写成 skill；eval = skill 的单元测试（rubric、盲测、异构裁判、循环到 10/10） | 门闸文档、审核 skill、验收合同模板、skill eval rubric |
| ③ Agent 友好架构 + 硬约束 | 代码库结构、lint / 编译 / CI 等能让 CI 变红的硬约束；最短路径就是正确路径 | 分层与所有权、构建 / 测试、检查命令、CI 门禁 |

三根支柱缺一不可：只有验证没有硬约束，错误会反复出现；只有 skills 没有 eval，无法判断 skill 是否可靠；只有架构没有验证，无法证明功能真的工作。验证层由 `$efe-verify` 生成/维护的项目本地验证 skill 与行为级 feature map 落地（实际驱动真实运行构建、清理不删证据、随代码维护），证据交给 `flow_verify`/`ui_compare`/O03–O05；可选 `$efe-adversarial` 补充属性/随机探索与独立对抗审查。

## 3. 信任阶梯（Stage 0–5）

| Stage | 名称 | 人的角色 | 并行规模（建议） | 进入条件（通用） | 升级证据 |
| --- | --- | --- | --- | --- | --- |
| 0 | 盯每一步 Watch every step | 微观管理者 | 1～几个 | 无信任，逐条看输出 | — |
| 1 | 验证 Verification | 看证据，不再手动复现 | 1–2 | agent 能真实运行应用、产出可核验证据；有 feature map 初版 | 验证 CLI + feature map 可用；真实截图 / 回读 / 断言记录 |
| 2 | Skills 技能 | 教练 / 后座司机 | 2–3 | 失败模式写成 skill；三道闸可执行；S0–S8 / D1–D15 有记录 | 门闸文档 + 验收合同 + 门控报告 / JSON 样例 |
| 3 | Evals 评测 | 定标准、看分数 | 4–8 | 关键 skill 有 rubric / 盲测 / 异构裁判，循环到 10/10；硬约束 CI 必红 | skill eval 记录 10/10、无假阳性 / 假阴性；CI 硬约束全绿且能变红；连续 2 轮零 BLOCKER、零 MAJOR 验收 |
| 4 | 云端规模化 Cloud agents | 主厨 | 数十～数百 | 本地信任稳定、eval 通过、硬约束与锁完备、人工批准 | 串行约束（桌面锁 / 单写端 / 页面锁）完备；成本 / 额度可控；人类批准记录 |
| 5 | 自动合并 Auto-merge | 事后抽检、定方向 | 数百+ | 硬约束足够硬、eval 稳定、自动合并 / 回滚 / 审计、人类事后抽检与签认 | 自动合并 / 回滚 / 审计机制；人类抽检与签认记录 |

**升级规则**：

- 升级必须同时满足「证据齐全 + 人类确认」，不得由 agent 自签。
- 禁止跳级：Stage 2 未固化不要直接开 Stage 4 的并行规模；Stage 4 / 5 需要人类批准。
- 发现假阳性 / 假阴性时，降级并行规模并先固化检查 / skill，不靠加人解决。
- 任何阶段都不得绕过项目红线（凭据、数据安全、不可逆动作、人工签认等）。

### 3.1 O07 模型信任曲线成长评估（交付输出项）

O01–O10 中的 O07 要求交付时给出**基于实证**的模型信任曲线成长评估（分模型 / 任务 / 阶段），至少包含可比较样本量、趋势、信任升级依据与数据是否充分；机器模板与字段见 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) 与 `profiles/delivery/`。

- **缺数据直说**：`data_sufficient=false` 时必须写 `insufficient_data_note`，不得填写 `score` / `growth` / `confidence_score`，不得捏造分数或增长曲线。
- **不自动升权**：`auto_privilege_change` 必须为 `false`；任何 `upgrade_applied=true` 都必须有 `human_confirmed=true` 与 `confirmed_by`，信任升级仍由人类确认（见第 3 节）。
- **证据边界**：O07 是交付输出与人工评估材料，不是自动升级开关；机器只检查字段、数据不足声明与不自动升权，不能证明评估结论真实或完整。

## 4. 度量指标与阈值（建议）

| 指标 | 定义 | 升级阈值（建议） | 数据来源 |
| --- | --- | --- | --- |
| 门控通过率 | `pass=true` 的交付 / 总交付 | Stage 3 前连续 2 轮 ≥ 90% | `QUALITY_GATE_DECISION.json` |
| 假阳性率 | 审核 / 人类验收发现的「报告通过但实际缺陷」/ 通过项 | 0（Stage 3 前） | 审核缺陷单 / 返工记录 |
| 假阴性率 | 实际通过但被误判失败 / 阻塞 | 低且可解释；eval 中 0 | eval 记录 |
| skill eval 分数 | rubric 平均 / 最低分 | 全部 10/10 | `evals/<skill>/` |
| feature map 覆盖率 | 有 feature 记录且有证据 / 用例的范围内功能占比 | 100%（缺证据标未取证 + 负责人） | `feature-map.tsv` |
| 硬约束红率 | 集成前检查红次数 / 集成次数 | 0（红即不合入） | CI / 检查日志 |
| 返工轮次 | 同一交付打回轮次 | ≤ 1；≥ 2 触发升级 / 固化 | 审核记录 |
| 纠正固化率 | 重复纠正已落检查 / skill / 模板的比例 | 100% | `lessons-ledger.tsv` |

## 5. Eval = skill 的单元测试

- 心智模型：eval 是 agent / skill 的单元测试；不需要专门框架，严谨程度自定。
- 流程：
  1. 协调 agent 写 rubric（如 8 维：触发 / 输入读取 / 检查完整性 / 证据判定 / 缺陷定位 / 打回升级 / 输出格式 / 脱敏红线）与正负例集。
  2. 子 agent 在独立目录盲测（目录名不暴露正在被评测）；至少 2 个不同模型 / 底座跑同一用例集。
  3. 异构裁判模型按 rubric 打分交叉核对；分歧项由协调 agent 复核。
  4. 循环修复 skill → 重跑 eval，直到全部用例 10/10、无假阳性 / 假阴性；保留每轮记录。
- 通过标准：全部 10/10；负例全部拦截；正例全部通过；无红线违反；裁判一致。
- 未通过 eval 的 skill 只能作为人工审核辅助，不能作为规模化自动放行依据。
- 模板见 [`templates/skill-eval-rubric.md`](../templates/skill-eval-rubric.md)。

## 6. 纠正→固化、代码库即记忆、园丁

- **代码库就是记忆**：agent 会照抄看到的模式；反模式会像病毒扩散。最短路径必须就是正确路径。
- **每纠正一次就固化**：优先改代码库结构 / 静态分析 / CI，其次 rules / 自动审查，再 skills，最后 style guide；不能只口头纠正。
- **园丁（Gardener）**：每个团队需要园丁角色，持续删除技术债、保持一条铺好的路、发现坏模式立刻加 lint / 检查防扩散。
- **小而原子化的 PR**：一个 PR 只做一件事，便于回滚、定位和作为上下文；不交超大 PR。
- **Feature Map**：物化的记忆——有哪些功能、用户怎么到达、快捷键、DOM / 控件选择器、对应源码 / 证据 / 用例；由自动化 / 园丁维护。
- **验证 CLI**：可复现地运行应用、收集证据、断言、生成报告；不让每个 agent 临时写不同脚本。
- **学习循环（reflect / ruminate / meditate / correct）**：每次纠正/每波收尾做 reflect，先问能否结构化（lint/类型/脚本/检查/测试/模板），否则路由到 `lessons-ledger.tsv`、对应 skill、规则表/原则或 backlog；周期性 ruminate 挖掘历史模式、meditate 修剪合并与审查 skill；同类错误 ≥2 次用 correct 修到最高层并证明检查在旧错误上变红。详见 [`docs/04-self-loop.md`](./04-self-loop.md) §1.1、[`docs/10-engineering-principles.md`](./10-engineering-principles.md) 与 [`skills/efe-rsi/references/learning-loop.md`](../skills/efe-rsi/references/learning-loop.md)（由 `$efe-rsi` 执行）；不另起重复台账。
- **规则表**：维护“规则 → 由什么强制 → 落点”；规则在而检查不在 = 待结构化候选，不是已完成固化。

## 7. 反模式

- 不信任一个 agent 就开一百个（禁止无信任规模化）。
- 只靠 rules / Bugbot / skills / style guide，不做硬约束 / CI。
- 不做 eval 就把 skill 当自动放行依据。
- 让临时绕过、为绕过辩护的注释、死代码、重复定义扩散。
- 用「基本一致 / 允许 / 低差异 / 暂不 / 后续」掩盖未验证项。
- 把模拟当真实对接、把工具超时当 PASS / FAIL、把静态推断当实测。
- 跳过三道闸 / 审核直接提交人类验收。
