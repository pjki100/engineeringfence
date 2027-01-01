# 05 智能体调用与工具

> 围栏不只约束「怎么写代码」，也约束「谁来写、怎么协作、用什么工具取证、怎么通知人」。本文给出通用的智能体调用与工具分层，具体平台能力以你使用的平台文档为准。

## 1. 调用分层

| 类别 | 工具 / 机制 | 用途 | 围栏要求 |
| --- | --- | --- | --- |
| 平台内协作 | crew 线程（Captain → 协调线程 → worker 线程）、subagent | 拆活、并行、独立验证 | 一个变更一个 owner；实现与审核分离；每个 worker 独立 worktree / 分支 |
| 定时 / 事件 | automation（定时 / 事件触发）、incoming webhook（外部唤醒） | 定时巡检、外部事件唤醒、机制评审提醒 | 自动化产出写入台账 / 报告；不得绕过门闸自动合并 |
| 生命周期自动接续 | 激活标记 `efe-output/efe-active.json` + 真实产物阶段检测 + Capy 原生 hooks（`hooks/efe-auto-trigger.js`：`sessionStart`/`userPrompt`/`beforeCompact`）+ 可移植常驻规则（`.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md`/`CLAUDE.md` 标记块） | 用户首次 `$efe` 后，后续请求无需再次输入 `$efe`：按真实状态识别当前阶段并加载对应技能/门禁，区分可逆自动步骤与人工门禁 | hooks 只读固定产物、fail-open、不联网/不执行目标项目代码/不读敏感内容；非 EFE 项目/闲聊不注入；配对设备需批准插件 hooks；规则是软约束，不替代门禁脚本/CI/人工审批；不自动合并、不自动发布、不自动写生产 |
| 人机通道 | 飞书（lark-cli / 通道桥 + watchdog）、应用内消息 | 决策、进度、验收清单、异常上报 | 只传脱敏摘要；不传凭据 / 敏感数据；人类决策留痕 |
| 桌面 / 浏览器执行 | computer use、Ego Lite（浏览器自动化 / 截图 / 断言）、Orca CLI（浏览器 / 桌面）、OpenSkyDrive（开源语音 + 屏幕控制，macOS，实验性） | 真实界面取证、截图对比、回归 | 工具失败记 `BLOCKED_TOOL`，不判 PASS / FAIL；截图脱敏；同一页面依赖动作串行 |
| 代码与数据 | git（main / feature 分支）、数据库（只读 / 受控写 + 审计）、构建工具、检查脚本 | 实现、回读、构建、检查 | 单写端；写后回读；禁止 DDL / 非白名单 DELETE；凭据不进入代码 / 日志 / 报告 |
| 记忆与文档 | 团队 Drive（`AGENTS.md` / `CREW.md` / `skills/` / 门闸文档 / `reference/` / `reports/`）、`feature-map.tsv`、`lessons-ledger.tsv` | 规则、流程、功能地图、台账 | 一个真相源；园丁维护；镜像同步 |
| 模型路由 | 按场景选模型（实现 / 研究 / 视觉 / 非 Web 入口） | 按场景选模型 | 模型路由不改变红线与门闸；敏感数据遵守模型数据边界 |

## 2. 团队角色与线程

```mermaid
flowchart TD
  U[人类] --> C[Captain / 负责人]
  C --> CO[协调线程 COORD]
  CO --> W1[实现 worker A]
  CO --> W2[实现 worker B]
  CO --> W3[实现 worker C]
  CO --> V1[独立验证 / 审核]
  CO --> G[园丁 / 基线维护]
  C --> R[视觉复审]
  V1 --> C
  G --> C
  R --> C
```

- **Captain / 负责人**：定范围、派发、审核、决策、向人类汇报；不代替实现者补证据。
- **协调线程（COORD）**：固定基线、维护公共文件、集成、构建 / 测试、重启服务、通知验证、重新分派。
- **实现 worker**：按 lane / slice 实现、验证、写报告与门控、交接。
- **独立验证 / 审核**：从零复审、核对证据与最新 head、写缺陷单。
- **园丁**：维护 feature map、硬约束、台账、反模式清理、skill eval。
- **视觉复审**：独立视角检查 UI / 截图 / 布局 / 脱敏。

## 3. 派发与并行规则

