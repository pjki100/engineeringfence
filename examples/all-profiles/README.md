# 八 profile 统一入口示例

本目录是脱敏的合成示例，用于演示 `tools/fence_profiles.py` 在一个项目根下同时运行八个可信 profile：

- `backend/`：后端 MVC / MyBatis-Plus / Mapper SQL / 数据库设计静态检查；
- `pc/`：Vue 3 + TypeScript PC 前端静态检查；
- `miniapp/`：uni-app → mp-weixin 静态检查；
- `performance/`：性能预算 + 原始样本 + acceptance 结果离线判定（不发流量）；
- `api_latency/`：API-3S 后端接口性能硬门（适用性能方案优先、3s 兜底、逐接口报告）；
- `delivery/`：O01–O10 通用工程交付输出清单（含上游回馈 patch/PR 索引）；
- `ui_compare/`：UI 对比像素门禁（真实 PNG 差异 + 显式阈值 + 签认差异，对应 O03）；
- `flow_verify/`：流程验证证据门禁（计划/结果/证据一致性、失败/缺测/模拟分列，对应 O04）；
- `fence-profiles.json`：显式声明八个 profile 及各自的 `profile_roots`，并设置 `require_acceptance: true`。

## 运行

`tools/fence_profiles.py` 要求工具仓与被扫根分离，因此**不要**直接对本目录运行；先复制到工具仓之外的独立目录：

```bash
# Linux / macOS
tmp="$(mktemp -d)"
cp -R examples/all-profiles "$tmp/project"
python3 tools/fence_profiles.py --root "$tmp/project" --require-acceptance --json

# Windows PowerShell
$tmp = Join-Path $env:TEMP ("fence-all-" + [guid]::NewGuid())
Copy-Item -Recurse examples/all-profiles $tmp
python tools/fence_profiles.py --root $tmp --require-acceptance --json
```

预期：退出码 `0`，`selected` 为 `["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]`，八个 profile 均为 `pass`，`acceptance_required=true`、`acceptance_satisfied=true`、`api_latency_required=true`、`api_latency_satisfied=true`、`delivery_required=true`、`delivery_satisfied=true`；`production_acceptance` 仍固定为 `not_determined`。

预检（不传 `--require-acceptance` 且 manifest 未开启 `require_acceptance`）可退出 `0` 并保留单 profile 的 `acceptance_ok` / `acceptance_status`，但 `acceptance_satisfied=false`，未要求的 `api_latency_satisfied` / `delivery_satisfied` 也为 `false`；正式验收命令必须显式带 `--require-acceptance`（或 manifest `require_acceptance: true`），不能靠省略字段降级。

## 反例（均应非零）

- 删除 `fence-profiles.json` 中任一 profile，或删除工具仓 `profiles/<name>/` 下的 `check.py` / `test_check.py` / `README.md`：缺包或未声明必跑项，不能通过。
- 选择 `backend` 且 `require_acceptance: true` 但不选择 `api_latency`：统一入口报 `E_API_LATENCY_REQUIRED`，整体退出 `1`；`require_acceptance: false` 时 `backend` 仍可做代码静态预检，但会明确警告“非接口验收”。
- 正式验收（`require_acceptance: true` 或 `--require-acceptance`）但不选择 `delivery`：统一入口报 `E_DELIVERY_REQUIRED`，整体退出 `1`；`delivery` 漏项、空模板、自审、O10 未提交或把本地 patch 当 PR 均不通过。
- 删除 manifest 的 `require_acceptance` 和 `delivery`、只留达标 `performance`（或再加一个缺 `api_latency` 的 `backend`）：作为预检可退出 `0`，但 `acceptance_required=false`、`acceptance_satisfied=false`、`api_latency_satisfied=false`、`delivery_satisfied=false`，并输出预检警告；同一组合传 `--require-acceptance` 则退出 `1`（`E_DELIVERY_REQUIRED`，选择 `backend` 时还报 `E_API_LATENCY_REQUIRED`），不能靠省略字段降级为正式验收放行。
- 将任一 profile 的 `profile_roots` 指向含违规样例的目录（如 `profiles/<name>/examples/violating` 的副本）：该 profile `fail`，整体退出 `1`。
- 将任一 `profile_roots` 指向空目录：该 profile `not_applicable`，整体退出 `3`，不能记为通过。
- 将 `performance/` 换成 `profiles/performance/examples/baseline/performance` 的副本并保留 `require_acceptance: true`：`baseline_established` 仅建立基线，整体退出 `1`（`E_ACCEPTANCE_REQUIRED`）。
- 将 `api_latency/` 换成 `profiles/api_latency/examples/fail-fallback-slow` 的副本：API-3S 失败，整体退出 `1`。
- 将 `delivery/` 换成 `profiles/delivery/examples/fail-pending-pr` 的副本：O10 仅本地 patch、未提交 PR，整体退出 `1`。
- 将 `ui-compare/` 换成 `profiles/ui_compare/examples/fail-project/ui-compare` 的副本：像素差异/缺证/伪签认等导致 `ui_compare` fail，整体退出 `1`。
- 将 `flow-verification/` 换成 `profiles/flow_verify/examples/fail-project/flow-verification` 的副本：失败/缺测/模拟/证据问题导致 `flow_verify` fail，整体退出 `1`。

本目录只用于示例与回归，不是生产证据；`tools/fence_gate.py` 会拒绝把 `examples/` 下的文件当作生产证据。
