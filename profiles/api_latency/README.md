# 后端接口性能离线门禁（profile=api_latency，API-3S）

> 定位：把“全量后端 API 盘点、逐接口端到端耗时样本、适用性能方案、逐接口人类授权、逐接口中文报告”变成可离线复核的证据链。  
> 不做什么：不发起 HTTP 请求、不压测、不连接数据库/网络、不执行被扫文件中的任何命令、不替代真实接口测试、业务正确性验收或人工签认。  
> 适用：任何需要把后端接口响应时间接入交付门禁的项目；不绑定 Spring、RuoYi、k6、JMeter 或某一种后端技术栈。  
> 已集成到通用仓 `profiles/api_latency/`；统一入口 `tools/fence_profiles.py` 与 manifest（含 `require_acceptance` / 可选 `profile_roots`）见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)，性能测试实施与验收规范见 [`docs/performance-testing.md`](../../docs/performance-testing.md)。

## 1. 快速开始

```bash
# 合规默认兜底示例：退出码 0
python check.py --root examples/pass-fallback --json

# 生效性能方案明确按 P95 验收：单次 4000ms 不按逐次 3s 否决，退出码 0
python check.py --root examples/pass-plan-p95 --json

# 人类逐接口授权 5s 上限：退出码 0
python check.py --root examples/pass-approval --json

# 违规示例：均值合格但单次超限 / 超时与业务失败 / 漏测 / 无效授权 / 方案冲突 / 方案无效 / 证据不足，退出码 1
python check.py --root examples/fail-fallback-slow --json
python check.py --root examples/fail-timeout-business --json
python check.py --root examples/fail-missing --json
python check.py --root examples/fail-invalid-approval --json
python check.py --root examples/fail-plan-conflict --json
python check.py --root examples/fail-plan-invalid --json
python check.py --root examples/fail-plan-evidence --json

# 不适用示例：退出码 3（不是通过）
python check.py --root examples/not-applicable --json

# 中文逐接口 Markdown 报告（stdout 或写文件）
python check.py --root examples/pass-fallback --markdown report.md
python check.py --root examples/pass-fallback --markdown -

# 自测
python -m unittest -v
```

`--root` 指向包含 `api-inventory.csv` / `api-samples.csv` 的目录；也可以直接指向项目根，由统一入口通过 `profile_roots.api_latency` 指定子目录。  
`--json` 时 stdout 只输出一个 JSON 对象；退出码：

| 退出码 | 含义 |
| --- | --- |
| `0` | 全量接口有样本、无失败/缺测/待核实，且时间判定通过（`status=pass`） |
| `1` | 检出超限、超时、HTTP 非 2xx、业务断言失败、漏测、无效方案/授权、冲突或证据不足（`status=fail`） |
| `2` | 参数/路径/JSON/CSV 解析错误，或检测到后端工程却缺少接口证据（`status=error`） |
| `3` | 未发现接口证据且未检测到后端工程（`status=not_applicable`，不是通过） |

JSON 至少包含：

```json
{
  "profile": "api_latency",
  "version": "1.0.0",
  "status": "pass|fail|error|not_applicable",
  "checked": 2,
  "findings": [
    {"rule": "API-TIME-001", "path": "api-samples.csv", "line": 4, "message": "..."}
  ],
  "summary": {
    "interfaces_total": 2,
    "interfaces_covered": 2,
    "interfaces_missing": 0,
    "interfaces_passed": 2,
    "interfaces_failed": 0,
    "interfaces_pending": 0,
    "samples_total": 3,
    "samples_over_limit": 0,
    "time_failures": 0,
    "exceptions": 0,
    "exceptions_used": 0,
    "invalid_exceptions": 0,
    "plans_total": 0,
    "plans_effective": 0,
    "plans_invalid": 0,
    "plans_conflicting": 0
  },
  "interfaces": [],
  "exceptions": [],
  "invalid_exceptions": [],
  "plans": [],
  "actual_conclusion": "pass",
  "expected_conclusion": "pass"
}
```

`actual_conclusion` / `expected_conclusion` 供统一入口 `require_acceptance` 判断；`status=pass` 只表示离线材料判定通过，不代表真实接口测试、业务验收或人工签认已完成。

## 2. 输入契约

```text
<root>/
  api-inventory.csv              # 必填：全量后端 API 盘点
  api-samples.csv                # 必填：逐接口原始样本（缺失时按漏测失败）
  api-latency-plan.json          # 可选：单个适用性能方案
  api-latency-plans/*.json       # 可选：多个性能方案（与单文件可同时存在）
  api-latency-approvals.json     # 可选：人类逐接口授权（默认空）
```

### 2.1 `api-inventory.csv`

表头必须严格为：

```csv
method,route,owner
GET,/api/orders/{id},owner-a
POST,/api/orders,owner-b
```

