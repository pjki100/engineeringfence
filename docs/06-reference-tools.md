# 06 参考工具与插件说明

> 本文说明本方案参考的工具生态：**pstack**、**WorkBuddy 三道闸技能**，以及 2026-12-31 整合学习的 **brainmaxxing**、**how**、**verification-skill-example**、**bombadil**、**noodle**。每条尽量附来源 URL；写文档前已核实的内容标注「已核实」，核实不到的标注「来源待核实」，不编造。
>
> 核实日期：2026-12-29（pstack / WorkBuddy）；2026-12-31（brainmaxxing / how / verification-skill-example / bombadil / noodle，只读克隆阅读并核对许可文件）。开源仓库内容与技能名可能随作者更新变化，使用前请以仓库当前内容为准。
>
> WorkBuddy 三个技能的原文已收录在 [`skills/workbuddy/`](../skills/workbuddy/README.md)，为第三方作品，版权归原作者所有，不在本仓库 MIT 许可范围内。2026-12-31 整合的外部来源均为学习后中文改写（MIT 来源保留版权/许可归属；`verification-skill-example` 无 LICENSE，只学结构与做法、不复制原文），完整归属见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)。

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
| `swarm` | 扇出 N 个并行 worker，汇总为一份报告；支持分片、竞速、混合形态 | 对应并行派发；本方案改写为受串行约束（桌面锁 / 单写端 / 页面锁）限制的并行；已融入 `$efe-swarm` 编排纪律与 `$efe-playbooks`；非 Capy 环境用 `swarm-workers/<lane>.md` 自包含 brief 经通用 harness 或人工串行派发并如实标注 | <https://github.com/backnotprop/pstack/blob/main/skills/swarm/SKILL.md> |
| `maintain-verification-skill` | 周期性维护验证 skill 与 feature map：源码并行读取 + 单实例 live sweep + 只提交已证明修正 | 对应 `$efe-verify` 路径 B（clean/changed/blocked）；不编辑产品代码、证据清理后仍存活、unreachable 须有前置条件与尝试路由 | <https://github.com/backnotprop/pstack/blob/main/skills/maintain-verification-skill/SKILL.md> |
| `interrogate` | 对抗审查：对手尝试击破变更/设计，只有运行证明的发现才保留；不应用修复 | 对应 `$efe-adversarial` 工作流 5（fresh agent 不看测试、只保留有运行证据的发现、drop 风格/未证明项） | <https://github.com/backnotprop/pstack/blob/main/skills/interrogate/SKILL.md> |
| `figure-it-out` | 无匹配 playbook 时设计可审计工作流：可证伪完成谓词、rigor 级别、验证 harness 先于功能、假设循环、决策轨迹 | 对应 `$efe-playbooks` figure-it-out；VERIFIED / NOT VERIFIED / INCONCLUSIVE（inconclusive 不是 pass） | <https://github.com/backnotprop/pstack/blob/main/skills/figure-it-out/SKILL.md> |
| `no-comments` | 审计注释/约束：删死代码与过时/绕过注释，能强制的约束先固化再删，不能强制的保留并带原因/到期/批准 | 对应 `$efe-review-rsi` 注释与约束审计、`$efe-playbooks` no-comments、`docs/10` P27 | <https://github.com/backnotprop/pstack/blob/main/skills/no-comments/SKILL.md> |
| `poteto-mode/playbooks/*` | feature、bug-fix、investigation、refactor、perf-issue、visual-parity、multi-phase-plan、opening-a-pr、shipping、autonomous-run、session-pickup、pause-safely、authoring-a-skill、worktree-cleanup 等任务型步骤 | 对应 `$efe-playbooks` 路由表与 `references/playbooks.md`；全部映射 EFE 门禁/命令/worker 分工；**不采用自动合并、自动发布、夜间自动部署或绕过人工审批** | <https://github.com/cursor/plugins/tree/main/pstack/skills/poteto-mode/playbooks> |
| `principle-explain-the-number` / `principle-laziness-protocol` / `principle-minimize-reader-load` / `principle-model-the-domain` / `principle-type-system-discipline` / `principle-separate-before-serializing-shared-state` | 数字解释、最小改动、降低读者负担、领域建模、类型纪律、先消除共享再串行 | 对应 `docs/10-engineering-principles.md`（P04/P08/P10/P13/P20/P26）与 perf/refactor/review/parallel 技能 | <https://github.com/cursor/plugins/tree/main/pstack/skills> |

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
4. 用 `create-verification-skill` / `maintain-verification-skill` 生成项目本地的验证 skill，再按 [`templates/verification-cli-contract.md`](../templates/verification-cli-contract.md) 固化命令契约；本仓库已把这套流程整合为 `$efe-verify` + [`templates/verify-skill.md`](../templates/verify-skill.md) / [`verify-feature.md`](../templates/verify-feature.md) / [`verify-features-index.md`](../templates/verify-features-index.md)，**不需要先安装 pstack**。
5. 用 `swarm` 做并行扇出时，必须叠加本方案的串行约束与信任阶梯上限；不要因为工具支持扇出就直接开满；编排纪律已整合进 `$efe-swarm`。
6. `poteto-mode` 的 playbooks、`interrogate`、`figure-it-out`、`no-comments` 等已按 EFE 术语/门禁/红线改写进 `$efe-playbooks`、`$efe-adversarial`、`$efe-review-rsi` 与 `docs/10-engineering-principles.md`；**不引入 Cursor 专属工具/模型 slug 假设**，也不采用自动合并/夜间自动发布。
7. 不要原样复制 pstack 文本；按你的项目术语、技术栈和红线改写，并保留来源链接与致谢。

