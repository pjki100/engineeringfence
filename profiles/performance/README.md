# 性能开发与性能测试离线门禁（profile=performance）

> 定位：把“性能预算、测试协议、原始样本、结果、基线、复测、报告”变成可离线复核的证据链。  
> 不做什么：不发起负载、不连接数据库/网络、不执行被扫文件中的任何命令、不替代真实压测、业务正确性验收或人工签认。  
> 适用：任何需要把性能测试结果接入 CI/交付门禁的项目；不绑定 k6、JMeter 或某一种后端/前端技术栈。  
> 已集成到通用仓 `profiles/performance/`；统一入口 `tools/fence_profiles.py` 与 manifest（含 `require_acceptance` / 可选 `profile_roots`）见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)，性能测试实施与验收规范见 [`docs/performance-testing.md`](../../docs/performance-testing.md)。

## 1. 快速开始

```bash
# 合规基线示例：退出码 0
python check.py --root examples/baseline --json

# 合规验收示例：退出码 0
python check.py --root examples/acceptance --json

# 违规示例：平均分位数 / 丢弃迭代 / 压测机饱和 / 缺基线，退出码 1
python check.py --root examples/fail-averaged-percentiles --json
python check.py --root examples/fail-dropped-iterations --json
python check.py --root examples/fail-loadgen-saturated --json
python check.py --root examples/fail-missing-baseline --json

# 不适用示例：退出码 3（不是通过）
python check.py --root examples/not-applicable --json

# 本地合成脚本（不发起负载）
python examples/run_local_synthetic.py

# 自测
python -m unittest -v
```

`--root` 指向项目根目录（其下存在 `performance/`），也可以直接指向包含 `plan.json` 的 `performance/` 目录。  
`--json` 时 stdout 只输出一个 JSON 对象；退出码：

| 退出码 | 含义 |
| --- | --- |
| `0` | 真跑、有覆盖、材料自洽且通过（`status=pass`） |
| `1` | 检出违规或证据不足（`status=fail`） |
| `2` | 参数/路径/JSON/CSV 解析错误（`status=error`） |
| `3` | 未发现可检查的性能产物（`status=not_applicable`，不是通过） |

JSON 至少包含：

```json
{
  "profile": "performance",
  "status": "pass|fail|error|not_applicable",
  "checked": 629,
  "findings": [
    {"rule": "PERF-STAT-02", "path": "performance/result.json#latency_ms.p95", "line": 0, "message": "..."}
  ],
  "expected_conclusion": "baseline_established",
  "actual_conclusion": "baseline_established",
  "metrics": {},
  "manual_checks": ["..."]
}
```

`manual_checks` 是机器无法证明、必须由人或独立验证补足的事项；`status=pass` 不代表这些事项已完成。

## 2. 目录契约

```text
performance/
  budget.json          # 性能预算（开发标准/团队阈值/SLA/基线来源）
  plan.json            # 测试协议：目标、负载模型、环境、数据、护栏、阈值
  raw/
    samples.csv        # 原始样本（逐迭代；可另放 baseline.csv、run1.csv 等）
  result.json          # 结果汇总（必须能由 raw 重算）
  baseline.json        # 验收模式需要；baseline 模式可无
  retest.json          # 可选；复测时记录原因、改动、环境一致性
  report.md            # 人读报告；必须含“结论”和“限制”
```

路径一律相对 `performance/`（也兼容相对项目根），拒绝绝对路径、盘符、UNC、`..`、NUL/换行和符号链接逃逸。  
`performance/` 存在但没有任何可识别产物时返回 `not_applicable`；有产物但缺关键文件时返回 `fail`，不会假绿。

## 3. 无历史基线、无 SLA 时的最小建基线流程

没有用户实测基线或 SLA 时，不要直接宣称“验收通过”。按下面顺序先建立可复算的基线：

1. **选一条关键业务流**：例如“列表查询”或“保存订单”，写清成功断言：HTTP 200 + 业务码 + 数据库/接口回读，而不是只看状态码。
2. **写临时预算** `performance/budget.json`：`source` 用 `team`，并在 `note` 明确“团队可配置阈值，不是行业标准”。至少覆盖延迟、错误率、丢弃比例、压测机 CPU/内存。
3. **写基线计划** `performance/plan.json`：`mode=baseline`；声明 `target.subject_sha`、`environment_id`、`environment_fingerprint`；选择 `workload.model=open`（到达率）或 `closed`（并发用户/VU）；写 `duration_seconds`、`warmup_seconds`、`scheduled_iterations`（open）或 `vus`（closed）、数据体量/分布/脱敏、`success_assertions`、`guardrails`；`thresholds` 可为空；`baseline.required=false`。
4. **在外部执行压测**：用 k6/JMeter/其他工具按计划施压；导出逐迭代 `raw/samples.csv`、`result.json`、`report.md`。本工具不发起负载。
5. **跑门禁**：`python check.py --root <项目根> --json`。通过时结论只能是 `baseline_established`，不是 `pass`。
6. **冻结基线**：把本次 `raw` 复制为 `raw/baseline.csv`，写 `baseline.json`（含环境指纹、样本数、分位数方法、p50/p95/p99、错误率、吞吐、原始样本路径）。基线必须能被重算。
7. **进入验收**：新建/修改 `plan.json` 为 `mode=acceptance`、`baseline.required=true`；阈值来源用 `baseline`（引用 `baseline.json`）或 `sla`（引用 SLA 证据文件），不要用无出处的数字。重跑同一环境；门禁会从当前 raw 重算并与基线/阈值比较。
8. **失败后复测**：一次只改一个因素；同环境重跑；写 `retest.json` 记录 `retest_of`、`reason`、`change`、`same_environment`、`environment_fingerprint`、`result_path`。复测不得用“平均分位数”掩盖回归。

> 如果已有 SLA 但没有基线：`baseline.required=false`，但至少一条阈值必须是 `source=sla` 且带 `evidence` 文件；否则门禁返回 `insufficient_evidence`。

## 3.1 开发性能要点（后端/数据库/PC/小程序）

> 这些是开发阶段应遵守的工程要点；机器门禁只校验可度量证据，不靠 grep 声称覆盖语义问题。

### 后端

- 列表/导出必须分页或流式，禁止无界查询；分页优先 keyset/游标，避免大 OFFSET。
- 禁止 N+1：批量查询、IN 分片、join 预取；循环内不调用 mapper/RPC。
- 事务短小，不在事务内做远程调用/大文件/慢查询；连接池、线程池、队列有界并监控。
- 缓存要有 TTL、失效、击穿保护；缓存 key 含租户/院别/数据版本；不缓存敏感明文。
- 序列化/日志/审计控制体积；大响应分页/压缩/流式；超时/重试/熔断有上限。
- 关键接口记录 p50/p95/p99、错误率、吞吐、应用/数据库 CPU/内存、慢 SQL 计数；阈值来自预算/SLA/基线。
- 写接口成功断言必须包含业务状态/DB 回读，不只看 HTTP 200。

