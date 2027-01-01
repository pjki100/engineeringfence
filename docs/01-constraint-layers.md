# 01 约束分层：优先投资能让 CI 变红的硬约束

> 来源：Lauren Tan（@poteto）的约束分层实践 + pstack `principle-encode-lessons-in-structure` / `correct` / `no-prose`。

## 1. 五层约束（从硬到软）

| 层 | 内容 | 性质 | 能否让 CI 变红 | 典型例子 |
| --- | --- | --- | --- | --- |
| ① 代码库结构 | 目录、模块边界、一个 feature 一个目录、最短路径就是正确路径 | 硬约束 | 能（结构 / import 检查） | 分层目录、纯函数边界、命名约定、禁止跨层 import、公共文件单一 owner |
| ② 静态分析 | lint / 编译 / 测试 / CI | 硬约束 | 能 | `mvn -DskipTests=false verify`、`yarn build`、`pnpm build:mp`、手写 SQL 只在 Mapper XML；单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery）；复杂/自定义 SQL 入 XML；禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；新业务表八字段（含 `del_flag`/`tenant_id NOT NULL`）、禁止 Mapper DDL、敏感信息扫描、证据存在性检查、`feature_id` 覆盖检查 |
| ③ Rules / 自动审查 | 规则文件、AI 代码审查、审核清单、生命周期自动接续（激活标记 + Capy hooks + 可移植常驻规则） | 软约束 | 不一定 | `AGENTS.md`、`CREW.md`、门闸文档、PR 审查、Captain 审核、`.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`hooks/efe-auto-trigger.js`（见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md)） |
| ④ Skills | markdown 流程 / playbook / 模板 | 软约束 | 不一定 | 审核 skill、验收合同模板、门控报告模板、检查脚本 |
| ⑤ Style guide | 人工评审风格指南 | 软约束 | 不能 | 审核清单、人工验收、代码风格偏好 |

**核心原则**：优先投资能让 CI 变红的硬约束（①②）。只有 rules / skills / style guide，代码库变垃圾只是时间问题。

> 自动触发/自动接续（激活标记、Capy hooks、常驻规则、技能 description 触发词）属于第 ③/④ 层软约束：帮助 agent 在正确节点加载正确技能与门禁，但不能替代 ①② 硬约束、脚本退出码、CI 与人工审批。

## 2. 为什么硬约束优先

- **软约束依赖 agent 记得**：rules 和 skills 会被上下文长度、模型能力、任务压力稀释；同一个错误会在不同线程重复出现。
- **硬约束让错误不可能发生**：lint 报错、类型错误、测试失败、CI 红灯，agent 必须修复才能合入。
- **代码库就是记忆**：agent 会照抄看到的模式。最短路径必须就是正确路径；反模式（临时绕过、为绕过辩护的注释、死代码、重复定义）会像病毒扩散。
- **可复现**：检查脚本和 CI 命令是审核者可以重跑的「杠杆」，而不是一次性口头检查。

## 3. 每纠正一次，先问「能不能变成硬约束」

当出现缺陷或重复纠正时，按以下顺序选择固化落点：

1. **① 代码库结构**：能否通过目录、模块边界、类型、接口设计让错误写不出来？
2. **② 静态分析 / CI**：能否加一条 lint、检查脚本、测试或 CI 门禁，让错误直接变红？
3. **③ Rules**：能否写进常驻规则文件，让 agent 每回合都看到？
4. **④ Skills / 模板**：能否写进流程、清单或模板，让下一次按步骤执行？
5. **⑤ Style guide**：最后才考虑人工评审提示。

> 只写进 skill 或风格指南不算固化完成；重复两次仍无硬约束动作，应升级处理。

**规则表与 `correct`**：在 `AGENTS.md` / `CREW.md` 或项目规则文档维护“规则 → 由什么强制 → 落点”表（示例见 [`docs/10-engineering-principles.md`](./10-engineering-principles.md) §1）。每次纠正按 `correct` 在能生效的最高层修：架构消除 → 类型/静态检查/CI（错误信息直接给出正确用法）→ 行为测试 → 文档/规则最后；证明新检查在真实历史错误上变红；规则已在却无强制 = 重复缺陷，当次修到最高层；错误已不可能发生就删规则。学习循环（reflect / ruminate / meditate / correct）见 [`docs/04-self-loop.md`](./04-self-loop.md) §1.1 与 [`skills/efe-review-rsi/references/learning-loop.md`](../skills/efe-review-rsi/references/learning-loop.md)。

## 4. 硬约束清单示例（HC-01～HC-14）

下面是一套可复用的硬约束清单。项目可按技术栈替换命令，但保留「检查命令 / 变红条件 / 落点」三列。

| ID | 硬约束 | 检查命令 / 方式 | 变红条件 |
| --- | --- | --- | --- |
| HC-01 | 后端单测通过 | Maven 根 `mvn -B -pl ruoyi-admin -am -DskipTests=false verify` | 退出码非 0 / 测试失败 / 零断言 / 跳过测试 |
| HC-02 | 前端构建通过 | PC 根 `yarn build:type && yarn build`；小程序根 `pnpm type-check && pnpm build:mp` | 退出码非 0 / 类型错误 |
| HC-03 | 手写/自定义 SQL 只在 Mapper XML；单表使用脚手架 MyBatis-Plus 封装 | `python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --json` | Java 注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段（`last/apply/inSql/notInSql/exists(sql)/having/setSql`）、无条件 Wrapper 更新/删除；单表 `BaseMapperPlus`/`IService`/`ServiceImpl`/Wrapper/`PageQuery` 与自定义 XML 允许 |
| HC-04 | 禁止 Mapper XML DDL | 同上（`SQL-XML-005`）并人工复核各模块 `src/main/resources/mapper/` | Mapper XML 出现 `CREATE/ALTER/DROP/TRUNCATE` 等 DDL；DDL 只能在 `script/sql` 迁移并按规范评审 |
| HC-05 | 禁止 SQL 字符串拼接/注入 | 同上（`SQL-XML-001`、`BE-SQL-001/002`）并复核各 Mapper XML 的 `${}` | Java 字符串拼 SQL、Wrapper 原始 SQL 片段、`${}` 拼接用户输入/动态表列/排序；动态列必须服务端白名单映射 |
| HC-06 | 逻辑删除默认与物理 DELETE 白名单 | 列出 `<delete` 语句、物理删除调用点与逻辑删除/恢复 SQL；核对 `tenant_id`/`del_flag` 前置条件 | 非白名单物理删除、无 WHERE 删除、通用删除路由；新业务默认 `del_flag` 逻辑删除，恢复/删除需带租户与前置状态 |
| HC-07 | 敏感信息扫描 | 扫描凭据、连接串、私有网络地址、敏感个人 / 客户字段 | 命中任一敏感模式 |
| HC-08 | 文件所有权 | `git diff --name-only --no-renames <baseline>..<被测 head>` 对照 `ownership.tsv`；`python3 tools/fence_gate.py ...` 校验每个改动文件恰好匹配一个 owner 且无多 owner 冲突 | 越界 / 公共文件非 owner / 多人同路径冲突 |
| HC-09 | 报告 / 门控一致性 | `python3 tools/fence_gate.py --root . --decision <path>`（字段、计数、报告/合同/交接/台账/所有权、证据存在且非空非占位、被测 head、阈值、交接/验收边界、显式适用性 N/A）；项目声明必跑 profile 时正式验收再跑 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <path> --json`（正式验收只接受 acceptance 预算 + 达标结果，baseline 不算验收；预检 `acceptance_satisfied=false`） | 退出码非 0 / 字段缺失 / 计数不一致 / 证据缺失/空/占位/过期 / 必需项 N/A 或被阻断 / 必跑 profile 缺包、空扫、失败、不适用、异常、声明矛盾或 baseline 冒充验收 |
| HC-10 | 链接 / 锚点 / JSON / TSV 有效 | 脚本检查相对链接、锚点、JSON 解析、TSV 列数；本仓库自检 `python -m unittest discover -s tests` | 缺失 / 解析失败 / 列数不一致 |
| HC-11 | 语言后门扫描 | 扫描「基本一致 / 大致 / 应该 / 大概 / 允许 / 低差异 / 暂不 / 后续 / 除了…都 / 忽略 / 无需」等模糊措辞 | 模糊豁免无证据 / 签认 |
| HC-12 | 模拟标记 | 检查模拟接口 `simulated: true`、UI 标识、SIM 卡、真实对接条件 | 缺任一标记 |
| HC-13 | 报告脱敏 | 扫描报告 / 截图 / 证据 | 敏感信息泄露 |
| HC-14 | 卡片证据匹配 | 检查每卡旧端 / 新端截图路径、同状态、未取证标记；`fence_gate.py` 只核对证据路径存在/非空/非占位/已提交，截图内容与同状态仍由 8 条清单 + 视觉复审 | 替代截图 / 未取证判一致 |

