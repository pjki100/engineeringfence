---
name: efe-verify
description: "EFE 验证优先：为项目生成并维护项目本地验证 skill（verify-<app>）与行为级 feature map（按功能分文件，固定四问：存在什么 / 用户如何到达 / 如何驱动 / 哪里容易骗人），像用户一样启动、doctor、驱动、取证、清理并端到端证明；支持源码并行核对 + 单实例 live sweep 维护与文档漂移/测试缺口/产品回归分诊；对接 flow_verify（O04）、ui_compare（O03）、O03/O04/O05 交付证据与 efe-testing/efe-delivery/efe-review/efe-rsi。用户要建立项目验证入口、写或维护 feature map、补流程/UI 证据或排查验证 skill 漂移时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“验证 skill/feature map/补流程或 UI 证据/验证漂移/继续做前端并验证”时使用。"
---

# EFE · 项目本地验证 skill 与行为级 feature map（`$efe-verify`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。依据：`docs/03-three-gates.md` §4、`docs/09-delivery-outputs.md`（O03–O05）、`templates/verification-cli-contract.md`、`templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`。

> **定位**：验证优先不是“多写测试”，而是**像真实用户一样驱动正在运行的应用**并留下可复核证据。项目本地验证 skill 是“怎么启动 / 怎么驱动 / 怎么取证 / 怎么清理”的唯一入口；行为级 feature map 是“有哪些功能 / 用户怎么到达 / 怎么驱动 / 哪里容易骗人”的按功能地图。两者由 `$efe-verify` 生成与维护，证据交给 `flow_verify`（O04）、`ui_compare`（O03）与交付审核，不替代人工验收。

## 适用场景 / 不适用

- 适用：项目没有脚本化的真实应用验证入口；要把一次性验证脚本收敛为可复用的项目本地验证 skill；要建/维护行为级 feature map；要为流程验证（O04）、UI 对照（O03）补真实驱动与证据；要审计验证 skill 是否与代码漂移。
- 适用：给 `$efe` 默认流水线、`$efe-testing`、`$efe-delivery`、`$efe-review` 提供项目内“怎么驱动”的稳定入口。
- 不适用：只跑静态 profile 就宣称验收；用内部 setter / 测试专用接口代替用户路径；把模拟、未执行、未取证写成通过；替人类签认布局与业务含义。

## 核心原则（红线）

1. **真实产物为准**：证据来自正在运行的真实应用与用户可见路径；不靠文件 mtime、自述、缓存输出、“能编译/页面能打开”。
2. **先 doctor 再驱动**：doctor 只读判断“这个实例值得驱动吗”（进程、版本/构建新鲜度、端口归属、登录态）；任何异常或失败驱动后先 doctor，必要时重启到已知状态。
3. **清理不删证据**：cleanup 只清实例与临时状态，证据在 skill 指定的位置保留；清理后必须确认证据仍存在。
4. **不伪造 PASS**：失败、未测、未取证、模拟、工具缺失分列；工具失败记 `BLOCKED_TOOL`，不判 PASS/FAIL；未运行不得写成通过。
5. **不改产品代码来让验证变绿**：验证 skill 的修改只动它自己的目录（SKILL.md、features/、它拥有的 harness 脚本）；产品回归只报告，不在文档里掩盖。
6. **脱敏与安全**：只使用合成/测试账号与数据；截图与证据脱敏；不写凭据、真实个人信息、业务标识明文、私有网络地址；不联网真实业务、不写生产库；不执行未知外部脚本、不全局安装工具。
7. **可复跑**：命令、版本、head、端口、选择器、等待条件、证据路径写清楚；等待可观察终态，不用固定 sleep。

## 路径 A：生成项目本地验证 skill（create）