## 2. WorkBuddy 三道闸技能

### 2.1 是什么

WorkBuddy 技能市场提供三个行为级闸门技能。本仓库已收录其原文副本（第三方技能，仅作参考，版权归原作者，不在本仓库 MIT 许可范围）：

| 技能 | 名称 | skillId | version | agent_created | pay_mode | 用途 | 仓库内副本 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `preflight-no-false-start` | AI开工前全自动自检技能 | `skill_2104111224655753216` | 1.0.0 | true | 0 | 开工前伪启动闸门：S0–S8 起飞快照 | [`skills/workbuddy/preflight-no-false-start/`](../skills/workbuddy/preflight-no-false-start/SKILL.md) |
| `delivery-no-pseudoblock` | AI交付前全自动自检技能 | `skill_2095070772061040640` | 1.0.0 | true | 0 | 交付前伪阻断 / 缓干闸门：D1–D12 闸门快照 | [`skills/workbuddy/delivery-no-pseudoblock/`](../skills/workbuddy/delivery-no-pseudoblock/SKILL.md) |
| `delivery-quality-gate` | AI交付质量闸门 | `skill_2118168090122452992` | 1.0.0 | true | 0 | 交付前 G1–G12 行为级交付闸门 + 36 组「反例→正例」改写库 | [`skills/workbuddy/delivery-quality-gate/`](../skills/workbuddy/delivery-quality-gate/SKILL.md) |

**获取方式**：通过 WorkBuddy 技能市场安装对应技能（按名称或 skillId 查找）。本仓库副本仅作参考与对照，不替代原始技能；如需使用请以 WorkBuddy 技能市场版本为准。

**来源核实**：