## 5. 落地建议

- **先跑通再上 CI**：新增检查必须先在现有代码上跑一遍并记录基线，避免一接入就全红导致团队绕过。
- **检查输出作为证据**：检查命令输出写入门控报告的 `RUN` 类证据，命中项必须修复或逐条解释。
- **不要用「历史遗留」跳过新增命中**：新增命中必须处理；历史问题单独建单排期。
- **检查脚本由园丁 / 协调者维护**：避免每个 worker 临时写不同脚本；检查命令本身也要有 eval（正例、负例、工具阻塞、零断言）。
- **结构优先于检查**：能通过目录、类型、接口让错误写不出来时，不要只加一条 grep。后端新业务表统一八字段（`id`/`tenant_id`/`create_dept`/`create_by`/`create_time`/`update_by`/`update_time`/`del_flag`），严格 MVC 单向依赖；单表使用脚手架 MyBatis-Plus 封装，手写/自定义 SQL 只在 Mapper XML；详见 [Java 规范](standards/backend.md)、[数据库规范](standards/database.md) 与 [backend profile](../profiles/backend/README.md)。
- **边界**：`fence_gate.py` 只核对材料中的机器可判事实，`fence_profiles.py` 只运行工具仓固定白名单的可信 profile 模块（不执行目标项目命令或脚本）；两者都不替代 8 条清单、视觉复审、业务正确性、模拟/真实对接判断与人工签认；所有权表/校验器是提交前检查，真正的写入权限由分支保护、凭证、DB 角色等执行端强制（OWASP Complete mediation），不能只靠提示词或表格。

