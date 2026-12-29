# API 延迟门禁示例

所有示例均为合成数据，仅用于验证离线判定逻辑，不代表真实项目或真实性能结果。

- `pass-fallback`：默认兜底 3s，恰好 3000ms 通过。
- `pass-plan-p95`：生效性能方案明确按 P95 验收，单次 4000ms 不按逐次 3s 否决。
- `pass-approval`：人类逐接口授权 5s 上限。
- `fail-fallback-slow`：均值合格但单次 4000ms 超限。
- `fail-timeout-business`：超时、HTTP 非 2xx、业务断言失败。
- `fail-missing`：接口漏测。
- `fail-invalid-approval`：owner 自批无效。
- `fail-plan-conflict`：两个生效方案同时适用，要求冲突。
- `fail-plan-invalid`：方案含无法自动验证的条件。
- `fail-plan-evidence`：方案要求最少样本数不足。
- `not-applicable`：无后端接口证据。
