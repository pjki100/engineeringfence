---
name: efe-api-performance
description: "EFE 接口测试与性能验收：后端接口延迟硬门 API-3S 与性能测试规范。判定优先级为适用生效性能方案 > 人类逐接口授权 > 单次端到端 ≤3000ms 兜底；保留原始失败，不用均值/P95/重跑去抵消超限，逐接口报告，缺测/待核实/例外分列。用户要设计性能测试方案、核对接口 3 秒门禁、准备 api-inventory.csv/api-samples.csv 或分析性能结果时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“接口太慢/性能测试/3 秒门禁/API-3S/压测/延迟预算”时使用。"
---

# EFE · 接口测试与性能验收（API-3S / performance）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。完整规范：`docs/performance-testing.md`、`profiles/api_latency/README.md`、`profiles/performance/README.md`。

## 适用场景

- 为后端接口/业务流设计性能测试、验收合同（目标 + 信号源 + 阈值 + 频率）、负载模型、原始样本与报告。
- 需要核对 API-3S 接口延迟硬门，准备或复核 `api-inventory.csv` / `api-samples.csv` / 方案/授权文件。
- 不适用：本 profile **不发请求、不压测、不联网**；真实发流量与接口业务正确性由项目测试工具与人工完成。

## API-3S 判定优先级（后一步不得覆盖前一步）

1. **适用、已生效且可核对的性能测试方案**：按方案的范围、阈值、比较符、统计口径与条件判定（更严或更宽均照办）。
2. **人类逐接口授权**：方案未规定响应时间时，须有可追溯的逐接口授权（接口、上限、依据、授权人、时间）；无效/过期/冲突授权不生效。
3. **兜底**：无适用方案且无逐接口授权时，每次端到端 **≤ 3000ms**（原始精度，恰好 3000 通过）。

不可抵扣规则：

- 单次超限不能被均值、P95/P99、预热、去失败或重跑抵消；失败样本保留。
- 超时、HTTP 非 2xx、业务断言失败、漏测、待核实、例外分列，不得整体放行。
- 放宽 3s 必须有可核对的人类确认方案或逐接口授权；待核实不得按 3s 判通过。
- 逐接口报告列依据、实测、缺测；未验证不放行，违规退回责任人复测。

## 性能测试证据链

- 合同四要素：目标、信号源、阈值、频率；口径显式化（单位、分位、窗口、舍入、时区）。
- 业务流与成功断言、负载模型（峰值/并发/到达率，开/闭模型）、环境/数据/冷热/预热、压测机校准。
- 原始样本不可删改；结果判定按优先级定状态；`baseline_established` 只建立基线，**不是验收**；正式验收只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`。
- 合成示例：`profiles/api_latency/examples/`、`profiles/performance/examples/`、`examples/all-profiles/`；模板：`templates/acceptance-contract.md`、`templates/verification-cli-contract.md`。

## 命令与必须运行脚本

```bash
# API-3S 离线证据门禁（退出码 0/1/2/3）
python3 profiles/api_latency/check.py --root <含 api-inventory.csv/api-samples.csv 的目录> --json
python3 profiles/api_latency/check.py --root <目录> --markdown report.md

# 性能预算 + 结果门禁
python3 profiles/performance/check.py --root <目录> --json

# 统一入口正式验收（backend 必须同时选 api_latency 与 delivery）
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --json
```

- 退出码：`0` pass；`1` 超限/失败/缺测/无效方案或授权/冲突；`2` 解析/路径错误或缺接口证据；`3` 不适用（**不是通过**）。
- 必须运行对应 `check.py` 与统一入口；测试方案、逐接口授权、放宽阈值与生产放行必须人工审批/签认。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本、CI 与人工审批执行。细则见 `docs/performance-testing.md` §4.5/§8 与 `docs/08-profile-entry.md`。
