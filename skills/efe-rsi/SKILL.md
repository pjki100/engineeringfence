---
name: efe-rsi
description: "EFE RSI 自循环与学习：模型信任曲线（Stage 0–5，不自动升权）、RSI 自循环四环、reflect/ruminate/meditate/correct 学习循环、lessons-ledger.tsv 唯一缺陷台账、O08 RSI 自循环优化建议与 O09 人类优化建议、规则表/工程原则维护；与 $efe-feedback（O10 脱敏上游回馈）和 $efe-delivery 明确分工。用户要复盘、沉淀 lessons-ledger、做学习循环/纠正固化、评估信任阶段或整理人类优化建议时使用。不承担代码/视觉审核执行（见 $efe-review）。项目已激活 EFE 时后续无需再次 $efe；用户说“RSI/复盘/学习循环/纠正固化/信任曲线/更新 lessons-ledger/人类优化建议”时使用。"
---

# EFE · RSI 自循环与学习（`$efe-rsi`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`docs/02-trust-curve.md`、`docs/04-self-loop.md`、`docs/09-delivery-outputs.md`、`docs/10-engineering-principles.md`；详细步骤见 [`references/learning-loop.md`](references/learning-loop.md)。

## 适用场景

- 每次纠正、每波收尾、审核/人类反馈/CI 失败/BLOCKED/返工之后做复盘与固化。
- 评估模型信任曲线与升级证据（O07）；把缺陷/纠正登记到唯一台账 `lessons-ledger.tsv` 并选择固化落点。
- 产出 O08 RSI 自循环优化建议与 O09 人类优化建议；维护“规则 → 由什么强制 → 落点”表与工程原则。
- 不适用：执行代码、视觉、流程、可用性或风险审核（由 `$efe-review` 承担）；代替人类验收或信任升级；直接提交公开 PR（通用改进走 `$efe-feedback`）。

## 信任曲线（Stage 0–5，不自动升权）

- **信任阶梯**：Stage 0 盯每一步 → Stage 1 验证（看证据）→ Stage 2 Skills（教练/后座司机）→ Stage 3 Evals（定标准看分数）→ Stage 4 云端规模化（主厨）→ Stage 5 自动合并（事后抽检）。
- **评估方式（O07）**：分模型/任务/阶段给样本量、趋势与升级依据；数据不足直说，不捏造分数/增长/置信度；`data_sufficient=false` 时写 `insufficient_data_note`，不得填 `score`/`growth`/`confidence_score`。
- **升级规则**：升级必须“证据齐全 + 人类确认”，agent 不得自签；`auto_privilege_change=false`；任何 `upgrade_applied=true` 须 `human_confirmed=true` 与 `confirmed_by`；禁止跳级，Stage 4/5 需人类批准；审核发现假阳性/假阴性时降级并行规模并先固化检查/skill，不靠加人解决。
- **证据来源**：验证 CLI + feature map 可用性、skill eval 10/10 记录、CI 硬约束全绿且能变红、连续 2 轮零 BLOCKER / 零 MAJOR 验收、串行约束与锁完备、成本/额度可控。

## 纠正固化（O08 / O09）与唯一台账

- **唯一缺陷台账**：任何缺陷/纠正（审核发现、视觉/人工反馈、CI 失败、BLOCKED、返工）记入 `lessons-ledger.tsv`（`lesson_id/date/source/defect/root_cause/fix_layer/landing/owner/status/verified_by`），**不另起重复台账**。
- **固化落点**：按 ①代码库结构 / ②CI 硬约束 / ③rules / ④skills / ⑤模板与 feature map 选择；复发项优先脚本/检查；`verified` 须有验证人与证据且落 ①/②；未验证不得关闭；同一根因复发未硬化会被 `fence_gate.py` 拒绝。
- **落地方法 `correct`**：同类错误出现 ≥2 次或规则已有却复发时，按“架构消除 → 类型/静态检查/CI → 行为测试 → 文档/规则（最后）”最高层修复，并证明新检查在真实历史错误上变红；例外写在违规行并带原因/到期/人类批准；错误不可能再发生就删规则。
- **O08 自循环优化建议**：每条写清缺陷→根因→围栏改动→复验，状态严格区分 `proposed / landed / verified`；`verified` 须有验证人与证据；不得把建议写成已验证。
- **O09 人类优化建议**：写清原因、建议、待确认决定与 owner；不虚构人类意见；如填 `human_opinion` 须 `human_confirmed=true` + `confirmed_by`。
- **自循环四环**：纠正固化环 → 信任阶梯环 → 机制评审环（每波收尾：重复缺陷/缺失检查/新 worker/skill/模板/自动化）→ 园丁巡检环（定期只读核验台账/证据/feature map/镜像/硬约束）。

## 学习循环（reflect / ruminate / meditate / correct）

