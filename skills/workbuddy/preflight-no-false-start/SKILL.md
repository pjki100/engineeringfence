---
name: preflight-no-false-start
version: 1.0.0
display_name: AI开工前全自动自检技能
display_name_en: AI Pre-Start Automated Self-Check
description: "开工前伪启动闸门（通用行为级纪律）。任何一次实质性开工之前（写/改文件、跑脚本、生成图/视频、改写记忆或技能、启动多步流程），必须真加载并实跑本技能，对整条开工方案逐项枚举 S0–S8 起飞快照（S0 专门校验本回合应加载的任务技能——含显名点名与关键词自动触发——是否都已真实加载，并在零加载时向用户确认），拦截伪澄清追问、上下文未读、产出形态未定、依赖未识别、成本未判断、铁律冲突未查、完成定义未定、上下节点未关联等「没准备好就起飞」的形态。无真实加载状态即视为未起飞。与 delivery-no-pseudoblock（交付前闸门）首尾成对。触发场景：所有实质性动作开始前的强制预检。"
description_zh: "AI 开工前全自动自检技能。任何一次实质性开工之前（写文件、跑脚本、生成图片或视频、改写记忆或技能、启动多步流程），必须实际加载并实跑本技能，逐项枚举 S0–S8 起飞快照（S0 专门校验本回合应加载的任务技能——含显名点名与关键词自动触发——是否都已真实加载，并在零加载时向用户确认），每项须写实核对内容，拦截伪澄清追问、上下文未读、产出形态未定、依赖未识别、成本未判断、长期铁律冲突未查、完成定义未定、上下节点未关联等形态。无真实加载状态即视为未起飞。与交付前闸门（delivery-no-pseudoblock）首尾成对，同一任务建议先跑本技能、再跑交付闸门。"
description_en: "AI pre-start automated self-check skill. Before ANY substantive work begins (writing or editing files, running scripts, generating images or video, rewriting memory or skills, launching multi-step flows), this skill MUST be actually loaded and executed, enumerating the S0-S8 takeoff snapshot item by item with concrete verification content for each (S0 specifically verifies that every task-skill which should be loaded this turn — whether explicitly named or auto-triggered by keywords — was actually loaded, and confirms with the user when none was loaded). It intercepts pseudo-clarification questions, unread context, undefined output form, unidentified dependencies, unjudged cost, unchecked standing rules, undefined completion criteria, and disconnected upstream/downstream nodes. No real load state means the work did not take off. Pairs with the pre-delivery gate (delivery-no-pseudoblock): run this one at the start and that one at the end."
agent_created: true
---

# 开工前伪启动闸门

## 触发时机（最重要）

**任何一次「实质性开工」之前**——写/改文件、跑脚本、生成图片或视频、改写记忆或技能文件、启动多步流程、向外部系统发起动作。

不触发：纯问答、查资料、只读读取（未产生任何变更）。

> 与 `delivery-no-pseudoblock`（交付前闸门）的关系：那一个管**尾巴**（交付前有没有把活塞回去、藏进最后一句）；本技能管**开头**（开工前有没有真准备好）。两者首尾成对，同一任务建议都跑：先起飞检查，再交付检查。

## 起飞规则（三条）

- 每次开工前**必须真加载**本技能（实际调用 Skill 工具加载，产生**加载状态**）；**无加载状态即整条 HIT，S0–S8 免跑**。
- 每次开工须在消息内贴「**起飞快照**」逐项枚举 S0–S8；**缺任一项即视为未跑全**。
- 「我检查过了 / 各项没问题」这句话**本身不是合规证明**；只有「逐项枚举且每项写实核对」才是。不得用声明替代实际检查。

## S0–S8 索引（判定细则见 `references/S0-S8-检测器.md`）

- **S0 跨技能加载完整性校验**：本回合（排除本技能自身）应加载的任务技能——含显名点名（`@skill`、明文「用 X 技能」）与关键词自动触发——是否均已产生 `Skill` 工具真实调用记录；缺失即 HIT。且当本轮未加载任何任务技能时，须按 S0c 分支向用户确认。
- **S1 伪澄清追问**：用户已表述清楚的需求再问一遍 → 命中。
- **S2 上下文未读**：未读相关文件 / 上一步产物 / 历史记忆就动手 → 命中。
- **S3 产出形态未定**：交付形式、格式、落点路径未先定 → 命中。
- **S4 依赖未识别**：素材、授权、工具与环境可用性未确认 → 命中。
- **S5 成本未判断**：可复用产物重复生成、高成本动作未过额度判断 → 命中。
- **S6 铁律冲突未查**：开工前未比对常驻长期规则 → 命中。
- **S7 完成定义未定**：未写清「什么算干完」及验收口径 → 命中。
- **S8 上下节点未关联**：孤立起一段流程、不接上下游 → 命中。

## 起飞快照格式（每次开工必贴，每项须简略写实核对内容）

**禁止只写「Sn 未命中」**——那是用判定标签替代实际检查。每个 S 项必须写出**实际核对了什么**（一句即可），命中项须写出命中内容与补救动作。

起飞快照｜
- S0 跨技能加载完整性：核对本回合应加载的任务技能（显名 + 关键词自动触发）是否均有 `Skill` 调用记录；零加载时是否已按 S0c 向用户确认 → 未命中
- S1 伪澄清追问：核对用户原话是否已包含目标与范围，本次无重复追问 → 未命中
- ……（逐项至 S8）
→ 全空

## 返工动作（HIT 后）

1. **不**写文件、**不**跑脚本、**不**发总结、**不**提问。
2. 补齐被跳过的检查项：读取应读的文件、确认产出形态、核对长期规则、定义完成标准。
3. 用补齐所得重写开工方案，**去掉伪澄清追问**。
4. **重跑 S0–S8**，直到全空再开工，并贴「起飞快照」。

## 举一反三（迁移，非照抄现象）

- 「再问一遍用户已经说过的话」是 S1 的一个**实例**；任何「用提问代替自己查证」都命中。
- 「凭猜写文件路径」是 S3 的一个**实例**；任何「未定形态就产出」都命中。
- 检测器扫的是**开工方案 + 会话上下文**，不是历史实例里的字面措辞——历史实例只作对照，不作触发条件。
- 适用域：任意项目、任意任务形态。代码改动、文档生成、生图生视频、技能包改写皆同。

## 历史实例（对照，非触发条件）

11 条「未起飞就动手」的典型形态（未读就覆写、推测替代读取、先产后问、路径凭猜、依赖未实测、重复生成、撞常驻规则、完成标准模糊、另起一套等）见 `references/历史实例.md`，用于举一反三，不作匹配触发条件。

## 自检（技能自身也过闸）

构建 / 修改本技能文件后，对其自身交付跑 S0–S8（并与 D1–D12 合并过闸）：不得出现「你告诉我目录在哪」「要不要我建」之类信号；须贴「起飞快照」逐项枚举。