**输入**：项目根、已有启动/测试/脚本说明、可用的浏览器/桌面/CLI 驱动工具与权限。**输出**：项目内 `skills/verify-<app>/SKILL.md`（按平台约定可放 `.agents/skills/`、`.cursor/skills/` 等）、`features/README.md`、`features/<feature>.md`（先 3–5 个）、harness 脚本（如有）、证据目录约定。

### 1. 采访仓库，不采访用户

能从代码与文档观察到的不要问人；只问真正无法观察且必须由人决定的事（凭据、测试账号、外部系统授权）。逐项回答并写入生成的 skill：

| 维度 | 要回答的问题 | 典型来源 |
| --- | --- | --- |
| 表面（Surface） | 用户真正接触什么：Web UI / CLI/TUI / 桌面应用 / API / 移动端/小程序 / 库？多表面时选主表面并注明其余 | 路由、命令、README、package.json / Makefile / pom |
| 启动（Run） | 本地怎么启动？端口、环境变量、种子数据、登录/鉴权、迁移；空数据目录能否到可用态 | 仓库自有 dev 命令优先；健康检查通过 ≠ 初始化完成 |
| 驱动（Drive） | agent 如何程序化交互？优先复用已有 harness（Playwright/Cypress/API 脚本/PTY/CDP），其次通用方案（浏览器 CDP、PTY/tmux、HTTP）；隔离多实例（端口、数据目录、profile） | 现有测试、脚本、调试端口 |
| 观察（Observe） | 能捕获什么证据：截图、终端转录、响应体、日志、退出码、DB/文件状态、剪贴板、网络/RPC 日志 | 现有工具与 profile 规范 |
| 隔离（Isolate） | 两个实例能否并行？不能就写清楚：拒绝双驱动共享实例，避免污染用户会话 | 端口/数据目录/profile 设计 |

若基线本身构建或启动失败：先修复或精确报告；不要在坏基线上生成“教学步骤”。仅为启动而补的无关静态资产/样例配置必须标为验证脚手架并在 cleanup 中移除。

### 2. 生成验证 skill（模板：`templates/verify-skill.md`）

生成的 `SKILL.md` 必须有 YAML frontmatter（`name: verify-<app>` 与说明应用、表面、何时使用的 `description`），并包含以下章节，内容全部来自第 1 步观察，不留占位符：

- **Launch**：启动应用的精确命令、就绪判定（日志行/提示符/可操作状态）、从空数据目录到可用态的步骤（迁移/种子数据/登录）、teardown；短生命周期 CLI 无长驻服务时说明“先构建一次，再每个 drive 独立 PTY/tmux 会话”。
- **Doctor**：一条只读检查，回答“实例是否值得驱动”：进程、版本/构建新鲜度、端口归属、登录态是否有效；异常时先跑它。
- **Drive**：本仓库真实可用的驱动配方与选择器/命令（优先稳定句柄：ARIA label、`data-*`、路由、提示符；坐标/类选择器只作回退）；同页依赖动作串行。
- **Evidence**：证明标准与证据落点（见下文“证据标准”）；写清触发与稳定终态、副作用断言、脱敏要求、失败时保留原始错误。
- **Cleanup**：如何只清理本次创建的实例与临时状态（按进程名 kill 禁止，只杀自己启动的）；清理不删证据；失败迭代也要清理。
- **Helpers**：随 skill 提供的脚本必须可执行且调用方式写在正文；需要读者反向工程的脚本不算 helper。
- **Feature map**：指向 `features/README.md` 与四问约定。

### 3. 播种行为级 feature map（模板：`templates/verify-feature.md`、`templates/verify-features-index.md`）

