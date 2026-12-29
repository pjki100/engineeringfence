# WorkBuddy 三道闸技能（第三方收录）

本目录收录 WorkBuddy 技能市场的三个行为级闸门技能原文，供参考与对照使用。**这三个技能是第三方作品，版权归原作者所有，仅作参考收录，不在本仓库的 MIT 许可范围内。** 本仓库未修改其正文内容。

## 来源与元数据

来源：WorkBuddy 技能市场（`source: marketplace`）。以下元数据取自各技能安装副本的 `_skillhub_meta.json`（本仓库不收录 `_skillhub_meta.json` 与 `_icon.png`）：

| 技能 | 名称 | skillId | version | agent_created | pay_mode | 用途 | 获取方式 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `delivery-quality-gate` | AI交付质量闸门 | `skill_2118168090122452992` | 1.0.0 | true | 0 | 交付前 G1–G12 行为级交付闸门 + 36 组「反例→正例」改写库 | WorkBuddy 技能市场安装 |
| `delivery-no-pseudoblock` | AI交付前全自动自检技能 | `skill_2095070772061040640` | 1.0.0 | true | 0 | 交付前伪阻断 / 缓干闸门：D1–D12 闸门快照 | WorkBuddy 技能市场安装 |
| `preflight-no-false-start` | AI开工前全自动自检技能 | `skill_2104111224655753216` | 1.0.0 | true | 0 | 开工前伪启动闸门：S0–S8 起飞快照 | WorkBuddy 技能市场安装 |

## 目录结构

```text
skills/workbuddy/
├── README.md
├── delivery-quality-gate/
│   ├── SKILL.md
│   └── references/
│       └── rewrite-library.md
├── delivery-no-pseudoblock/
│   └── SKILL.md
└── preflight-no-false-start/
    ├── SKILL.md
    └── references/
        ├── S0-S8-检测器.md
        └── 历史实例.md
```

## 各技能说明

### delivery-quality-gate（AI交付质量闸门）

- **定位**：交付前强制质量闸门（行为级纪律）。任何一次向用户交付结果之前（`present_files`、最终总结、结论、状态汇报、提问/征询），必须实际加载并实跑 G1–G12 十二项闸门检测。
- **拦截的十二类交付缺陷**：责任转嫁、半途交付、最优步隐藏、伪阻断提问、尾巴豁免、自主闭环缺失、正确性外推、非确定性实现、验证失真、术语含糊、文本后门、开工即盖章。
- **配套资源**：`references/rewrite-library.md` 提供 36 组「反例 → 正例」改写对照，按 G1–G12 分组，每组 3 条。
- **注意**：它是 G1–G12 行为级交付闸门，**不是**「验收合同 → 交付物清单 → 三路审查 → 分级 → 修复复审 → 门控产物」那条流水线；后者是本仓库 `docs/03-three-gates.md` 中的「交付质量门流水线」，为本方案自建（源自真实项目打样沉淀）。

### delivery-no-pseudoblock（AI交付前全自动自检技能）

- **定位**：交付前伪阻断 / 缓干闸门（通用行为级纪律）。任何一次向用户交付结果之前，必须真加载并实跑本技能，对整条消息（含结尾尾巴）逐项枚举 D1–D12 闸门快照。
- **拦截形态**：责任转嫁、半途交付、最优步隐藏、伪阻断提问、尾巴豁免、自主闭环缺失、语言后门、先盖章后干活等把活推回用户或用声明替代实际扫描的缓干形态。
- **与 delivery-quality-gate 的关系**：D1–D12 与 G1–G12 高度重叠，可二选一或叠加；本仓库 `docs/03-three-gates.md` 将两者去重合并为 D1–D15（保留 D1–D12，新增 D13–D15 吸收 G 的非重叠细节与豁免边界）。

### preflight-no-false-start（AI开工前全自动自检技能）

- **定位**：开工前伪启动闸门（通用行为级纪律）。任何一次实质性开工之前（写/改文件、跑脚本、生成图/视频、改写记忆或技能、启动多步流程），必须真加载并实跑本技能，对整条开工方案逐项枚举 S0–S8 起飞快照。
- **拦截形态**：伪澄清追问、上下文未读、产出形态未定、依赖未识别、成本未判断、铁律冲突未查、完成定义未定、上下节点未关联等「没准备好就起飞」的形态。
- **配套资源**：`references/S0-S8-检测器.md` 给出 S0–S8 的判定锚点、信号词、反例、正例与补救动作；`references/历史实例.md` 提供 11 条典型形态对照。
- **与 delivery-no-pseudoblock 的关系**：两者首尾成对，同一任务建议先跑本技能（开工前），再跑交付闸门（交付前）。

## 许可与致谢

- 上述三个技能的版权归原作者所有；本仓库仅作参考收录，**不在本仓库 MIT 许可范围内**。
- 如需使用，请通过 WorkBuddy 技能市场安装对应技能，并遵守其原始许可与使用条款。
- 本仓库对三个技能的引用与改写说明见 [`docs/06-reference-tools.md`](../../docs/06-reference-tools.md) 与 [`docs/03-three-gates.md`](../../docs/03-three-gates.md)。
