# 交付质量门报告模板

> 保存为 `verification/<lane>/<slice>/QUALITY_GATE_REPORT.md`；与 `QUALITY_GATE_DECISION.json`、`acceptance-contract.md`、`handoff.md`、`decision-log.tsv` 一起提交。
> 交付前运行 `python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json`；若项目声明了必跑 profile，正式验收再运行 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --json`。机器校验通过只表示材料/必跑项自洽，不等于业务验收/合并批准。
> O01–O10 是独立交付输出清单（不是 D16，不修改 D1–D15），见 [`docs/09-delivery-outputs.md`](../docs/09-delivery-outputs.md) 与 [`templates/delivery-outputs.json`](./delivery-outputs.json)；正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`。
> **人类可读入口**：本报告与证据是给人看的——截图必须显性渲染（同目录真实 `![图注](相对路径)`，或由 `python3 tools/efe_report.py --root <项目根>` 生成的 `efe-output/human-report.html` 内嵌 base64），禁止只写路径；缺失截图写明确“缺失 / 未采集”占位。交付前运行 `python3 tools/efe_report.py --check-report efe-output/human-report.html` 校验。约定见 [`templates/REPORT-CONVENTIONS.md`](./REPORT-CONVENTIONS.md)。

## 1. 基本信息

| 字段 | 值 |
| --- | --- |
| lane / slice | `<lane>` / `<slice>` |
| owner | `<worker/agent>` |
| 基线 head | `<commit sha>` |
| 交付 head | `<commit sha>` |
| 分支 / worktree | `<branch>` / `<path>` |
| 构建指纹 | `<构建工具版本、产物 hash 或构建时间>` |
| 验收合同 | `<acceptance-contract.md 路径>` |
| 审核者 | `<独立审核者 / Captain>` |
| 信任阶梯阶段 | `<Stage 0-5>` |
| 时间 | `<ISO8601 +08:00>` |

## 2. 第一道闸：S0–S8 开工前快照

| ID | 检查项 | 结论（通过 / 不通过） | 证据 / 说明 |
| --- | --- | --- | --- |
| S0 | 技能 / 文档真加载（实际读取 + 消息贴快照） |  |  |
| S1 | 无伪澄清追问（可查已查，只问人类决策） |  |  |
| S2 | 上下文已读（基线 / 行为卡 / head / 差异单） |  |  |
| S3 | 产出形态已定（路径 / 格式） |  |  |
| S4 | 依赖已识别（数据库 / 桌面锁 / 页面 / 其他 lane / 公共文件） |  |  |
| S5 | 成本已判断（单元 / 工具 / 写动作） |  |  |
| S6 | 铁律冲突已查（约束编号） |  |  |
| S7 | 完成定义已定（验收合同） |  |  |
| S8 | 上下游已关联（上游 / 下游 / 交接） |  |  |

> 结论列只填 `通过` / `不通过`（`未命中` = 通过，`命中` = 不通过；不接受 `是` / `否`，避免反模式行名导致正反语义歧义）。证据列必须写实际核对内容（文件路径 + 关键约束编号 / 行号 / 摘要），不能只写「未命中」或照抄提示。

## 3. 第二道闸：D1–D15 交付前自检

| ID | 检查项 | 结论（通过 / 不通过） | 证据 / 说明 |
| --- | --- | --- | --- |
| D1 | 责任转嫁（豁免：只能从用户处获得的信息） |  |  |
| D2 | 半途交付（豁免：必须由用户做的外部动作） |  |  |
| D3 | 最优步隐藏 |  |  |
| D4 | 伪阻断提问（BLOCKED 前已排查；豁免：真分叉决策） |  |  |
| D5 | 尾巴豁免（整条消息含结尾 / 括号 / PS 均扫描） |  |  |
| D6 | 自主闭环 |  |  |
| D7 | 活干到底（实现 → 验证 → 报告 → 人类验收准备；数据正确性全负责） |  |  |
| D8 | 确定性代码（可重复构建 / 测试；纯函数 + 显式规则 + 单测） |  |  |
| D9 | 可靠验证（无假阳性 / 假阴性；覆盖完整） |  |  |
| D10 | 沟通准确（报告与证据一致；零翻译负担） |  |  |
| D11 | 语言后门审计（模糊措辞逐条处置；动机条件式禁止 / 预埋钩子） |  |  |
| D12 | 闸门加载时机（先过闸后交付；发送前最后加载） |  |  |
| D13 | 可核验依据（正确性不外推；默认假设 / 源头缺失映射 / 收尾三件事） |  |  |
| D14 | 隐含口径显式化（阈值 / 舍入 / 时区 / 币种写进代码或说明） |  |  |
| D15 | 豁免边界（自取 / 外部动作 / 真分叉） |  |  |

