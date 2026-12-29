---
name: efe-review-rsi
description: "EFE 审核、对比验证与自循环：8 条审核清单与独立视觉复审、UI 原型/设计/旧版对照（同页签同状态真实截图、布局实测）、流程验证、功能可用性评估、风险评估、模型信任曲线（Stage 0–5，不自动升权）、RSI 自循环与纠正固化台账、需要人类优化的建议。用户要审核交付、做 UI/流程/可用性/风险报告、评估信任阶段或沉淀 lessons-ledger/上游回馈时使用。"
---

# EFE · 审核、对比验证与自循环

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
- 重复问题（ping-pong）升级负责人；同一错误连续两次无新信息转 BLOCKED/升级，不无限重试。

## 对比验证与专项报告

- **UI 对照（O03）**：同状态真实截图、布局实测 JSON、差异与未验证分列；禁止用主界面/其他页签代替；未取证不判一致；可用 `profiles/ui_compare/check.py` 做像素差异/阈值/签认差异门禁（不替代人工布局与流程审核）。
- **流程验证（O04）**：逐流程写前提、关键步骤/分支、预期、实际、结果、证据、未验证环节；可用 `profiles/flow_verify/check.py` 校验计划/结果/证据/hash 与失败缺测模拟分列（不替代人工流程覆盖审核）。
- **可用性（O05）**：以用户任务能否完成、阻塞与限制评估；不能用 HTTP 200、页面有元素或系统在线替代。
- **风险（O06）**：风险、依据、影响、应对、负责人/复验；或 `none_declared=true` + 理由。
- **模板**：`templates/acceptance-contract.md`、`templates/quality-gate-report.md`、`templates/quality-gate-decision.json`、`templates/delivery-outputs.json`、`templates/decision-log.tsv`、`templates/worker-handoff.md`、`templates/ownership.tsv`、`templates/lessons-ledger.tsv`。

## 信任曲线、RSI 与人类优化建议

- **信任阶梯 Stage 0–5（O07）**：分模型/任务/阶段给样本量、趋势与升级依据；数据不足直说，不捏造分数/增长；升级须人类确认，**不自动升权**；禁止跳级，Stage 4/5 需人类批准。
- **纠正固化（O08）**：任何缺陷/纠正（审核、视觉复审、人类反馈、CI 失败、BLOCKED、返工）记入 `lessons-ledger.tsv` 并指定落点（①代码库结构 ②CI 硬约束 ③rules ④skills ⑤模板/feature map）；复发项优先脚本/检查；`verified` 须有验证人与证据且落 ①/②。
- **自循环四环**：纠正固化环 → 信任阶梯环 → 机制评审环（每波收尾：重复缺陷/缺失检查/新 worker/skill/模板/自动化）→ 园丁巡检环（定期只读核验）。
- **人类优化建议（O09）**：写清原因、建议、待确认决定与 owner；不虚构人类意见。
- **上游回馈（O10）**：脱敏最小反例/回归用例 → 改通用规则/模板/检查器 → 复验 → patch + 公开 PR（未授权只留本地 patch 并如实标待提交）→ 记录审核状态/版本/吸收；私有内容绝不外传。可用 `$efe-feedback` / `tools/efe_feedback.py` 生成 `efe-output/feedback/feedback.md`、`feedback.json`（含 `o10_patch`）、可选 patch 摘要与待人工清单；自动拒绝私有路径/内部代号/真实项目或人员数据/凭据/原始业务数据；无改动输出 `no_upstream_change` + rationale；默认停在待人工，只有人类确认并授权才调用已登录 `gh` 发公开 PR（无权限走 fork），不自动合并/改 main。

## 必须运行脚本与人工审批

- 必须运行材料门/统一入口（若配置）；O10 上游回馈运行 `python3 tools/efe_feedback.py --root <项目根> --json`（默认停在待人工；提交前先 `--dry-run` 并由人类确认授权）；人工审核与视觉复审必须由独立审核者执行。
- 人类审批：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任升级、人类验收。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本、CI 与人工审批执行。细则见 `docs/03-three-gates.md`、`docs/02-trust-curve.md`、`docs/04-self-loop.md`。