| 规则 | 说明 |
| --- | --- |
| 一次 2–3 个 worker（默认） | 先关键路径（阻塞下游的合约 / 公共壳 / 核心写集），能合并的尽快合并再派下一批 |
| 并行规模按信任阶梯放量 | Stage 1–2 起步 2–3 个；Stage 3 才可扩到 4–8；Stage 4 / 5 需人类批准，禁止跳级 |
| 串行约束不因并发放宽 | 同一桌面实例 / 桌面锁串行；同一核心记录单写端；同一页面依赖动作串行；同一文件单 owner；公共文件协调者独占；高影响写 / 故障 / 并发 / 删除 / 打印 / 外发用例单独安排 |
| 一个变更一个 owner | 每个功能切片 / 缺陷修复 / 证据补采 / 报告返工只有一个 owner |
| 一个文件同一时刻只有一个写入者 | 跨 lane 需要改对方文件时，向协调者提变更请求；`ownership.tsv` 登记每个路径模式的唯一 owner，`fence_gate.py` 校验改动文件恰好匹配一个 owner 且无多 owner 冲突 |
| 公共文件只有协调者可改 | 依赖清单 / 锁文件 / 路由 / 全局样式 / 公共异常 / 数据源配置 / 根规则文件 / 既有签认文档 / 历史报告与证据 |
| 实现与审核分离 | 实现者不得审核自己的交付；独立审核优先不同模型 / 底座 |
| 一个提交只做一件事 | 提交信息写清 lane / slice / 动作 / 验证结果；不混入无关格式化或他人改动 |
| 集成 head 唯一 | 所有报告 / 门控 / 交接引用最新被测 head；禁止旧 head 文案；先提交被测代码得到被测 head，再提交报告 / 证据并引用被测 head，避免报告引用自身提交 SHA 的循环 |
| 权限在执行端强制 | 分支保护、凭证、DB 角色等执行端限制写入与越权；`ownership.tsv` / 提示词只是声明，不能替代执行端权限（OWASP Complete mediation） |
| 禁止 force push / amend 他人提交 / rebase 已合入提交 / 删除他人分支 | 保护历史与可追溯性 |