> 来源：D1–D12 来自 WorkBuddy `delivery-no-pseudoblock`；D13–D15 来自 WorkBuddy `delivery-quality-gate` G1–G12 与 D1–D12 的非重叠细节（G7 / G8 / G1 / G2 / G4），并补入 G 的豁免条件。G↔D 对照见 `docs/03-three-gates.md` 第 2.1 节。结论列与证据列规则同 §2；任一 `不通过` 时 `pass` 必须为 `false`。

## 4. 验收合同对照

| 指标 | 阈值 | 实际值 | 判定（通过 / 不通过 / BLOCKED / N/A） | 证据 |
| --- | --- | --- | --- | --- |
| BLOCKER | = 0 |  |  |  |
| MAJOR | 人类验收 = 0；中间交接 ≤ 2（每条有 owner + 计划） |  |  |  |
| 覆盖率 | 100% |  |  |  |
| 构建 / 单测 | 退出码 0 |  |  |  |
| 前端 / 客户端构建 | 退出码 0 |  |  |  |
| 写集 / 事务 / 回读 | 100% |  |  |  |
| DELETE 白名单 | 无越界 |  |  |  |
| 模拟标记 | 100% |  |  |  |
| UI 对比卡 | 同状态 + 布局数据 |  |  |  |
| 脱敏 | 无敏感信息 |  |  |  |
| 硬约束 HC-01～HC-14 | 全绿 |  |  |  |
| feature map 覆盖 | 100% 有 `feature_id` |  |  |  |
| skill / CLI eval（如适用） | 10/10、无假阳性 / 假阴性 |  |  |  |

> 判定枚举：`通过` / `不通过` / `BLOCKED` / `N/A`（等价 `PASS` / `FAIL` / `BLOCKED` / `N/A`）；`NOT_RUN` / `SKIP` 不算通过；`N/A` 需在证据列写明范围/理由（不能只填「不适用」）。`pass=true` 时不得有 `不通过` / `BLOCKED` / `NOT_RUN` / `SKIP`。必需项（BLOCKER、MAJOR、覆盖率、构建/单测、写集/事务/回读、DELETE 白名单、模拟标记、脱敏、硬约束 HC-01～HC-14、feature map 覆盖）不得以 `N/A` 作为通过；前端/客户端构建、UI 对比卡、skill/CLI eval 为条件项，不适用时填 `N/A` 并在证据列写明依据。例外：decision JSON `applicability` 与验收合同 §2.4 显式声明 `no_database_frontend`（无数据库纯前端）时，写集/事务/回读、DELETE 白名单、模拟标记、硬约束 HC-01～HC-14 可填 `N/A`；显式声明 `generic`（通用模块）时，硬约束 HC-01～HC-14 可填 `N/A`；未声明或声明不一致时仍按必需项拒绝。阈值含 `100%` 的行实际值须是数值 `100%`（不是字符串包含），阈值含 `10/10` 且判定通过时实际值须是数值 `10/10`；BLOCKER / MAJOR 实际值须与 decision JSON 计数一致。

## 5. 交付物清单（六类）

| 类别 | 路径 | 状态（齐全 / 缺失） | 说明 |
| --- | --- | --- | --- |
| RUN |  |  | 构建 / 测试 / 检查命令输出 |
| RESULT |  |  | 接口 / 数据库回读 / 断言 / 审计 |
| VISUAL |  |  | 旧端 / 新端截图、布局 JSON、视口记录；人类报告里必须内嵌渲染图片（不得只给路径） |
| DOC |  |  | 报告 / 差异单 / 模拟清单 / 需人工清单 / 交接 |
| MODEL |  |  | 写集 / 状态映射 / 白名单核对 / 模拟开关 |
| PACKAGE |  |  | commit SHA / 构建指纹 / 门控产物 / 证据清单 |

> 六类缺一不可；`pass=true` 时状态均须为 `齐全`，路径须真实存在且非占位。

## 6. 三路审查结果

| 审查路 | 审查者 | 结果（通过 / 问题数） | 问题清单 |
| --- | --- | --- | --- |
| 一致性（报告 vs 证据 vs head vs 决定） |  |  |  |
| 完整性（范围 / 动作 / 用例 / 交付物 / 分列） |  |  |  |
| 展示质量（卡片 / 布局数据 / 脱敏 / 可读性 / 人类报告截图是否显性渲染） |  |  |  |

> `pass=true` 时三路结果不得为 `不通过` / `未审` / `待审` / `缺失` / `BLOCKED`；问题清单无问题填「无」。

## 7. 问题清单与修复-复审

| defect_id | 卡片 / 用例 | 规则 / 清单项 | 级别 | 是否必需 | 位置 / 复现条件 | 问题 | 期望 | 实际 | 所需证据 | 修复计划 | 负责人 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  |  |  |  |  |  |  |

