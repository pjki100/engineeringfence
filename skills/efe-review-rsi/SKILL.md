---
name: efe-review-rsi
description: "EFE 审核、对比验证与自循环：8 条审核清单与独立视觉复审、UI 原型/设计/旧版对照（同页签同状态真实截图、布局实测）、流程验证、功能可用性评估、风险评估、模型信任曲线（Stage 0–5，不自动升权）、RSI 自循环与纠正固化台账、reflect/ruminate/meditate/correct 学习循环（高信号过滤、原则提炼、规则表与结构强制）、UI/交互质量检查、注释与约束审计、需要人类优化的建议。用户要审核交付、做 UI/流程/可用性/风险报告、评估信任阶段、沉淀 lessons-ledger/原则或做上游回馈时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“审查/复审/8 条清单/视觉复审/可用性/风险/信任曲线/复盘/RSI/更新 lessons-ledger”时使用。"
---

# EFE · 审核、对比验证与自循环

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`docs/03-three-gates.md` §4、`docs/02-trust-curve.md`、`docs/04-self-loop.md`、`docs/09-delivery-outputs.md`。

## 适用场景

- 负责人/独立审核者要审核交付报告与证据；做 UI 对照、流程验证、可用性、风险评估。
- 每波收尾评估模型信任曲线、机制评审、把缺陷固化为检查/规则/模板并脱敏回馈上游（`$efe-feedback` / `tools/efe_feedback.py`）。
- 不适用：代替人类验收签认；实现者自审自己的交付。

## 审核：8 条清单 + 独立视觉复审

任一失败即打回，不得“部分通过”或先验收后补：

1. **证据匹配**：同页签/同状态/同弹窗的真实旧端与新端截图并排；无替代截图；旧端缺失 =「未取证」+ 补采负责人，绝不判一致。
2. **正常业务流**：无异常弹窗/崩溃；旧端异常先排查，处理不了写清已尝试/缺什么/需要人做什么并上报。
3. **布局**：位置/对齐/列序/面板位置/区域归属一致或有签认；以实测坐标/尺寸/列序/面板数据判定，不能只看元素存在。
4. **时效**：报告、证据、门控与最新被测 head/决定同步；摘要数字与正文逐卡一致。
5. **编号**：同一 case ID 不双关；模拟卡用独立 `SIM-xx`；新增追加不重排。
6. **判定/声称**：每个“一致/通过”有证据；证据不足判未取证/待补采/BLOCKED；模拟通过标「PASS（模拟）」。
7. **覆盖**：范围内模块/页签/流程/动作可追溯到 `feature-map.tsv`；缺证列未取证并写负责人。
8. **脱敏**：报告与截图不含个人信息、业务标识明文、凭据、私有网络地址；证据只存脱敏摘要。

- 先跑机器校验：`python3 tools/fence_gate.py --root . --decision <path> --expected-head <sha>`；配置 profile 时正式验收跑 `tools/fence_profiles.py ... --require-acceptance`。退出码非 0 直接打回；退出码 0 仍需全量人工审核。
- 独立视觉复审（不同模型/视角）不能替代 8 条清单，反之亦然；缺陷写位置/复现条件/所需证据/级别/负责人；复审从零开始，不信任 owner 摘要。
- **审核输入衔接**：`$efe-how` 的解释/架构批判/blast-radius（安全事实 + 运行证明或 unproven）与 `$efe-adversarial` 的独立对抗审查（fresh agent 不看测试；只保留有运行证据的发现）可作为审核与风险输入，但不替代 8 条清单、视觉复审与人工验收；UI/交互质量按 [`references/ui-quality-checklist.md`](references/ui-quality-checklist.md) 逐项核对，不替代像素门禁与签认。
- **注释与约束审计（no-comments）**：清理死代码、过时/解释性注释、被注释代码、为绕过辩护的注释与 `do not remove/change` 约束；能由架构/类型/测试/CI 强制的先固化再删，不能强制的保留并写原因/到期/批准人；不得删除安全/正确性抑制注释而无等价保障（细则见 `$efe-playbooks` 与 `docs/10-engineering-principles.md` P27）。
- 重复问题（ping-pong）升级负责人；同一错误连续两次无新信息转 BLOCKED/升级，不无限重试。

## 对比验证与专项报告