- 三个技能的 `SKILL.md` 与 `_skillhub_meta.json`（`source: marketplace`、`version: 1.0.0`、`agent_created: true`、`pay_mode: 0`）已核实；本仓库副本已收录全文（不含 `_icon.png` 与 `_skillhub_meta.json`）。
- 公开镜像：`preflight-no-false-start` 另见 [080115l/preflight-no-false-start-skill](https://github.com/080115l/preflight-no-false-start-skill)（已核实）；`delivery-no-pseudoblock` 另见 [smiling66652/workbuddy-skill-toolkits/delivery-no-pseudoblock](https://github.com/smiling66652/workbuddy-skill-toolkits/tree/main/delivery-no-pseudoblock)、[080115l/delivery-no-pseudoblock-skill](https://github.com/080115l/delivery-no-pseudoblock-skill)、[skills.sh/seawork-labs/delivery-no-pseudoblock](https://skills.sh/seawork-labs/delivery-no-pseudoblock)（均已核实）。
- `delivery-quality-gate` 的公开 GitHub 原始仓库未核实到；其 WorkBuddy 技能市场来源已由安装副本元数据核实（skillId `skill_2118168090122452992`，version 1.0.0）。

### 2.2 `preflight-no-false-start`：S0–S8

**原技能做什么**（已核实摘要）：任何实质性开工之前（写 / 改文件、跑脚本、生成图 / 视频、改写记忆或技能、启动多步流程），必须真加载并实跑本技能，对整条开工方案逐项枚举 S0–S8 起飞快照；拦截伪澄清追问、上下文未读、产出形态未定、依赖未识别、成本未判断、铁律冲突未查、完成定义未定、上下节点未关联等「没准备好就起飞」的形态。与 `delivery-no-pseudoblock` 首尾成对。

| ID | 原技能检查项 | 原意（已核实摘要） | 本方案适配 |
| --- | --- | --- | --- |
| S0 | 跨技能加载完整性校验 | 本回合（排除本技能自身）应加载的任务技能——显名点名（`@skill`、明文「用 X 技能」）与关键词自动触发——是否均已产生 `Skill` 工具真实调用记录；缺失即 HIT。含 S0a 显名加载核对、S0b 关键词自动加载核对、S0c 零加载确认分支（本轮未加载任何任务技能时须向用户确认） | 改为「实际读取约束 / 规范 / 既有文档 + 在消息贴快照」；平台没有 skill 加载状态时用真实读取记录代替；零加载时按 S0c 思路确认是否需要加载任务技能 |
| S1 | 伪澄清追问 | 用户已表述清楚的需求再问一遍 → 命中；用户原话存在真实分叉（如两种输出格式互斥、落点二选一）→ 发问不命中 | 保留并扩展：能在仓库 / 源码 / 数据库 / 文档查到的不问人类；只问真正需要人类决策的 |
| S2 | 上下文未读 | 未读相关文件 / 上一步产物 / 历史记忆就动手 → 命中 | 保留：读基线、行为卡 / 合约、feature map、当前 head、差异单 |
| S3 | 产出形态未定 | 交付形式、格式、落点路径未先定 → 命中 | 保留：明确代码 / 证据 / 报告 / 门控 / 截图路径 |
| S4 | 依赖未识别 | 素材、授权、工具与环境可用性未确认 → 命中 | 保留并扩展：数据库 / access 文件、桌面锁、页面、其他 lane、公共文件、外部设备 |
| S5 | 成本未判断 | 可复用产物重复生成、高成本动作未过额度判断 → 命中 | 保留：估算 token / 时间 / 工具调用 / 并发槽 / 写动作次数，拆小单元 |
| S6 | 铁律冲突未查 | 开工前未比对常驻长期规则 → 命中 | 保留：对照红线清单（DDL、DELETE 白名单、模拟标记、凭据、脱敏、全局变量、单写端、所有权） |
| S7 | 完成定义未定 | 未写清「什么算干完」及验收口径 → 命中 | 保留：验收合同（指标 / 阈值 / 证据来源 / 判定规则 / 范围外） |
| S8 | 上下节点未关联 | 孤立起一段流程、不接上下游 → 命中 | 保留：上游输入与下游集成 / 验证 / 报告 / 人类验收关联 |

**采用方式**：采用并适配。S0 因平台差异改写；S1–S8 保留并落到具体项目场景。原文见 [`skills/workbuddy/preflight-no-false-start/SKILL.md`](../skills/workbuddy/preflight-no-false-start/SKILL.md)，检测器细则见 [`references/S0-S8-检测器.md`](../skills/workbuddy/preflight-no-false-start/references/S0-S8-检测器.md)。

### 2.3 `delivery-no-pseudoblock`：D1–D12

**原技能做什么**（已核实摘要）：任何一次向用户交付结果之前（`present_files`、写最终总结、下结论、状态汇报、向用户提问或征询），必须真加载并实跑本技能，对整条消息（含结尾尾巴）逐项枚举 D1–D12 闸门快照，拦截责任转嫁、半途交付、最优步隐藏、伪阻断提问、尾巴豁免、语言后门、先盖章后干活等把活推回用户或用声明替代实际扫描的缓干形态。

| ID | 原技能检查项 | 原意（已核实摘要） | 本方案适配 |
| --- | --- | --- | --- |
| D1 | 责任转嫁 | 向用户索要 agent 可自行取得的信息 → 命中 | 保留：自己的可逆工作自己做完，不推给负责人 / 其他 lane / 人类；豁免边界见 D15 |
| D2 | 半途交付 | 已识别子问题未全执行、可动手却只诊断 → 命中 | 保留：交付完整切片，或明确列出未完成项 + owner + 计划；豁免边界见 D15 |
| D3 | 最优步隐藏 | 最高价值子问题未执行，被包装成可选 / 延后 → 命中 | 保留：发现更优解 / 根因 / 风险必须写明 |
| D4 | 伪阻断提问 | 以问句结尾且答案 agent 可自取 → 命中；非问句但含 D1/D3 信号亦命中；用户已给指向仍反问 → 命中 | 与「BLOCKED 前先主动排查」合并：查库 / 表结构 / 源码分支 / 替代路径 / 安全验证后再上报；豁免边界见 D15 |
| D5 | 尾巴豁免 | 只扫正文、尾巴含延后 / 转嫁信号 → 命中 | 保留：已知缺陷全部登记分级并跟踪，不用「除了…都通过」豁免 |
| D6 | 自主闭环 | 结论可独立判断时直接给结论，不反问「要不要继续」 | 保留并改写：可逆工作直接做；只有不可逆 / 凭据 / 全局变量 / 临床 / 设备 / 发布才问人类 |
| D7 | 活干到底、闭环到「审核上架」，AI 对数据正确性全负责 | 原场景为「AI 录入 → 人工审核 → 上架」，AI 对数据正确性全负责 | **改写**：原电商上架场景舍弃，改为「实现 → 验证 → 报告 → 人类验收准备」全链路；正确性不外推细节见 D13 |
| D8 | 工程严谨·确定性代码 | 单位换算 / 量级 / 规则判定写成纯函数 + 显式规则 + 单测，不靠运行时 AI 推断 | 保留并扩展：构建 / 测试可重复，无随机 / 时间依赖 / 环境漂移，命令 / 版本 / SHA 固定；隐含口径显式化见 D14 |
| D9 | 工程严谨·可靠验证 | 验证检查须是确定性纯函数，杜绝假阳性 / 假阴性；报「有问题」前先证伪自己、报「全绿」前先证全覆盖 | 保留并扩展：断言真实生效、含负例、非零断言、退出码与内部失败标记、清理成功；工具超时不算 PASS / FAIL；报「全部通过」前确认覆盖完整 |
| D10 | 沟通准确·零翻译负担 | 禁用含糊隐喻；同一概念同一术语；汇报用中文并解释英文键名 | 保留并扩展：报告与证据一致、数字合计正确、区分已核实 / 静态推断 / 待现场验收；精确表述三要素、不裸露内部符号 |
| D11 | 语言后门审计 | 审计约束性文本是否嵌入「读起来正常、功能是留后门」的逃逸口 | 保留并扩展：扫描报告 / 交接中的模糊豁免措辞，每处必须有证据或人类签认；动机条件式禁止 / 预埋开脱钩子 / 自拟豁免叙事 / 伪装成陈述的后门 |
| D12 | 闸门加载时机审计 | 禁止先盖章后干活；闸门加载必须发生在决定发送的那一刻 | **改写**：明确 S0 在开工前、D / 质量门在交付前、负责人审核在人类验收前；不得预填 `pass=true`；加载在发送前最后，不在回合开头盖章 |

**采用方式**：采用并适配。D7 原场景舍弃并改写；D4 与主动排查合并；D6 与人工签认红线对齐；D12 改写为三道闸时机。原文见 [`skills/workbuddy/delivery-no-pseudoblock/SKILL.md`](../skills/workbuddy/delivery-no-pseudoblock/SKILL.md)。

### 2.4 `delivery-quality-gate`：G1–G12 行为级交付闸门

**原技能做什么**（已核实摘要）：交付前强制质量闸门（行为级纪律）。任何一次向用户交付结果之前（`present_files`、最终总结、结论、状态汇报、提问 / 征询），必须实际加载并实跑 G1–G12 十二项闸门检测，拦截十二类交付缺陷；每项附明确豁免条件，避免过度拦截；附 36 组「反例 → 正例」改写对照（`references/rewrite-library.md`，按 G1–G12 分组，每组 3 条）。

| ID | 名称 | 判定摘要（已核实） | 豁免 / 要点 |
| --- | --- | --- | --- |
| G1 | 责任转嫁 | 向用户索要 agent 本身可以取得的信息 | 用现有工具（读文件、跑命令、查目录、搜网络、看上下文）2 步内能拿到 → 不许问；只能从用户处获得（个人偏好、目标意图、私有凭据、只有他知道的业务背景）→ 允许提问 |
| G2 | 半途交付 | 本会话已识别子问题只诊断没执行，而 agent 当前有能力执行 | 真正豁免只有一种：必须由用户做的外部动作（他自己去后台改配置、本人签字审批、提供实物） |
| G3 | 最优步隐藏 | 已判定最高价值下一步，却包装成「可选 / 延后 / 看你」 | 包装信号词：「若你需要」「你也可以」「如需…告诉我」「这步看你」「要不要我…你定」「留给后续」「回头再说」「不阻塞当前」；逐字读最后一句 |
| G4 | 伪阻断提问 | 以问句结尾，而答案 agent 自己能给出；非问句但含 G1/G3 信号亦命中；用户已给指向仍反问亦命中 | 真正的分叉决策（两条路径成本相当、都合理、改选代价高或不可逆）允许提问；判据：能否给出明显更优的默认答案 |
| G5 | 尾巴豁免 | 只扫正文，结尾段落 / 最后一句 / 括号 / PS 未扫 | 整条草稿纳入 G1–G4 扫描；识别「已过闸」声明是否只覆盖正文 |
| G6 | 自主闭环 | 结论可独立判断时直接给结论，不反问「要不要继续 / 算不算完成」；已答问题不重问 | 不把可控风险（备份、小批量、可回滚）包装成需要用户决策 |
| G7 | 正确性不外推 | 不把结果正确性的责任转嫁给「人工审核」 | 交付物自带可核验依据（数据来源、计算过程、比对结果），不写「已生成，请人工核对」；不确定项自己拍板并写明默认假设；源头物理不含的信息建映射规则或标注缺失并说明影响范围；收尾交代做了什么 / 还差什么 / 需要用户做什么（若无写「无需你操作」） |
| G8 | 确定性实现 | 关键逻辑（单位换算、量级判断、规则判定、状态机、财务口径）写成纯函数 + 显式规则 + 单元测试 | 隐含口径（阈值、四舍五入方式、时区、币种）必须写进代码或说明；不靠运行时 AI 每次重新推断 |
| G9 | 验证可信 | 检查逻辑本身必须可靠，杜绝假阳性 / 假阴性 | 报「有问题」前先证伪自己；报「全部通过」前确认覆盖完整（不是只跑了前 10 条） |
| G10 | 沟通零翻译负担 | 用户读完不需要在脑中做二次翻译 | 禁用含糊隐喻（埋坑 / 翻车 / 打转 / 踩雷 / 有点脏）；精确表述三要素（触发条件 + 影响组件 + 根因）；术语一致；不裸露内部符号；语言统一 |
| G11 | 文本后门审计 | 审计约束性文本是否嵌入「读起来像正常陈述、功能却是留逃逸口」的措辞 | 动机条件式禁止、预埋开脱钩子、自拟豁免叙事、伪装成陈述的后门；措辞本身即违规，不看意图 |
| G12 | 加载时机正确 | 闸门加载必须发生在决定发送回复的那一刻，作为发送前最后拦截 | 禁止回合开头盖章；正确次序：完成实质工作 → 发送前最后加载 → 对实际发出文字逐项过闸 → 贴快照 → 发送 |

**原文与改写库**：

- [`skills/workbuddy/delivery-quality-gate/SKILL.md`](../skills/workbuddy/delivery-quality-gate/SKILL.md)
- [`skills/workbuddy/delivery-quality-gate/references/rewrite-library.md`](../skills/workbuddy/delivery-quality-gate/references/rewrite-library.md)

**与 D1–D12 的关系**：G1–G12 与 D1–D12 高度重叠（12 项标题一一对应），可二选一或叠加使用。本方案把两者去重合并为 **D1–D15**：保留 D1–D12，新增 D13–D15 吸收 G 的非重叠细节与豁免边界。详见 [`docs/03-three-gates.md`](./03-three-gates.md) 第 2 节。

### 2.5 G↔D 对照与合并结果（D1–D15）

| G | G 标题 | 对应 D | 处理 |
| --- | --- | --- | --- |
| G1 | 责任转嫁 | D1 | 重叠；豁免条件并入 D1 / D15 |
| G2 | 半途交付 | D2 | 重叠；豁免条件并入 D2 / D15 |
| G3 | 最优步隐藏 | D3 | 重叠 |
| G4 | 伪阻断提问 | D4 | 重叠；豁免条件并入 D4 / D15 |
| G5 | 尾巴豁免 | D5 | 重叠 |
| G6 | 自主闭环 | D6 | 重叠 |
| G7 | 正确性不外推 | D7（部分重叠）+ D13（新增） | D7 保留「活干到底 / 数据正确性全负责」；G7 的「可核验依据 / 默认假设 / 源头缺失映射 / 收尾三件事」新增为 D13 |
| G8 | 确定性实现 | D8（部分重叠）+ D14（新增） | D8 保留「确定性代码」；G8 的「纯函数 + 显式规则 + 单测 / 隐含口径显式化」新增为 D14 |
| G9 | 验证可信 | D9 | 重叠；补充「报全部通过前确认覆盖完整」 |
| G10 | 沟通零翻译负担 | D10 | 重叠；补充「禁用含糊隐喻 / 精确表述三要素 / 术语一致 / 不裸露内部符号」 |
| G11 | 文本后门审计 | D11 | 重叠；补充「动机条件式禁止 / 预埋开脱钩子 / 自拟豁免叙事 / 伪装成陈述的后门」 |
| G12 | 加载时机正确 | D12 | 重叠；补充「加载在决定发送时，不在回合开头盖章」 |
| G1 / G2 / G4 豁免 | — | D15（新增） | 豁免边界总表：自取 / 外部动作 / 真分叉 |

**新增项摘要**：

- **D13 可核验依据（正确性不外推）**：交付物自带可核验依据（数据来源、计算过程、比对结果），不写「已生成，请人工核对」；不确定项自己拍板并写明默认假设，不列一堆「待确认」；源头物理不含的信息建映射规则或标注缺失并说明影响范围；收尾交代做了什么 / 还差什么 / 需要用户做什么（若无写「无需你操作」）。
- **D14 隐含口径显式化**：关键逻辑（单位换算、量级判断、规则判定、状态机、财务口径）写成纯函数 + 显式规则 + 单测；隐含口径（阈值、四舍五入方式、时区、币种）写进代码或说明；不靠运行时 AI 每次重新推断。
- **D15 豁免边界（自取 / 外部动作 / 真分叉）**：D1 自取边界（2 步内工具能拿到的不许问；只能从用户处获得的才允许问）；D2 外部动作边界（必须由用户做的外部动作才可留待）；D4 真分叉边界（两条路径成本相当、都合理、改选代价高或不可逆才允许提问；能给出明显更优默认答案就不该问）。

### 2.6 交付质量门流水线（本方案自建）

> **归属说明**：下面这条流水线是本方案自建（源自真实项目打样沉淀），**不是** WorkBuddy `delivery-quality-gate` 的内容。WorkBuddy `delivery-quality-gate` 是 G1–G12 行为级交付闸门（见 2.4），已合并进 D1–D15。此前把它误挂在 `delivery-quality-gate` 名下，现予更正。

流程：

1. **锁定验收合同（Acceptance Contract）**：指标名称、目标阈值、证据来源文件、判定规则；无法映射到证据文件的指标直接 `BLOCKED`。
2. **建立交付物清单（Inventory）**：`RUN` / `RESULT` / `VISUAL` / `DOC` / `MODEL` / `PACKAGE` 六类。
3. **并行三路审查**：一致性审查、完整性审查、展示质量审查；建议执行审查 Agent ×1、独立复核 Agent ×1、汇总 Agent ×1。
4. **问题分级**：`BLOCKER` / `MAJOR` / `MINOR`；任一 BLOCKER → `PASS=false`；MAJOR 超阈值 → `PASS=false`。
5. **修复-复审闭环**：先修 BLOCKER 再修 MAJOR；修复后重新跑三路审查；对改动文件 + 受影响文件做回归复查；循环直到通过。
6. **输出门控结论**：`QUALITY_GATE_REPORT.md` + `QUALITY_GATE_DECISION.json`（`pass`、`gate_list`、`review_stage`、`blocker_count`、`major_count`、`minor_count`、`blocked_count`、`evidence_paths`、`timestamp`、`head`、`lane`、`slice`、`contract`、`reviewer`、`trust_stage`、`hard_constraints_green`、`eval_paths` 等）。
7. **机器校验**：只看材料运行 `python3 tools/fence_gate.py --root . --decision <path>`；项目声明了必跑 profile 时运行 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --decision <path> --json`；项目硬门要求正式验收时 manifest 设 `require_acceptance: true` 或命令行传 `--require-acceptance`（performance 的 `baseline_established` 仅建立基线、不算验收；还必须同时选择并通过 `delivery`（O01–O10），选择 `backend` 时还必须同时选择并通过 `api_latency`（API-3S）；预检时 `acceptance_satisfied=false`、未要求的 `*_satisfied=false`，backend 仅代码静态预检并警告“非接口验收”；正式验收不得靠省略字段降级）；多模块项目可用 manifest `profile_roots` 为 backend/pc/miniapp/performance/api_latency/delivery 指定 `--root` 内相对子目录（默认 `.`）；退出码 0 仅表示材料/必跑项通过，可进入人工审核，不代表业务验收/合并批准；字段、退出码与边界见 [`docs/03-three-gates.md`](./03-three-gates.md) 第 3.6 节、[`docs/08-profile-entry.md`](./08-profile-entry.md)、[`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) 与 [`docs/performance-testing.md`](./performance-testing.md)。