### 数据库（SQL Server 等）

- 用实际执行计划、STATISTICS IO/TIME、Query Store 验证，不只看“有索引”；关注扫描/查找、预估 vs 实际行数、排序/哈希溢出、键查找、参数嗅探。
- 索引按查询设计：高选择性/覆盖索引；避免过度索引（写放大/存储）；定期看缺失索引、未使用索引、碎片。
- 避免 `SELECT *`、在索引列上套函数/隐式转换、前导 `%` LIKE、无界排序、大事务、长锁。
- 数据体量与分布要接近生产（含偏斜/热点/历史数据）；统计信息更新；慢 SQL 阈值由团队配置（示例 200ms 不是标准）。
- 连接池、最大并发、超时、隔离级别与业务匹配；死锁/阻塞/等待类型纳入诊断。
- 测试数据用合成/脱敏；不读生产明细；不执行 DDL/破坏性操作。

### PC Web

- 实验室指标：LCP、INP、CLS、TTFB、长任务（>50ms）、资源体积/请求数；真实用户指标按 75th percentile 分移动/桌面。
- 首屏关键资源优先；代码分割/懒加载/图片压缩与尺寸/字体/缓存；避免主线程长任务，拆分/让出/Web Worker。
- 大列表虚拟滚动/分页；输入防抖/节流；组件卸载清理定时器/监听/请求；避免内存泄漏。
- 实验室 Lighthouse 分数会波动，不能单独作为验收结论；需结合真实用户/业务指标。

### 小程序

- 启动：包体/分包/按需注入/首屏渲染/缓存；启动耗时按平台文档与团队目标配置（微信建议值不是通用标准）。
- 运行时：setData 频率与数据量（微信体验评分示例 ≤20 次/秒、≤256KB）、WXML 节点数/深度/子节点、长列表/图片/内存。
- 网络：合并请求/缓存/失败重试上限/超时；避免频繁 setData 与无意义渲染；真机/弱网验证。
- 使用 wx.getPerformance/体验评分等官方工具采集；实验室与真实用户指标分开报告。

## 3.2 测试类型、停止条件与隔离回收

| 类型 | 目的 | 进入条件 | 退出/停止条件 |
| --- | --- | --- | --- |
| `smoke` | 脚本/环境/成功断言可用 | 最小样本、单场景 | 任一成功断言失败、错误率超限、压测机饱和 |
| `load` | 预期平均/峰值负载 | 基线/预算/数据就绪 | 达到时长且样本量达标；阈值/错误率/丢弃/压测机超限 |
| `stress` / `peak` | 超过预期容量找拐点 | 有回滚/隔离/监控 | 达到停止条件（错误率/p99/资源/丢弃）立即停；不把崩溃当通过 |
| `soak` | 长时间稳定/泄漏 | 稳定负载、监控 | 时长到；内存/连接/队列趋势恶化即停 |
| `spike` | 突发峰值/恢复 | 可回滚、限流 | 峰值后恢复；未恢复/错误率超限即停 |
| `breakpoint` | 逐步加压找极限 | 隔离环境、监控 | 达到极限/停止条件；记录拐点与恢复 |

- `plan.stop_conditions` 必须声明错误率、p99、压测机 CPU/内存、丢弃比例上限和 `on_breach`（`abort` 或 `record`）；实际执行时达到任一条件应停止或记录并拒绝结论。
- `plan.isolation` 必须声明 `dedicated_environment=true`、`production=false`、`cleanup`、`data_reset`；测试后停止压测、清理合成数据、还原快照、确认无残留负载。
- 不触碰生产；不在共享业务库上做破坏性/高并发写入；不执行 DDL；不把压测机瓶颈当被测系统结论。

## 3.3 实验室指标与真实用户指标

- **实验室（lab）**：可控环境、合成/脱敏数据、固定版本/环境指纹、可重复；用于基线、回归、容量和故障演练；不能完全代表生产。
- **真实用户（field/RUM）**：按 75th percentile 分移动/桌面；受设备、网络、缓存、用户行为影响；不能与实验室数字直接混比。
- 报告必须标明指标来源（lab/field）、环境、数据、采样窗口；不要把 Lighthouse 分数当真实用户指标，也不要把实验室 p95 当生产 SLO。

## 4. 统计口径与判定规则

### 4.1 分位数

- `result.percentile_method` 必须显式声明：`nearest_rank` 或 `linear`。
  - `nearest_rank`：排序后取第 `ceil(p/100 * n)` 个值（1-based）。
  - `linear`：R-7 线性插值，`h=(n-1)*p/100`。
- 门禁从 `raw` 重算 p50/p95/p99，与 `result.latency_ms` 比较；不一致即 `PERF-STAT-01`。
- **禁止平均分位数**：多个 run/scenario 合并时，必须合并原始样本后重算；`aggregation=mean_of_percentiles` 直接 `PERF-STAT-03`；报告值等于各 run/scenario 分位数算术平均且不等于合并重算值时 `PERF-STAT-02`。
- `latency_scope` 可选 `all`（默认，含失败请求）或 `success_only`；必须在 plan/result 中一致声明。

### 4.2 开放到达率与闭环并发

- `workload.model=open`：按目标到达率施压，必须声明 `arrival_rate_rps`、`scheduled_iterations`、`dropped_iterations`。  
  - `scheduled_iterations = completed_iterations + dropped_iterations`（测量窗口内）。
  - 无 ramp 时，`scheduled_iterations` 应与 `arrival_rate_rps * duration_seconds` 一致（10% 容差）。
  - `dropped_ratio = dropped_iterations / scheduled_iterations` 超过 `guardrails.max_dropped_ratio` → 测试无效，不能下结论。
- `workload.model=closed`：按并发用户/VU 施压，必须声明 `vus`。闭环下响应变慢会降低到达率（coordinated omission），不能把“并发数”直接当吞吐；闭环不应报告 `dropped_iterations>0`。
- 两种模型都要声明 `duration_seconds`、`warmup_seconds`、数据体量/分布/脱敏、成功断言、环境指纹。

### 4.3 压测端瓶颈与丢弃迭代

