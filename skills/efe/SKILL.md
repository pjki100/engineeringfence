---
name: efe
description: "Engineering Fence（EFE）总入口：为 AI 辅助开发套用全流程工程围栏——开工前 S0–S8、实现、静态 profiles（后端 Java/RuoYi Mapper XML/DB、PC Vue 3+TS、小程序 uni-app→mp-weixin）、UI 对比/流程验证/性能测试三件套与 API-3S、交付 D1–D15 与质量门、O01–O10 交付输出、可用性/风险/信任曲线/RSI 与人工审批，含 PC 与小程序并行开发隔离规范，以及 computer use/Ego/Orca/OpenSkyDrive/自动化/飞书/模型路由等工具执行层约束。用户说 EFE、$efe、工程围栏、三道闸、交付前检查、接入工程围栏，或问项目该怎么按围栏做时使用。"
---

# EFE · Engineering Fence 总入口

EFE（Engineering Fence，工程围栏）让 AI agent 在多人、多线程、并行开发里默认做对：硬约束 + 引导 + 可复核证据 + 自循环。覆盖后端接口、PC 前端、小程序端、性能/接口延迟、交付输出与人工验收的完整开发测试流程；小程序并行只是其中一个专题。

仓库与全部脚本/文档：https://github.com/pjki100/engineeringfence

## 适用场景

- 新项目或新切片接入工程围栏；交付前过闸、补证据、跑静态检查与正式验收。
- 涉及后端接口（Java/RuoYi/Mapper XML/DB）、PC 前端（Vue 3+TS）、小程序（uni-app→mp-weixin）、性能、API-3S 接口延迟、O01–O10 交付输出、UI 对照、流程验证、可用性、风险、信任曲线、RSI 与上游回馈。
- 不适用：只问一段实现建议、不涉及交付证据的轻量问答（可直接回答，不必套全套）。

## 全流程地图（按需调用子技能）

| 阶段 | 做什么 | 调用 |
| --- | --- | --- |
| 开工前 | 读文档/查前提/定产出/写验收合同；贴 S0–S8 快照 | `$efe` + `docs/03-three-gates.md` §1、`templates/acceptance-contract.md` |
| 实现与静态检查 | backend / pc / miniapp / performance / api_latency / delivery 六项 profile | `$efe-profiles` |
| 接口与性能 | 适用性能方案优先 > 人类逐接口授权 > 3s 兜底；原始样本与逐接口报告 | `$efe-api-performance` |
| 测试三件套 | UI 对比（O03，ui_compare 集成中）、流程验证（O04，flow_verify 集成中）、性能（performance + api_latency / O02） | `$efe-testing` |
| 交付前 | D1–D15 自检、质量门报告/决策 JSON、O01–O10 交付清单 | `$efe-delivery` |
| 审核与回馈 | 8 条清单+视觉复审、UI 对照、流程/可用性/风险、信任曲线、RSI、人类优化建议 | `$efe-review-rsi` |
| PC 并行 | 独立 worktree/端口/缓存/浏览器会话，共享组件与锁文件串行协调，汇合交叉回归与 UI 同状态对比 | `$efe-pc-parallel` |
| 小程序并行 | 多 agent 隔离、并行构建/自测、汇合交叉回归 | `$efe-miniapp-parallel` |
| 工具/执行层 | computer use、Ego Lite、Orca CLI、OpenSkyDrive、automation/incoming webhook、飞书人机通道、模型路由及其围栏约束 | `$efe-tools` |

## 最小步骤

1. 定范围、非目标与验收合同（`templates/acceptance-contract.md`）。
2. 写 `fence-profiles.json`，显式声明适用 profiles 与 `profile_roots`（`docs/08-profile-entry.md`）。
3. 开发并按 profile 自测；交付前运行：
   - `python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <sha>`（只看材料）
   - `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <path> --expected-head <sha> --json`（必跑 profiles + 材料门；工具仓与目标根必须分离）
4. 按 `docs/03-three-gates.md` 完成 D1–D15、三路审查、8 条清单与独立视觉复审；按 `docs/09-delivery-outputs.md` 交齐 O01–O10。
5. 把缺陷与纠正记入 `lessons-ledger.tsv`，按 `docs/04-self-loop.md` 固化，并按 O10 脱敏回馈上游。

## 必须运行脚本与人工审批

- **必须运行**：`tools/fence_gate.py` 与 `tools/fence_profiles.py`（Python 3.10+，仅标准库，离线；不执行目标项目命令）。退出码 `0` 只表示材料/必跑项通过，可进入人工审核，**不代表业务验收、合并批准或生产放行**。
- **必须人工审批**：凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布；信任阶段升级须人类确认，agent 不得自签或自动放权。
- **边界**：本 skill 只是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批共同执行。CI 配置见仓库 `.github/workflows/fence-ci.yml`。

## 参考

`README.md`、`docs/`（01–09）、`docs/performance-testing.md`、`tools/`、`templates/`、`examples/all-profiles/`、`profiles/`、`examples/miniapp-parallel-poc/`。