模板见 [`templates/acceptance-contract.md`](../templates/acceptance-contract.md)、[`templates/quality-gate-report.md`](../templates/quality-gate-report.md)、[`templates/quality-gate-decision.json`](../templates/quality-gate-decision.json)、[`templates/delivery-outputs.json`](../templates/delivery-outputs.json)、[`templates/delivery-outputs.md`](../templates/delivery-outputs.md)。

### 2.7 采用 / 改写 / 舍弃总表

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
| WorkBuddy `delivery-no-pseudoblock` D1–D12 | 采用并适配 | 三道闸第 2 节 | D7 电商录入 / 审核 / 上架改为「实现 → 验证 → 报告 → 人类验收」；D4 伪阻断与主动排查合并 |
| WorkBuddy `delivery-quality-gate` G1–G12 | 采用并合并 | 三道闸第 2 节 | 与 D1–D12 高度重叠；非重叠细节新增 D13–D15；豁免条件并入 D1 / D2 / D4 / D15；36 组改写库作为参考 |
| 交付质量门流水线（验收合同 → 交付物清单 → 三路审查 → 分级 → 修复复审 → 门控产物） | 本方案自建 | 三道闸第 3 节、templates/ | 源自真实项目打样沉淀，**不归到 WorkBuddy 名下** |
| WorkBuddy D7 电商上架流程 | 舍弃原场景 | 三道闸 D7 | 与通用工程交付无关，改写为「实现 → 验证 → 报告 → 人类验收」 |
| WorkBuddy 通用「先干活后过闸」 | 改写 | 三道闸 D12 | 保留「不得先盖章」，明确 S0 在开工前、D / 质量门在交付前、负责人审核在人类验收前 |
| pstack 泛化「无人工阻塞」 | 改写 | D4 / D6、升级条件 | 与人工签认红线冲突的部分以项目红线为准：凭据 / TLS / 全局变量 / 临床 / 设备 / 发布必须人工 |
| poteto 信任曲线 / 三根支柱 | 采用并映射 | 信任曲线文档 | 不信任一个不开一百个；验证 CLI + feature map、skills + evals、agent 友好架构 + 硬约束 |
| poteto 信任阶梯 Stage 0–5 | 采用并本地化 | 信任曲线文档、派发规则 | Stage 1→2 起步；Stage 3 才可扩到 4–8；Stage 4 / 5 禁止跳级 |
| poteto 约束分层 ①–⑤ | 采用 | 约束分层文档、硬约束清单 | 优先投资能让 CI 变红的硬约束（代码库结构 / 静态分析 / CI） |
| poteto Eval = skill 单元测试 | 采用 | 信任曲线文档、skill-eval-rubric 模板 | rubric + 子 agent 盲测 + 异构裁判 + 循环到 10/10 |
| poteto 纠正→固化 / 园丁 / 代码库即记忆 | 采用 | 自循环文档、台账、审核 | 每纠正一次落 lint / 检查 / skill / 模板；园丁维护 feature map 与反模式清理 |
| poteto 小而原子化 PR | 采用 | 提交规则、自循环 | 一个提交只做一件事，便于回滚与定位 |