- `result.load_generator` 必须包含 `tool`、`version`、`cpu_percent`、`memory_percent`、`saturated`。
- `saturated=true`、CPU/内存超过 `guardrails.max_loadgen_cpu_percent` / `max_loadgen_memory_percent` → 测试无效（`PERF-LOADGEN-02/03`），因为结果可能测到的是压测机而不是被测系统。
- 开放模型丢弃迭代可能来自压测机 VU 不足，也可能来自被测系统变慢；无论哪种，超过团队允许的 `max_dropped_ratio` 都不能宣称“按目标到达率完成测试”。
- 预热：`warmup_seconds>0` 时，raw 必须有 `warmup` 列并标记预热行，或 `result.warmup_excluded=true`；否则 `PERF-RAW-04`。

### 4.4 基线与复测

- `baseline` 模式：只建立基线，结论 `baseline_established`；不能输出 `pass`。
- `acceptance` 模式：
  - `baseline.required=true` 时必须有 `baseline.json`，环境 ID/指纹一致，样本数 ≥ `min_samples`，且基线 raw 可重算；否则 `insufficient_evidence`。
  - `baseline.required=false` 时至少一条 `source=sla` 且带 `evidence` 的阈值；否则 `insufficient_evidence`。
- 复测：`plan.retest.of_run_id` 非空时必须存在 `retest.json`，且 `retest_of` 匹配、`same_environment=true`、环境指纹一致、`reason`/`change` 非空、`result_path` 存在。

### 4.5 何时拒绝作结论

出现以下任一情况，门禁不会给 `pass`，而是 `invalid` 或 `insufficient_evidence`：

- 缺 `plan.json` / `budget.json` / `result.json` / 原始样本 / 报告；
- 原始样本为空、列缺失、时间/延迟不合法、`latency_ms` 大于 `end_ms-start_ms` 容差；
- 报告值与 raw 重算不一致，或分位数被平均；
- 压测机饱和/CPU/内存超限；
- 开放模型丢弃比例超限，或 `scheduled != completed + dropped`；
- 有效样本数小于 `min_samples`；
- 预热未证明剔除；
- 验收缺基线且无 SLA 证据，或基线环境不一致/基线 raw 不可重算；
- 结论与协议/重算结果不一致（尤其 `result.conclusion=pass` 但实际应为 `fail`/`invalid`/`insufficient_evidence`）。

### 4.6 绝对上限与相对回退

- 每个预算给绝对上限（如 p95 ≤ 110ms、错误率 ≤ 1%、丢弃比例 = 0）。
- 验收可再加相对回退阈值：`comparison: "relative_to_baseline"`、`unit: "multiplier"`、`op: "<="`、`value: 1.10` 表示当前 p95 ≤ 基线 p95 × 1.10；吞吐可用 `op: ">="`、`value: 0.90`。
- 相对阈值仍必须引用 `budget_id`；门禁同时检查相对回退和预算绝对上限，任一失败即 `fail`；基线缺失/不可重算即 `insufficient_evidence`。
- 相对阈值仅支持 `latency_ms` / `error_rate` / `throughput_rps`；错误率/丢弃比例建议用绝对上限，避免基线为 0 时倍率失真。

## 5. 文件 schema

### 5.1 `budget.json`

```json
{
  "schema_version": 1,
  "budgets": [
    {
      "id": "B1",
      "metric": "latency_ms",
      "stat": "p95",
      "target": 120,
      "unit": "ms",
      "source": "team",
      "owner": "checkout-team",
      "measurement": "performance/result.json",
      "note": "团队初始预算，非行业标准；有 SLA 或实测基线后替换。"
    }
  ]
}
```

- `source`：`sla` / `baseline` 必须提供存在且非空的 `evidence`；`team` 必须提供 `note`，说明是团队可配置阈值。
- 支持的 `metric/stat/unit`：
  - `latency_ms`：`p50|p95|p99`，`ms`
  - `error_rate`：`rate`，`ratio`（0..1）
  - `dropped_ratio`：`rate`，`ratio`（0..1）
  - `throughput_rps`：`rate`，`rps`
  - `loadgen_cpu_percent` / `loadgen_memory_percent`：`value|max`，`percent`（0..100）
  - `completed_iterations` / `failed_iterations` / `sample_count` / `scheduled_iterations` / `dropped_iterations`：`count`，`count`

### 5.2 `plan.json`

```json
{
  "schema_version": 1,
  "plan_id": "checkout-baseline-2026-12",
  "mode": "baseline",
  "test_type": "load",
  "target": {
    "name": "checkout-api",
    "subject_sha": "abc1234",
    "environment_id": "perf-lab-a",
    "environment_fingerprint": "sha256:...",
    "data_fingerprint": "sha256:..."
  },
  "workload": {
    "model": "open",
    "scenario": "checkout",
    "arrival_rate_rps": 10,
    "duration_seconds": 10,
    "warmup_seconds": 0,
    "scheduled_iterations": 100,
    "latency_scope": "all",
    "cache_state": "warm"
  },
  "data": {
    "volume": "1000 synthetic orders",
    "distribution": "uniform synthetic",
    "sanitized": true
  },
  "success_assertions": ["HTTP 200 and business code 0", "order persisted and readable"],
  "guardrails": {
    "min_samples": 100,
    "max_error_rate": 0.02,
    "max_dropped_ratio": 0.0,
    "max_loadgen_cpu_percent": 70,
    "max_loadgen_memory_percent": 80,
    "require_loadgen_not_saturated": true
  },
  "isolation": {
    "dedicated_environment": true,
    "production": false,
    "cleanup": "delete synthetic records after run",
    "data_reset": "restore synthetic dataset snapshot"
  },
  "stop_conditions": {
    "max_error_rate": 0.02,
    "max_p99_ms": 500,
    "max_loadgen_cpu_percent": 70,
    "max_loadgen_memory_percent": 80,
    "max_dropped_ratio": 0.0,
    "on_breach": "abort"
  },
  "observability": {
    "slow_sql_threshold_ms": 200,
    "collect_system_metrics": true,
    "metrics_source": "app-and-db-monitoring"
  },
  "thresholds": [],
  "baseline": {"required": false, "path": "baseline.json"},
  "retest": {"of_run_id": null, "reason": null},
  "report": {"required": true, "path": "report.md"}
}
```

- `mode=acceptance` 时 `thresholds` 至少一条；每条阈值必须引用 `budget_id`，绝对阈值不能比预算更宽松。
- 绝对阈值示例：

```json
{
  "id": "T1",
  "budget_id": "B1",
  "metric": "latency_ms",
  "stat": "p95",
  "op": "<=",
  "value": 110,
  "unit": "ms",
  "source": "baseline",
  "evidence": "baseline.json"
}
```

- 相对回退阈值示例（同时受 B1 绝对上限约束）：