**质量门槛**：一条记录/原则要留下，至少满足高信号（没有它 agent 会可靠地做错）、高频（多数会话/同类任务会遇到）或高影响（做错会显著损害或返工）；且 6 个月后仍成立、会改变未来行为、不是现有条目的换领域复述。宁可少而准。详见 [`references/learning-loop.md`](references/learning-loop.md)。

- **reflect（每次纠正 / 每波收尾）**：读 `lessons-ledger.tsv`、相关 skill、规则表与 `docs/10-engineering-principles.md` → 扫描本会话/本波（错误与纠正、偏好、代码库知识、工具怪癖、决策与理由、skill/编排摩擦、重复手工步骤）→ 跳过琐碎/已记录/会过期细节 → **先问能否变 lint/类型/脚本/检查/模板/测试**（能则结构化并跳过文字笔记）→ 路由到 `lessons-ledger.tsv`、对应 skill、规则表/原则或 backlog → 验证（新检查在旧错误上变红、修复后变绿；skill 变更重跑 eval）→ 输出 Reflect Summary。
- **ruminate（周期性 / 按需）**：只在授权范围内读历史会话/台账/审核记录；先建现有记录快照给只读分析子代理避免重复；抽取纠正原话（脱敏）、反复偏好、技术学习、工作流、摩擦与期望能力；按频率/事实准确性/影响积极过滤，呈现候选表（finding / 频率与证据 / 建议动作）由用户确认后落地；清理临时文件。
- **meditate（定期审计与修剪）**：审计过时/冗余/低价值/冗长/孤儿/冲突条目并合并修剪；只有独立、有 2+ 条证据、可执行的新模式才提炼为新原则；对照原则审查 skill 是否冲突、错过结构强制、重复机制已处理内容、`description` 是否臃肿；应用变更走 diff 评审；输出 Pruned / Extracted / Skill review / Housekeep 摘要。
- **correct（纠正 → 最高层固化）**：同错误类出现 ≥2 次或规则已有却复发时，按架构消除 → 类型/静态检查/CI（错误信息给出正确用法，存量模式只拦新增）→ 行为测试 → 文档/规则（最后）修复；证明新检查在真实历史错误上变红；例外写在违规行上带原因/到期/人类批准；维护“规则 → 由什么强制”表，错误不可能再发生就删规则。

## 规则表与工程原则维护

- 在 `AGENTS.md` / `CREW.md` 或项目规则文档维护“规则 → 由什么强制 → 落点”表（示例见 `docs/10-engineering-principles.md` §1）；规则在而检查不在 = 待结构化候选，不是已完成固化。
- 操作者纠正时：修错误并加规则；规则已存在却无强制 = 重复缺陷，当次修到最高层；无法自动强制的判断类原则保留并附反例、触发场景与验收。
- 原则维护：P25 Encode Lessons in Structure（把教训编码进结构）、P28 High-Signal Memory（高信号记忆）等；meditate 时审计 skill 是否与原则/规则冲突或重复。
- 判断类原则与结构强制分开：能结构化的必须落 ①/②；原则只是判断依据，不替代脚本/CI/人工审批。

## 与其他技能的分工

- **`$efe-review`**：负责审核/验收执行、视觉与 UI 质量检查、流程/可用性/风险审核与缺陷裁决；本技能不执行这些审核，只消费其缺陷与纠正并做固化/学习。
- **`$efe-delivery`**：负责 O01–O10 交付输出与质量门材料；本技能产出 O08 RSI 自循环优化建议与 O09 人类优化建议，并维护 `lessons-ledger.tsv`。
- **`$efe-feedback`**：负责 O10 脱敏上游回馈包与人类授权后的公开 PR；本技能把可复用通用改进脱敏后交给 `$efe-feedback`，私有内容绝不外传。
- 唯一缺陷台账仍是 `lessons-ledger.tsv`；信任升级、公开 PR、合并/发布与人类验收仍由人类审批。

## 人类可读报告（复盘与建议给人看时要显性）

- O07 信任曲线、O08 RSI 建议、O09 人类优化建议等给人看的产出，用 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`（状态徽标分列、缺失明确占位、证据内嵌渲染），并用 `--check-report` 校验；禁止只给路径。约定见 `templates/REPORT-CONVENTIONS.md`。

## 必须运行脚本与人工审批

- 必须运行材料门/统一入口（若配置）；O10 上游回馈运行 `python3 tools/efe_feedback.py --root <项目根> --json`（默认停在待人工；提交前先 `--dry-run` 并由人类确认授权）。
- 人类审批：信任阶段升级、公开 PR 提交授权、合并/发布、生产写入、凭据/TLS、范围/基线变更、不可逆动作与人类验收；agent 不得自签；不伪造 PASS/证据，不自动合并/发布/写生产。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本、CI 与人工审批执行。细则见 `docs/02-trust-curve.md`、`docs/04-self-loop.md`、`docs/09-delivery-outputs.md`、`docs/10-engineering-principles.md`、`skills/efe-feedback/SKILL.md`、`skills/efe-delivery/SKILL.md`。