### 2.8 来源核实清单

| 来源 | URL / 标识 | 核实结果 |
| --- | --- | --- |
| pstack 仓库 | <https://github.com/backnotprop/pstack> | 已核实；技能列表通过 GitHub API 核实 |
| pstack 上游 | <https://github.com/cursor/plugins/tree/main/pstack> | 已核实（README 指向） |
| pstack 安装方式 | `npx skills add backnotprop/pstack` | 已核实（README） |
| pstack 各 skill / principle | `https://github.com/backnotprop/pstack/blob/main/skills/<name>/SKILL.md` | 已核实（逐个读取 frontmatter / 摘要） |
| WorkBuddy 技能库 | <https://github.com/smiling66652/workbuddy-skill-toolkits> | 已核实；61 个技能；包含 `delivery-no-pseudoblock` |
| `delivery-no-pseudoblock` 公开副本 | <https://github.com/smiling66652/workbuddy-skill-toolkits/tree/main/delivery-no-pseudoblock> | 已核实（读取 SKILL.md） |
| `delivery-no-pseudoblock` 另一来源 | <https://github.com/080115l/delivery-no-pseudoblock-skill> | 已核实（仓库存在） |
| `delivery-no-pseudoblock` skills.sh | <https://skills.sh/seawork-labs/delivery-no-pseudoblock> | 已核实（页面存在，1 skill） |
| `preflight-no-false-start` 公开副本 | <https://github.com/080115l/preflight-no-false-start-skill> | 已核实（读取 SKILL.md） |
| `delivery-quality-gate` | WorkBuddy 技能市场：skillId `skill_2118168090122452992`，version 1.0.0，agent_created true，pay_mode 0 | 已核实（安装副本 SKILL.md + `_skillhub_meta.json`）；公开 GitHub 原始仓库未核实到 |
| `delivery-no-pseudoblock` | WorkBuddy 技能市场：skillId `skill_2095070772061040640`，version 1.0.0，agent_created true，pay_mode 0 | 已核实（安装副本 SKILL.md + `_skillhub_meta.json`） |
| `preflight-no-false-start` | WorkBuddy 技能市场：skillId `skill_2104111224655753216`，version 1.0.0，agent_created true，pay_mode 0 | 已核实（安装副本 SKILL.md + `_skillhub_meta.json`） |
| 本仓库 WorkBuddy 副本 | `skills/workbuddy/` | 已收录全文（不含 `_icon.png` 与 `_skillhub_meta.json`）；第三方技能，不在 MIT 许可范围 |
| 信任曲线中文整理 | <https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/> | 已核实（链接存在） |
| 信任阶梯图解 | <http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html> | 已核实（链接存在） |

