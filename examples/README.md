# 示例数据说明

本目录是脱敏的合成示例，只用于说明字段格式与校验器自测，**不是生产证据**。

- `feature-map.example.tsv`：功能地图示例。
- `lessons-ledger.example.tsv`：纠正固化台账示例（合成 owner/reviewer 名称）。
- `ownership.example.tsv`：多人同仓同路径写入的所有权表示例。
- `fence-profiles.example.json`：项目显式适用清单示例（`profiles` 白名单 + 可选 `profile_roots` / `decision` / `expected_head` / `require_acceptance`）。
- `fence-profiles.performance.example.json`：性能硬门要求验收的 manifest 示例（`require_acceptance=true`；`baseline_established` 不算验收；同时选择 `delivery`，选择 `backend` 时还需 `api_latency`；正式验收命令可再传 `--require-acceptance` 防省略降级）。
- `all-profiles/`：八 profile 统一入口合成示例（backend/pc/miniapp/performance/api_latency/delivery/ui_compare/flow_verify + `profile_roots` + `require_acceptance=true`）；复制到工具仓之外运行，详见其 `README.md`。
- `miniapp-parallel-poc/`：小程序双 worker 并发/隔离/并行重放合成 PoC 源码（仓库只收源码，运行产物与截图由本地复跑生成）。
- `profiles/api_latency/examples/`：API-3S 正反例（默认 3s 兜底、适用性能方案优先、人类逐接口授权、超时/业务失败、漏测、无效授权、方案冲突/无效/证据不足）。
- `profiles/delivery/examples/`：O01–O10 正反例（十项齐全、待提交 PR、漏项、本地 patch 冒充 PR、数据不足填分数、HTTP 200 代替可用性、自审）。
- `applicability.no-database-frontend.example.json`：无数据库纯前端首用验收的 `decision.applicability` 示例；验收合同 §2.4 必须写同样的项目类型、适用范围、不适用项与理由。

`tools/fence_gate.py` 会拒绝把 `examples/` 或 `templates/` 下的文件当作生产证据；`tools/fence_profiles.py` 只读取目标项目的 manifest 并运行工具仓 `profiles/` 下的可信模块，不执行目标项目脚本。真实交付请把证据放在 `verification/<lane>/<slice>/` 下，并随交付提交。