- 从路由、命令、菜单、文档识别用户可感知功能，先写 3–5 个；`features/README.md` 是索引 + 约定 + **sweep 顺序**（全量回归从上到下走，最后走跨表面旅程）。
- 每个功能一个文件，固定四个 H2：
  1. **存在什么（Sub-features）**：该功能包含哪些子功能/模式/入口/门控变体。
  2. **用户如何到达（How to get to it）**：从用户视角的前置条件、入口、菜单/快捷键/路由/权限；缺前置条件时旅程应报失败并写进 Gotchas，不得弱化旅程让它通过。
  3. **如何驱动（Driving it with <harness>）**：真实驱动命令/步骤与稳定选择器；覆盖该变更可能触及的成功 / 取消 / 错误 / 空 / 持久化路径。
  4. **哪里容易骗人（Gotchas）**：看似工作实则骗人的点（陈旧构建、缓存、登录态串扰、固定 sleep、只验像素不验副作用、dry-run 仍触网、跨源 iframe、原生菜单/系统文件拖放需人工等）。
- 文件过长或某节需要独立前置条件时拆分；新增/修改功能与 UI 变更在同一 PR 更新 feature map，或由维护通道处理。
- 与 `feature-map.tsv` 的关系：markdown feature 文件是“怎么驱动 / 哪里骗人”的详细地图；`feature-map.tsv` 保留 `feature_id` 索引、证据与用例映射，两者同步维护。

### 4. 端到端证明生成的 skill

按生成 skill 自己的说明完整跑一遍：**launch → doctor → 驱动 1 个已映射功能 → 采集证据 → cleanup → 确认证据仍在原位**。失败就修，且每次失败迭代也跑 cleanup（不留下孤儿进程/端口）。清理吃掉了证据、doctor 没先跑、只证明“能打开”都算失败。若只在替代环境（容器/本地栈）证明，列出替代环境额外做的每一步，并标明这些步骤在真实目标上仍未验证。**没实际跑过的验证 skill 只是草稿，不是交付物。**

### 5. 交付维护入口

告诉用户后续用本 skill 的“路径 B：维护”保持 feature map 诚实；维护周期只在用户询问时建议，不擅自定时。

## 路径 B：维护验证 skill（maintain）

**输入**：项目本地验证 skill 目录、feature map、当前 head。**输出**：三选一并明确声明——`clean`（每个功能都有源码核对 + live 驱动覆盖，无可交付修正；不开分支/PR）、`changed`（一个 PR 只含已证明的文档/harness/feature map 修正）、`blocked`（覆盖未完成或已证明修正无法安全提交，写清卡点）。

**编辑范围**：只改验证 skill 自己的目录（SKILL.md、`features/`、它拥有的 harness 脚本）。**不改产品代码**：地图描述的行为应用不再做，要么是文档漂移（改地图），要么是产品回归（报告，不在文档里掩盖）。

1. **定位目标**：找正文含 Launch/Drive 且带 feature map 的项目本地验证 skill；多个候选先问用户；没有就转路径 A，不凭空造目标。
2. **索引卫生**：读 `features/README.md` 并 glob 同目录文件；修复缺失、多余、重复、死链；轻量检查，不生成库存脚本。
3. **源码波（只读并行）**：每个 feature 文件一个只读子代理（Capy 可用 `subagent.create` + `machine: "shared"`，或只读线程/顺序阅读；不可用就串行并如实注明）。每个子代理只从源码解释“这个用户功能怎么工作”，标出可能的文档漂移并给引用，返回一条精简的 live 验证配方；子代理**不驱动应用、不编辑文件**。返回结构：功能摘要 / 源码入口 / 可能漂移或无 / 一条配方。
4. **对账**：每个 feature 文件都有返回摘要；合并重叠配方为尽量少的状态；抽查被引用的漂移，不重复证明 clean 声明；扫近期变更中用户可见但地图缺失的表面（必须有具体源码路径才能判缺失）。
5. **Live pass（必须，即使源码看起来 clean）**：协调者独占全部驱动。按验证 skill 自己的 Launch 模型（服务器/UI 用一个长驻实例串行驱动；短生命周期 CLI 每次 drive 用全新隔离会话）。每个功能至少驱动一次，全程守住三条不变量：
   - **先健康检查**：首次驱动前 doctor；每次新会话 doctor；任何失败驱动后再 doctor；doctor 看不见的失败（进程健康但 UI 卡死）重置到已知状态或重启，不靠祈祷。
   - **证据存活**：到目前为止的证据在每次 cleanup 后仍在原位，实测确认，不假设。
   - **不留残留**：drive 启动的一切在不再有用后清理；失败迭代残留同样清理（共享实例只清残留，不清实例）。
   - doctor 失败若由 skill 漂移造成，属漂移：在编辑范围内修并重试一次（只重启被修影响的），仍失败才判 `blocked`。
   - 无法到达的功能只能标 `verified-unreachable`，且必须给出具体前置条件（登录/权限/OS/外部状态）与尝试过的路由；地图漏写前置条件本身就是漂移。
   - 任何 harness 修复在提交前必须重新 live 驱动证明；最后一次 drive（含复证）之后再做最终 teardown。