> 级别 ∈ `BLOCKER` / `MAJOR` / `MINOR` / `BLOCKED`；状态 ∈ `open` / `fixed` / `verified` / `closed`。未关闭（`open` / `fixed`）行数须与 §8 和 decision JSON 计数一致；`MAJOR` / `BLOCKED` 行必须有负责人 + 修复计划；`verified` / `closed` 行的所需证据须可核验（路径型须存在）。`位置 / 复现条件` 写清文件:行 / 页面 / 接口与复现步骤；`是否必需` 对 `BLOCKED` 行必填（是/否），标「否」须在验收合同 Out of scope 列出；必需项被阻断时 `pass` 不能为 true；同一规则/检查项重复命中须回到对应检查并登记固化。

### 修复-复审轮次

| 轮次 | 时间 | 提交 head | 修复项 | 复审结论 | 审核者 |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

> 有已修复 / 已验证 / 已关闭缺陷时至少填一行；无修复轮次可留空。最后一轮复审结论不得为不通过。

## 7.1 硬约束与固化

| 项 | 结果 / 路径 |
| --- | --- |
| HC-01～HC-14 检查输出 |  |
| feature map 更新 |  |
| skill / CLI eval 记录 |  |
| 纠正→固化落点（`lessons-ledger.tsv`） |  |
| 可复用 verify 步骤（正常 + 故意失败样例） |  |
| 园丁复核 |  |

> 有缺陷时「纠正→固化落点」必须填 `lessons-ledger.tsv` 路径；feature map 路径型须存在且非占位模板；skill / CLI eval 不适用可填「不适用」。`pass=true` 时「可复用 verify 步骤」必须给出正常样例与故意失败样例的实际运行/观察/失败证据（不能填「不适用」或「无」）。`硬约束 HC-01～HC-14` 仅在 decision `applicability` 与合同 §2.4 显式声明 `N/A`（如 `generic` 或 `no_database_frontend`）时允许填「不适用（写明范围/理由）」，否则必须给出实际检查输出。

## 8. 门控结论

| 字段 | 值 |
| --- | --- |
| pass | `<true/false>` |
| review_stage | `<handoff/acceptance>` |
| blocker_count |  |
| major_count |  |
| minor_count |  |
| blocked_count |  |
| 证据路径 |  |
| 人类可读报告 | `efe-output/human-report.html`（由 `tools/efe_report.py` 生成；截图内嵌渲染；`--check-report` 校验） |
| 已知缺口 |  |
| 需人工事项 |  |
| 结论说明 |  |

- 通过规则：任一 BLOCKER → `pass=false`；`acceptance` 下 MAJOR 必须为 0；`handoff` 下 MAJOR≤2 且每条有 owner + 修复计划、合同 §8 有明确授权；`hard_constraints_green` 必须为 true；Stage 3+ 须有 eval 路径；BLOCKED 列明原因 / 已尝试 / 缺什么 / 需要人做什么 / owner。
- 与 `QUALITY_GATE_DECISION.json` 保持一致；交付前运行 `tools/fence_gate.py` 校验。

## 9. O01–O10 通用工程交付输出清单（非 D16）

> O01–O10 是交付输出清单，不是 D16，不修改 D1–D15；机器入口为 `profiles/delivery/`，索引模板见 [`templates/delivery-outputs.json`](./delivery-outputs.json) 与 [`templates/delivery-outputs.md`](./delivery-outputs.md)。未测、模拟、不适用（说明理由）、失败与通过必须分开；有缺口可出阶段报告，但不得宣称验收通过。

| ID | 交付输出 | 状态（pass/fail/blocked/not_run/simulated/not_applicable） | 证据 / 索引 | 缺口 / 原因 / owner |
| --- | --- | --- | --- | --- |
| O01 | 系统模块功能（系统自身） |  |  |  |
| O02 | 接口测试报告（适用性能方案优先、3s 兜底） |  |  |  |
| O03 | UI 原型/设计或旧版界面对比测试报告 |  |  |  |
| O04 | 流程验证测试报告 |  |  |  |
| O05 | 系统功能可用性评估报告 |  |  |  |
| O06 | 风险评估报告 |  |  |  |
| O07 | 模型信任曲线成长评估 |  |  |  |
| O08 | 工程围栏 RSI 自循环优化建议 |  |  |  |
| O09 | 需要人类优化建议 |  |  |  |
| O10 | 工程围栏优化 patch 补丁与公开仓 PR |  |  |  |

> 正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`；选择 `backend` 时还必须同时选择并通过 `api_latency`；预检不声称 `acceptance_satisfied=true`。O10 未授权公开只制本地 patch 并诚实标待提交，不是完成；PR 发出即可记录为 `open`，不需要假装已合并；无须把 PR 编号预先写进待开 PR 的代码。