- **UI 对照（O03）**：同状态真实截图、布局实测 JSON、差异与未验证分列；禁止用主界面/其他页签代替；未取证不判一致；可用 `profiles/ui_compare/check.py` 做像素差异/阈值/签认差异门禁（不替代人工布局与流程审核）。
- **流程验证（O04）**：逐流程写前提、关键步骤/分支、预期、实际、结果、证据、未验证环节；可用 `profiles/flow_verify/check.py` 校验计划/结果/证据/hash 与失败缺测模拟分列（不替代人工流程覆盖审核）。
- **可用性（O05）**：以用户任务能否完成、阻塞与限制评估；不能用 HTTP 200、页面有元素或系统在线替代。
- **风险（O06）**：风险、依据、影响、应对、负责人/复验；或 `none_declared=true` + 理由。
- **模板**：`templates/acceptance-contract.md`、`templates/quality-gate-report.md`、`templates/quality-gate-decision.json`、`templates/delivery-outputs.json`、`templates/decision-log.tsv`、`templates/worker-handoff.md`、`templates/ownership.tsv`、`templates/lessons-ledger.tsv`。

## 信任曲线、RSI 与人类优化建议

- **信任阶梯 Stage 0–5（O07）**：分模型/任务/阶段给样本量、趋势与升级依据；数据不足直说，不捏造分数/增长；升级须人类确认，**不自动升权**；禁止跳级，Stage 4/5 需人类批准。
- **纠正固化（O08）**：任何缺陷/纠正（审核、视觉复审、人类反馈、CI 失败、BLOCKED、返工）记入 `lessons-ledger.tsv` 并指定落点（①代码库结构 ②CI 硬约束 ③rules ④skills ⑤模板/feature map）；复发项优先脚本/检查；`verified` 须有验证人与证据且落 ①/②。落地方法用 `correct`：同类错误出现 ≥2 次按“架构消除 → 类型/静态检查/CI → 行为测试 → 文档/规则”最高层修复，并证明新检查在真实历史错误上变红。
- **自循环四环**：纠正固化环 → 信任阶梯环 → 机制评审环（每波收尾：重复缺陷/缺失检查/新 worker/skill/模板/自动化）→ 园丁巡检环（定期只读核验）。
- **学习循环（reflect / ruminate / meditate）**：见下文“学习循环”与 [`references/learning-loop.md`](references/learning-loop.md)；与现有 `lessons-ledger.tsv`、信任曲线、园丁巡检、O08/O10 共用一套体系，**不另起重复台账**。
- **人类优化建议（O09）**：写清原因、建议、待确认决定与 owner；不虚构人类意见。
- **上游回馈（O10）**：脱敏最小反例/回归用例 → 改通用规则/模板/检查器 → 复验 → patch + 公开 PR（未授权只留本地 patch 并如实标待提交）→ 记录审核状态/版本/吸收；私有内容绝不外传。可用 `$efe-feedback` / `tools/efe_feedback.py` 生成 `efe-output/feedback/feedback.md`、`feedback.json`（含 `o10_patch`）、可选 patch 摘要与待人工清单；自动拒绝私有路径/内部代号/真实项目或人员数据/凭据/原始业务数据；无改动输出 `no_upstream_change` + rationale；默认停在待人工，只有人类确认并授权才调用已登录 `gh` 发公开 PR（无权限走 fork），不自动合并/改 main。

## 学习循环（reflect / ruminate / meditate / correct）

**质量门槛**：一条记录/原则要留下，至少满足高信号（没有它 agent 会可靠地做错）、高频（多数会话/同类任务会遇到）或高影响（做错会显著损害或返工）；宁可少而准。详见 [`references/learning-loop.md`](references/learning-loop.md)。

