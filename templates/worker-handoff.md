# Worker 交接模板

> 保存为 `verification/<lane>/<slice>/handoff.md`，随提交 / 合入 / 通知验证发送。交付前运行 `tools/fence_gate.py` 核对交接与门控产物、改动文件所有权。
> **被测 head 与报告提交分离**：先提交被测代码得到被测 head，再提交报告 / 证据 / 门控产物；`交付 head` 填被测 head，不要填报告提交自身 SHA（避免循环引用）。

## 1. 基本信息

| 字段 | 值 |
| --- | --- |
| lane / slice | `<lane>` / `<slice>` |
| owner | `<worker/agent>` |
| 基线 head | `<commit sha>` |
| 交付 head | `<commit sha>` |
| 分支 / worktree | `<branch>` / `<path>` |
| 交接时间 | `<ISO8601 +08:00>` |
| 评审阶段 | `<handoff/acceptance>` |
| 门控结论 | `<pass=true/false，BLOCKER=<n>，MAJOR=<n>，BLOCKED=<n>>` |
| 人类可读报告 | `<efe-output/human-report.html 或附件；截图内嵌渲染，禁止只给路径>` |

## 2. 改动文件

```text
<git diff --name-only --no-renames <baseline>..<head> 输出，逐行列出>
```

> 改动文件清单为 `git diff --name-only --no-renames <baseline>..<被测 head>` 输出，由 `tools/fence_gate.py` 对照 `ownership.tsv` 校验：每个文件必须恰好匹配一个所有权模式且 owner 与报告 owner 一致；公共文件只能由其 owner 修改；git 仓库内还会与真实 diff 核对。不要只靠口头勾选。

## 3. 验证证据

| 类别 | 命令 / 接口 / 证据 | 结果 | 路径 |
| --- | --- | --- | --- |
| 构建 / 单测 | `<项目测试命令>` |  |  |
| 前端 / 客户端构建 | `<项目构建命令>` |  |  |
| 行为 / 写集 / 回读 |  |  |  |
| UI / 布局 / 截图 |  |  |  |
| 模拟 / 需人工 |  |  |  |
| 门控报告 / JSON |  |  |  |

> 交接给人类时：截图/证据必须在人类可读版本（`efe-output/human-report.html`，由 `python3 tools/efe_report.py --root <项目根>` 生成）或随附图片中显性渲染（同目录真实 `![图注](相对路径)` 或 base64 内嵌）；本表的路径列只作可追溯。禁止把相对路径/截图路径当成展示，缺失截图写“缺失 / 未采集”占位与 owner。

## 4. 未完成项

| 项 | 原因 | 是否 BLOCKED | 负责人 | 计划 / 下一步 |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

## 5. 阻塞 / 需人工

| 项 | 已尝试什么 | 缺什么 | 需要人做什么 | 负责人 |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

## 6. 下游动作

- [ ] 协调者集成（cherry-pick → 构建 / 测试 → 重启服务 → 通知验证）
- [ ] 独立验证（UI / 行为）
- [ ] 负责人审核（8 条清单 + 视觉复审）
- [ ] 人类验收 / 签认

## 7. 决策日志

- 路径：`verification/<lane>/<slice>/decision-log.tsv`
- 关键决策摘要：

## 8. 纠正固化

| lesson_id | 缺陷 / 纠正 | 固化落点（①–⑤） | 具体落点 | 状态 |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |
