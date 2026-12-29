# Verification CLI 契约模板

> 用于把一次性验证脚本固化为可复现 CLI；保存为 `verification/verification-cli/contract.md`。CLI 本身也要有 eval（见 `skill-eval-rubric.md`）。项目规范 / 性能等必跑 profile 的 `check.py` 契约（`--root <只读目标目录> --json`、stdout JSON、退出码 0/1/2/3）见 [`docs/08-profile-entry.md`](../docs/08-profile-entry.md)。

## 1. 基本信息

| 字段 | 值 |
| --- | --- |
| CLI 名称 / 版本 | `<project>-verify @ <version/commit>` |
| 维护 owner | `<lane/agent>` |
| 依赖 | 浏览器自动化工具版本、运行时 / 构建工具版本 |
| 证据根目录 | `verification/<lane>/<slice>/` |

## 2. 命令契约

| 命令 | 作用 | 输入 | 输出 / 证据 | 失败条件 |
| --- | --- | --- | --- | --- |
| `<cli> build` | 构建后端 / 前端 | 仓库根 | 构建日志、退出码、构建指纹 | 任一构建失败 |
| `<cli> test` | 跑单测 / 检查 | 仓库根 | 测试输出、断言清单、退出码 | 测试失败 / 零断言 |
| `<cli> check` | 硬约束检查（SQL / DDL / DELETE / 敏感 / 所有权 / 链接 / JSON / TSV / D11） | 仓库根、diff 范围 | 检查报告 JSON | 任一硬约束红 |
| `<cli> run` | 启动 / 重启服务 | 端口、配置 | 健康检查、启动日志 | 启动失败 / 健康检查非 200 |
| `<cli> shot` | 截取新端截图 | case_id、状态、视口 | `shots/<case>-<state>-<viewport>-bs.png` | 截图失败（保留原始错误） |
| `<cli> layout` | 实测布局（坐标 / 尺寸 / 列序 / 面板） | case_id、选择器 / 页面 | `evidence/<case>-layout.json` | 元素缺失 / 测量失败 |
| `<cli> viewport` | 五档视口 + 连续 resize | case_id、视口列表 | `evidence/<case>-viewport.json`、截图 | 溢出 / 遮挡 / 操作不可达 |
| `<cli> assert` | 执行断言集 | case_id、断言文件 | 断言结果 JSON、退出码 | 任一断言失败 / 零断言 |
| `<cli> report` | 生成 / 校验报告与门控 | 证据目录、模板 | `QUALITY_GATE_REPORT.md`、`QUALITY_GATE_DECISION.json` | 字段缺失 / 计数不一致 |

## 3. 输出与退出码

- 退出码：`0` 全部通过；`1` 断言失败；`2` 工具 / 环境阻塞（映射 BLOCKED）；`3` 硬约束红；`4` 配置 / 输入错误。
- 每次运行写 `run_id`、`case_id`、`head`、`timestamp`、`tool_version`、`evidence_paths`；结果记录唯一，不覆盖历史。
- 零断言、漏结果、内部失败标记、清理失败一律非 0 退出。
- 证据脱敏：不写敏感数据 / 凭据 / 私有网络地址；截图表格行模糊。

## 4. 与 Feature Map 的关联

- 每个命令接受 `feature_id` / `case_id`，并在 `feature-map.tsv` 中可追溯。
- 新增功能必须先在 feature map 登记，再写验证脚本；feature map 与用例表由园丁维护。

## 5. 自测（CLI 的 eval）

> 每个可复用 verify 步骤必须同时给正常样例与故意失败样例，并记录实际运行 / 观察 / 失败输出；只有正常样例通过不算可靠验证（D9）。

| 用例 | 输入 | 期望 |
| --- | --- | --- |
| 正例 | 正常页面 / 断言 | 退出 0，证据齐全 |
| 负例 | 故意失败断言 | 退出 1，保留原始错误 |
| 工具阻塞 | 浏览器工具不可用 | 退出 2，标 BLOCKED_TOOL，不判 PASS / FAIL |
| 硬约束红 | 含 DDL / SQL 在业务代码 | 退出 3，列出命中文件 / 行 |
| 零断言 | 空断言集 | 非 0 退出，不判 PASS |
| 脱敏 | 截图含敏感列 | 检查失败 / 要求模糊 |