- **reflect（每次纠正 / 每波收尾）**：读 `lessons-ledger.tsv`、相关 skill、规则表与 `docs/10-engineering-principles.md` → 扫描本会话/本波（错误与纠正、偏好、代码库知识、工具怪癖、决策与理由、skill/编排摩擦、重复手工步骤）→ 跳过琐碎/已记录/会过期细节 → **先问能否变 lint/类型/脚本/检查/模板/测试**（能则结构化并跳过文字笔记）→ 路由到 `lessons-ledger.tsv`、对应 skill、规则表/原则或 backlog → 验证（新检查在旧错误上变红、修复后变绿；skill 变更重跑 eval）→ 输出 Reflect Summary。
- **ruminate（周期性 / 按需）**：只在授权范围内读历史会话/台账/审核记录；先建现有记录快照给只读分析子代理避免重复；抽取纠正原话（脱敏）、反复偏好、技术学习、工作流、摩擦与期望能力；按频率/事实准确性/影响积极过滤，呈现候选表（finding / 频率与证据 / 建议动作）由用户确认后落地；清理临时文件。
- **meditate（定期审计与修剪）**：审计过时/冗余/低价值/冗长/孤儿/冲突条目并合并修剪；只有独立、有 2+ 条证据、可执行的新模式才提炼为新原则；对照原则审查 skill 是否冲突、错过结构强制、重复机制已处理内容、`description` 是否臃肿；应用变更走 diff 评审；输出 Pruned / Extracted / Skill review / Housekeep 摘要。
- **correct（纠正 → 最高层固化）**：同错误类出现 ≥2 次或规则已有却复发时，按架构消除 → 类型/静态检查/CI（错误信息给出正确用法，存量模式只拦新增）→ 行为测试 → 文档/规则（最后）修复；证明新检查在真实历史错误上变红；例外写在违规行上带原因/到期/人类批准；维护“规则 → 由什么强制”表，错误不可能再发生就删规则。
- **衔接不重复**：唯一缺陷台账仍是 `lessons-ledger.tsv`（`verified` 落 ①/② 且有验证人/证据）；原则见 `docs/10-engineering-principles.md`；通用改进脱敏后走 `$efe-feedback`（O10）；私有内容不进公开回馈。

## UI / 交互质量检查

视觉复审与 PC/小程序 UI 审核配合 [`references/ui-quality-checklist.md`](references/ui-quality-checklist.md) 逐项检查（不替代像素门禁、布局实测与人工签认）：

- **布局细节**：同心圆角（外 = 内 + padding）、图标光学居中、阴影代替硬边框、动态数字 `tabular-nums`、标题 `text-wrap: balance`、图片细 outline、对齐/列序/面板实测、命中区 ≥40×40px、焦点态可见。
- **状态完整**：空态/加载态/错误态/禁用态齐全；错误可恢复；加载不跳布局；禁用有原因；对比度可读且不只靠颜色表达状态。
- **动效**：只过渡会变的属性（禁止 `transition: all`）；优先 `transform`/`opacity`；`will-change` 仅用于可合成属性且确有卡顿时；时长分档（微反馈 100–150ms / 小过渡 200–300ms / 中等 300–500ms）；可中断；尊重 `prefers-reduced-motion`。
- **业务可用性**：文案一致、无占位/调试残留；表格/表单/权限/脱敏与正常/取消/错误/空/持久化路径均真实驱动；小程序触摸目标、安全区与胶囊避让正确。
- **记录**：每项写页面/路由/视口/状态/证据路径/期望 vs 实际/级别/owner/复验；区分实测差异、未取证、模拟、签认排除；不得用“基本一致/低差异/暂不”掩盖。

## 注释与约束审计（no-comments）

- 扫描 diff/文件的死代码、过时注释、解释“做什么”的注释、被注释代码、为绕过辩护的注释、`do not remove/change` 约束注释与安全/正确性抑制注释。
- 能删的直接删；能由架构/类型/测试/CI 强制的先固化（证明检查在历史错误上变红）再删；无法强制的保留并写原因/到期/批准人；安全/正确性抑制不得无等价保障删除。
- 修复根因，不做症状 guard；根因在范围外时落最小范围内修复并报告其余；例外写在违规行并带人类批准；输出删除/保留/固化清单。

## 必须运行脚本与人工审批

- 必须运行材料门/统一入口（若配置）；O10 上游回馈运行 `python3 tools/efe_feedback.py --root <项目根> --json`（默认停在待人工；提交前先 `--dry-run` 并由人类确认授权）；人工审核与视觉复审必须由独立审核者执行。
- 人类审批：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任升级、人类验收。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本、CI 与人工审批执行。细则见 `docs/03-three-gates.md`、`docs/02-trust-curve.md`、`docs/04-self-loop.md`、`docs/10-engineering-principles.md`、`skills/efe-how/SKILL.md`、`skills/efe-adversarial/SKILL.md`、`skills/efe-verify/SKILL.md`。