- `method` 必须为大写 HTTP 方法（如 `GET` / `POST`）；`route` 必须以 `/` 开头，使用路由模板（如 `/api/orders/{id}`），禁止查询参数、片段、空白、控制字符和通配符 `*`。
- `(method, route)` 必须唯一；`owner` 必填。盘点必须覆盖全量后端 API，不能只列抽样接口。
- 表头不符、重复接口、空 owner、非法 method/route 均返回 `error`（退出码 2）。

### 2.2 `api-samples.csv`

表头必须严格为：

```csv
method,route,sample_id,elapsed_ms,http_status,business_ok,timed_out
GET,/api/orders/{id},s1,3000,200,true,false
GET,/api/orders/{id},s2,2999.999,200,true,false
```

- `sample_id` 全局唯一；`(method, route)` 必须在 `api-inventory.csv` 中。
- `elapsed_ms` 是从客户端发起请求到**完整读完响应体**的单调时钟耗时，使用十进制毫秒原始精度；禁止四舍五入、浮点截断或只记录服务端处理时间。
- `http_status` 为 3 位整数（100–599）；`timed_out=true` 时允许留空。
- `business_ok` / `timed_out` 只接受小写 `true` / `false`。
- 样本行格式错误返回 `error`（退出码 2）；接口无样本按漏测失败（`API-MISSING-001`），不会假绿。

## 3. 判定规则

### 3.1 默认兜底 3s

当没有适用的生效性能方案规定响应时间要求，且没有有效的人类逐接口授权时：

- 每个接口的**每一次**样本都必须满足 `elapsed_ms <= 3000`（原始精度十进制毫秒比较；恰好 `3000` 通过，`3000.001` 不通过）。
- 任何单次 `>3000ms`、超时、HTTP 非 2xx、业务断言失败、漏测都不能被均值/P95/P99、预热、剔除失败、重跑或“平均合格”覆盖。
- 失败样本保留在 `failing_samples` 与 Markdown 报告中；打回理由列出具体 `sample_id`、耗时、HTTP 状态、业务断言、超时与原因；复测要求写明同 method+route、同场景/环境与数据条件、保留原始失败。

### 3.2 适用性能方案优先（3s 是兜底，不是叠加硬上限）

读取 `api-latency-plan.json` 与 `api-latency-plans/*.json`。只有同时满足以下条件的方案才生效并适用：

1. `status == "effective"`；`draft` / `superseded` / `example` / `revoked` 非生效方案被忽略并给出警告，不能当批准。
2. 结构可核对：`schema_version=1`、`plan_id`、`version`、`source`、`approved_by`、`approved_at`、`expires_at`、`scope` 均有效；`approved_by` 不能是 worker/agent/bot/self 等非人类标记，也不能与范围内接口 owner 相同；时间必须带时区、未过期、`approved_at <= now < expires_at`。
3. `scope.interfaces` 精确列出适用接口（`method` + `route`），且都在 `api-inventory.csv` 中；不允许通配符。
4. 方案可自动验证：`response_time` 只支持以下字段与取值：
   - `threshold_ms`：正十进制毫秒数；
   - `comparator`：`<=`（或 `≤`）或 `<`；
   - `statistic`：`per_sample`、`max`、`mean`、`p1`–`p99`（最近秩 nearest-rank）；
   - `conditions`（可选）：`min_samples` 正整数；`require_http_2xx` / `require_business_ok` / `require_no_timeout` 只能为 `true`（不能放宽正确性）。
   - 未知字段、未知条件、无法自动验证的条件、非法阈值/比较符/统计口径、owner 自批、过期/未来时间、占位值等都会使方案无效并列为**待核实**，不会退回 3s 判通过。

方案生效且适用于该接口时，严格按方案的范围、阈值、比较符、统计口径和条件判定；**更严或更宽均照办**。例如方案明确只按 `p95 <= 3000ms` 验收时，单次 4000ms 不会按逐次 3s 否决，但原始超限样本仍计入 `samples_over_limit` 并在报告中保留。方案未规定 `response_time` 时，适用接口按人类逐接口授权或默认 3s 兜底。

多个生效且有效的方案同时适用于同一接口时，视为要求冲突，列**待核实**（`API-PENDING-001`），不判通过。方案无效/无法验证且覆盖该接口（或 scope 无法确定）时，同样列**待核实**，不退回 3s 判通过。

方案示例（`api-latency-plan.json`）：

```json
{
  "schema_version": 1,
  "plan_id": "plan-p95",
  "version": "1.0",
  "status": "effective",
  "source": "docs/performance-testing.md#api-3s",
  "approved_by": "human-reviewer",
  "approved_at": "2026-01-01T00:00:00+00:00",
  "expires_at": "2099-12-31T23:59:59+00:00",
  "scope": {
    "interfaces": [
      {"method": "GET", "route": "/api/orders/{id}"}
    ]
  },
  "response_time": {
    "threshold_ms": "3000",
    "comparator": "<=",
    "statistic": "p95",
    "conditions": {"min_samples": 20}
  }
}
```

### 3.3 人类逐接口授权（默认空）

