# 项目本地验证 Skill 模板（verify-<app>）

> 由 `$efe-verify` 生成；保存到项目本地 `skills/verify-<app>/SKILL.md`（按平台可放 `.agents/skills/`、`.cursor/skills/` 等，路径以项目约定为准）。**所有占位符必须替换为从仓库实际观察到的命令、端口、选择器与路径；没实际跑过的 skill 只是草稿。** 配套模板：[`verify-features-index.md`](./verify-features-index.md)、[`verify-feature.md`](./verify-feature.md)、[`verification-cli-contract.md`](./verification-cli-contract.md)。

```markdown
---
name: verify-<app>
description: "<应用名> 的验证入口：启动、doctor、像用户一样驱动、取证、清理；用于 <Web/CLI/桌面/API/小程序> 的 <主要表面> 行为验证、截图/布局/流程取证与回归。"
---

# Verify <app>

<一句话说明这个应用是什么、用户如何接触、本 skill 负责哪个主要表面与哪些不负责的表面。>

## Launch

- 启动命令：`<从仓库文档/脚本观察到的精确命令>`
- 前置：`<依赖版本 / 环境变量（只写名称）/ 迁移 / 种子数据 / 登录>`
- 就绪判定：`<日志行 / 提示符 / 可操作状态；不要只写端口通或健康检查 200>`
- 从空数据目录到可用态：`<步骤>`
- Teardown：`<如何停止本次启动的进程；只杀自己启动的，不按进程名 kill>`
- 多实例/隔离：`<端口、数据目录、浏览器 profile 如何隔离；不能并行时明确拒绝双驱动共享实例>`

## Doctor

只读检查“这个实例值得驱动吗”：

```bash
<一条只读命令：进程/端口归属/版本与构建新鲜度/登录态检查>
```

- 期望输出/退出码：`<...>`
- 异常时：`<重启/清理步骤；先 doctor 再驱动；失败驱动后重新 doctor>`

## Drive

- 驱动方式：`<已有 harness（Playwright/API/PTY/CDP）或项目脚本；命令示例>`
- 稳定选择器/句柄：`<ARIA label / data-* / 路由 / 提示符；类选择器仅作回退>`
- 等待策略：`<等待可观察终态（如 wait-settle），禁止固定 sleep>`
- 同页动作串行；并发限制：`<...>`

## Evidence

- 证据目录：`<verification/<lane>/<slice>/evidence/ 或项目约定；清理后证据必须仍存在>`
- 人类可读报告：`python3 tools/efe_report.py --root <项目根> --out efe-output/human-report.html`；截图内嵌渲染（data URI）、图注、状态分列，缺失写明“缺失 / 未采集”；禁止只给路径。
- 证明标准：走真实用户路径；同一证据包含触发 + 稳定终态；验证副作用（DOM/数据/文件/网络/回读/刷新往返），不只像素。
- 截图/脱敏要求：`<只使用合成数据；敏感列模糊；不写凭据/个人信息/私有地址>`
- 失败时：保留原始错误、命令、head、时间戳、已尝试恢复步骤；工具失败记 `BLOCKED_TOOL`，不判 PASS/FAIL。

## Cleanup

- 只清理本次创建的实例与临时状态：`<命令>`
- 不删除证据；清理后确认证据路径仍存在。
- 失败迭代也执行 cleanup，不留下孤儿进程/端口。

## Helpers

| 脚本/命令 | 作用 | 调用方式（正文可见） |
| --- | --- | --- |
| `<path>` | `<...>` | `<...>` |

## Feature map

行为地图在 [`features/README.md`](features/README.md)：每个功能一个文件，固定四问（存在什么 / 用户如何到达 / 如何驱动 / 哪里容易骗人）；全量回归按 README 的 sweep 顺序从上到下走。`feature-map.tsv` 保留 `feature_id`、证据与用例映射。

## 边界

- 不伪造 PASS；失败、未测、未取证、模拟、`BLOCKED_TOOL` 分列。
- 不修改产品代码来让验证变绿；产品回归只报告。
- 只使用合成/测试数据；不联网真实业务、不写生产库；不执行未知外部脚本、不全局安装工具。
- 证据对接 `flow_verify`（O04）、`ui_compare`（O03）与 O03–O05 交付输出；不替代人工验收。
```
