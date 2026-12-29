---
name: efe-testing
description: "EFE 测试三件套：UI 对比测试（同页签/同状态真实截图、布局实测、O03，配套 ui_compare 模块集成中）、流程验证测试（前提/步骤/预期/实际/证据/失败与缺测门禁、O04，配套 flow_verify 模块集成中）、性能测试（performance 预算+结果、api_latency API-3S 方案优先/逐接口授权/3s 兜底、O02）。用户要做 UI 对比、流程验证、性能/接口延迟测试或准备 O02/O03/O04 证据时使用。"
---

# EFE · 测试三件套：UI 对比 / 流程验证 / 性能

仓库：https://github.com/pjki100/engineeringfence 。依据：`docs/03-three-gates.md` §4、`docs/09-delivery-outputs.md`（O02–O04）、`docs/performance-testing.md`。静态 profile 只是预检，**不等于完整验收**；三类测试都必须有真实执行证据、独立审核与人工审批。

## 适用场景

- 交付前要补齐 O02（接口测试）、O03（UI 对比）、O04（流程验证）证据，或做性能验收与 API-3S 判定。
- 需要知道三类测试分别该跑什么、证据长什么样、哪些情况不得判通过。
- 不适用：只跑静态 `check.py` 就宣称验收通过；未执行/模拟/缺测按通过处理。

## 三类测试

| 测试 | 目标与最低证据 | 机器入口 / 当前状态 | 交付项 |
| --- | --- | --- | --- |
| **UI 对比测试** | 以确认的原型/设计或约定旧版界面为基线，对同页签/同状态/同弹窗的真实截图并排对比；布局用实测坐标/尺寸/列序/面板位置判定，不能只看元素存在；旧端缺失判「未取证」不判一致；截图须正常业务流、已脱敏；记录差异与未验证项 | 计划/集成中模块：`profiles/ui_compare/`（真实 PNG 图像差异比较、同状态/尺寸/阈值、正反例）；**当前仓库版本尚未包含该模块**，集成后命令为 `python3 profiles/ui_compare/check.py --root <目录> --json`。集成前按 `docs/03-three-gates.md` §4 人工审核与 `delivery`/`fence_gate.py` 材料门核对，不伪造工具输出 | O03 |
| **流程验证测试** | 逐流程写前提、关键步骤/分支（含失败/异常路径）、预期、实际、结果、证据与未验证环节；失败/缺测/未执行不得判通过 | 计划/集成中模块：`profiles/flow_verify/`（流程/步骤/证据/失败缺测门禁、正反例）；**当前仓库版本尚未包含该模块**，集成后命令为 `python3 profiles/flow_verify/check.py --root <目录> --json`。集成前按 O04 模板与人工流程验证执行并保留证据 | O04 |
| **性能测试** | 性能预算、测试计划、原始样本、结果、基线、复测与报告；`baseline_established` 只建立基线不是验收；正式验收只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`；API-3S 按「适用生效性能方案 > 人类逐接口授权 > 单次端到端 ≤3000ms 兜底」，单次超限不可被均值/P95/重跑抵消，逐接口中文报告，失败/缺测/待核实/例外分列 | 已集成：`profiles/performance/check.py`、`profiles/api_latency/check.py`、`tools/fence_profiles.py` | O02 |

## 命令

```bash
# 性能 + API-3S（已集成；离线只读、不发流量）
python3 profiles/performance/check.py --root <目录> --json
python3 profiles/api_latency/check.py --root <目录> --json
python3 profiles/api_latency/check.py --root <目录> --markdown report.md

# UI 对比 / 流程验证（模块集成后；当前分支尚未包含，勿伪造结果）
# python3 profiles/ui_compare/check.py --root <目录> --json
# python3 profiles/flow_verify/check.py --root <目录> --json

# 统一入口（正式验收：必跑 profiles + 材料门；backend 必带 api_latency，且必带 delivery）
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json \
  --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json \
  --expected-head <sha> --json
```

- 退出码：`0` pass（仅表示所跑检查通过）；`1` fail（超限/失败/缺测/声明矛盾等）；`2` error/配置/路径错误；`3` not_applicable（**不是通过**）。
- UI 对比取证工具：Ego Lite / computer use / Orca CLI 等仅作执行手段；工具失败记 `BLOCKED_TOOL` 不判 PASS/FAIL，保留原始错误与恢复尝试，截图脱敏，同一页面依赖动作串行（见 `$efe-tools` 与 `docs/05-agent-invocation.md` §6）。
- 合成示例：`profiles/api_latency/examples/`、`profiles/performance/examples/`、`examples/all-profiles/`；模板：`templates/delivery-outputs.json`、`templates/delivery-outputs.md`、`templates/acceptance-contract.md`、`templates/quality-gate-decision.json`。

## 必须运行脚本与人工审批

- 必须运行：已集成模块的 `check.py` 与统一入口（`--require-acceptance` 为正式验收）；UI 对比/流程验证在模块集成前按 O03/O04 人工执行并留证，集成后必须跑对应模块。`fence_gate.py` / `fence_profiles.py` 退出 `0` 只表示材料/必跑项自洽，**不代表业务验收、合并批准或生产放行**。
- 人工审批：性能方案/逐接口授权/放宽阈值、UI 差异签认与独立视觉复审、真实外部对接/设备、凭据/TLS、范围/基线变更、发布/合并；人类验收前 BLOCKER=0 且 MAJOR=0。
- 未执行、模拟、缺测、未取证必须如实分列；不得把静态检查或计划中的模块写成已完成验收。
- 本 skill 只是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。细则见 `docs/03-three-gates.md`、`docs/09-delivery-outputs.md`、`docs/performance-testing.md`、`profiles/performance/README.md`、`profiles/api_latency/README.md`。
