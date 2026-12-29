---
name: efe
description: "Engineering Fence（EFE）总入口与默认全自动流水线：调用 $efe 后自动识别项目根/技术栈与适用 profiles，生成或校验 fence-profiles.json，运行静态/行为/API-3S/performance/UI 对比/流程验证检查，生成 O01–O10 交付输出与证据索引、质量门草稿和 efe-output/ 汇总；覆盖后端 Java/RuoYi、PC Vue3+TS、小程序、性能、UI 对比、流程验证、审核/信任曲线/RSI、PC/小程序并行与工具执行层约束。用户说 EFE、$efe、工程围栏、三道闸、交付前检查或接入工程围栏时使用。"
---

# EFE · Engineering Fence 总入口（默认全自动流水线）

> **默认模式：调用 `$efe` 后自动执行完整流程，无需额外参数。**

EFE（Engineering Fence，工程围栏）覆盖后端接口、PC 前端、小程序端、性能/API-3S、UI 对比、流程验证、O01–O10 交付输出、审核/RSI 与人工审批的完整开发测试流程；PC 与小程序并行只是其中两个专题。仓库：https://github.com/pjki100/engineeringfence

## 默认自动步骤（`$efe` 无参数即执行）

1. **识别项目**：确定项目根、技术栈与适用 profiles（`backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`），并记录非目标与边界。
2. **生成/校验 manifest**：项目已有 `fence-profiles.json` 则校验；没有则按探测结果生成（放 `efe-output/fence-profiles.json`，需复核；不覆盖项目原有文件）。
3. **运行检查**：运行 `tools/efe_run.py`（只调工具仓可信脚本，不执行目标项目命令）及必要的 `tools/fence_profiles.py` / `tools/fence_gate.py`；覆盖当前可用的静态、行为、API-3S、performance、ui_compare、flow_verify、delivery 检查。
4. **生成 O01–O10 与证据索引**：在 `efe-output/` 生成 `delivery-outputs.draft.json`（全部 `not_run`，不填 pass）、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`（恒 `pass=false`）、`pending-human.md`。
5. **项目测试命令**：仅在项目已有且授权范围内运行可安全只读/本地的测试命令（如 typecheck / lint / 单测 / build / 浏览器回归），保留命令、版本、SHA 与输出；不执行未知脚本、不联网业务、不写生产库。
6. **自动修复可逆静态问题并重跑**：仅修复静态 findings/格式/配置类可逆问题，重跑相关检查；不得改测试来制造通过。
7. **汇总最终输出物**：写入 `efe-output/`（或用户指定目录）：
   - `efe-summary.md`、`efe-results.json`
   - `profiles/<name>.json`（各 profile 原始结果）
   - `delivery-outputs.draft.json`、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`
   - `pending-human.md`（未完成/待人工清单；含 UI/flow 证据、项目测试、凭据、审批）
8. **停在 BLOCKED**：遇到失败、缺测、缺证、需要凭据、真实外部系统/设备、不可逆动作或合并/发布时停止推进，输出明确原因、已尝试步骤与需要人做什么。

确定性命令（可复跑）：

```bash
python3 tools/efe_run.py --root <项目根> --out efe-output [--require-acceptance] [--json]
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <JSON> --expected-head <sha> --json
python3 tools/fence_gate.py --root . --decision <JSON> --expected-head <sha> --json
```

## 子技能（按需调用）

| 阶段 | 做什么 | 调用 |
| --- | --- | --- |
| 静态 profiles | backend / pc / miniapp / performance / api_latency / delivery / ui_compare / flow_verify | `$efe-profiles` |
| 测试三件套 | UI 对比（`ui_compare` + O03）、流程验证（`flow_verify` + O04）、性能（`performance` + `api_latency` + O02） | `$efe-testing` |
| 接口与性能 | 方案优先 > 逐接口授权 > 3s 兜底；原始样本与逐接口报告 | `$efe-api-performance` |
| 交付闸门 | S0–S8、D1–D15、质量门、O01–O10、上游回馈 | `$efe-delivery` |
| 审核与 RSI | 8 条清单+视觉复审、UI 对照、流程/可用性/风险、信任曲线、RSI、人类优化建议 | `$efe-review-rsi` |
| PC 并行 | 独立 worktree/端口/缓存/浏览器会话，共享文件单写端，汇合交叉回归 | `$efe-pc-parallel` |
| 小程序并行 | 多 agent 隔离、并行构建/自测、汇合交叉回归、PoC 复跑 | `$efe-miniapp-parallel` |
| 工具/执行层 | computer use、Ego Lite、Orca CLI、OpenSkyDrive、automation/webhook、飞书、模型路由 | `$efe-tools` |

## 明确边界

- **自动完成 ≠ 自动审批**：不得伪造 `pass`，不得自动合并/发布/改生产/写库/绕过人类签认；最终输出必须分列已通过、失败、未测、模拟、待人工。
- 退出码 `0` 只表示材料/所跑检查通过，可进入人工审核；`production_acceptance` 固定 `not_determined`。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。
- 必须人工审批：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任阶段升级。
- 细则：`README.md`、`docs/01`–`docs/09`、`docs/performance-testing.md`、`tools/`、`templates/`、`profiles/`、`examples/all-profiles/`、`examples/miniapp-parallel-poc/`。
