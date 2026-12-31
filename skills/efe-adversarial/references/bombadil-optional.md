# Bombadil（可选）：Web / 终端 UI 属性测试与随机探索

> **可选能力，不是强制依赖**。Bombadil 是 Antithesis 开源的 Web/终端 UI 属性测试工具（MIT，https://github.com/antithesishq/bombadil ；本仓库不随附二进制/源码，不全局安装、不执行外部未知脚本）。未安装时记录“未运行 + 原因 + 替代探索结果”，记 `BLOCKED_TOOL`/未运行，不判 PASS/FAIL。版本与命令以项目实际安装的可执行文件为准；不要假设新版本选项在旧版本存在。

## 何时值得用

- Web UI（任意 DOM 框架：SPA / SSR / 静态 HTML）或终端程序（CLI / REPL / TUI，stdin/stdout）需要**随机/组合探索**，找样例测试想不到的状态序列、时序与输入。
- 已有一组可表达为属性的不变量/最终性/绝不条件，希望在本地/CI 有界运行并保留可复现 trace。

## 前置与获取（按项目授权）

- 优先使用项目已有的本地可执行文件（例如 npm devDependency 的 `./node_modules/.bin/bombadil`）；没有时由项目负责人决定安装方式与版本，不在本插件里强推全局安装。
- 运行 `bombadil --version`、`--help` 与子命令帮助确认可用选项；工具自带指南可用 `bombadil skill show fuzzing`、`writing-specifications`、`investigating-failures`（若该命令可用；否则读项目锁定版本的帮助与文档）。
- 浏览器默认通过 Chrome DevTools Protocol 驱动 Chrome/Chromium；可用 `--chrome-variant headless-shell` 提升吞吐（不自动下载浏览器）；BiDi 为实验性，能力随浏览器不同。

## 规格（spec）形状（TypeScript）

- 规格导出**属性（properties）**与**动作生成器（action generators）**；可从 `@antithesishq/bombadil` 导入默认属性/动作，也可自定义。
- 例：抽取一个 DOM 值（`extract`），声明最终性属性（如“提交搜索后 10 秒内到达结果页”），注册领域动作（如搜索）与等待动作，再导出动作集合。具体 API 名称与签名以项目安装版本的 TypeScript 定义与自带指南为准，不凭记忆写。
- 属性类型：
  - **always / 不变量**：每个可达状态必须成立；
  - **eventually / 最终性**：动作后限定时间/事件内到达目标状态；
  - **never / 绝不**：禁止出现的状态或序列。
- 动作生成器：默认动作 + 领域动作（带可读标签，失败可复现）；避免只生成无效动作或只覆盖单一入口。
- 与 EFE 契约对齐：属性来自验收合同/文档/用户流程，不是复述实现；UI 流程映射到 `$efe-verify` 的 feature 文件与 `flow_verify`（O04）；发现的 UI 差异用同状态截图与布局实测固化到 `ui_compare`（O03）。

## 运行与失败工作流（有界）

1. **有界运行**：固定种子/运行次数/时间上限/允许 URL 等选项并记录；不要无界狂跑消耗资源。
2. **失败保留 trace**：不删除失败 trace；记录命令、版本、选项、seed、head。
3. **复现**：用与原始运行**相同选项** + trace 复现（如 `--reproduce=<trace>`）；复现不一致会报错，先对齐选项再排查 flaky。
4. **收缩（shrink）**：把长 trace 缩成仍违反同一属性的最短 trace（实验性；选项/输出格式可能变）；收缩后得到的新 trace 可复现、可检查。
5. **检查（inspect / trace）**：交互式查看器看动作/时间线/状态前后/截图/违反项；终端可用 trace 列出状态、动作、URL、违反项，`--screenshots` 导出每状态截图，`--state` 选区间，`--json` 输出机器可读状态。大 trace 解析放子代理，主线程留缩小后的发现。
6. **台账与固化**：按 `$efe-adversarial` 工作流 4 分诊（finding 或测试 bug 记录）；复发问题写入 `lessons-ledger.tsv`；最小复现、命令输出、trace/截图路径作为 O04/O06/审核证据，脱敏后再归档。

## 边界

- 不替代 `flow_verify`/`ui_compare`/真实用户流程/人工验收；属性通过不等于业务验收。
- 不联网真实业务、不写生产库、不使用真实个人数据；只用本地/合成环境与脱敏数据。
- 工具失败/超时/缺失：保留原始错误与恢复尝试，记 `BLOCKED_TOOL` 或未运行，不判 PASS/FAIL。
- 本文件只说明可选集成；不复制 Bombadil 源码或大段文档。完整手册：https://antithesishq.github.io/bombadil/ 。
