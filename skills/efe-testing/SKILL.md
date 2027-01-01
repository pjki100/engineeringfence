---
name: efe-testing
description: "EFE 测试三件套：UI 对比测试（ui_compare：真实 PNG 像素差异、显式阈值、签认区域，对应 O03）、流程验证测试（flow_verify：计划/结果/证据/hash 一致性与失败缺测模拟门禁，对应 O04）、性能测试（performance 预算+结果、api_latency API-3S 方案优先/逐接口授权/3s 兜底，对应 O02），并衔接项目本地验证 skill/行为级 feature map（$efe-verify）与属性/对抗验证（$efe-adversarial）。用户要做 UI 对比、流程验证、性能/接口延迟测试或准备 O02/O03/O04 证据时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“跑测试/UI 对比/流程验证/性能测试/补 O02–O04 证据”时使用。"
---

# EFE · 测试三件套：UI 对比 / 流程验证 / 性能

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。依据：`docs/03-three-gates.md` §4、`docs/09-delivery-outputs.md`（O02–O04）、`docs/performance-testing.md`。静态 profile 只是预检，**不等于完整验收**；三类测试都必须有真实执行证据、独立审核与人工审批。

## 适用场景

- 交付前补齐 O02（接口测试）、O03（UI 对比）、O04（流程验证）证据，或做性能验收与 API-3S 判定。
- 需要知道三类测试分别跑什么、输入格式、证据要求与不得判通过的情形。
- 不适用：只跑静态检查就宣称验收通过；未执行/模拟/缺测按通过处理。

## 三类测试与命令

| 测试 | 目标与最低证据 | 机器入口（已集成） | 交付项 |
| --- | --- | --- | --- |
| **UI 对比测试** | 基线（原型/设计/旧版）与实装同页签/同状态/同弹窗真实截图；布局实测；差异与未验证分列；旧端缺失判未取证不判一致；正常业务流、脱敏 | `python3 profiles/ui_compare/check.py --root <项目根> --json`：读取 `ui-compare/manifest.json`，真实解码 PNG 逐像素比较，显式阈值（无隐式默认），签认差异需 `id/region/reason/approved_by/approved_at`，禁止整图豁免/伪签认；退出码 `0/1/2` | O03 |
| **流程验证测试** | 逐流程前提、步骤/分支（含失败路径）、预期、实际、结果、证据与未验证；失败/缺测/模拟不得放行 | `python3 profiles/flow_verify/check.py --root <项目根> --json`：读取 `flow-verification/plan.json`+`results.json`（或 `flow-evidence.json`），校验流程/步骤齐全、证据存在非空非占位、声明 hash/size 与文件一致、声明与实际一致；退出码 `0/1/2` | O04 |
| **性能测试** | 预算、计划、原始样本、结果、基线、复测与报告；`baseline_established` 不是验收；API-3S 逐接口报告 | `python3 profiles/performance/check.py --root <目录> --json`、`python3 profiles/api_latency/check.py --root <目录> --json`（离线只读、不发流量/请求） | O02 |

统一入口（正式验收需 `--require-acceptance`，且必须选择并通过 `delivery`；选 `backend` 时还必须选并通过 `api_latency`）：

```bash
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json \
  --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json \
  --expected-head <sha> --json
```

`fence-profiles.json` 中可选 profile：`ui_compare`（`profile_roots` 通常为 `.`，读取 `<root>/ui-compare/manifest.json`）、`flow_verify`（通常为 `.`，读取 `<root>/flow-verification/`）；也可直接单独运行 `check.py`。合成示例见 `profiles/ui_compare/examples/`、`profiles/flow_verify/examples/`、`profiles/api_latency/examples/`、`profiles/performance/examples/`、`examples/all-profiles/`。

## 项目本地验证 skill、feature map 与对抗验证（配合，不替代）

三类测试是**证据门禁**；真实驱动与取证由项目本地验证 skill + 行为级 feature map 承担，具体流程见 `$efe-verify`：

