---
name: efe-delivery
description: "EFE 交付前闸门与交付输出：执行开工前 S0–S8 与交付前 D1–D15 自检、验收合同、质量门报告/QUALITY_GATE_DECISION.json、三路审查、8 条清单+视觉复审，以及 O01–O10 通用交付输出（模块、接口测试、UI 对照、流程验证、可用性、风险、信任曲线、RSI、人类优化建议、脱敏上游 patch/PR），并衔接项目本地验证 skill/feature map、代码理解批判、对抗验证与场景 playbooks。用户准备交付/验收、写质量门材料、补 O01–O10 或做上游回馈时使用；审核执行见 $efe-review、RSI 学习见 $efe-rsi、环境补齐见 $efe-env-setup。项目已激活 EFE 时后续无需再次 $efe；用户说“验收/交付/质量门/提交前检查/O01–O10/补齐证据/写报告”时使用。"
---

# EFE · 交付闸门与 O01–O10 交付输出

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。完整规则：`docs/03-three-gates.md`、`docs/09-delivery-outputs.md`。

## 适用场景

- 一个切片实现完成，准备交付、写质量门报告/决策 JSON、提交负责人审核或人类验收。
- 需要按 O01–O10 逐项交齐证据，或把项目问题脱敏回馈上游。
- 不适用：尚未实现/未验证就想要“通过”；本流程不替代真实测试与人工验收。

## 三道闸（按顺序，不得先盖章后补）

1. **开工前 S0–S8**：读文档、自查前提、定产出形态、识依赖、判成本、查红线、定完成定义（验收合同）、关联上下游；在开工消息贴快照（`docs/03-three-gates.md` §1）。
2. **交付前 D1–D15**：逐条自检并写入 `QUALITY_GATE_REPORT.md`（不转嫁、不半途、不隐藏最优步、不伪阻断、不尾巴豁免、自主闭环、活干到底、确定性、可靠验证含负例、沟通准确、语言后门审计、闸门时机、可核验依据、隐含口径显式化、豁免边界）。G1–G12 已并入 D1–D15，**只跑一遍**。
3. **交付质量门流水线**：验收合同 → 六类交付物 `RUN / RESULT / VISUAL / DOC / MODEL / PACKAGE` → 三路审查（一致性/完整性/展示质量）→ `BLOCKER/MAJOR/MINOR/BLOCKED` 分级 → 修复-复审 → `QUALITY_GATE_REPORT.md` + `QUALITY_GATE_DECISION.json` → 负责人 8 条清单 + 独立视觉复审 → 零缺陷才交人类验收。

## O01–O10 交付输出（默认契约，非 D16）

| ID | 交付输出 |
| --- | --- |
| O01 | 可运行系统模块本身（版本/入口/复现/范围；不得只交说明） |
| O02 | 接口测试报告（适用性能方案优先、3s 兜底；逐接口，缺测/失败/例外/待核实分列） |
| O03 | UI 原型/设计或旧版界面对比报告（同页签同状态真实截图、布局差异、未验证分列） |
| O04 | 流程验证测试报告（前提/步骤/预期/实际/结果/证据/未验证） |
| O05 | 功能可用性评估（以用户任务能否完成评估，不用 HTTP 200 替代） |
| O06 | 风险评估（依据/影响/应对/负责人/复验） |
| O07 | 模型信任曲线成长评估（样本量/趋势/升级依据；数据不足直说；不自动升权） |
| O08 | 工程围栏 RSI 自循环优化建议（缺陷→根因→围栏改动→复验；区分 proposed/landed/verified） |
| O09 | 需要人类优化的建议（原因/建议/待确认决定；不虚构人类意见） |
| O10 | 脱敏优化 patch + 上游公开 PR（最小反例/回归→改规则/模板/检查器→复验→patch+PR→审核状态/版本/吸收） |