```json
{
  "id": "T6",
  "budget_id": "B1",
  "metric": "latency_ms",
  "stat": "p95",
  "op": "<=",
  "value": 1.10,
  "unit": "multiplier",
  "comparison": "relative_to_baseline",
  "source": "baseline",
  "evidence": "baseline.json"
}
```

- `test_type`：`smoke` / `load` / `stress` / `peak` / `soak` / `spike` / `breakpoint`。
- `workload.cache_state`：`cold` / `warm` / `mixed`，显式声明冷热状态。
- `isolation`：必须 `dedicated_environment=true`、`production=false`，并写清 `cleanup` / `data_reset`。
- `stop_conditions`：错误率、p99、压测机 CPU/内存、丢弃比例上限与 `on_breach`（`abort`/`record`）。
- `observability`：`slow_sql_threshold_ms`（团队配置）、`collect_system_metrics=true`、`metrics_source`。

### 5.3 `raw/samples.csv`

必需列：

```text
iteration_id,scenario,start_ms,end_ms,latency_ms,status,success
```

可选列：`warmup`（`true/false/1/0/yes/no`）。  
`start_ms`/`end_ms` 可用 epoch 毫秒或相对毫秒；要求 `end_ms >= start_ms`、`latency_ms >= 0`、`latency_ms <= end_ms - start_ms + max(1ms, 1%)`。  
raw 只记录已完成的迭代；丢弃迭代数由 `result.dropped_iterations` 报告，并与 `scheduled_iterations` 对账。

### 5.4 `result.json`

```json
{
  "schema_version": 1,
  "run_id": "run-2026-12-29-01",
  "plan_id": "checkout-baseline-2026-12",
  "subject_sha": "abc1234",
  "environment_id": "perf-lab-a",
  "environment_fingerprint": "sha256:...",
  "data_fingerprint": "sha256:...",
  "started_at": "2026-12-29T02:00:00Z",
  "duration_seconds": 10,
  "raw_path": "raw/samples.csv",
  "percentile_method": "nearest_rank",
  "warmup_excluded": true,
  "completed_iterations": 100,
  "failed_iterations": 1,
  "scheduled_iterations": 100,
  "dropped_iterations": 0,
  "error_rate": 0.01,
  "throughput_rps": 10.0,
  "latency_ms": {"p50": 50, "p95": 95, "p99": 99},
  "load_generator": {
    "tool": "synthetic-loadgen",
    "version": "1.0",
    "cpu_percent": 45,
    "memory_percent": 50,
    "saturated": false
  },
  "system_metrics": {
    "app_cpu_percent": 35,
    "app_memory_percent": 40,
    "db_cpu_percent": 30,
    "db_memory_percent": 45,
    "slow_sql_count": 0
  },
  "frontend_metrics": {
    "lcp_ms": 2100,
    "inp_ms": 180,
    "cls": 0.08,
    "ttfb_ms": 600,
    "miniapp_launch_ms": 2200,
    "setdata_calls_per_sec": 12,
    "setdata_kb": 120,
    "wxml_nodes": 800
  },
  "conclusion": "baseline_established"
}
```

- `conclusion` 只能是 `baseline_established` / `pass` / `fail` / `invalid` / `insufficient_evidence`。
- `system_metrics` 必填：应用/数据库 CPU、内存与慢 SQL 计数；慢 SQL 阈值来自 `plan.observability.slow_sql_threshold_ms`。
- `frontend_metrics` 可选：PC/小程序指标；有对应预算/阈值时门禁会校验。
- 多 run 聚合：`runs` 数组每项含 `run_id`、`raw_path`、`latency_ms`；顶层指标必须由合并 raw 重算，不能平均分位数。
- `threshold_results` 可选；若提供，必须与门禁重算的 `actual`/`passed` 一致；相对阈值可带 `limit`。

### 5.5 `baseline.json`

```json
{
  "schema_version": 1,
  "baseline_id": "baseline-2026-12-29",
  "subject_sha": "abc1234",
  "environment_id": "perf-lab-a",
  "environment_fingerprint": "sha256:...",
  "data_fingerprint": "sha256:...",
  "captured_at": "2026-12-29T02:00:00Z",
  "raw_path": "raw/baseline.csv",
  "sample_count": 100,
  "percentile_method": "nearest_rank",
  "latency_ms": {"p50": 50, "p95": 95, "p99": 99},
  "error_rate": 0.01,
  "throughput_rps": 10.0
}
```

### 5.6 `retest.json`

```json
{
  "schema_version": 1,
  "retest_of": "run-2026-12-29-01",
  "reason": "p95 regression after query change",
  "change": "added composite index",
  "same_environment": true,
  "environment_fingerprint": "sha256:...",
  "result_path": "result.json"
}
```

### 5.7 `report.md`

必须非空，并包含“结论”和“限制”（或 `Conclusion` / `Limitations`）章节。建议模板：

```markdown
# 性能测试报告

## 结论
（baseline_established / pass / fail / invalid / insufficient_evidence，以及一句话理由）

## 环境与负载
（subject_sha、环境指纹、open/closed、到达率或 VU、时长、预热、数据体量/分布/脱敏）

## 指标与阈值
（p50/p95/p99、错误率、吞吐、丢弃比例、压测机 CPU/内存、阈值来源）

## 证据
（raw、result、baseline、retest、日志/监控路径）

## 限制
（未覆盖场景、环境差异、样本量、统计口径、需人工确认事项）
```

## 6. 规则表

