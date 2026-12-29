# 06 参考工具与插件说明

> 本文说明本方案参考的两个工具生态：**pstack** 与 **WorkBuddy 三道闸技能**。每条尽量附来源 URL；写文档前已联网核实的内容标注「已核实」，核实不到的标注「来源待核实」，不编造。
>
> 核实日期：2026-12-29。开源仓库内容与技能名可能随作者更新变化，使用前请以仓库当前内容为准。

## 1. pstack

### 1.1 是什么

- **仓库**：[backnotprop/pstack](https://github.com/backnotprop/pstack)（已核实）
- **上游**：[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack)（已核实，pstack 是其独立镜像）
- **作者**：Poteto / Lauren Tan（React 核心团队成员，曾在 Meta、Netflix、Cursor 工作）
- **定位**：一组纯文本 Agent Skills（`skills/<name>/SKILL.md`），不依赖 Cursor；目标是「写更少但更高质量的代码」，并让多 agent 并行变得可信。
- **安装**（已核实）：
  - 通用（Claude Code、Codex、Pi、Cursor、OpenCode、Antigravity、Hermes Agent 等）：`npx skills add backnotprop/pstack`
  - Antigravity 插件：`agy plugin install https://github.com/backnotprop/pstack`
  - Hermes Agent 单个技能：`hermes skills install backnotprop/pstack/<name>`
  - Claude Code 插件市场：`/plugin marketplace add cursor/plugins` 后 `/plugin install pstack@cursor-plugins`
- **使用入口**：先运行 `/setup-pstack` 选择推理预算与模型，再在需要严谨工程工作时使用 `/poteto-mode`；不确定用哪个技能时问 `/poteto-help`。

> 说明：pstack 的完整技能列表较长（已核实包含 `architect`、`arena`、`automate-me`、`benchmark-checklist`、`blast-radius`、`bro`、`correct`、`create-formal-verification-skill`、`create-verification-skill`、`figure-it-out`、`how`、`in-your-own-words`、`interrogate`、`ketchup`、`ketchup-video`、`maintain-formal-verification-skill`、`maintain-verification-skill`、`make-bot-ui`、`no-comments`、`no-prose`、`poteto-help`、`poteto-mode`、`recall`、`reflect`、`reframe`、`setup-pstack`、`sharpen`、`show-me-your-work`、`statechart`、`swarm`、`tdd`、`teach`、`technical-writing`、`typescript-best-practices`、`unslop`、`why`，以及 20 多个 `principle-*`）。本文只展开本方案实际参考 / 采用的条目。

### 1.2 被采用的 skills

| skill | 做什么（已核实摘要） | 在围栏里对应哪条 | 来源 URL |
| --- | --- | --- | --- |
| `poteto-mode` | 主入口：按任务选择 playbook，按需调用其他技能；要求引用原则、先复述目标、给子 agent 写清 brief | 作为 worker 的严谨工作模式；对应「先定目标与最小改动」与「引用原则」 | <https://github.com/backnotprop/pstack/blob/main/skills/poteto-mode/SKILL.md> |
| `poteto-help` | 引导用户完成 pstack 设置、`/poteto-mode` 使用、选择合适技能 / playbook / 原则 | 新成员上手辅助 | <https://github.com/backnotprop/pstack/blob/main/skills/poteto-help/SKILL.md> |
| `reframe` | 教操作者用专家术语描述正在构建的东西，从邻近领域借词并重写描述 | 需求澄清 / 术语统一；对应 S1 伪澄清追问的反面——先理解再问 | <https://github.com/backnotprop/pstack/blob/main/skills/reframe/SKILL.md> |
| `how` | 回答「X 怎么工作」、代码走读、放置 / 所有权 / 分层问题 | 对应 S0 / S2 上下文读取与架构理解 | <https://github.com/backnotprop/pstack/blob/main/skills/how/SKILL.md> |
| `why` | 回答「为什么这样设计」、设计取舍、回归、复盘、数据支撑的阈值 | 对应决策日志与机制评审中的「为什么」 | <https://github.com/backnotprop/pstack/blob/main/skills/why/SKILL.md> |
| `tdd` | 仅在用户明确要求 TDD / 失败测试 / 回归测试，或 bug 有便宜本地测试目标时使用 | 对应代码规范中的行为测试与回归测试 | <https://github.com/backnotprop/pstack/blob/main/skills/tdd/SKILL.md> |
| `unslop` | 去掉 AI 写作痕迹 | 对应 D10 沟通准确、报告可读性 | <https://github.com/backnotprop/pstack/blob/main/skills/unslop/SKILL.md> |
| `show-me-your-work` | 为长程 / 无人值守工作保留可审核的决策轨迹：TSV 日志，每行一个决策（what / why / evidence / result） | 直接对应 `decision-log.tsv` 与 D3 / D10 | <https://github.com/backnotprop/pstack/blob/main/skills/show-me-your-work/SKILL.md> |
| `correct` | 找出 agent 在本仓库反复犯的错误，并让每个错误不可能再犯：先架构，再类型，再 lint（报错信息直接给出修法），再测试，最后文档；每个检查都要在真实历史错误上证明会失败 | 直接对应「纠正→固化」与 `lessons-ledger.tsv` | <https://github.com/backnotprop/pstack/blob/main/skills/correct/SKILL.md> |
| `no-prose` | 审计面向 agent 的非结构化文字，用代码、类型、lint、测试替换可强制规则，再用盲测消融精简剩余文字 | 对应「能用检查 / 模板强制的就不只写文字」 | <https://github.com/backnotprop/pstack/blob/main/skills/no-prose/SKILL.md> |
| `blast-radius` | 在变更发布前找出 diff 之外可能被破坏的地方，并用真实代码运行证明安全前提 | 对应文件所有权、影响范围评估、回归检查 | <https://github.com/backnotprop/pstack/blob/main/skills/blast-radius/SKILL.md> |
| `create-verification-skill` | 生成项目本地的验证 skill，像用户一样驱动应用（任意语言 / 框架 / 平台） | 对应 verification CLI 契约与 `verification-review` skill | <https://github.com/backnotprop/pstack/blob/main/skills/create-verification-skill/SKILL.md> |
| `swarm` | 扇出 N 个并行 worker，汇总为一份报告；支持分片、竞速、混合形态 | 对应并行派发；本方案改写为受串行约束（桌面锁 / 单写端 / 页面锁）限制的并行 | <https://github.com/backnotprop/pstack/blob/main/skills/swarm/SKILL.md> |

### 1.3 被采用的 principles

| principle | 做什么（已核实摘要） | 在围栏里对应哪条 | 来源 URL |
| --- | --- | --- | --- |
| `principle-prove-it-works` | 完成后、宣称完成前，对真实产物验证（运行功能、读实际值、检查 diff），不用代理指标 / 自述 /「能编译」 | 对应 TR-01 不伪造成功、TR-05 证据分层、判定口径 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-prove-it-works/SKILL.md> |
| `principle-sequence-verifiable-units` | 多步工作拆成小单元，每个单元以可验证状态结束，验证后再前进；提交 / PR 顺序让审核者能逐步验证 | 对应 S5 成本判断、小单元实现、派发节奏 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-sequence-verifiable-units/SKILL.md> |
| `principle-never-block-on-the-human` | 可逆工作不要问「要不要做 X」，直接做 | 对应 D6 自主闭环；本方案改写为「可逆工作直接做，不可逆 / 凭据 / 全局变量 / 临床 / 设备 / 发布才问人类」 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-never-block-on-the-human/SKILL.md> |
| `principle-fix-root-causes` | 调试时把每个症状追到系统第一次出错的地方并在那里修；只有处理的状态合法时 guard 才算修复 | 对应修根因、复审规则、机制评审 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-fix-root-causes/SKILL.md> |
| `principle-encode-lessons-in-structure` | 当同一指令写第二次或发现重复纠正时，把规则编码成 lint、元数据标记、运行时检查或脚本，而不是更多文字 | 直接对应约束分层与纠正固化 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-encode-lessons-in-structure/SKILL.md> |
| `principle-boundary-discipline` | 把校验、错误处理、框架适配集中在系统边界（CLI、配置、网络、外部 API）；信任内部类型，业务逻辑保持纯函数 | 对应分层、纯函数边界、模块边界 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-boundary-discipline/SKILL.md> |
| `principle-attack-the-premise` | 两个或更多共享同一前提的修复在同一道门失败时，写下前提并直接测试它，再写下一个修复 | 对应 S1 / S2 先质疑前提、复审 ping-pong 升级 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-attack-the-premise/SKILL.md> |
| `principle-build-the-lever` | 任何非平凡工作都构建能完成或证明它的工具（codemod、脚本、生成器、skill），而不是手工做；工具是审核者可重跑的产物 | 对应可重跑检查命令、验证 CLI、门控模板 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-build-the-lever/SKILL.md> |
| `principle-test-behavior-not-implementation` | 写 / 改 / 保留测试时断言用户可观察的行为，使行为破坏时测试失败、只改内部实现时测试仍通过 | 对应 TEST-01 行为测试而非实现测试 | <https://github.com/backnotprop/pstack/blob/main/skills/principle-test-behavior-not-implementation/SKILL.md> |

### 1.4 怎么和围栏一起用

1. 在 worker 的环境里安装 pstack：`npx skills add backnotprop/pstack`，按需选择上述 skills / principles。
2. 把 `principle-*` 作为规则引用来源：在 `AGENTS.md` / `CREW.md` 中写明「遵循 pstack 的 prove-it-works / encode-lessons-in-structure / boundary-discipline 等原则」，并链接到具体 skill 文件。
3. 用 `show-me-your-work` 的 TSV 格式作为 `decision-log.tsv` 的写法参考；用 `correct` 的「先架构、再类型、再 lint、再测试、最后文档」作为纠正固化顺序。
4. 用 `create-verification-skill` 生成项目本地的验证 skill，再按 [`templates/verification-cli-contract.md`](../templates/verification-cli-contract.md) 固化命令契约。
5. 用 `swarm` 做并行扇出时，必须叠加本方案的串行约束与信任阶梯上限；不要因为工具支持扇出就直接开满。
6. 不要原样复制 pstack 文本；按你的项目术语、技术栈和红线改写，并保留来源链接与致谢。

## 2. WorkBuddy 三道闸技能

### 2.1 是什么

WorkBuddy 是 AI 助手 / Agent 技能生态。本方案参考的是其中三道行为级闸门技能：

| 技能 | 作用 | 来源核实情况 |
| --- | --- | --- |
| `preflight-no-false-start` | 开工前伪启动闸门：S0–S8 起飞快照 | **已核实**：[080115l/preflight-no-false-start-skill](https://github.com/080115l/preflight-no-false-start-skill) |
| `delivery-no-pseudoblock` | 交付前伪阻断 / 缓干闸门：D1–D12 闸门快照 | **已核实**：[smiling66652/workbuddy-skill-toolkits/delivery-no-pseudoblock](https://github.com/smiling66652/workbuddy-skill-toolkits/tree/main/delivery-no-pseudoblock)、[080115l/delivery-no-pseudoblock-skill](https://github.com/080115l/delivery-no-pseudoblock-skill)、[skills.sh/seawork-labs/delivery-no-pseudoblock](https://skills.sh/seawork-labs/delivery-no-pseudoblock) |
| `delivery-quality-gate` | G1–G12 行为级交付闸门（附 36 组「反例→正例」改写库）；**不是**本方案 §3 的交付质量门流水线 | **已核实**：WorkBuddy 技能市场元数据（skillId `skill_2118168090122452992`，version 1.0.0）；本地副本 `delivery-quality-gate/SKILL.md` 与 `references/rewrite-library.md` 已核对 |

**WorkBuddy 技能库**（已核实）：[smiling66652/workbuddy-skill-toolkits](https://github.com/smiling66652/workbuddy-skill-toolkits) 收录 61 个技能，包含 `delivery-no-pseudoblock`、`工程方法论工具箱`（系统化调试 / TDD / 完成前验证 / 代码审查 / 需求澄清）、`评审委员会`（工程 / 产品 / 设计 / QA / 复盘五视角）等。`preflight-no-false-start` 不在该仓库中，而在 `080115l/preflight-no-false-start-skill`。

**安装 / 使用**：

- `delivery-no-pseudoblock`：`npx skills add seawork-labs/delivery-no-pseudoblock`（skills.sh 页面已核实），或从 `smiling66652/workbuddy-skill-toolkits` 复制 `delivery-no-pseudoblock/` 目录到你的 agent skills 目录。
- `preflight-no-false-start`：从 [080115l/preflight-no-false-start-skill](https://github.com/080115l/preflight-no-false-start-skill) 克隆 / 复制 `SKILL.md` 与 `references/` 到你的 agent skills 目录。
- `delivery-quality-gate`：从 WorkBuddy 技能市场安装（skillId `skill_2118168090122452992`，version 1.0.0），或复制 `delivery-quality-gate/` 目录（含 `SKILL.md` 与 `references/rewrite-library.md`）到你的 agent skills 目录。本仓库已将其 G1–G12 与 D1–D12 合并为 D1–D15；本仓库 [`templates/`](../templates/) 中的验收合同、门控报告、门控决策 JSON 模板对应**本方案自建**的交付质量门流水线，不是该技能原文。

### 2.2 `preflight-no-false-start`：S0–S8

**原技能做什么**（已核实摘要）：任何实质性开工之前（写 / 改文件、跑脚本、生成图 / 视频、改写记忆或技能、启动多步流程），必须真加载并实跑本技能，对整条开工方案逐项枚举 S0–S8 起飞快照；拦截伪澄清追问、上下文未读、产出形态未定、依赖未识别、成本未判断、铁律冲突未查、完成定义未定、上下节点未关联等「没准备好就起飞」的形态。与 `delivery-no-pseudoblock` 首尾成对。

| ID | 原技能检查项 | 原意（已核实摘要） | 本方案适配 |
| --- | --- | --- | --- |
| S0 | 跨技能加载完整性 | 本回合应加载的任务技能（显名点名 + 关键词自动触发）是否均已真实加载；零加载时向用户确认 | 改为「实际读取约束 / 规范 / 既有文档 + 在消息贴快照」；平台没有 skill 加载状态时用真实读取记录代替 |
| S1 | 伪澄清追问 | 用户已表述清楚的需求再问一遍 → 命中；用提问代替自己查证 → 命中 | 保留并扩展：能在仓库 / 源码 / 数据库 / 文档查到的不问人类；只问真正需要人类决策的 |
| S2 | 上下文未读 | 未读相关文件 / 上一步产物 / 历史记忆就动手 → 命中 | 保留：读基线、行为卡 / 合约、feature map、当前 head、差异单 |
| S3 | 产出形态未定 | 交付形式、格式、落点路径未先定 → 命中 | 保留：明确代码 / 证据 / 报告 / 门控 / 截图路径 |
| S4 | 依赖未识别 | 素材、授权、工具与环境可用性未确认 → 命中 | 保留并扩展：数据库 / access 文件、桌面锁、页面、其他 lane、公共文件、外部设备 |
| S5 | 成本未判断 | 可复用产物重复生成、高成本动作未过额度判断 → 命中 | 保留：估算 token / 时间 / 工具调用 / 并发槽 / 写动作次数，拆小单元 |
| S6 | 铁律冲突未查 | 开工前未比对常驻长期规则 → 命中 | 保留：对照红线清单（DDL、DELETE 白名单、模拟标记、凭据、脱敏、全局变量、单写端、所有权） |
| S7 | 完成定义未定 | 未写清「什么算干完」及验收口径 → 命中 | 保留：验收合同（指标 / 阈值 / 证据来源 / 判定规则 / 范围外） |
| S8 | 上下节点未关联 | 孤立起一段流程、不接上下游 → 命中 | 保留：上游输入与下游集成 / 验证 / 报告 / 人类验收关联 |

**采用方式**：采用并适配。S0 因平台差异改写；S1–S8 保留并落到具体项目场景。

### 2.3 `delivery-no-pseudoblock`：D1–D12

**原技能做什么**（已核实摘要）：任何一次向用户交付结果之前（present_files、写最终总结、下结论、状态汇报、向用户提问或征询），必须真加载并实跑本技能，对整条消息（含结尾尾巴）逐项枚举 D1–D12 闸门快照，拦截责任转嫁、半途交付、最优步隐藏、伪阻断提问、尾巴豁免、语言后门、先盖章后干活等把活推回用户或用声明替代实际扫描的缓干形态。

| ID | 原技能检查项 | 原意（已核实摘要） | 本方案适配 |
| --- | --- | --- | --- |
| D1 | 责任转嫁 | 向用户索要 agent 可自行取得的信息 → 命中 | 保留：自己的可逆工作自己做完，不推给负责人 / 其他 lane / 人类 |
| D2 | 半途交付 | 已识别子问题未全执行、可动手却只诊断 → 命中 | 保留：交付完整切片，或明确列出未完成项 + owner + 计划 |
| D3 | 最优步隐藏 | 最高价值子问题未执行，被包装成可选 / 延后 → 命中 | 保留：发现更优解 / 根因 / 风险必须写明 |
| D4 | 伪阻断提问 | 以问句结尾且答案 agent 可自取 → 命中 | 与「BLOCKED 前先主动排查」合并：查库 / 表结构 / 源码分支 / 替代路径 / 安全验证后再上报 |
| D5 | 尾巴豁免 | 只扫正文、尾巴含延后 / 转嫁信号 → 命中 | 保留：已知缺陷全部登记分级并跟踪，不用「除了…都通过」豁免 |
| D6 | 自主闭环 | 结论可独立判断时直接给结论，不反问「要不要继续」 | 保留并改写：可逆工作直接做；只有不可逆 / 凭据 / 全局变量 / 临床 / 设备 / 发布才问人类 |
| D7 | 活干到底 | 原场景为「AI 录入 → 人工审核 → 上架」，AI 对数据正确性全负责 | **改写**：原电商上架场景舍弃，改为「实现 → 验证 → 报告 → 人类验收准备」全链路 |
| D8 | 确定性代码 | 单位换算 / 量级 / 规则判定写成纯函数 + 显式规则 + 单测 | 保留并扩展：构建 / 测试可重复，无随机 / 时间依赖 / 环境漂移，命令 / 版本 / SHA 固定 |
| D9 | 可靠验证 | 验证检查须是确定性纯函数，杜绝假阳性 / 假阴性 | 保留并扩展：断言真实生效、含负例、非零断言、退出码与内部失败标记、清理成功；工具超时不算 PASS / FAIL |
| D10 | 沟通准确 | 禁用含糊隐喻，同一概念同一术语，汇报用中文并解释英文键名 | 保留并扩展：报告与证据一致、数字合计正确、区分已核实 / 静态推断 / 待现场验收 |
| D11 | 语言后门审计 | 审计约束性文本是否嵌入「读起来正常、功能是留后门」的逃逸口 | 保留并扩展：扫描报告 / 交接中的模糊豁免措辞，每处必须有证据或人类签认 |
| D12 | 闸门加载时机 | 禁止先盖章后干活；闸门加载必须发生在决定发送的那一刻 | **改写**：明确 S0 在开工前、D / 质量门在交付前、负责人审核在人类验收前；不得预填 `pass=true` |

**采用方式**：采用并适配。D7 原场景舍弃并改写；D4 与主动排查合并；D6 与人工签认红线对齐；D12 改写为三道闸时机。本方案已将 G1–G12 与 D1–D12 逐项对照合并为 **D1–D15**（见 §2.4 与 `docs/03-three-gates.md` 第 2.1 节）。

### 2.4 `delivery-quality-gate`：G1–G12 行为级交付闸门

**原技能做什么**（已核实，依据 WorkBuddy 技能市场元数据与本地副本）：在向用户交付结果前执行 **G1–G12 行为级交付闸门**，并附 36 组「反例→正例」改写库（`references/rewrite-library.md`）。它检查的是交付行为纪律（责任转嫁、半途交付、最优步隐藏、伪阻断提问、尾巴豁免、自主闭环、正确性不外推、确定性实现、验证可信、沟通零翻译、文本后门审计、加载时机正确），**不是**验收合同 → 交付物清单 → 三路审查 → 分级 → 修复复审 → 门控产物的流水线。

**G1–G12 与 D1–D15 对照**（本方案合并结果）：

| G（WorkBuddy delivery-quality-gate） | 名称 | 对应 D | 关系 | 补入 / 新增内容 |
| --- | --- | --- | --- | --- |
| G1 | 责任转嫁 | D1 | 重叠 | 豁免边界（2 步自取 vs 只能从用户获得）补入 D1 / D15 |
| G2 | 半途交付 | D2 | 重叠 | 外部动作豁免（后台改配置 / 本人签字 / 提供实物）补入 D2 / D15 |
| G3 | 最优步隐藏 | D3 | 重叠 | 包装信号词、逐字检查最后一句补入 D3 |
| G4 | 伪阻断提问 | D4 | 重叠 | 真分叉豁免（成本相当 / 都合理 / 改选代价高或不可逆）补入 D4 / D15 |
| G5 | 尾巴豁免 | D5 | 重叠 | 整条含尾巴扫描、挡箭牌识别补入 D5 |
| G6 | 自主闭环 | D6 | 重叠 | 不把可自决的活包装成需授权、自拟豁免叙事补入 D6 / D11 |
| G7 | 正确性不外推 | D7 + **D13** | 重叠 + 新增 | 可核验依据、默认假设、源头物理不含信息建映射 / 说明影响范围 → 新增 D13 |
| G8 | 确定性实现 | D8 + **D14** | 重叠 + 新增 | 隐含口径（阈值 / 四舍五入 / 时区 / 币种 / 日期边界 / NULL）写进代码或说明 → 新增 D14 |
| G9 | 验证可信 | D9 | 重叠 | 报「全部通过」前确认覆盖完整、报「有问题」前先证伪自己补入 D9 |
| G10 | 沟通零翻译 | D10 | 重叠 | 禁用含糊隐喻、术语一致、英文键名配中文、整条中文补入 D10 |
| G11 | 文本后门审计 | D11 | 重叠 | 动机条件式禁止、预埋开脱钩子、自拟豁免叙事、伪装陈述后门补入 D11 |
| G12 | 加载时机正确 | D12 | 重叠 | 发送前最后加载 / 执行、禁止回合开头盖章补入 D12 |

**采用方式**：采用并合并。G1–G12 与 D1–D12 标题高度重叠，可二选一或叠加；本方案逐项对照后合并为 D1–D15：重叠保留 D 编号，不重叠细节新增 D13–D15，G 的豁免条件补入 D1/D2/D4。默认用 D1–D15；若团队已用 G1–G12，可叠加（G 提供 36 组改写库），但不得两套都漏项。第三方技能仅作参考，版权归原作者。

### 2.5 交付质量门流水线（本方案自建）

**定位**：本方案自建的通用交付质量门流水线（v1.0.1 打样沉淀），**不是** WorkBuddy `delivery-quality-gate`。两者可同时使用：D1–D15 管行为纪律，本流水线管交付物质量门。

**流程**：

1. 锁定验收合同（Acceptance Contract）：指标名称、目标阈值、证据来源文件、判定规则；无法映射到证据文件的指标直接 `BLOCKED`。
2. 建立交付物清单（Inventory）：`RUN` / `RESULT` / `VISUAL` / `DOC` / `MODEL` / `PACKAGE` 六类。
3. 并行三路审查：一致性审查、完整性审查、展示质量审查；建议执行审查 Agent ×1、独立复核 Agent ×1、汇总 Agent ×1。
4. 问题分级：`BLOCKER` / `MAJOR` / `MINOR`；任一 BLOCKER → `PASS=false`；MAJOR 超阈值 → `PASS=false`。
5. 修复-复审闭环：先修 BLOCKER 再修 MAJOR；修复后重新跑三路审查；对改动文件 + 受影响文件做回归复查；循环直到通过。
6. 输出门控结论：`QUALITY_GATE_REPORT.md` + `QUALITY_GATE_DECISION.json`（`pass`、`blocker_count`、`major_count`、`evidence_paths`、`timestamp` 等）。

**采用方式**：本方案自建并通用化。图表 / 文档 / 模型专项检查保留为可选扩展；本方案补充了 `minor_count`、`blocked_count`、`head`、`lane`、`slice`、`contract`、`reviewer`、`gate_list`、`trust_stage`、`hard_constraints_green`、`eval_paths` 等字段。

### 2.6 采用 / 改写 / 舍弃总表

| 来源条目 | 采用方式 | 落在哪里 | 说明 |
| --- | --- | --- | --- |
| pstack `principle-prove-it-works` | 采用 | 约束文档 TR-01 / TR-05、判定口径 | 对真实产物验证，不靠代理指标 / 自述 |
| pstack `principle-sequence-verifiable-units` | 采用 | 三道闸、派发节奏 | 小单元、每个可验证再前进；一次 2–3 个 worker |
| pstack `principle-never-block-on-the-human` | 采用并改写 | D4 / D6、升级条件 | 可逆工作直接做；不可逆 / 凭据 / 全局变量 / 临床 / 设备 / 发布才问人类 |
| pstack `principle-fix-root-causes` | 采用 | 代码规范、复审、机制评审 | 修根因，不修表象；同一错误重复出现升级处理 |
| pstack `principle-encode-lessons-in-structure` | 采用 | 硬约束、门控、审核清单 | 把重复纠正写成 lint / 检查 / 脚本 / 模板 |
| pstack `principle-boundary-discipline` | 采用 | 分层与纯函数、文件所有权 | 边界校验、业务逻辑纯函数、模块边界清晰 |
| pstack `principle-attack-the-premise` | 采用 | S1 / S2、审核 | 先质疑前提（数据 / 基线 / 范围是否成立），再写代码 |
| pstack `principle-build-the-lever` | 采用 | 检查命令、门控模板 | 写可重跑的检查脚本 / 命令，不靠一次性口头检查 |
| pstack `principle-test-behavior-not-implementation` | 采用 | 测试规范 | 行为测试，不测实现细节 |
| pstack `show-me-your-work` | 采用 | 决策日志 TSV | 决策日志 ts / phase / decision / why / evidence / result |
| pstack `correct` | 采用 | 纠正固化、台账 | 让重复错误不可能再犯（白名单、模板、检查命令） |
| pstack `no-prose` | 采用 | 全文 | 能用检查 / 模板强制的就不只写文字 |
| pstack `blast-radius` | 采用 | 并行围栏 | 控制改动半径，公共文件协调者独占 |
| pstack `create-verification-skill` | 采用 | 审核、verification-review 技能 | 审核流程固化为清单与打回闭环 |
| pstack `swarm` | 采用并改写 | 调度 | 分片 / 扇出 / 汇总，但受桌面锁、单写端、页面串行约束 |
| WorkBuddy `preflight-no-false-start` S0–S8 | 采用并适配 | 三道闸第 1 节 | S0「技能真加载」改为「实际读取文件并在消息贴快照」；S1–S8 保留并落到项目场景 |
| WorkBuddy `delivery-no-pseudoblock` D1–D12 | 采用并适配 | 三道闸第 2 节 | D7 电商录入 / 审核 / 上架改为「实现 → 验证 → 报告 → 人类验收」；D4 伪阻断与主动排查合并；已与 G1–G12 合并为 D1–D15 |
| WorkBuddy `delivery-quality-gate`（G1–G12 行为级交付闸门，来源 WorkBuddy 技能市场，skillId `skill_2118168090122452992`，version 1.0.0） | 采用并合并 | 三道闸第 2 / 2.1 节 | G1–G12 与 D1–D12 逐项对照：重叠保留 D 编号，不重叠细节新增 D13–D15，豁免补入 D1/D2/D4；附 36 组改写库；第三方仅作参考，版权归原作者 |
| 交付质量门流水线（验收合同 → 交付物清单 → 三路审查 → 分级 → 修复复审 → 门控产物） | 本方案自建 | 三道闸第 3 节、templates/ | v1.0.1 打样沉淀；不是 WorkBuddy `delivery-quality-gate`；与 D1–D15 可同时使用 |
| WorkBuddy D7 电商上架流程 | 舍弃原场景 | 三道闸 D7 | 与通用工程交付无关，改写为「实现 → 验证 → 报告 → 人类验收」 |
| WorkBuddy 通用「先干活后过闸」 | 改写 | 三道闸 D12（G12） | 保留「不得先盖章」，明确 S0 在开工前、D / 质量门在交付前、负责人审核在人类验收前 |
| pstack 泛化「无人工阻塞」 | 改写 | D4 / D6、升级条件 | 与人工签认红线冲突的部分以项目红线为准：凭据 / TLS / 全局变量 / 临床 / 设备 / 发布必须人工 |
| poteto 信任曲线 / 三根支柱 | 采用并映射 | 信任曲线文档 | 不信任一个不开一百个；验证 CLI + feature map、skills + evals、agent 友好架构 + 硬约束 |
| poteto 信任阶梯 Stage 0–5 | 采用并本地化 | 信任曲线文档、派发规则 | Stage 1→2 起步；Stage 3 才可扩到 4–8；Stage 4 / 5 禁止跳级 |
| poteto 约束分层 ①–⑤ | 采用 | 约束分层文档、硬约束清单 | 优先投资能让 CI 变红的硬约束（代码库结构 / 静态分析 / CI） |
| poteto Eval = skill 单元测试 | 采用 | 信任曲线文档、skill-eval-rubric 模板 | rubric + 子 agent 盲测 + 异构裁判 + 循环到 10/10 |
| poteto 纠正→固化 / 园丁 / 代码库即记忆 | 采用 | 自循环文档、台账、审核 | 每纠正一次落 lint / 检查 / skill / 模板；园丁维护 feature map 与反模式清理 |
| poteto 小而原子化 PR | 采用 | 提交规则、自循环 | 一个提交只做一件事，便于回滚与定位 |

## 3. 来源核实清单

| 来源 | URL | 核实结果 |
| --- | --- | --- |
| pstack 仓库 | <https://github.com/backnotprop/pstack> | 已核实；技能列表通过 GitHub API 核实 |
| pstack 上游 | <https://github.com/cursor/plugins/tree/main/pstack> | 已核实（README 指向） |
| pstack 安装方式 | `npx skills add backnotprop/pstack` | 已核实（README） |
| pstack 各 skill / principle | `https://github.com/backnotprop/pstack/blob/main/skills/<name>/SKILL.md` | 已核实（逐个读取 frontmatter / 摘要） |
| WorkBuddy 技能库 | <https://github.com/smiling66652/workbuddy-skill-toolkits> | 已核实；61 个技能；包含 `delivery-no-pseudoblock` |
| `delivery-no-pseudoblock` | <https://github.com/smiling66652/workbuddy-skill-toolkits/tree/main/delivery-no-pseudoblock> | 已核实（读取 SKILL.md） |
| `delivery-no-pseudoblock` 另一来源 | <https://github.com/080115l/delivery-no-pseudoblock-skill> | 已核实（仓库存在） |
| `delivery-no-pseudoblock` skills.sh | <https://skills.sh/seawork-labs/delivery-no-pseudoblock> | 已核实（页面存在，1 skill） |
| `preflight-no-false-start` | <https://github.com/080115l/preflight-no-false-start-skill> | 已核实（读取 SKILL.md） |
| `delivery-quality-gate` | WorkBuddy 技能市场（skillId `skill_2118168090122452992`，version 1.0.0）；本地副本 `delivery-quality-gate/SKILL.md` | **已核实**：WorkBuddy 技能市场元数据与本地副本（含 `references/rewrite-library.md`） |
| 信任曲线中文整理 | <https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/> | 已核实（链接存在） |
| 信任阶梯图解 | <http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html> | 已核实（链接存在） |