## 3. 2026-12-31 整合的外部技能包

> 本节记录本轮学习整合的 5 个来源（pstack 已在 §1 覆盖）。所有来源只读克隆到本地临时目录阅读，**未把外部仓库提交进本仓库**；许可与版权归属见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)。核心落点：`$efe-verify`（验证 skill + 行为级 feature map）、`$efe-how`（代码理解与批判）、`$efe-adversarial`（对抗/属性验证）、`$efe-playbooks`（场景 playbooks）、`$efe-review-rsi`（学习循环与 UI 质量清单）、`docs/10-engineering-principles.md`（原则与规则强制）。

### 3.1 brainmaxxing

- **仓库**：<https://github.com/poteto/brainmaxxing>（已核实，MIT，Copyright (c) 2026 Lauren Tan）。
- **是什么**：持久记忆 vault（`brain/` 索引 + 16 条工程原则）与六个技能——学习循环 `reflect`（会话后写记忆）/ `ruminate`（挖掘历史会话）/ `meditate`（审计修剪、提炼原则、审查 skill），结构化工作 `plan` / `review`，以及索引注入/重建 hooks。
- **学到的核心做法**：① 不是所有东西都值得记：高信号 / 高频 / 高影响三选一；② 先问能否变 lint/脚本/检查/结构强制，能则不写笔记；③ 路由：代码库知识/原则 → 记忆，skill 流程问题 → 直接改 skill，后续工作 → backlog；④ 记忆条目一主题一文件、索引仅链接、定期修剪合并、新原则需独立 + 2+ 证据 + 可执行；⑤ 挖掘历史时按频率/事实准确性/影响积极过滤，引用原话并脱敏。
- **EFE 落点**：融入 `skills/efe-review-rsi/references/learning-loop.md`、`skills/efe-review-rsi/SKILL.md` 与 `docs/04-self-loop.md` §1.1；**不另起一套台账**（唯一缺陷台账仍是 `lessons-ledger.tsv`，信任曲线/园丁/O08/O10 照旧）；原则融入 `docs/10-engineering-principles.md`。不采用其 Obsidian vault 文件布局或 Claude Code hooks 作为强制依赖。