6. **分诊**：
   - 用户视角描述错误/缺失 → 文档漂移，改地图。
   - 行为正常但 harness 驱动不了 → harness 缺口，修 harness（遵循 Helpers 规则：可执行 + 正文写明调用）。
   - 应用行为确实坏了 → 产品缺口，记录给用户，**不进这个 PR**。
7. **提交或停止**：`changed` 提交一个 PR 只含已证明修正，提交前重读每个改动文件；`clean` / `blocked` 不开 PR，如实报告覆盖情况与缺口。运行笔记（覆盖功能、不可达前置、确认漂移、结论）放临时位置，不提交。

## 路径 C：证据标准与 EFE 门禁对接

### 证据标准（proof bar）

- 驱动真实运行构建，走用户可见 UI / 已注册快捷键 / 菜单 / 正常后端链路；`eval`/脚本只用于**用户路径之后**检查状态，不能把调用内部 handler 当主要证明。
- 先跑 doctor；陈旧 bundle 上的录屏不是证据。
- 同一条证据（录屏/截图序列/日志）里同时包含**触发**与**稳定终态**；等待可观察终态（`wait-settle` 等），不用固定 sleep。
- 验证副作用，不只像素：DOM/数据属性、剪贴板、网络/RPC 日志、文件内容、DB 回读、刷新/切走再回来的持久化往返。
- 优先 ARIA label、`data-component`、`data-action-id`、`data-*` 等稳定选择器；类选择器只作回退。
- 真实 OS 文件拖放、原生上下文菜单、系统浏览器登录等，除非驱动有一等支持，否则标人工；不得假装自动化覆盖。
- mock 只放在生产边界本就隔离的外部系统处；dry-run/测试模式要实际观察它跳过了什么（文件、网络、git refs），不能只看名字。

### 与现有测试/交付门禁对接

| 对接对象 | 关系 | 命令 / 路径 |
| --- | --- | --- |
| 流程验证 `flow_verify`（O04） | feature 文件的入口、分支与成功/取消/错误/空/持久化路径 → `flow-verification/plan.json` 的流程与步骤；真实驱动结果、证据路径、hash 写入 `results.json`；`flow_verify` 只校验计划/结果/证据/hash 一致，不执行目标代码 | `python3 profiles/flow_verify/check.py --root <项目根> --json` |
| UI 对比 `ui_compare`（O03） | 同页签/同状态/同弹窗真实截图 → `ui-compare/manifest.json`；像素差异、显式阈值、签认区域由 `ui_compare` 校验；布局实测 JSON 与业务流程仍由人工审核 | `python3 profiles/ui_compare/check.py --root <项目根> --json` |
| feature map TSV | `feature-map.tsv` 的 `feature_id` 与 markdown feature 文件互相对应；8 条清单第 7 条覆盖要求可追溯 | `templates/feature-map.tsv`、`templates/verify-feature.md` |
| 测试三件套 | 本 skill 负责真实驱动与取证；`ui_compare`/`flow_verify` 负责证据门禁；`performance`/`api_latency` 负责预算与 API-3S 证据；不互相替代 | `$efe-testing`、`$efe-api-performance` |
| 交付与审核 | 验证结果填入 O03/O04/O05 交付证据与 `delivery-outputs.json`；独立审核按 8 条清单 + 视觉复审；未测/模拟/未取证分列 | `$efe-delivery`、`$efe-review`、`docs/09-delivery-outputs.md` |
| 统一入口 | 正式验收显式开启；选 `ui_compare`/`flow_verify` 后必须通过；仍不替代人工 O03/O04 审核 | `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --json` |

