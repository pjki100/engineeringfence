# 工程围栏（Engineering Fence）

> 让 AI agent 在多人、多线程、大规模并行开发里默认做对的一套通用工程围栏方案。

**一句话价值**：围栏 = 让 agent 默认做对的结构（硬约束）+ 让 agent 知道怎么做的引导（软约束）+ 让 agent 能证明自己做对了的验证 + 让机制自我完善的自循环。

这套方案来自一个真实的企业级客户端 1:1 重构打样项目：旧 C/S 客户端迁移到 B/S，多智能体并行开发，人类负责决策与验收。项目在打样阶段暴露了报告假阳性、证据过期、替代截图、布局偏差无签认、伪阻断等问题；我们把纠正沉淀成约束、门闸、模板和自循环，并吸收了 pstack 的工程原则与 WorkBuddy 三道闸技能，整理成项目无关的通用版本。

## 它解决什么问题

- **agent 说「做完了」，但证据不可信**：用验收合同、交付物清单、三路审查和门控 JSON 把「完成」变成可核对的证据。
- **并行越多越乱**：用文件所有权、单写端、信任阶梯和并行上限控制规模，不信任一个 agent 就不要开一百个。
- **同一个错误反复出现**：用纠正固化台账把每次纠正落到代码库结构、CI 硬约束、rules、skills 或模板，而不是只口头提醒。
- **软约束靠不住**：优先投资能让 CI 变红的硬约束；rules / skills / style guide 只是补充。

## 目录结构

```text
.
├── README.md                     # 本文件
├── LICENSE                       # MIT
├── fence-diagram.html            # 单文件 5 页签交互图示（浅/深色自适应）
├── docs/
│   ├── 01-constraint-layers.md   # 约束分层：五层，优先投资硬约束
│   ├── 02-trust-curve.md         # 信任曲线与信任阶梯 Stage 0–5
│   ├── 03-three-gates.md         # 三道闸：开工前 / 交付前 / 审核
│   ├── 04-self-loop.md           # 自循环机制：四个环
│   ├── 05-agent-invocation.md    # 智能体调用与工具
│   ├── 06-reference-tools.md     # 参考工具与插件说明（pstack / WorkBuddy）
│   └── 07-how-to-use.md          # 三种角色怎么用、新项目 7 步接入、FAQ
├── templates/                    # 9 个通用模板
│   ├── acceptance-contract.md
│   ├── quality-gate-report.md
│   ├── quality-gate-decision.json
│   ├── decision-log.tsv
│   ├── worker-handoff.md
│   ├── feature-map.tsv
│   ├── skill-eval-rubric.md
│   ├── verification-cli-contract.md
│   └── lessons-ledger.tsv
├── examples/                     # 脱敏示例数据
│   ├── feature-map.example.tsv
│   └── lessons-ledger.example.tsv
└── skills/workbuddy/             # 第三方技能原文收录（不在 MIT 许可范围）
    ├── README.md
    ├── delivery-quality-gate/    # G1–G12 行为级交付闸门 + 36 组改写库
    ├── delivery-no-pseudoblock/  # D1–D12 交付前闸门
    └── preflight-no-false-start/ # S0–S8 开工前闸门
```

## 30 秒快速开始

1. 打开 [`fence-diagram.html`](./fence-diagram.html) 看全景（5 个页签：围栏全景 / 自循环 / 信任曲线 / 约束分层 / 多智能体与工具）。
2. 读 [`docs/01-constraint-layers.md`](./docs/01-constraint-layers.md) 和 [`docs/02-trust-curve.md`](./docs/02-trust-curve.md)，判断你的团队现在处于哪个信任阶段。
3. 把 [`templates/`](./templates/) 复制进你的项目，先启用最小闭环：**验收合同 + 门控报告 + 门控决策 JSON + 决策日志 + lessons-ledger**。
4. 按 [`docs/07-how-to-use.md`](./docs/07-how-to-use.md) 的「新项目 7 步接入」逐项配置。
5. 第一波只开 2–3 个 worker，按三道闸跑通一轮，再按信任阶梯决定是否放量。

## 怎么用（按角色）

| 角色 | 先读 | 日常动作 |
| --- | --- | --- |
| 团队负责人 / Captain | [信任曲线](./docs/02-trust-curve.md)、[三道闸](./docs/03-three-gates.md)、[如何使用](./docs/07-how-to-use.md) | 定范围与验收合同、派发 worker、按 8 条清单审核、决定是否升级信任阶段 |
| Worker（实现 / 验证） | [约束分层](./docs/01-constraint-layers.md)、[三道闸](./docs/03-three-gates.md)、[智能体调用](./docs/05-agent-invocation.md) | 开工前贴 S0–S8 快照、按小单元实现、交付前过 D1–D15 与质量门、写交接与决策日志 |
| 审核者 / 独立验证 | [三道闸](./docs/03-three-gates.md)、[自循环](./docs/04-self-loop.md)、[如何使用](./docs/07-how-to-use.md) | 从零复审、核对证据与最新 head、写缺陷单、推动纠正固化 |