- **证据来源衔接**：O03/O04/O05 的真实驱动与取证由项目本地验证 skill + 行为级 feature map 提供（`$efe-verify`，`templates/verify-*.md`），再由 `ui_compare`/`flow_verify` 做证据门禁；O06 风险可参考 `$efe-how` 的 blast-radius（安全事实 + 运行证明/unproven）与 `$efe-adversarial` 的属性/对抗发现；O08 建议由 `$efe-rsi` 学习循环（reflect/ruminate/meditate/correct）产生并按 `proposed/landed/verified` 分列；审核执行与视觉复审由 `$efe-review` 承担，O10 脱敏上游回馈由 `$efe-feedback` 承担。以上均为证据输入，不替代 8 条清单、独立审核与人工验收。
- **playbook 对应**：feature / bug-fix / refactor / perf / visual parity / multi-phase-plan / opening-a-PR / shipping / overnight 等任务按 `$efe-playbooks` 执行，仍受本 skill 的三道闸与 O01–O10 契约约束；`overnight` 只到 verified + CI 绿 + 待人工，不自动合并/发布/夜间自动部署。
- `delivery-outputs.json` 状态只能是 `pass / fail / blocked / not_run / simulated / not_applicable`；未测、模拟、不适用、失败与通过**分列**，不得宣称验收通过。
- 顶层 `review_status=approved` 才可 pass；`reviewer != owner`；`report_stage=stage` 是阶段报告（`actual_conclusion=stage_only`），不是验收通过。
- O10 未授权公开只制本地 patch 并如实标待提交；PR 发出可记 `open`（已提≠已合并）；私有实现/报告/原始数据/内部路径/凭据绝不进公开 PR。
- O10 可用 `$efe-feedback` / `tools/efe_feedback.py` 生成脱敏回馈包（`feedback.md`、`feedback.json`、可选 patch 摘要与待人工清单，含 `o10_patch`）；默认停在待人工，只有人类确认并授权才调用已登录 `gh` 发公开 PR（无权限走 fork），不自动合并/改 main；无改动输出 `no_upstream_change` + rationale。
- 模板：`templates/delivery-outputs.json`、`templates/delivery-outputs.md`、`templates/quality-gate-report.md`、`templates/quality-gate-decision.json`、`templates/acceptance-contract.md`、`templates/lessons-ledger.tsv`、`templates/ownership.tsv`、`templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`。
- 原则依据：`docs/10-engineering-principles.md`（Prove It Works / Encode Lessons in Structure / Sequence Verifiable Units 等）；批判与影响半径见 `$efe-how`；独立对抗审查见 `$efe-adversarial`；学习循环见 `skills/efe-rsi/references/learning-loop.md`。

## 人类可读报告（给人看的必须显性、可视）

- 机器 JSON（`delivery-outputs.json`、`QUALITY_GATE_DECISION.json`、profile 结果 JSON）保持原样；**给人看的版本不能只给路径**。交付前运行 `python3 tools/efe_report.py --root <项目根>` 生成自包含单文件 HTML `efe-output/human-report.html`：截图 base64 内联 + 图注 + 点击放大、O01–O10 状态徽标分列、缺失截图显示“缺失 / 未采集”占位；再运行 `python3 tools/efe_report.py --check-report efe-output/human-report.html` 校验没有裸路径/坏链接。UI 对比（`ui_compare`）证据直接读 `ui-compare/manifest.json`；内置输入之外的自定义报告用 `templates/report-manifest.json` 汇总。约定见 `templates/REPORT-CONVENTIONS.md` 与 `docs/12-human-readable-reports.md`。
- 向人汇报时，主要截图用附件内联展示；禁止把相对路径/截图路径当展示。

## 必须运行脚本与人工审批

```bash
python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <sha> --json
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance \
  --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <sha> --json

# $efe 默认流水线：汇总检查并生成 efe-output/ 草稿（不执行目标项目命令；草稿恒 pass=false）
python3 tools/efe_run.py --root . --out efe-output [--require-acceptance] --json

# O10 上游回馈（按需）：脱敏包与待人工清单；默认不 push/开 PR/合并/改 main
python3 tools/efe_feedback.py --root <项目根> --json
```

- UI 对比（O03）可用 `profiles/ui_compare/check.py`，流程验证（O04）可用 `profiles/flow_verify/check.py`；O02 用 `profiles/api_latency/check.py` 与 `profiles/performance/check.py`。
- `efe-output/` 中的 `delivery-outputs.draft.json` / `QUALITY_GATE_*.draft.*` 只是草稿，所有 O01–O10 为 `not_run`，不得当验收通过；需按本文与 `docs/09-delivery-outputs.md` 补真实证据、独立审核与人类确认。

- 退出码 `0` 仅表示材料/必跑项自洽，可进入人工审核；**不等于业务验收、合并批准或生产放行**。`gate_list` 固定 `D1-D15`，不新增 D16。
- 必须人工审批：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布；人类验收前 MAJOR 必须清零、BLOCKER=0。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本退出码、CI 与人工审批执行。细则见 `docs/03-three-gates.md`、`docs/09-delivery-outputs.md`、`profiles/delivery/README.md`。