| 规则 | 触发/检查 | 失败定位 | 修复 |
| --- | --- | --- | --- |
| `PERF-BUDGET-01` | 缺 `budget.json` 或 `budgets` 为空 | `performance/budget.json` | 补预算文件；至少一条可度量预算 |
| `PERF-BUDGET-02` | 预算 id/metric/stat/target/unit/source/owner/measurement 缺失、重复、占位或越界 | `budget.json#budgets[i]` | 按 schema 补齐；数值用有限数字 |
| `PERF-BUDGET-03` | `sla`/`baseline` 缺 evidence；`team` 缺 note | `budget.json#budgets[i]` | 补证据文件或说明“团队可配置阈值，非标准” |
| `PERF-BUDGET-04` | 阈值未引用预算、与预算 metric/stat/unit 不一致或比预算更宽松；相对阈值与预算 metric/stat 不一致 | `plan.json#thresholds[i]` | 阈值绑定预算且不松于预算；相对阈值仍受预算绝对上限约束 |
| `PERF-PLAN-01` | 缺 `plan.json` 或顶层不是对象 | `performance/plan.json` | 补测试计划 |
| `PERF-PLAN-03` | `plan_id`/`mode` 缺失或非法 | `plan.json` | 填 `baseline` 或 `acceptance` |
| `PERF-PLAN-04` | 负载模型/场景/open 到达率/closed VU 缺失或非法 | `plan.json#workload` | 明确 open/closed 及对应参数 |
| `PERF-PLAN-05` | `guardrails` 缺失/非法 | `plan.json#guardrails` | 填 min_samples、错误率、丢弃比例、压测机 CPU/内存、saturated 要求 |
| `PERF-PLAN-06` | 数据体量/分布/脱敏/成功断言缺失 | `plan.json#data` / `success_assertions` | 补数据代表性、`sanitized=true`、业务成功断言 |
| `PERF-PLAN-07` | target 的 name/subject_sha/environment_id/environment_fingerprint/data_fingerprint 缺失 | `plan.json#target` | 补被测版本、环境与数据指纹 |
| `PERF-PLAN-08` | duration/warmup/ramp/think_time/latency_scope/cache_state 非法 | `plan.json#workload` | 用非负/正数；scope 用 `all`/`success_only`；cache_state 用 `cold`/`warm`/`mixed` |
| `PERF-PLAN-10` | baseline/retest/report 配置缺失或非法 | `plan.json` | 补 required/path/reason |
| `PERF-PLAN-11` | `test_type` 缺失或不在 smoke/load/stress/peak/soak/spike/breakpoint | `plan.json#test_type` | 明确测试类型 |
| `PERF-PLAN-12` | `isolation`/`stop_conditions`/`observability` 缺失或非法（含 production=true、未声明清理/还原、未声明慢 SQL 阈值/系统指标采集） | `plan.json` | 补隔离回收、停止条件、慢 SQL 阈值与监控来源 |
| `PERF-THRESH-01` | acceptance 无阈值或 thresholds 非数组 | `plan.json#thresholds` | 至少一条阈值；无基线先跑 baseline |
| `PERF-THRESH-02` | 阈值字段缺失/占位/不支持/来源无证据/team 无 note；相对阈值 unit 非 multiplier 或 metric 不支持 | `plan.json#thresholds[i]` | 按 schema 补齐；不要用 TBD |
| `PERF-THRESH-03` | `threshold_results` 与重算不一致、缺失或多余 | `result.json#threshold_results` | 删除手填结果或按重算更新 |
| `PERF-THRESH-04` | 绝对阈值/相对回退阈值/预算绝对上限未通过，或指标无法计算 | `result.json#thresholds[i]` | 修性能或修测试；不要改结论掩盖 |
| `PERF-THRESH-05` | 相对回退阈值缺少可重算的基线指标 | `result.json#thresholds[i]` | 先建立/修复基线，或改用绝对阈值 |
| `PERF-RAW-01` | 原始样本缺失、路径不安全、缺必需列 | `raw/...` | 导出完整 CSV；路径放 `performance/` 内 |
| `PERF-RAW-02` | 行字段为空/非数值/success/warmup 非法 | `raw/...:line` | 修导出格式；空行可忽略 |
| `PERF-RAW-03` | 时间戳倒挂、延迟为负或延迟大于跨度容差 | `raw/...:line` | 统一时间单位与起止口径 |
| `PERF-RAW-04` | 声明 warmup>0 但未证明剔除 | `result.json` | raw 加 `warmup` 列或 `warmup_excluded=true` |
| `PERF-RESULT-01` | 缺 `result.json` 或顶层不是对象 | `performance/result.json` | 补结果汇总 |
| `PERF-RESULT-02` | 必填字段缺失/占位，或 plan_id/subject/env/data_fingerprint 不一致 | `result.json` | 与 plan 对齐；不要复制旧结果 |
| `PERF-RESULT-03` | duration/latency_scope 与 plan 不一致 | `result.json` | 统一口径 |
| `PERF-RESULT-04` | 完成/失败数、错误率、吞吐与 raw 重算不一致 | `result.json` | 从 raw 重算；不要手改汇总 |
| `PERF-RESULT-05` | `system_metrics` 缺失/非法，或 `frontend_metrics` 非法 | `result.json#system_metrics` / `frontend_metrics` | 补应用/数据库 CPU、内存、慢 SQL 计数；前端/小程序指标按需补 |
| `PERF-STAT-01` | 分位数方法缺失/非法，或 p50/p95/p99 与 raw 重算不一致 | `result.json#latency_ms` | 声明方法；从 raw 重算 |
| `PERF-STAT-02` | 报告分位数等于各 run/scenario 分位数算术平均而非合并重算 | `result.json#latency_ms.p95` | 合并 raw 后重算 |
| `PERF-STAT-03` | `aggregation=mean_of_percentiles` 等 | `result.json#aggregation` | 删除平均分位数口径 |
| `PERF-LOADGEN-01` | load_generator 字段缺失/非法 | `result.json#load_generator` | 补工具、版本、CPU/内存、saturated |
| `PERF-LOADGEN-02` | 压测机 `saturated=true` | `result.json#load_generator.saturated` | 扩容/分布式压测后重跑；本次无效 |
| `PERF-LOADGEN-03` | 压测机 CPU/内存超过 guardrail | `result.json#load_generator` | 降低压测端开销或扩容后重跑 |
| `PERF-OPEN-01` | open 模型缺 dropped/scheduled | `result.json` | 补 `dropped_iterations`、`scheduled_iterations` |
| `PERF-OPEN-02` | 丢弃比例超过 `max_dropped_ratio` | `result.json#dropped_iterations` | 增加 VU/压测机或修被测系统；本次无效 |
| `PERF-OPEN-03` | closed 模型报告 dropped>0 | `result.json#dropped_iterations` | 闭环改用 `interrupted_iterations` 并说明 |
| `PERF-OPEN-04` | `scheduled != completed + dropped` | `result.json#scheduled_iterations` | 对账；不要漏记丢弃 |
| `PERF-OPEN-05` | 无 ramp 时 scheduled 与 rate×duration 不一致 | `result.json#scheduled_iterations` | 核对到达率/时长/调度 |
| `PERF-GUARD-01` | 错误率超过 `max_error_rate` | `result.json#error_rate` | 修错误；结论应为 fail |
| `PERF-GUARD-02` | 有效样本数小于 `min_samples` | `result.json#completed_iterations` | 延长时长/提高样本量后重跑 |
| `PERF-BASE-01` | acceptance 缺基线且无 SLA 证据 | `baseline.json` | 先跑 baseline 或提供 SLA 证据 |
| `PERF-BASE-02` | 基线环境 ID/指纹或数据指纹不一致 | `baseline.json` | 同环境、同数据指纹重跑基线 |
| `PERF-BASE-03` | 基线 raw 缺失/不可重算/指标不一致 | `baseline.json` | 保留基线 raw 并重算 |
| `PERF-BASE-04` | 基线样本数不足 | `baseline.json#sample_count` | 增加基线样本量 |
| `PERF-RETEST-01` | 声明复测但缺 `retest.json` 或 `retest_of` 不匹配 | `retest.json` | 补复测记录 |
| `PERF-RETEST-02` | 复测未声明同环境或指纹不一致 | `retest.json` | 同环境重跑 |
| `PERF-RETEST-03` | 复测 reason/change 缺失 | `retest.json` | 写清原因与改动 |
| `PERF-RETEST-04` | 复测 result_path 不存在 | `retest.json#result_path` | 指向真实结果文件 |
| `PERF-REPORT-01` | 报告缺失或为空 | `report.md` | 补报告 |
| `PERF-REPORT-02` | 报告缺“结论”或“限制” | `report.md` | 补章节 |
| `PERF-CONCL-01` | conclusion 不在允许枚举 | `result.json#conclusion` | 用允许值 |
| `PERF-CONCL-02` | conclusion 与协议/重算结果不一致 | `result.json#conclusion` | 按实际重算改结论 |
| `PERF-CONCL-03` | 假绿：应为 fail/invalid/insufficient 却写 pass；或 baseline 写 pass / acceptance 写 baseline_established | `result.json#conclusion` | 拒绝假绿；按阶段写结论 |
| `PERF-ERROR` | 参数/路径/JSON/CSV 解析错误 | 输入路径 | 修输入；退出码 2 |