完整说明见 [`docs/07-how-to-use.md`](./docs/07-how-to-use.md)。

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [01 约束分层](./docs/01-constraint-layers.md) | 五层约束（代码库结构 / 静态分析 / rules / skills / style guide），哪些能让 CI 变红，如何投资 |
| [02 信任曲线与信任阶梯](./docs/02-trust-curve.md) | 信任曲线、三根支柱、Stage 0–5 升级条件与证据、并行规模上限 |
| [03 三道闸](./docs/03-three-gates.md) | 开工前 S0–S8、交付前 D1–D15（D1–D12 与 G1–G12 去重合并）、交付质量门流水线（本方案自建：验收合同 / 交付物清单 / 三路审查 / 分级 / 修复复审）、审核清单与视觉复审 |
| [04 自循环机制](./docs/04-self-loop.md) | 纠正固化环、信任阶梯环、机制评审环、园丁巡检环 |
| [05 智能体调用与工具](./docs/05-agent-invocation.md) | crew 线程、subagent、automation、incoming webhook、飞书通道、computer use、Ego Lite、Orca、OpenSkyDrive、模型路由 |
| [06 参考工具与插件说明](./docs/06-reference-tools.md) | pstack 每个被采用的 skill / principle 做什么、怎么装、对应围栏哪条；WorkBuddy 三个技能（S0–S8 / D1–D12 / G1–G12）说明、G↔D 对照、采用/改写/舍弃清单与来源核实 |
| [07 如何使用这套围栏](./docs/07-how-to-use.md) | 三种角色操作手册、新项目 7 步接入、最小可用路径、常见问题 |

## 来源与致谢

这套方案不是凭空设计的，主要吸收了以下公开实践：

- **Lauren Tan（@poteto）的信任曲线、三根支柱、信任阶梯、约束分层、skill eval、纠正→固化与园丁实践**：公开演讲与社区整理材料启发了本方案的信任模型与自循环设计。相关中文整理见 [信任曲线演讲全文中文版](https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/) 与 [信任阶梯图解](http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html)。
- **[pstack](https://github.com/backnotprop/pstack)**（[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack) 的独立镜像，作者 Poteto / Lauren Tan）：提供 `principle-*` 工程原则与 `show-me-your-work`、`correct`、`no-prose`、`blast-radius`、`create-verification-skill`、`swarm` 等 skills。安装方式：`npx skills add backnotprop/pstack`。详见 [06 参考工具与插件说明](./docs/06-reference-tools.md)。
- **WorkBuddy 技能市场三个行为级闸门技能**：
  - `preflight-no-false-start`（AI开工前全自动自检技能，S0–S8 起飞快照，skillId `skill_2104111224655753216`，version 1.0.0，agent_created true，pay_mode 0）；
  - `delivery-no-pseudoblock`（AI交付前全自动自检技能，D1–D12 闸门快照，skillId `skill_2095070772061040640`，version 1.0.0，agent_created true，pay_mode 0）；
  - `delivery-quality-gate`（AI交付质量闸门，G1–G12 行为级交付闸门 + 36 组「反例→正例」改写库，skillId `skill_2118168090122452992`，version 1.0.0，agent_created true，pay_mode 0）。
  三个技能的原文已收录在 [`skills/workbuddy/`](./skills/workbuddy/README.md)（第三方作品，仅作参考，版权归原作者，不在本仓库 MIT 许可范围内）。本方案把 D1–D12 与 G1–G12 去重合并为 **D1–D15**（保留 D1–D12，新增 D13–D15 吸收 G 的非重叠细节与豁免边界）。公开镜像参考：[080115l/preflight-no-false-start-skill](https://github.com/080115l/preflight-no-false-start-skill)、[smiling66652/workbuddy-skill-toolkits](https://github.com/smiling66652/workbuddy-skill-toolkits)、[skills.sh/seawork-labs/delivery-no-pseudoblock](https://skills.sh/seawork-labs/delivery-no-pseudoblock)。详见 [06 参考工具与插件说明](./docs/06-reference-tools.md)。
- **交付质量门流水线（本方案自建）**：验收合同 → 交付物清单（RUN / RESULT / VISUAL / DOC / MODEL / PACKAGE）→ 三路审查 → BLOCKER / MAJOR / MINOR 分级 → 修复-复审 → 门控报告 / 决策 JSON。这条流水线源自真实项目打样沉淀，**不是** WorkBuddy `delivery-quality-gate` 的内容；后者是 G1–G12 行为级交付闸门。

## License

本项目采用 [MIT License](./LICENSE)，版权归 Yang Chen 所有。

`skills/workbuddy/` 下收录的 WorkBuddy 三个技能（`delivery-quality-gate`、`delivery-no-pseudoblock`、`preflight-no-false-start`）为第三方作品，版权归原作者所有，**不在本仓库 MIT 许可范围内**；详见 [`skills/workbuddy/README.md`](./skills/workbuddy/README.md)。