- 门禁通过且 `human_approved=true` 后，按 `$efe-swarm` 产出的 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md` 派发（harness-neutral）：以其中的波次/批次/`parallelism.max_active_workers` 为并行上限；**Capy 原生**由 Captain 在用户明确确认且具备 crew/thread 权限时用 `tools.thread.create` 创建 worker、`tools.message.agent` 派发 `worker.brief`；**通用 agent harness**（Cursor / Claude Code / Codex / 其他可并行或可新开会话的 agent 工具）把单个 `swarm-workers/<lane>.md` 交给 fresh agent/会话/任务；**人工/单 agent 串行**按 `dispatch_batches` 与 `workers[].run_order` 同顺序执行并如实标注“串行执行（无并行）”；worker 按 `report_path` 写报告与证据即可回收，不依赖 Capy 工具；排队/失败重试与证据汇总按 `skills/efe-swarm/SKILL.md` 执行；普通环境不得伪造 worker 或结果。
- 执行模式选择：`tools/efe_swarm.py --harness auto|capy|generic|manual`（或环境变量 `EFE_HARNESS`）只影响输出中的推荐/协议，始终同时给出三种模式；能力探测只读取环境变量名提示，不确认权限；非 Capy 环境使用 `swarm-workers/<lane>.md` 与通用 harness/人工串行，无 Capy 权限时绝不声称已创建线程/worker，也不依赖 Capy 专属工具名继续。
- **任务路由与只读探索**：任务型工作流按 `$efe-playbooks` 选择（feature / bug-fix / investigation / refactor / perf / visual parity / multi-phase-plan / opening-a-PR / shipping / overnight / figure-it-out 等），仍受 S0–S8、D1–D15 与人工审批约束；代码理解/架构批判/blast radius 用 `$efe-how`——简单问题单代理，复杂问题拆 2–4 个互不重叠的只读角度并行（Capy 可用只读子代理/线程；无权限时串行并如实标注），综合后再裁决；验证 skill 维护的源码波用只读子代理（`$efe-verify`）；独立对抗审查用 fresh agent/线程且**不看测试**（`$efe-adversarial`）。只读 brief 必须自包含、不改文件、不伪造并行或结果；大输出解析放子代理，主线程留摘要（`docs/10-engineering-principles.md` P14/P21/P22/P23）。

### 3.1 生命周期自动触发与接续（`docs/11-auto-trigger-matrix.md`）

- **核心**：不是只做“`$efe` 后续继续”的单一路由，而是覆盖整个 EFE 生命周期的节点触发矩阵——preflight、技术方案审核/人类确认、worker-plan、swarm 派发、开发、并行汇合、验证 skill/feature map、UI 对比/视觉复审、流程验证、API-3S/性能、O01–O10 交付输出、上游回馈 O10、质量门、独立审核、RSI 学习循环、人类验收。每个节点都有真实产物触发信号、自动可逆动作、必须停下等人工的门禁与应加载技能，详见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md)。
- **激活信号**：`efe-output/efe-active.json`（`kind=efe-activation`、`active=true`；不含凭据/敏感数据；`active=false` 停用）或已有 EFE 产物（`efe-output/`、`fence-profiles.json`、`efe-input.json`、`solution-approval.json`）。无标记/无产物的普通项目与一次性闲聊不注入 EFE 指令。
- **Capy 原生**：`plugin.json` 的 `extensions["ai.capy"].hooks` 指向 `hooks/efe-auto-trigger.js`（静态字面量声明 `sessionStart`/`userPrompt`/`beforeCompact`，仅 import `@capy/plugin-sdk` + 相对模块 + `node:*`，`timeoutSeconds=10`，fail-open，不 block 用户）。`sessionStart`（含压缩后）按真实 `efe-output` 状态注入当前阶段/下一步/技能/人工门禁；`userPrompt` 按自然语言场景追加路由（显式 `$efe`/`$skill` 与闲聊跳过）；`beforeCompact` 保留阶段摘要。只读固定产物、不回显内容/绝对路径/用户输入、不联网、不执行目标项目代码。配对设备升级插件版本后需在 Settings → Devices → Plugin hooks 重新批准；未批准时规则文件回退。
- **非 Capy**：`tools/efe_activate.py --install-rules`（`efe_run.py` 默认调用，`--no-rules` 可跳过）幂等写入带 `<!-- efe-guard:start/end -->` 标记的常驻规则，保留用户内容、不覆盖已有无标记文件；`--status --json` 只读输出当前阶段/下一步/缺失证据/人工门禁。Harness 实际机制与限制见 `docs/11` §4：Capy 读 `.capy/rules` + `AGENTS.md`；Cursor 读 `.cursor/rules/*.mdc`（`alwaysApply: true`）；Claude Code 读 `CLAUDE.md`（已有 `AGENTS.md` 时默认 `@AGENTS.md` 导入）；Codex/通用读 `AGENTS.md`。不写 `.claude/settings.json` hooks；技能需安装；规则是软指引。
- **自动 vs 人工**：可逆离线动作（读取/核对产物、preflight、方案审核/AI 草案、worker-plan、swarm 清单/brief 生成、静态检查、修可逆静态问题、写草稿/证据、更新台账/规则、生成脱敏回馈包）可自动推进；方案确认 `human_approved=true`、创建 worker/并行派发、凭据/TLS/真实外部系统/不可逆动作、合并/发布/生产写入、公开 PR 提交授权、信任升级必须停下等人类确认；不得绕过审批或伪造 PASS/证据/执行结果。
- **缺工具与环境补齐**：preflight 缺必需/按栈需要工具时加载 `$efe-env-setup`，读取 `efe-output/preflight.md/json` 列出缺口/必要性/影响，先向用户说明将安装什么、用什么包管理器/版本管理器及影响范围并取得确认后再安装，安装后重新运行 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；未确认不得静默安装或改全局环境；失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明并继续离线步骤，不伪造 PASS。
- **技能 description 与交叉引用**：17 个 `efe*` 技能 description 均 ≤1024 字符，加入自然语言触发词（继续做前端、修 bug、排查、重构、跑测试、验收、审查、RSI/复盘、环境补齐/缺失工具、提交 PR、小程序、后端接口、性能等）与“已激活项目后续无需再次 `$efe`”说明；各技能正文顶部链接 `docs/11`；`skills/efe/SKILL.md` 含完整矩阵摘要与命令；审核与 RSI 已拆分为 `$efe-review`（审核/验收执行）与 `$efe-rsi`（自循环/学习/信任曲线），环境补齐为 `$efe-env-setup`。


## 4. 集成节奏

每次 worker 交付按固定节奏执行，缺一步不得通知验证：

| 步骤 | 执行者 | 动作 | 通过标准 / 证据 |
| --- | --- | --- | --- |
| 1. 提交 | worker | 先提交被测代码得到被测 head；再提交交接模板、报告、证据与门控产物并引用被测 head | 被测 head SHA、报告提交 SHA、改动文件清单、`QUALITY_GATE_DECISION.json`（`pass=true`） |
| 2. 合入 | 协调者 | cherry-pick 到集成分支；冲突由 owner 配合解决 | 集成 head（被测 head）SHA；`git show --stat` 核对文件所有权 |
| 3. 构建与测试 | 协调者或指定验证者 | 构建 + 单测 + 硬约束检查 HC-01～HC-14（若项目定义）+ `python3 tools/fence_gate.py --root . --decision <path>`；项目声明必跑 profile 时再跑 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --decision <path> --json` | 命令退出码 0；HC 全绿（或显式 N/A 且合同一致）；`fence_gate.py` / `fence_profiles.py` 退出码 0（仅材料/必跑项通过，不等于业务验收）；输出存档；任一红即拒绝合入 |
| 4. 重启服务 | 协调者 | 重启后端 / 前端预览服务（如需要） | 健康检查 200；启动日志无凭据泄露 |
| 5. 通知验证 | 协调者 | 通知独立验证 / 负责人，附被测 head、构建指纹、改动文件、验证范围、已知缺口 | 通知记录；验证方以该 head 为准 |
| 6. 失败处理 | 协调者 | 构建 / 测试 / 硬约束 / 启动失败：不合入或回退集成提交，通知 owner 在原 worktree 修复后重走 | 失败日志 + 回退 SHA |
| 7. 固化与园丁 | 园丁 / 协调者 | 本轮缺陷 / 纠正落检查 / skill / 模板 / feature map；更新台账；复发项优先变脚本 / 检查 | 固化记录 + 更新后的 feature map / 检查 + `lessons-ledger.tsv` 验证证据 |

- 集成后必须更新集成 / 被测 head 记录；所有报告引用最新被测 head。
- 同一时间只允许一个集成操作；集成期间不并行重启服务 / 跑写用例。

## 5. 人机通道

- **飞书 / 应用内消息**：用于决策、进度、验收清单、异常上报；只传脱敏摘要，不传凭据、敏感数据、私有网络地址。
- **通道桥 + watchdog**：双向消息桥接与守护进程，确保消息不丢；桥接脚本与配置由协调者 / 通道 owner 维护。
- **升级到人类**：按 [`docs/03-three-gates.md`](./03-three-gates.md) 第 4.5 节的条件升级，写清已尝试 / 缺什么 / 需要人做什么。
- **人类未回复前**：不推进依赖该决策的不可逆步骤；可并行推进不依赖该决策的可逆工作。

## 6. 桌面 / 浏览器取证工具

> 对应可安装技能：[`skills/efe-tools/SKILL.md`](../skills/efe-tools/SKILL.md)（`$efe-tools`），涵盖本节与第 5、7 节的工具/执行层围栏约束。

| 工具 | 用途 | 注意事项 |
| --- | --- | --- |
| computer use | 桌面截图 / 点击 / 键盘 | 操作前确认窗口与状态；截图脱敏；失败保留原始错误 |
| Ego Lite | 浏览器自动化、截图、断言、视口 / resize 实测 | 同一页面依赖动作串行；`fill()` 成功不等于覆盖键盘事件链；工具失败记 `BLOCKED_TOOL` |
| Orca CLI | 浏览器 / 桌面操作 | 与 Ego 一样保留原始错误与恢复尝试 |
| OpenSkyDrive | 开源语音 + 屏幕控制（macOS，实验性） | 实验性工具，不作为唯一取证路径；失败时回退到其他工具 |

**取证原则**：

- 每个结论可复现：给出 commit SHA、构建 / 测试命令与输出、接口请求 / 响应摘要、数据库回读摘要、截图 / 布局 JSON 路径。
- 证据脱敏：只存脱敏摘要 / 哈希 / 安全引用；不写敏感个人信息、业务标识明文、凭据、私有网络地址。
- 证据可读且路径有效：报告引用的文件真实存在，路径相对仓库或明确绝对路径；截图可打开。
- 证据与判定一致：证据不足判「未取证 / 待补采 / BLOCKED」，不得判一致 / 通过。
- 工具失败与应用失败分开：`ERROR / TIMEOUT / BLOCKED_TOOL` 映射 BLOCKED，不折算通过；有明确断言不符才是 FAIL。
- 完整性：PASS 须满足预期断言集合完整、结果记录唯一、退出成功且无内部失败标记、证据可读取、清理成功；漏结果 / 零断言 / 缺期望不能通过。

## 7. 模型路由

模型路由只决定由谁执行，不改变红线与门闸；换模型不豁免审核与证据要求。

| 场景 | 选型思路 | 注意事项 |
| --- | --- | --- |
| 写代码 / 长程 agentic / 快速问答 | 代码能力强的模型；按任务难度调整推理档位 | 简单任务用低推理档位，难题用高推理档位 |
| 研究 / 核对最新事实 / 省 token 编码 / 非 Web 入口（Slack、Linear、API、CLI、自动化）/ 兜底 | 支持所有入口的模型 | 广告版模型可能只能在 Web / 桌面 App 线程使用；自动化 / API / CLI 回合可能失败 |
| 视觉 / 截图 / 文档 / 表格 / UI 自检 | 原生多模态模型 | 视觉复审使用不同模型 / 底座，避免自我复核 |

**硬限制（以你使用的平台文档为准）**：

- 部分模型只能在特定入口使用；不支持的推理档位会失败而非降级。
- 免费模型可能不提供零数据保留（No ZDR）：不得把凭据、敏感个人数据、客户敏感数据、私有网络地址放进提示词、报告或证据；敏感数据改用付费 ZDR 模型、BYOK 或脱敏摘要。
- 模型路由与入口限制变化较快，重要决策前以平台文档与模型选择器为准。

## 8. 工具与 skill 清单（示例）

| 名称 | 类型 | 用途 |
| --- | --- | --- |
| `AGENTS.md` | 规则 | 负责人自己的常驻规则（只注入负责人） |
| `efe-output/efe-active.json` | 激活标记 | EFE 激活项目标记（`kind=efe-activation`、`active=true/false`；无凭据/敏感数据；`tools/efe_activate.py` 幂等写入） |
| `tools/efe_activate.py` | 激活/阶段检测/规则 | 写激活标记；幂等安装 `.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md`/`CLAUDE.md` 标记块；`--status --json` 只读输出当前阶段/下一步/缺失证据/人工门禁 |
| `hooks/efe-auto-trigger.js` / `hooks/efe-auto-trigger-core.js` | Capy hooks | `sessionStart`/`userPrompt`/`beforeCompact`：按真实 `efe-output` 状态注入阶段/下一步/路由，fail-open、只读固定产物、不联网/不执行目标项目代码 |
| `docs/11-auto-trigger-matrix.md` | 文档 | 12 节点生命周期自动触发矩阵、激活信号、Capy hooks 与非 Capy 常驻规则、限制与验证方式 |
| `templates/efe-guard.md` | 模板 | 常驻规则标记块模板（供手工复制到任意 harness 规则文件；与 `tools/efe_activate.py` 写入内容一致） |
| `CREW.md` | 规则 | 所有 crew 线程共用规则（每回合读） |
| `skills/efe` / `skills/efe-*` | skills | EFE 插件 17 个技能：`$efe` 默认流水线；`$efe-verify`（项目验证 skill + 行为级 feature map）、`$efe-how`（代码理解与架构批判 + blast radius）、`$efe-adversarial`（属性/对抗验证，Bombadil/Hegel 可选）、`$efe-playbooks`（场景 playbooks）、`$efe-swarm`、`$efe-profiles`、`$efe-testing`、`$efe-api-performance`、`$efe-delivery`、`$efe-review`（审核/验收执行：8 条清单 + 视觉复审 + UI 质量清单 + 注释审计）、`$efe-rsi`（RSI 自循环、学习循环、信任曲线与 lessons-ledger 唯一台账）、`$efe-env-setup`（读取 preflight 缺口，先向用户说明并取得确认后安装工具并复检）、`$efe-feedback`、`$efe-pc-parallel`、`$efe-miniapp-parallel`、`$efe-tools`；description 含自然语言触发词与已激活项目自动接续说明（≤1024 字符），正文顶部链接 `docs/11-auto-trigger-matrix.md` |
| `docs/10-engineering-principles.md` | 文档 | 工程原则与“规则 → 由什么强制”对照表（pstack / brainmaxxing / noodle 改写） |
| `skills/verification-review` | skill | 对比报告审核流程 + 8 条清单（可并入项目验证 skill / `$efe-review`） |
| 门闸文档 01–09 | 文档 | 全局约束、代码规范、UI 交互、功能质量、门闸与验收、并行围栏、审核打回、切片清单、信任曲线、自循环 |
| `templates/*` | 模板 | 验收合同、门控报告、门控决策 JSON、O01–O10 交付索引（`delivery-outputs.json` / `delivery-outputs.md`）、决策日志、worker 交接、feature map、skill eval rubric、verification CLI 契约、ownership、fence-profiles、lessons-ledger、项目验证 skill 模板（`verify-skill.md` / `verify-feature.md` / `verify-features-index.md`） |
| `tools/fence_gate.py` | 校验器 | 无依赖 Python 标准库材料门校验（决策/报告/合同/交接/台账/所有权/证据/head/阈值/适用性声明）；只看材料，不执行必跑项；`tests/test_fence_gate.py` 正反例回归 |
| `tools/fence_profiles.py` | 统一入口 | 读取项目显式 `fence-profiles.json`（可选 `profile_roots` 指定各 profile 子目录），只运行工具仓固定白名单 `profiles/{backend,pc,miniapp,performance,api_latency,delivery}/check.py`；可选联动材料门；不执行目标项目脚本；正式验收（`require_acceptance=true` 或 `--require-acceptance`）时 baseline 不算验收，且必须同时选择并通过 `delivery`，选择 `backend` 时还必须同时选择并通过 `api_latency`；预检时 `acceptance_satisfied=false`、未要求的 `*_satisfied=false`，backend 仅代码静态预检并警告“非接口验收”；`tests/test_fence_profiles.py` 集成测试 |
| `profiles/backend/`、`profiles/pc/`、`profiles/miniapp/`、`profiles/performance/`、`profiles/api_latency/`、`profiles/delivery/`、`profiles/ui_compare/`、`profiles/flow_verify/` | profile 模块 | 八个已集成的可信模块（各含 `check.py` / `test_check.py` / `README.md`）；backend 为 RuoYi 风格 Java / 严格 MVC / 单表使用脚手架 MyBatis-Plus 封装、手写与自定义 SQL 在 Mapper XML / 新业务表八字段 / 建表迁移静态检查（禁止注解/Provider/Java 字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；默认强制 tenant_id 与 del_flag；历史表/非 MySQL 方言不强行套新库 DDL 规则但新增业务表不豁免），pc 为 Vue 3 + TypeScript 静态检查（支持 `--baseline` 冻结存量），miniapp 仅 uni-app → mp-weixin（并行模式见其 README），performance 是预算 + 结果、不发流量，api_latency 是 API-3S 后端接口性能硬门（适用性能方案优先/3s 兜底/逐接口授权/中文报告），delivery 是 O01–O10 交付输出清单（非 D16，不改 D1–D15），ui_compare 是 UI 对比像素门禁（O03，不启动浏览器），flow_verify 是流程验证证据门禁（O04，不执行目标项目代码）；多模块项目可用 manifest `profile_roots` 指定各 profile 子目录；`$efe` 默认流水线可用 `tools/efe_run.py` 汇总到 `efe-output/`（不执行目标项目命令、不伪造 pass） |
| `feature-map.tsv` | 数据 | 功能 → 入口 → 证据 |
| `lessons-ledger.tsv` | 数据 | 缺陷 → 根因 → 固化落点 → 状态 |
| 镜像 / 核对脚本 | 脚本 | 门闸镜像到 Drive / 核对一致性 |
| 飞书 CLI / 通道桥 / watchdog | 脚本 | 飞书文档、消息、Drive、事件、双向通道 + 守护 |
| Ego Lite / Orca CLI / computer use / OpenSkyDrive | 工具 | 浏览器 / 桌面取证 |
| incoming webhook + automation | 机制 | 外部唤醒 / 定时巡检 |