- 工具失败记 `BLOCKED_TOOL`（保留原始错误与恢复尝试），不判 PASS/FAIL；缺测、未取证、模拟与通过分列。
- 项目级验证 CLI 的完整命令契约仍按 `templates/verification-cli-contract.md` 固化；验证 skill 的 harness 是它的前端入口，不替代契约与 eval。
- 验证 skill 变更本身建议按 `templates/skill-eval-rubric.md` 做 eval（正例 + 故意失败样例）；未通过 eval 只能作为人工审核辅助。

## 正例 / 反例与验收

**正例**：
- 生成的 `verify-shop` 有 Launch/Doctor/Drive/Evidence/Cleanup，`features/checkout.md` 四问齐全；已实跑“加购→结算成功→刷新后订单仍在”，证据保留；`flow_verify` 计划/结果/证据 hash 一致，`ui_compare` 同状态截图通过，人工仍复核布局。
- 维护时发现地图写“点击导出即下载”，源码显示已改为异步任务：标文档漂移并修正地图；live pass 证明异步完成通知与文件副作用；harness 缺口在同一 PR 修复并复证；产品回归另报不入 PR。

**反例**：
- 只写 SKILL.md 没跑过就交付；只截“页面能打开”；用 `eval` 调内部函数当主证明；cleanup 删掉证据；把未到达标 `verified-unreachable` 却不写前置条件与尝试路由；把产品回归写进文档掩盖；在验证 skill 的 PR 里顺手改产品代码；把模拟/未测写成通过。

**验收清单**：
- [ ] Launch/Doctor/Drive/Evidence/Cleanup/Helpers 齐全且来自仓库观察，无占位符
- [ ] 至少 1 个 feature 端到端实跑并保留证据（清理后仍在）
- [ ] `features/README.md` 索引与文件一致；每个 feature 文件四问齐全，覆盖相关成功/取消/错误/空/持久化路径
- [ ] 维护通道声明 clean/changed/blocked；只改验证 skill 目录；未把产品回归写进文档
- [ ] 与 `flow_verify` / `ui_compare` / `feature-map.tsv` / O03–O05 的映射已写清并实际运行对应检查
- [ ] 失败、缺测、未取证、模拟、`BLOCKED_TOOL` 如实分列；未伪造 PASS

## 人类可读报告

- 验证证据（截图/日志/流程）给人看时用 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`（截图内嵌渲染、图注、状态分列、缺失占位）；`--check-report` 校验；禁止只给路径。约定见 `templates/REPORT-CONVENTIONS.md` 与 `docs/12-human-readable-reports.md`。

## 必须运行脚本与人工审批

- 必须运行：项目验证 skill 自身的 doctor/drive/cleanup；对接的 `python3 profiles/flow_verify/check.py --root <项目根> --json`、`python3 profiles/ui_compare/check.py --root <项目根> --json`、`python3 tools/fence_profiles.py ... --require-acceptance --json`（若项目配置）；验证 skill / CLI 变更按 `templates/skill-eval-rubric.md` 做 eval。
- 人工审批：凭据/TLS、真实账号与外部系统、范围/基线变更、不可逆动作、发布/合并、人类验收签认；独立视觉复审与 8 条清单不能由实现者自审。
- 本 skill 是流程指引，**不能自动强制门禁**；门禁由脚本退出码、CI 与人工审批执行。外部来源与许可见 [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md)。