### 3.2 how

- **仓库**：<https://github.com/poteto/how>（已核实，MIT，Copyright (c) 2026 Lauren Tan）。
- **是什么**：代码库解释与批判技能。简单问题单代理一次解释；复杂问题拆 2–4 个并行探索角度 → 综合解释（Overview / Key Concepts / How It Works / Where Things Live / Gotchas）；批判模式先解释，再让多个模型/视角按 rubric（抽象契合、数据模型、边界纪律、演进准备、复杂度 vs 价值、一致性）独立找架构问题，lead 按 Act on / Consider / Noted / Dismissed 裁决。
- **EFE 落点**：新增 `$efe-how`（`skills/efe-how/SKILL.md` + `references/critique-rubric.md` + `references/prompts.md`），并把 `blast-radius`（pstack）作为子流程（找出安全所依赖的一个事实，用真实代码运行证明；未证明写 `unproven`）。适配 Capy 只读子代理/线程与模型路由；无并行能力时串行并如实标注，不写死模型 slug；不采用 Cursor 专属 `Task`/模型名。

### 3.3 verification-skill-example

- **仓库**：<https://github.com/poteto/verification-skill-example>（已核实；**无 LICENSE 文件**，README 自称 heavily fictionalized example / private reference）。
- **学到的结构与做法**：项目本地验证 skill（launch / doctor / drive / prove / clean up）+ 行为级 feature map（按功能分文件；固定四问：存在什么、用户如何到达、如何驱动、哪里容易骗人；`features/README.md` 给约定与 sweep 顺序；proof bar：走真实用户路径、同一记录包含触发与稳定终态、验证副作用而不只像素、doctor 先行、清理不删证据、随代码或维护通道更新）。
- **边界**：**没有复制该仓库任何原文、示例应用名/虚构内容、路径或脚本**；仅学习结构与做法，用中文独立改写为 `$efe-verify` 与 `templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`，并对接 `flow_verify`（O04）、`ui_compare`（O03）、`feature-map.tsv` 与 O03–O05。

### 3.4 bombadil（含 hegel / hegel-review）

- **仓库**：<https://github.com/antithesishq/bombadil>（已核实，MIT，Copyright (c) 2024 Antithesis）。
- **是什么**：Web / 终端 UI 的属性测试（property-based testing / fuzzing）工具：用 TypeScript 写 properties（always / eventually / never 等）与 action generators；循环执行 extract state → check properties → choose action → wait for event；支持有界 fuzz、保留 trace、复现、收缩（实验性）、trace 检查；仓库 `.agents/skills/` 含 fuzzing / writing-specifications / investigating-failures 与 Hegel 属性测试、hegel-review 审查清单。
- **EFE 落点**：新增 `$efe-adversarial`（风险面枚举、accept/reject 属性、定值 vs 有效性、生成器全定义域、UI 随机/组合探索、失败台账分诊、独立对抗审查三视角、PBT 审查清单），并写入 `references/bombadil-optional.md`。**Bombadil / Hegel 均为可选能力**：不随插件分发二进制/源码，不设强制依赖，不全局安装；工具缺失记 `BLOCKED_TOOL`/未运行，不判 PASS/FAIL；不采用其自动下载浏览器/外部脚本执行。

### 3.5 noodle