## 7. 示例

| 目录 | 预期退出码 | 预期结论 | 说明 |
| --- | --- | --- | --- |
| `examples/baseline` | 0 | `baseline_established` | 100 条合成样本，p95=95ms，错误率 1%，无丢弃，压测机 45%/50% |
| `examples/acceptance` | 0 | `pass` | 同环境/同数据指纹基线 + 绝对阈值 + 相对回退（p95 ≤ 基线×1.10）+ PC/小程序指标阈值 |
| `examples/fail-averaged-percentiles` | 1 | `invalid` | 两个 run 的 p95 被平均为 195ms；合并 raw 重算 p95=290ms |
| `examples/fail-dropped-iterations` | 1 | `invalid` | open 模型 100 调度、90 完成、10 丢弃，丢弃比例 10% > 0 |
| `examples/fail-loadgen-saturated` | 1 | `invalid` | 压测机 CPU 95%、saturated=true |
| `examples/fail-missing-baseline` | 1 | `insufficient_evidence` | acceptance 缺基线且无 SLA 证据 |
| `examples/not-applicable` | 3 | `not_applicable` | 没有 `performance/` 产物，不是通过 |

示例中的数字全部是合成数据，仅用于演示重算与判定；不是行业标准，也不代表任何真实系统。

- `examples/run_local_synthetic.py`：只复制合成基线到临时目录并运行门禁，再收紧阈值演示失败；不启动服务、不访问网络、不生成真实负载。
- `examples/k6-smoke.template.js`：本地/受控环境的 k6 冒烟模板（开放到达率、业务检查、阈值、`dropped_iterations` 断言）；不会被门禁或测试执行，使用前替换 URL/阈值并确认非生产、非大规模压测。

## 8. 来源表（可追踪）

> 说明：以下均为本次实际打开的公开来源；引用只做摘要/短句归因，不复制长文。  
> 类型区分：**正式标准**（ISO）、**行业认证大纲**（ISTQB）、**技术规范/工作草案**（W3C/OpenTelemetry）、**官方工具/平台文档**（k6/JMeter/Prometheus/Chrome/微信）、**工程建议**（Google SRE/Microsoft/AWS/web.dev）、**团队可配置阈值**（k6 thresholds 与本文 `budget.json`/`plan.json`）。  
> 没有任何来源给出“所有系统通用的毫秒/RPS 数值”；数值阈值必须由团队按 SLA、实测基线或业务预算配置。