- **`$efe-verify`**：生成/维护项目本地 `verify-<app>`（Launch / Doctor / Drive / Evidence / Cleanup / Helpers）与按功能分文件的行为级 feature map（固定四问：存在什么 / 用户如何到达 / 如何驱动 / 哪里容易骗人；`features/README.md` 给 sweep 顺序）；像用户一样驱动真实运行构建并保留证据（清理不删证据），对接 `flow_verify` 的 `flow-verification/plan.json`+`results.json`（O04）与 `ui_compare` 的 `ui-compare/manifest.json`（O03），并支撑 O05 可用性评估。模板：`templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`。
- **`$efe-adversarial`**：可选属性/随机探索与独立对抗审查（不变量、accept/reject、失败 trace 复现/收缩/台账分诊；Bombadil/Hegel 等为可选工具，缺失记 `BLOCKED_TOOL`/未运行，不设强制依赖）；发现进入 O04/O06/审核证据，不替代真实驱动与人工验收。
- **分工**：`$efe-verify` 负责“怎么真实驱动与取证”；`$efe-testing` 负责“证据格式/一致性与门禁”；`$efe-review` 负责“8 条清单 + 独立视觉复审 + 业务含义”；`$efe-delivery` 负责“O01–O10 交付输出与质量门”。任何一层通过都不等于业务验收/合并批准。

## 三类测试的边界

- **ui_compare**：只做像素对比与门禁；不启动浏览器、不生成截图；图片一致 ≠ 业务流程/交互/权限通过。截图取证由 Ego Lite / computer use / Orca CLI 或项目验证 skill（`$efe-verify`）完成（同状态、正常业务流、脱敏；工具失败记 `BLOCKED_TOOL`，同页动作串行）。O03 仍需人工核对布局、列序、面板位置、文案与流程，并按 `$efe-review` 的 UI/交互质量清单复核。
- **flow_verify**：只校验计划/结果/证据与声明一致性；不执行目标项目代码/浏览器/API。真实流程由 Ego / Playwright / computer use / API 脚本执行；流程覆盖与证据业务含义仍需人工审核。
- **performance / api_latency**：`performance` 只读预算与结果，不发流量；`api_latency` 按「适用生效性能方案 > 人类逐接口授权 > 单次端到端 ≤3000ms 兜底」，单次超限不可被均值/P95/重跑抵消，超时/HTTP 非 2xx/业务失败/漏测/待核实/例外分列；逐接口中文报告；真实压测/接口测试由项目工具与人工完成。

## 人类可读报告（截图必须显性渲染）

- 三类测试（O02/O03/O04）的交付报告给人看时必须显性、可视：运行 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`（UI 对比参考图/实装图并排内嵌、流程步骤证据内嵌、状态徽标分列、缺失明确占位）；`python3 tools/efe_report.py --check-report <报告>` 校验不存在未内嵌图片/裸路径。只给 `ui-compare/...`、`flow-verification/...` 路径不算交付。
- 约定见 `templates/REPORT-CONVENTIONS.md`、`docs/12-human-readable-reports.md`。

## 必须运行脚本与人工审批

- 必须运行：已集成模块的 `check.py` 与统一入口（正式验收显式 `--require-acceptance`）；`tools/efe_run.py` 可自动运行这些检查并汇总到 `efe-output/`。退出码 `0` 只表示所跑检查通过，**不代表业务验收、合并批准或生产放行**。
- 人工审批：性能方案/逐接口授权/放宽阈值、UI 差异签认与独立视觉复审、流程覆盖与业务含义、真实外部对接/设备、凭据/TLS、范围/基线变更、发布/合并；人类验收前 BLOCKER=0 且 MAJOR=0。
- 未执行、模拟、缺测、未取证必须如实分列；不得把静态检查或草稿写成已完成验收。
- 本 skill 只是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。细则见 `profiles/ui_compare/README.md`、`profiles/flow_verify/README.md`、`profiles/performance/README.md`、`profiles/api_latency/README.md`、`docs/03-three-gates.md`、`docs/09-delivery-outputs.md`、`docs/performance-testing.md`、`skills/efe-verify/SKILL.md`、`skills/efe-adversarial/SKILL.md`。