## 6. 反模式

- 只靠 rules / Bugbot / skills / style guide，不做硬约束和 CI。
- 把检查写成一次性口头提醒，没有可重跑命令。
- 检查命令没有负例，永远返回 0（假阴性）。
- 为了通过检查而删除 / 弱化既有测试，或用 `@Disabled` 掩盖失败。
- 让临时绕过、为绕过辩护的注释、死代码留在代码库里。

## 7. 外部依据与适用边界

以下为公开一手资料中与实证缺陷直接相关的做法；具体数值均为原文示例/实现选择，不是行业标准，不照搬数字或自治程度。

| 来源（公开 URL） | 已落到哪条现有检查 / 模板 | 适用边界 |
| --- | --- | --- |
| GitHub Docs — [required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) / [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) | 最新被测 head；旧提交、跳过、未跑不算通过；`fence_gate.py` 的 head/证据/阈值检查 | 平台规则只是示例；本地门禁需自行实现同等语义并测试 |
| Anthropic — [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | RESULT 至少一条环境终态回读（DB/API），不只看截图/自述；能力集与回归集分开 | 自动评分可能误判；分数与证据仍需抽读原始记录 |
| OpenAI — [Harness engineering](https://openai.com/index/harness-engineering/) | 复发项优先变脚本/检查（`lessons-ledger` verified 须落 ①/②）；错误信息带修复指引 | 原文自述依赖其仓库结构，不照搬自治/自动合并程度 |
| Google SRE — [Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/) / [Handling Overload](https://sre.google/sre-book/handling-overload/) | 同一错误签名连续两次无新信息则停止自动重试，转 BLOCKED/升级，不跳过修复（REV-04） | 重试次数/预算由项目自定，原文数字不是标准 |
| OWASP GenAI — [LLM06:2025 Excessive Agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/) | 权限在执行端强制（分支保护/凭证/DB 角色）；高影响动作人工审批 | 日志/限流只限损害，不防过度代理；低风险可逆动作不必一律审批 |
| Boris Cherny — [This is how I use Claude Code today](https://x.com/bcherny/status/2135821781680509089)（[线程整理](https://threadreaderapp.com/thread/2135821781680509089)，2026-12-23 UTC） | S7 验收合同写目标+信号源+阈值+频率；D9/第三道闸给正常+故意失败 verify 样例；S0/S6 补非目标与必要边界；复核意见写位置/复现条件 | 仅采用与现有 S/D 检查兼容的增量，不新增审批或自动放权；原文以公开线程为准 |
| [pstack](https://github.com/cursor/plugins/tree/main/pstack) / [brainmaxxing](https://github.com/poteto/brainmaxxing)（MIT，Lauren Tan） | 工程原则与 `correct` 最高层固化、`encode-lessons-in-structure`、`attack-the-premise`、`prove-it-works`、`explain-the-number` 等；规则表与学习循环 | 中文改写进 `docs/10-engineering-principles.md` 与 `docs/04-self-loop.md` §1.1；不采用无人工阻塞/自动合并等与红线冲突部分；版权归属见 `THIRD_PARTY_NOTICES.md` |
| [how](https://github.com/poteto/how)（MIT，Lauren Tan） | 代码解释与多视角架构批判 rubric | 改写为 `$efe-how`；只读输入，不替代审核与验收 |
| [bombadil](https://github.com/antithesishq/bombadil)（MIT，Antithesis）与 hegel / hegel-review | 属性测试、随机/组合探索、失败 trace 复现/收缩、PBT 审查清单 | 改写为 `$efe-adversarial` 可选能力；不随附二进制/不设强制依赖；工具缺失记 `BLOCKED_TOOL`/未运行 |
| [verification-skill-example](https://github.com/poteto/verification-skill-example)（无 LICENSE） | 项目本地验证 skill + 行为级 feature map（四问、sweep 顺序、proof bar）的结构与做法 | **只学结构与做法，未复制原文/示例内容**；改写为 `$efe-verify` 与 `templates/verify-*.md`，对接 `flow_verify`/`ui_compare`/O03–O05 |
| [noodle](https://github.com/poteto/noodle)（MIT，Lauren Tan） | 多 agent 编排/角色分工/失败时间盒、plan/execute/quality/refine/review/adversarial-review/testing/debugging、UI/交互打磨清单 | 改写进 `$efe-swarm`、`$efe-playbooks`、`$efe-review-rsi/references/ui-quality-checklist.md`；不引入 Noodle 运行时、自动合并或夜间自动发布 |