| # | 类型 | 来源 | URL | 原文定位 | 支持的规则/适用边界 |
| --- | --- | --- | --- | --- | --- |
| 1 | 正式标准 | ISO/IEC 25010:2023 | https://www.iso.org/standard/78176.html | Abstract / Product quality model | 定义产品质量模型与九类特性，用于性能效率的分类与度量设计；**不提供数值阈值**。仅阅读官方摘要页，全文需购买。 |
| 2 | 行业认证大纲 | ISTQB Certified Tester Performance Testing (CT-PT) v1.0, 2018 | https://istqb.org/?sdm_process_download=1&download_id=3591 | §1.1 p.10-11；§1.2 p.12；§2.1.1 p.17；§4.1.2 p.33-34；§4.2.5 p.44-45；§4.2.8 p.49；§4.3 p.50；§4.4 p.51-53；§5.1 p.55 | 性能测试类型、可复现性、指标/基线、测试计划、吞吐与并发、闭环/开放系统、稳态/预热、平均值的局限、失败事务对吞吐的影响、压测机也要监控。**是认证大纲，不是 ISO 标准；90th percentile 是示例，不是通用阈值。** |
| 3 | 技术规范/工作草案 | W3C Event Timing API | https://www.w3.org/TR/event-timing/ | §1 Overview；§1.2 Interactions | 定义用户交互延迟的浏览器测量 API，INP 由其派生；**W3C Working Draft，定义测量而非阈值**。 |
| 4 | 技术规范/工作草案 | W3C Largest Contentful Paint | https://w3c.github.io/largest-contentful-paint/ | §1 Introduction | 定义 LCP 的测量目标与候选条目；**草案，不规定 2.5s 等阈值**。 |
| 5 | 技术规范 | OpenTelemetry Metrics SDK Specification | https://opentelemetry.io/docs/specs/otel/metrics/sdk/ | Histogram Aggregations / Explicit Bucket Histogram Aggregation / Base2 Exponential Bucket Histogram Aggregation | 直方图分桶与聚合规范；支持“用直方图/桶聚合而不是平均分位数”。**是 instrumentation 规范，不是测试通过标准。** |
| 6 | 官方工具文档 | Prometheus — Histograms and summaries | https://prometheus.io/docs/practices/histograms/ | 开头说明；Summaries 段 | 明确指出“you cannot aggregate quantiles”；支持 `PERF-STAT-02/03` 的“合并原始样本/桶后重算”。**Prometheus 语境，概念通用。** |
| 7 | 官方工具文档 | Grafana k6 — Open and closed models | https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/ | 开头；Closed Model；Drawbacks of using the closed model；Open model | 闭环迭代开始依赖上一次完成；开放模型到达率与迭代完成解耦；闭环慢响应会降低到达率（coordinated omission）。支持 `PERF-PLAN-04`、`PERF-OPEN-*`。**k6 executor 语义，概念通用。** |
| 8 | 官方工具文档 | Grafana k6 — Dropped iterations | https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/ | 开头；SUT-related iteration drops | `dropped_iterations` 记录未启动迭代；高延迟/长迭代会导致无空闲 VU；团队应定义可接受丢弃率（error budget）。支持 `PERF-OPEN-01/02`。**k6 指标；可接受比例由团队配置。** |
| 9 | 官方工具文档 | Grafana k6 — Arrival-rate VU allocation | https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/arrival-rate-vu-allocation/ | Pre-allocation in arrival-rate executors；You probably don't need maxVUs | 到达率执行器需要足够 VU；运行中分配 VU 会消耗 CPU/内存并可能压垮压测机、扭曲结果。支持 `PERF-LOADGEN-02/03`。**k6 语境。** |
| 10 | 官方工具文档 | Grafana k6 — Thresholds | https://grafana.com/docs/k6/latest/using-k6/thresholds/ | 开头 | “Thresholds are the pass/fail criteria that you define”；阈值是团队自定义的 SLO 表达式。支持 `PERF-THRESH-02` 与“阈值不是行业标准”。**k6 语法。** |
| 11 | 官方工具文档 | Grafana k6 — Load test types | https://grafana.com/docs/k6/latest/testing-guides/test-types/ | 开头与类型表 | smoke/load/stress/soak/spike/breakpoint 的目的与顺序；避免“过山车”负载。支持测试类型选择与基线/峰值/长稳分层。**k6 建议，不是强制标准。** |
| 12 | 官方工具文档 | Apache JMeter — Best Practices | https://jmeter.apache.org/usermanual/best-practices.html | §16.2 Use the correct Number of Threads；Listeners/CSV 输出相关段落 | 线程数不当会遇到 Coordinated Omission；监听器/功能模式会增加压测端开销；建议 CSV 输出、少用 Listeners。支持 `PERF-LOADGEN-03` 与测量开销控制。**JMeter 语境。** |
| 13 | 官方工具文档 | Apache JMeter — Glossary | https://jmeter.apache.org/usermanual/glossary.html | 90% Line (90th Percentile)；Throughput | 90th percentile 是“90% 样本不超过该值”；吞吐=请求数/总时间（含样本间隔）。支持 `PERF-STAT-01` 与吞吐口径。**JMeter 定义。** |
| 14 | 官方工具文档 | Apache JMeter — Component Reference | https://jmeter.apache.org/usermanual/component_reference.html | Aggregate Report；Thread Group；Open Model Thread Group；Constant Throughput Timer | Aggregate Report 给出 90/95/99% Line；Thread Group 是并发用户池；Open Model Thread Group 为实验性开放模型；吞吐定时器受线程/服务端能力限制。支持 `PERF-PLAN-04`、`PERF-STAT-01`。**JMeter 语境。** |
| 15 | 官方工具文档 | Apache JMeter — Generating Dashboard Report | https://jmeter.apache.org/usermanual/generating-dashboard.html | 14.1 Overview；statistic_window | 报告含 3 个可配置百分位；`statistic_window` 默认 20000，影响百分位精度与内存。支持“分位数计算窗口/精度需显式声明”。**JMeter 语境。** |
| 16 | 工程建议 | Google SRE Book — Chapter 4, Service Level Objectives | https://sre.google/sre-book/service-level-objectives/ | Service Level Terminology / Indicators / Objectives | SLI 是“carefully defined quantitative measure”；SLO 是“target value or range of values ... measured by an SLI”；SLI 常聚合为 rate/average/percentile。支持 `PERF-PLAN-03`、`PERF-THRESH-02` 的 SLI/SLO 口径。**Google 工程实践，不是标准。** |
| 17 | 工程建议 | Google SRE Book — Chapter 6, Monitoring Distributed Systems | https://sre.google/sre-book/monitoring-distributed-systems/ | Worrying About Your Tail | 平均延迟 100ms 时 1% 请求可能 5s；建议用延迟桶/直方图区分慢平均与长尾。支持 `PERF-STAT-01/02` 与尾延迟关注。**Google 工程实践。** |
| 18 | 工程建议 | Microsoft Azure Well-Architected — Architecture strategies for performance testing | https://learn.microsoft.com/en-us/azure/well-architected/performance-efficiency/performance-test | 术语表；Define acceptance criteria...；Mirror your production environment；Validate changes with hypothesis-driven experiments | 性能目标/阈值/预算/基线/回归定义；SLO 95% ≤200ms 则设 p95 阈值；同负载对比 baseline 与 variant；生产近似环境。支持 `PERF-THRESH-*`、`PERF-BASE-*`、`PERF-RETEST-*`。**Microsoft 建议；200ms 等是示例。** |
| 19 | 工程建议 | Microsoft Azure Well-Architected — Architecture strategies for defining performance targets | https://learn.microsoft.com/en-us/azure/well-architected/performance-efficiency/performance-targets | Set specific targets；Use percentiles | 用 P99/P95/P50 而非简单平均；目标要数值化、可测量；错误率/延迟示例。支持 `PERF-STAT-01` 与“阈值必须显式”。**Microsoft 建议；示例数字不是标准。** |
| 20 | 工程建议 | AWS Well-Architected — PERF05-BP02 Evaluate your workload performance | https://docs.aws.amazon.com/wellarchitected/latest/framework/perf05-bp02.html | Desired outcome；Implementation guidance | 日常性能不能预测峰值；比较 p50/p95/p99、吞吐、错误率、饱和与资源；一次改一个因素并重跑后再接受修复。支持 `PERF-BASE-*`、`PERF-RETEST-*`、`PERF-STAT-01`。**AWS 建议。** |
| 21 | 工程建议 | AWS Well-Architected — PERF05-BP04 Load test your workload | https://docs.aws.amazon.com/wellarchitected/latest/performance-efficiency-pillar/perf_process_culture_load_test.html | Implementation guidance | 用合成/脱敏数据；按预定义 KPI/阈值自动比较；定期与变更后复测。支持 `PERF-PLAN-06`、`PERF-BASE-*`。**AWS 建议。** |
| 22 | 工程建议 | AWS Well-Architected — PERF01-BP03 Derive and establish KPIs | https://docs.aws.amazon.com/wellarchitected/latest/framework/perf01-bp03.html | Implementation guidance | 每个指标需要历史基线、目标范围、区分可接受/警告/严重的阈值。支持 `PERF-BUDGET-*`、`PERF-THRESH-*`。**AWS 建议。** |
| 23 | 工程建议 | web.dev — Web Vitals | https://web.dev/articles/vitals | Core Web Vitals | LCP 2.5s、INP 200ms、CLS 0.1；按 75th percentile 分移动/桌面评估。支持前端预算与“分位数而非平均”。**Google 推荐，不是正式标准；需结合真实用户数据。** |
| 24 | 工程建议 | web.dev — How the Core Web Vitals metrics thresholds were defined | https://web.dev/articles/defining-core-web-vitals-thresholds | Refresher；Choice of percentile | 阈值来自研究/可达性分析；用 75th percentile 分类。支持“阈值是推荐值，团队可配置”。**Google 方法说明。** |
| 25 | 工程建议 | web.dev — Performance budgets 101 | https://web.dev/articles/performance-budgets-101 | 开头；Establish a baseline | 性能预算是“a set of limits imposed on metrics that affect site performance”；先设预算/基线再持续跟踪。支持 `PERF-BUDGET-*`。**web 工程建议。** |
| 26 | 官方工具文档 | Chrome for Developers — Lighthouse performance scoring | https://developer.chrome.com/docs/lighthouse/performance/performance-scoring | Why your score fluctuates；How the Performance score is weighted | Lighthouse 分数受设备/条件影响会波动；分数是加权平均；建议看分布而非单一数字。支持“实验室分数不能单独作为验收结论”。**Lighthouse 语境。** |
| 27 | 官方平台文档 | 微信小程序 — Launch Performance | https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start.html?lang=en | 3. Launch Performance Optimization 表 | 官方建议启动耗时：Android 3.7s/2.6s/3.0s，iOS 1.8s/0.9s/1.2s（下载/本地包/整体平均）。支持小程序启动预算。**微信平台建议，不是通用标准。** |
| 28 | 官方平台文档 | 微信小程序 — Performance（体验评分规则） | https://developers.weixin.qq.com/miniprogram/dev/framework/audits/performance.html?lang=en | §4 setData 调用频率；§5 setData 数据大小；§6 WXML 节点数 | 评分条件：setData ≤20 次/秒、JSON.stringify 后 ≤256KB、WXML 节点 <1000/深度 <30/子节点 ≤60。支持小程序运行时预算。**微信体验评分口径，不是通用标准。** |
| 29 | 官方平台文档 | 微信小程序 — Runtime Performance | https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips.html?lang=en | 开头 | 运行时性能直接影响滚动/响应延迟；内存过高会导致黑屏/崩溃。支持小程序运行时指标选择。**微信平台文档。** |
| 30 | 工程建议 | web.dev — Time to First Byte (TTFB) | https://web.dev/articles/ttfb | What is a good TTFB score? | TTFB 0.8s 以下为“good”，1.8s 以上为“poor”，是 rough guide。支持前端/服务端响应预算。**Google 建议，非 Core Web Vital。** |
| 31 | 工程建议 | web.dev — Optimize long tasks | https://web.dev/articles/optimize-long-tasks | 开头 | 主线程任务超过 50ms 视为 long task；阻塞期=总时长-50ms。支持前端交互延迟诊断。**浏览器主线程语境。** |
| 32 | 官方数据库文档 | Microsoft SQL Server — Monitor and Tune for Performance | https://learn.microsoft.com/en-us/sql/relational-databases/performance/monitor-and-tune-for-performance?view=sql-server-ver17 | Monitor and tuning databases for performance；Monitor in a dynamic environment | 监控响应时间/查询/索引/CPU/磁盘/网络；随用户、数据、查询变化持续评估；支持慢 SQL、基线、数据库性能诊断。**SQL Server 官方文档。** |
| 33 | 官方数据库文档 | Microsoft SQL Server — Monitor Performance by Using the Query Store | https://learn.microsoft.com/en-us/sql/relational-databases/performance/monitoring-performance-by-using-the-query-store?view=sql-server-ver17 | 开头；Information in the Query Store | Query Store 自动捕获查询、计划、运行时统计历史，帮助定位计划变化导致的性能差异；支持慢 SQL/回归诊断。**SQL Server 官方文档。** |
| 34 | 官方数据库文档 | Microsoft SQL Server — Index Architecture and Design Guide | https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-index-design-guide?view=sql-server-ver17 | 开头；Index basics | 索引设计是数据库/应用性能关键；缺少索引、过度索引、设计不当是主要性能问题；索引在查询速度、更新成本、存储间权衡。支持索引/慢 SQL 开发要点。**SQL Server 官方文档。** |

