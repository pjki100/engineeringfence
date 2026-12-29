# 性能测试报告（合成示例）

## 结论

baseline_established（已建立基线，不代表验收通过）

## 环境与负载

- 环境：perf-lab-a（合成环境指纹）
- 负载模型：开放模型，10 iterations/s，持续 10s
- 数据：1000 条合成订单，均匀分布，已脱敏

## 指标与阈值

- p50/p95/p99：50/95/99 ms
- 错误率：0.01
- 丢弃迭代：0
- 压测机：CPU 45%，内存 50%，saturated=false

## 证据

- `performance/raw/samples.csv`
- `performance/result.json`
- `performance/baseline.json`（验收示例）

## 限制

- 本示例为合成数据，仅用于演示离线门禁；不代表任何真实系统性能。
- 阈值是团队示例配置，不是行业标准；真实项目需按 SLA 或实测基线替换。
