---
name: efe-review
description: "EFE 审核与验收把关：8 条审核清单与独立视觉复审、UI 原型/设计/旧版对照（同页签同状态真实截图、布局实测）、流程验证审核、功能可用性评估、风险评估、缺陷单与裁决、UI/交互质量清单、注释与约束审计（no-comments）。用户要审核交付、复审报告、做 UI/流程/可用性/风险审核或核对验收证据时使用。不承担 RSI 学习循环与信任评估（见 $efe-rsi）。项目已激活 EFE 时后续无需再次 $efe；用户说“审核/复审/代码审查/视觉复审/8 条清单/验收/可用性/风险评估/UI 质量/注释审计”时使用。"
---

# EFE · 审核与验收把关（`$efe-review`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`docs/03-three-gates.md` §4、`docs/09-delivery-outputs.md`、`docs/10-engineering-principles.md`（P21 独立验证等）。

## 适用场景

- 负责人/独立审核者要审核交付报告与证据；做 UI 对照、流程验证审核、功能可用性评估、风险评估与缺陷裁决。
- 需要执行 8 条审核清单、独立视觉复审、UI/交互质量清单、注释与约束审计，或写缺陷单与打回意见。
- 不适用：代替人类验收签认；实现者自审自己的交付；RSI 学习循环、信任评估与台账固化（由 `$efe-rsi` 承担）；O10 脱敏上游回馈（由 `$efe-feedback` 承担）。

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
- **流程验证审核（O04）**：逐流程写前提、关键步骤/分支、预期、实际、结果、证据、未验证环节；可用 `profiles/flow_verify/check.py` 校验计划/结果/证据/hash 与失败缺测模拟分列（不替代人工流程覆盖审核）。
- **功能可用性评估（O05）**：以用户任务能否完成、阻塞与限制评估；不能用 HTTP 200、页面有元素或系统在线替代。
- **风险评估（O06）**：风险、依据、影响、应对、负责人/复验；或 `none_declared=true` + 理由。
- **缺陷单与裁决**：每个失败项写 `defect_id`、卡片/用例、清单项、级别、是否必需、位置/复现条件、问题、期望、实际、所需证据、修复计划、负责人、状态；复审从零开始，open → fixed → verified → closed，未验证不得关闭；零缺陷才提交人类验收。
- **模板**：`templates/acceptance-contract.md`、`templates/quality-gate-report.md`、`templates/quality-gate-decision.json`、`templates/delivery-outputs.json`、`templates/decision-log.tsv`、`templates/worker-handoff.md`、`templates/ownership.tsv`。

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

## 与其他技能的分工

- **本技能**：审核/验收执行、视觉复审、UI 对照、流程/可用性/风险审核、缺陷单与裁决、UI 质量清单、注释与约束审计。
- **`$efe-rsi`**：消费本技能与人类反馈/CI/BLOCKED 产生的缺陷与纠正，做自循环、学习与信任评估、台账固化；本技能不承担这些内容。
- **`$efe-feedback`**：只做 O10 脱敏上游回馈包；**`$efe-delivery`**：O01–O10 交付输出与质量门材料；**`$efe-verify` / `$efe-testing`**：真实驱动与证据门禁。审核结论不替代人类验收与合并审批。

## 人类可读报告（审核对象必须能直接看懂）

- 审核/视觉复审看的是人类可读版本：交付方须提供 `efe-output/human-report.html`（`python3 tools/efe_report.py --root <项目根>` 生成：截图 base64 内嵌、图注、状态分列、缺失占位）；若只有相对路径/截图路径，按「展示质量」打回。
- 用 `python3 tools/efe_report.py --check-report <报告>` 核对没有未内嵌图片、坏链接或裸路径代替图；视觉复审仍以真实渲染图为准（不看路径、不看 owner 摘要）。约定见 `templates/REPORT-CONVENTIONS.md` 与 `docs/12-human-readable-reports.md`。

## 必须运行脚本与人工审批

- 必须运行材料门/统一入口（若配置）；人工审核与视觉复审必须由独立审核者执行。
- 人类审批：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任升级、人类验收。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本、CI 与人工审批执行。细则见 `docs/03-three-gates.md`、`docs/09-delivery-outputs.md`、`docs/10-engineering-principles.md`、`skills/efe-how/SKILL.md`、`skills/efe-adversarial/SKILL.md`、`skills/efe-verify/SKILL.md`。