## 9. 与工程围栏对接

- 作为 `profile=performance` 的离线检查器接入：`python check.py --root <repo> --json`，退出码 0/1/2/3 与围栏约定一致。
- 对接验收合同：把 `budget.json` 的阈值来源、`plan.json` 的负载模型/环境/数据、`result.json` 的结论写入验收合同；没有基线/SLA 时只能写 `baseline_established` 或 `insufficient_evidence`。
- 对接可靠验证：`pass` 必须来自 raw 重算，不接受手填汇总；`threshold_results` 与重算不一致即失败。
- 对接可核验依据：`raw`、`result`、`baseline`、`retest`、`report` 均需存在且可复算；路径限制在 `--root` 内。
- 对接口径显式：open/closed、到达率/VU、预热、分位数方法、延迟范围（all/success_only）、压测机饱和、丢弃比例、基线环境指纹都必须显式声明。
- 不新增围栏编号；本模块只提供性能域的机器可判事实，人工审核/业务验收/真实压测仍由对应责任方完成。

## 10. 限制与不适用

- **不发起负载**：本工具不运行 k6/JMeter，也不访问被测系统；真实压测必须由团队在受控环境执行。
- **不验证业务正确性**：`success_assertions` 是计划声明；真实写集/回读/业务状态仍需独立验证。
- **不证明统计显著性**：`min_samples` 只是最低样本量护栏；是否足够取决于分布、置信区间和业务风险。
- **不替代生产监控**：实验室/预发结果不能完全代表生产；生产验证需另行设计并遵守安全边界。
- **不提供通用数值阈值**：示例中的 110ms、1%、70% 等均为合成/团队示例；真实阈值必须来自 SLA、实测基线或业务预算。
- **不覆盖所有性能类型**：当前协议聚焦负载/基线/验收/复测；容量极限、长稳、尖峰、恢复等需在 plan 中扩展场景并保留同样证据链。
- **不解析所有工具原生格式**：需要把 k6/JMeter/其他工具结果导出为约定的 CSV/JSON；不直接读取二进制结果或数据库。
- **不执行被扫文件**：只解析 JSON/CSV/Markdown；输入中的命令、脚本、模板不会被运行。
- **不适用**：仓库没有 `performance/` 产物时返回 `not_applicable`（退出码 3），不能当作通过；若项目声明了性能门禁但未提供产物，应在 CI 中把退出码 3 视为未完成而不是成功。