`api-latency-approvals.json` 顶层必须为 `{"schema_version": 1, "approvals": [...]}`，不允许未知顶层字段。每条授权：

```json
{
  "method": "GET",
  "route": "/api/orders/{id}",
  "approver": "human-reviewer",
  "basis": "业务负责人确认该接口允许 5s 上限",
  "approved_at": "2026-01-01T00:00:00+00:00",
  "expires_at": "2099-12-31T23:59:59+00:00",
  "max_ms": "5000"
}
```

- 必须精确匹配 `method` + `route`；禁止通配符、查询参数、大小写不规范的 method、未知接口、重复授权。
- `approver` 必须是非占位人类标识，不能是 worker/agent/bot/self/example 等非人类标记，也不能与接口 owner 相同（owner 自批无效）。
- `basis` 必须是非占位人审依据；`approved_at` / `expires_at` 必须带时区、未过期、`approved_at <= now < expires_at`。
- `max_ms` 可选：提供时作为该接口逐次 `<= max_ms` 的新上限；未提供时表示该接口经人类授权不设时间上限（仍不能放宽超时、HTTP 2xx、业务断言、漏测）。
- 授权只放宽时间，不放宽业务正确性、HTTP 2xx、超时、漏测；无效授权会使对应接口列待核实，并使整体不通过。
- 机器只校验授权文件的结构、独立性与时间边界，**不能证明审批人身份**；授权文件必须由独立审批人维护并受仓库权限 / CODEOWNERS / CI 保护。不能由 worker 自填，不能把示例当批准。

### 3.4 失败、缺测、待核实与例外分列

- 失败：时间判定不通过、超时、HTTP 非 2xx、业务断言失败；逐接口列出具体请求、owner、打回理由与同场景复测要求。
- 漏测：盘点中的接口在 `api-samples.csv` 无样本；单独列 `API-MISSING-001`，不能通过。
- 待核实：适用方案无效/无法验证、方案要求冲突、方案 `min_samples` 不足、人类授权无效；单独列 `API-PENDING-001`，不能退回 3s 判通过。
- 例外：有效人类逐接口授权单独列在 `exceptions`，并标明是否实际使用（`exceptions_used`）；有效方案优先于授权时，授权不生效并给出警告。
- 原始失败样本保留；报告不得用均值/P95/P99、预热、剔除失败或重跑覆盖原始失败。

## 4. 中文逐接口报告

默认输出 Markdown；`--markdown <path>` 写文件，`--markdown -` 输出到 stdout（不能与 `--json` 同用）。报告包含：

- 结论、范围总数、覆盖/漏测、样本数、最大值、超限次数、失败/漏测/例外/待核实/打回数量；
- 判定依据（默认 3s、方案优先、授权边界、待核实规则）；
- 逐接口表：method、route、owner、样本数、最大值、判定依据、阈值/统计口径、实际结果、超限、失败、漏测、例外、状态、打回/复测要求；
- 不通过明细：每个接口的状态、判定依据、打回理由、具体失败请求（原始失败保留）、同场景复测要求；
- 漏测接口、例外与授权、适用性能方案、待核实、说明（脱敏与机器校验边界）。

## 5. 示例

`examples/` 全部为合成数据，仅用于验证离线判定逻辑，不代表真实项目或真实性能结果：

| 示例 | 预期 | 说明 |
| --- | --- | --- |
| `pass-fallback` | 退出 0 | 默认兜底 3s，恰好 3000ms 通过 |
| `pass-plan-p95` | 退出 0 | 生效方案明确按 P95 验收，单次 4000ms 不按逐次 3s 否决 |
| `pass-approval` | 退出 0 | 人类逐接口授权 5s 上限 |
| `fail-fallback-slow` | 退出 1 | 均值合格但单次 4000ms 超限 |
| `fail-timeout-business` | 退出 1 | 超时、HTTP 非 2xx、业务断言失败 |
| `fail-missing` | 退出 1 | 接口漏测 |
| `fail-invalid-approval` | 退出 1 | owner 自批无效 |
| `fail-plan-conflict` | 退出 1 | 两个生效方案同时适用，要求冲突 |
| `fail-plan-invalid` | 退出 1 | 方案含无法自动验证的条件 |
| `fail-plan-evidence` | 退出 1 | 方案要求最少样本数不足 |
| `not-applicable` | 退出 3 | 无后端接口证据 |

## 6. 与统一入口的关系

- `tools/fence_profiles.py` 白名单包含 `api_latency`；manifest 中显式选择后运行 `check.py --root <profile-root> --json`。
- 选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时，必须同时选择并通过 `api_latency`；未配置、只交分位数/baseline、漏测、失败或待核实均不得放行。
- 预检（未开启正式验收）时 `backend` 仍可独立执行代码静态预检，但统一入口会明确警告“非接口验收”，且 `acceptance_satisfied=false`、未要求的 `*_satisfied=false`。
- 本模块只做离线证据判定；真实接口测试、压测、数据库回读、业务正确性与人工签认仍需独立执行和签收。