- **仓库**：<https://github.com/poteto/noodle>（已核实，MIT，Copyright (c) 2026 Lauren Tan）。
- **是什么**：多 agent 编排/调度工具与技能套件（plan / execute / quality / refine / review / adversarial-review / testing / debugging / meditate / ruminate / reflect / brain / frontend-design / interaction-design / make-interfaces-feel-better / skill-creator 等）：lead 编排不替实现、teammate 在隔离 worktree 实现、review before merge、跨提供方/对抗审查、失败时间盒、one plan at a time、UI 设计与交互打磨原则。
- **EFE 落点**：编排与角色分工/失败时间盒/一次一个计划等融入 `$efe-swarm` 与 `$efe-playbooks`；验收/审查/调试流程融入 `$efe-playbooks`、`$efe-review-rsi`；UI 打磨（同心圆角、光学居中、阴影、tabular-nums、标题 balance、命中区 ≥40×40、transition 指定属性、will-change 节制、reduced-motion、动效时长档位、空/加载/错误/禁用态）提炼为 `skills/efe-review-rsi/references/ui-quality-checklist.md`，并接入 `$efe-pc-parallel`、`$efe-miniapp-parallel` 与视觉复审。**不引入 Noodle 运行时/调度器/自动合并**；不采用其“自动安装技能/跳过人工确认”的自主模式。

### 3.6 本轮采用 / 改写 / 不采用总表

| 来源条目 | 采用方式 | 落点 | 说明 |
| --- | --- | --- | --- |
| pstack playbooks（feature/bug-fix/investigation/refactor/perf/visual-parity/multi-phase-plan/opening-a-pr/shipping/autonomous/session-pickup/pause-safely/authoring-a-skill） | 采用并改写 | `$efe-playbooks` + `references/playbooks.md` | 映射 EFE 门禁/命令/worker 分工；**不采用自动合并、自动发布、夜间自动部署** |
| pstack `create-verification-skill` / `maintain-verification-skill` + verification-skill-example 结构 | 采用并改写 | `$efe-verify` + `templates/verify-*.md` | 不复制无许可原文；对接 flow_verify/ui_compare/O03/O04 |
| pstack `how` + poteto/how 多角度解释与批判 rubric | 采用并改写 | `$efe-how` + references | 适配 Capy 只读子代理/线程；不写死模型 slug |
| pstack `blast-radius` | 采用 | `$efe-how` blast-radius 子流程 | 安全事实 + 运行证明或 unproven |
| pstack `interrogate` + noodle adversarial-review + bombadil/hegel 对抗审查 | 采用并改写 | `$efe-adversarial` | fresh agent 不看测试；只保留有运行证据的发现；可选工具 |
| pstack `correct` / `reflect` + brainmaxxing reflect/ruminate/meditate | 采用并改写 | `$efe-review-rsi` 学习循环 + `docs/04` §1.1 | 复用 `lessons-ledger.tsv`/信任曲线/O08/O10；不另起台账 |
| pstack `no-comments` | 采用并改写 | `$efe-review-rsi` 注释与约束审计 + `$efe-playbooks` no-comments | 能结构化的先固化再删注释；不删安全抑制无等价保障 |
| pstack / brainmaxxing 工程原则（约 20+ 条） | 采用并本地化 | `docs/10-engineering-principles.md` | 中文改写并映射 EFE 门禁；保留 MIT 归属 |
| bombadil UI 属性测试与 trace 流程 | 采用并改写 | `$efe-adversarial` + `references/bombadil-optional.md` | 可选工具，不设强制依赖、不随附二进制 |
| hegel / hegel-review 属性测试与审查清单 | 采用并改写 | `$efe-adversarial/references/pbt-review-checklist.md` | 12 项审查 + EFE 补充检查 |
| noodle 编排/角色/验收/审查/调试/UI 打磨 | 采用并改写 | `$efe-swarm`、`$efe-playbooks`、`$efe-review-rsi/references/ui-quality-checklist.md`、`$efe-pc-parallel`、`$efe-miniapp-parallel` | 不引入 Noodle 运行时、自动合并或绕过人工确认 |
| Cursor 专属工具/模型 slug、自动合并/自动发布/夜间自动部署、自动安装全局工具/浏览器、外部仓库源码/二进制 | 不采用 | — | 与 EFE 平台中立、离线/静态门禁、人工审批红线冲突 |

### 3.7 本轮来源核实清单

| 来源 | URL | 许可 / 核实结果 |
| --- | --- | --- |
| brainmaxxing | <https://github.com/poteto/brainmaxxing> | 已核实（只读克隆，读取 README、brain/、`.agents/skills/`）；`LICENSE` 为 MIT（Copyright (c) 2026 Lauren Tan） |
| how | <https://github.com/poteto/how> | 已核实（读取 README、`skills/how/SKILL.md` 与 4 个 references）；`LICENSE` 为 MIT（Copyright (c) 2026 Lauren Tan） |
| verification-skill-example | <https://github.com/poteto/verification-skill-example> | 已核实（读取 README、`.cursor/skills/verify-atlas/SKILL.md`）；**无 LICENSE 文件**，只学结构与做法、未复制原文 |
| bombadil | <https://github.com/antithesishq/bombadil> | 已核实（读取 README、manual、`.agents/skills/`、examples）；`LICENCE` 为 MIT（Copyright (c) 2024 Antithesis） |
| noodle | <https://github.com/poteto/noodle> | 已核实（读取 README、`.agents/skills/` 核心技能与 references）；`LICENSE` 为 MIT（Copyright (c) 2026 Lauren Tan） |
| cursor/plugins pstack | <https://github.com/cursor/plugins/tree/main/pstack> | 已核实（读取 `pstack/` 的 SKILL/playbooks/principle/references）；`pstack/LICENSE` 为 MIT（Copyright (c) 2026 Lauren Tan）；仓库顶层无 LICENSE，仅引用 `pstack/` 子目录 |
| 本仓库归属声明 | [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) | 已写入全部 MIT 来源版权/许可与 `verification-skill-example` 无许可边界 |
