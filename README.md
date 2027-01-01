# 工程围栏（EFE · Engineering Fence）

**一句话**：让 AI agent 在并行开发里默认做对的一套通用工程围栏——硬约束（能让 CI 变红）+ 流程引导（skills）+ 可复核证据（静态/行为/API/性能/UI/流程检查）+ 自循环（缺陷→固化→回馈）。

**适用场景**：多人/多线程/多 agent 的软件开发交付，覆盖 **后端接口（Java/RuoYi/MyBatis-Plus/Mapper XML/DB）、PC 前端（Vue 3 + TS）、小程序（uni-app → mp-weixin）、性能与 API-3S、UI 对比、流程验证、O01–O10 交付输出、审核/信任曲线/RSI 回馈**。不是小程序专用，也不替代真实业务验收。

![工程围栏全景：从切片、开工前 S0–S8、开发与检查、验证、交付质量门、O01–O10、独立审核到人类验收](docs/assets/fence-diagram/01-overview.png)

## 新项目默认脚手架

按 [本地双包说明](scaffold/README.md) 准备 ZIP，在工具仓执行 `python tools/efe_init.py --root ../my-app`。默认将 `ruoyi-tdesign-main.zip` 展开为 `ruoyi-tdesign/`（Java、SQL、`ruoyi-ui/`），将 `unibest.zip` 展开为 `unibest/`，并写入[项目清单](templates/ruoyi-unibest.json)。原包不入库；也可传 `--archives <本地目录>`。初始化只做离线准备，两棵树默认被 Git 隔离，审计敏感配置后才能解除忽略。

开发规范：[PC · Vue 3 / TDesign](docs/standards/pc.md) · [Java 后端](docs/standards/backend.md) · [数据库](docs/standards/database.md) · [微信小程序 · unibest](docs/standards/miniapp.md)。在项目根准备需求或技术方案，再从工具仓运行 `python tools/efe_run.py --root ../my-app`。须通过方案审核并获人类确认才能实施；现有项目不覆盖，`examples/` 不是初始化模板。

## 1. 它解决什么问题

- **agent 说“做完了”但证据不可信**：用验收合同、交付物清单、三路审查和门控 JSON 把“完成”变成可核对证据。
- **并行越多越乱**：用文件所有权、单写端、信任阶梯与并行上限控制规模；PC / 小程序并行各有隔离规范。
- **同一个错误反复出现**：用 `lessons-ledger.tsv` 把纠正固化到代码库结构、CI 硬约束、rules、skills 或模板。
- **软约束靠不住**：优先投资能让 CI 变红的硬约束；skills 是流程指引，**不能自动强制门禁**。

## 2. 安装（Capy 插件 / Agent Skills）

本仓库是标准 Agent Plugins 布局：根 [`plugin.json`](./plugin.json)（`name: "efe"`）+ 根 `skills/<name>/SKILL.md`。**默认调用名是 `$efe`**（Engineering Fence 为全称）。

| 方式 | 操作 |
| --- | --- |
| **Capy 插件（推荐）** | 打开 <https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence>，或在 Settings → MCP & plugins → Add your own → GitHub repository 粘贴仓库 URL；安装后输入 `$efe`。v1.7.0 起插件带原生 hooks（`sessionStart`/`userPrompt`/`beforeCompact`），**配对设备需在 Settings → Devices → Plugin hooks 重新批准**；云机器自动运行 |
| **分支预览（插件开发分支）** | <https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence/tree/feat/capy-plugin> |
| **skills.sh CLI** | `npx skills add pjki100/engineeringfence`（Claude Code / Codex / Cursor / Pi / OpenCode / Antigravity 等） |

> 边界：skills 是流程指引，不能自动强制门禁；真正拦截靠 `tools/fence_gate.py`、`tools/fence_profiles.py`、CI 与人工审批。`skills/workbuddy/` 是第三方技能原文（不在 MIT 范围），不是本插件技能。

### 2.1 按场景快速上手

**安装**：Capy 插件 <https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence>（安装后输入 `$efe`），或 `npx skills add pjki100/engineeringfence`。

| 场景 | 可复制用法 | 边界 / 你要做什么 |
| --- | --- | --- |
| **A. 新系统，只有需求没有技术方案** | `$efe 按 requirements.md / business-flows.md / environment.md 执行：先做 preflight，再起草 technical-solution.draft.md 并做 solution-review；我确认 human_approved 后再生成 worker-plan 并继续开发交付。` | 先出 **AI 草案**（明确标记“需人类审核”）；你审核确认 `human_approved=true` 前不生成 worker-plan、不开始开发。 |
| **B. 已有技术方案** | `$efe 读取 technical-solution.md 做 solution-review 审核；通过且我确认 human_approved 后生成 worker-plan 并继续交付。` | **直接审核、不重写**人类方案；门禁未通过或未确认停在待人工。 |
| **C. 已有项目接入 / 交付前检查** | `$efe 检查当前项目：先做工具 preflight 表格，再跑适用 profiles 与交付检查，列出缺测与待人工。` | 先出 preflight 表格；缺必需/按栈需要工具记 `BLOCKED_TOOL`/降级建议，**不伪造 PASS**；不自动合并/发布。 |
| **D. 把项目经验做 RSI 上游回馈** | 调用 `$efe-feedback`，或 `python3 tools/efe_feedback.py --root <项目根> --json`（输入模板 `templates/feedback-input.json`）。 | 默认停在待人工；自动拒绝私有路径/内部代号/人员/凭据/原始数据；无改动输出 `no_upstream_change`；你确认脱敏并授权 `--authorized-submit --human-confirmed` 才发公开 PR，不自动合并/不改 main。 |
| **E. 方案已确认，自动分工开发/测试/审核** | `$efe-swarm`（或 `python3 tools/efe_swarm.py --root <项目根> --out efe-output [--harness auto\|capy\|generic\|manual] [--json]`） | 仅在 solution-review 通过且 `human_approved=true`、worker-plan 已生成时输出 `swarm-dispatch.md/json` 与每个 worker 的自包含 brief `swarm-workers/<lane>.md`（目标、独占文件范围、禁止修改项、验收命令、必须证据、report_path、依赖波次、停止条件、人工审批边界、并行上限）；测试/审核 worker 独立于实现 worker。**harness-neutral**：Capy 原生需你**再次明确确认创建 worker**且 Captain 有权限，才按波次用 `tools.thread.create` + `tools.message.agent` 派发；非 Capy（Cursor/Claude Code/Codex/其他 harness）把单个 brief 交给 fresh agent/会话/任务，或无并行能力时按 `dispatch_batches`/`run_order` 人工串行并如实标注，不依赖 Capy 工具；缺任一条件停在 `pending_human`/`BLOCKED`、不生成 worker brief；不自动启动外部 CLI/agent、不自动合并/发布/写生产。 |
| **F. 项目验证 skill + 行为级 feature map** | `$efe-verify`（模板 `templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`） | 生成/维护项目本地 `verify-<app>`（Launch/Doctor/Drive/Evidence/Cleanup）与按功能分文件的 feature map（四问：存在什么/用户如何到达/如何驱动/哪里容易骗人）；必须端到端实跑一次并保留证据（清理不删证据）；对接 `flow_verify`（O04）、`ui_compare`（O03）与 O03–O05；不修改产品代码来让验证变绿。 |
| **G. 理解代码 / 架构批判 / 影响半径** | `$efe-how` | 简单问题单代理解释；复杂问题 2–4 个只读角度并行（无权限串行并如实标注）后综合；批判模式先解释再多视角 critic + rubric，按 Act on/Consider/Noted/Dismissed 裁决；blast radius 找出安全所依赖的事实并用真实代码运行证明（未证明写 `unproven`）；只读，不改代码。 |
| **H. 属性/随机探索与对抗审查** | `$efe-adversarial` | 不变量/属性（accept/reject、roundtrip、等价路径、文档语义定值）、风险面枚举、随机/组合 UI 探索、失败 trace 复现/收缩/台账分诊、fresh agent 不看测试的独立对抗审查；Bombadil/Hegel 等为可选工具（缺失记 `BLOCKED_TOOL`/未运行，不设强制依赖）；不得弱化失败或加宽容度 hack。 |
| **I. 按任务类型走 EFE 流程** | `$efe-playbooks` | feature / bug-fix / investigation / refactor / perf / visual parity / multi-phase-plan / opening-a-PR / shipping / overnight / session pickup / pause safely / authoring-a-skill / no-comments / figure-it-out，映射现有门禁、命令与 worker 分工；overnight 只到 verified + CI 绿 + 待人工，不自动合并/发布/夜间自动部署。 |
| **J. 审核与验收把关** | `$efe-review`（`references/ui-quality-checklist.md`） | 8 条审核清单 + 独立视觉复审、UI 对照/布局实测、流程验证审核、功能可用性/风险评估、缺陷单与裁决、UI/交互质量清单、注释与约束审计；不承担 RSI 学习与信任评估。 |
| **K. RSI 自循环与学习** | `$efe-rsi`（`references/learning-loop.md`） | reflect/ruminate/meditate/correct 与 `lessons-ledger.tsv` 唯一台账、信任曲线（Stage 0–5，不自动升权）、O08 RSI 建议/O09 人类优化建议、规则表/工程原则维护；与 `$efe-feedback`（O10 脱敏上游回馈）和 `$efe-delivery` 分工；不执行代码/视觉审核。 |
| **L. 环境补齐（缺工具时）** | `$efe-env-setup` | 读取 `efe-output/preflight.md/json` 列出缺失/不可用/待人工确认工具、必要性与影响；**先向用户说明将安装什么、用什么包管理器/版本管理器、影响范围并取得确认**（明确授权“帮我装好”可视为同意；未确认不得静默安装或改全局环境）；优先官方/受信任包管理器与用户级/项目级安装；覆盖 Node/nvm/corepack/pnpm/yarn、Python/uv/pip、Java/Maven、Docker、浏览器；安装后重跑 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，不伪造 PASS。 |

**需要你确认的四件事**

1. **方案确认**：人类技术方案或 AI 草案须 `human_approved=true`（`solution-approval.json` / `efe-input.json` 或 `--human-approved`）后才生成 worker-plan、进入开发；确认方式见 §3.1 与 `docs/07-how-to-use.md`。
2. **Worker 派发确认**：`swarm-dispatch` 为 `ready` 后，开始派发仍需你**明确确认**（方案已确认 ≠ 已授权开线程）；Capy 原生仅在 Captain 具备 crew/thread 权限且你确认后，按波次/批次用 `tools.thread.create` 创建 worker、用 `tools.message.agent` 派发 brief；非 Capy 使用 `swarm-workers/<lane>.md` 通用 agent harness 或人工串行（如实标注串行），不依赖 Capy 工具；不自动开线程/不消耗额度/不自动启动外部 CLI/agent，不伪造 worker 或执行结果。
3. **缺工具处理**：preflight 发现缺必需/按栈需要工具时，由你决定安装、替代或降级回退；需要补齐时加载 `$efe-env-setup`，先说明将安装什么/包管理器/影响范围并取得你的确认后再安装，安装后重新运行 preflight 与相关 profile 复检；**未确认不得静默安装或改全局环境**；工具缺失不判业务失败，但记 `BLOCKED_TOOL`，不伪造 PASS。
4. **合并/发布审批**：PR 合并、发布、生产写入、凭据/TLS、真实外部对接/设备与信任升级必须由人类审批；swarm 不自动合并/发布/写生产/写库，工具不自动改 main。

**`efe-output/` 主要产物**：`preflight.md/json`、`solution-review.md/json`、按需 `technical-solution.draft.md`、门禁通过后 `worker-plan.md/json`、`swarm-dispatch.md/json`（worker 调度清单；默认不自动开线程）、`swarm-workers/<lane>.md`（就绪后每个 worker 的自包含 brief；`--no-worker-briefs` 可跳过）、`efe-summary.md`、`efe-results.json`、`human-report.html`（人类可读单文件报告）、`profiles/<name>.json`、`delivery-outputs.draft.json`、`QUALITY_GATE_REPORT.draft.md`、`QUALITY_GATE_DECISION.draft.json`（恒 `pass=false`）、`pending-human.md`；O10 回馈在 `efe-output/feedback/`（`feedback.md`、`feedback.json`、可选 patch 与 `pending-human.md`）。通过门禁并生成 `worker-plan.md/json` 后，运行 `$efe-swarm` 生成 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`，按波次/批次与执行模式（Capy 原生 / 通用 harness / 人工串行）派发（见场景 E）；默认只产出调度清单与 brief，不自动创建 worker 线程、不消耗额度、不自动启动外部 CLI/agent。

**人类可读报告（给人看的必须显性、可视）**：机器 JSON（`delivery-outputs.json`、`ui-compare/manifest.json`、`flow-verification/*.json`、`QUALITY_GATE_DECISION.json`）保持不变；给人看的版本由 `python3 tools/efe_report.py --root <项目根>` 生成 `efe-output/human-report.html`——截图 base64 内联 + 图注 + 点击放大、状态徽标分列（通过/失败/阻塞/未测/模拟/不适用/待判定）、缺失截图显示“缺失 / 未采集”占位，不生成坏链接；`python3 tools/efe_report.py --check-report <报告>` 校验没有未内嵌图片或裸路径代替图。约定见 [`templates/REPORT-CONVENTIONS.md`](templates/REPORT-CONVENTIONS.md) 与 [`docs/12-human-readable-reports.md`](docs/12-human-readable-reports.md)。

### 2.2 首次 `$efe` 之后自动接续（生命周期自动触发，无需每轮重新点名）

用户第一次用 `$efe` 开始开发后，后续只说“继续做前端”“修一下这个 bug”“跑测试/验收/审查/提交 PR/重构”等也会自动接续对应技能与门禁；只在**已激活的 EFE 项目**生效，不干扰非 EFE 项目或一次性闲聊。完整生命周期矩阵见 [`docs/11-auto-trigger-matrix.md`](./docs/11-auto-trigger-matrix.md)。

**激活信号**：首次 `$efe`（`tools/efe_run.py`）自动写入 `efe-output/efe-active.json`（轻量、幂等、不含凭据/敏感数据），并复用现有产物检测：`efe-output/`、`fence-profiles.json`、`efe-input.json`、`solution-approval.json`。把标记的 `active` 设为 `false` 可停用 Capy hooks 与 `--status` 检测（非 Capy 规则需同时移除受管规则/标记块，或保留规则内 `active=false` 忽略条款）。

**Capy 原生（插件 hooks）**：`plugin.json` 的 `extensions["ai.capy"].hooks` 指向 `hooks/efe-auto-trigger.js`（静态字面量声明、仅 import `@capy/plugin-sdk` + 相对模块 + `node:*`、`timeoutSeconds=10`、fail-open 不 block 用户）：

- `sessionStart`（含压缩后）：读取 `efe-output/` 等真实产物状态，注入**当前阶段 + 下一步 + 阶段技能 + 人工门禁**（preflight → 方案审核/确认 → worker-plan → swarm 派发 → 开发/并行汇合 → 验证 skill/feature map → UI/流程/API/性能证据 → O01–O10 → 上游回馈 → 质量门 → 独立审核/RSI → 人类验收）。
- `userPrompt`：按自然语言场景追加路由（继续/前端/修 bug/排查/重构/测试/验收/审查/PR/小程序/后端/性能等）；显式 `$efe`/`$skill`、闲聊与未命中场景不重复注入。
- `beforeCompact`：保留阶段/下一步摘要供压缩后继续。
- 只读固定产物（只取枚举/布尔/计数），不联网、不执行目标项目代码、不读凭据/敏感内容、不回显绝对路径或用户输入；输出长度受控。代码变更通过落盘产物（worker 报告、验证 skill/feature map、证据、门禁结果）体现，下一轮 `sessionStart` 自动更新阶段。
- **配对设备升级到 v1.7.0 后需重新批准 hooks**（审批绑定整包摘要）；未批准时 `.capy/rules/efe-guard.md` 与 `AGENTS.md`/`CLAUDE.md` 规则可作为回退。

**非 Capy（可移植常驻规则）**：`tools/efe_activate.py` 幂等安装带 `<!-- efe-guard:start/end -->` 标记的规则（保留用户内容、不覆盖已有无标记文件），默认目标 `all`：

```bash
python3 tools/efe_activate.py --root <项目根> --json                       # 激活标记 + 常驻规则（幂等）
python3 tools/efe_activate.py --root <项目根> --status --json              # 只读：当前阶段 / 下一步 / 缺失证据 / 人工门禁
python3 tools/efe_activate.py --root <项目根> --install-rules --targets capy,cursor,agents,claude --json
```

| Harness | 实际生效机制 | 安装文件 | 限制 / 人工步骤 |
| --- | --- | --- | --- |
| Capy | 原生 hooks；规则回退读 `AGENTS.md`（fallback `CLAUDE.md`）、`.capy/rules/*.md`、`.cursor/rules/*.mdc`（`alwaysApply: true`） | `.capy/rules/efe-guard.md`、`AGENTS.md`/`CLAUDE.md` | hooks 需插件安装/设备批准；规则是软指引 |
| Cursor | `.cursor/rules/efe-guard.mdc`（`alwaysApply: true`）；部分版本也读 `AGENTS.md` | `.cursor/rules/efe-guard.mdc`、`AGENTS.md` | 需通过 `npx skills add pjki100/engineeringfence` 或技能目录安装 EFE 技能 |
| Claude Code | `CLAUDE.md` 标记块；已有 `AGENTS.md` 时默认创建 `@AGENTS.md` 导入（单真相源） | `CLAUDE.md`（+ `AGENTS.md`） | 不写 `.claude/settings.json` hooks；需安装技能 |
| Codex / 通用 | 根 `AGENTS.md` 标记块 | `AGENTS.md` | 需安装技能；规则不强制门禁 |
| 手动/其他 | 复制 [`templates/efe-guard.md`](./templates/efe-guard.md) 标记块 | 任意常驻规则文件 | 手工维护；不夸大为自动 hook |

**自动可做 vs 必须停下等人类**：可逆、离线、可复核的动作（读取/核对产物、preflight、方案审核/AI 草案、worker-plan、swarm 清单/brief 生成、静态检查、修可逆静态问题、写草稿/证据、更新台账/规则、生成脱敏回馈包）可直接推进；**方案确认 `human_approved=true`、创建 worker/并行派发、凭据/TLS/真实外部系统/不可逆动作、合并/发布/生产写入、公开 PR 提交授权、信任升级**必须停下等人类确认；不伪造 PASS/证据，不自动合并、不自动发布、不自动写生产。技能 description 已加入自然语言触发词与“已激活项目无需再次 `$efe`”说明（17 个技能，全部 ≤1024 字符）；非 Capy 的实际自动能力取决于 harness 是否读取规则文件并加载已安装技能，不夸大。


## 3. 3 分钟上手

### 3.1 一键默认用法：`$efe`

调用 `$efe` 即进入**默认全自动流水线**，无需额外参数；用户只需准备需求/业务流程/环境（可选提供人类技术方案），worker 分工调度方案由 `$efe` 自动生成：

0. **工具前置检查（preflight）**：先运行 `tools/efe_preflight.py`，输出 `efe-output/preflight.md`（Markdown 表格）与 `preflight.json`：逐项列出工具/类别/必要性/检测方式/状态/版本/说明/缺失时影响/安装或替代建议。在 `efe-summary.md` 与控制台提醒缺失工具；必需或按栈需要工具缺失时明确 `BLOCKED_TOOL`/降级说明与回退建议（**工具缺失不是业务失败，不伪造 PASS**），继续可执行的离线步骤。
1. **技术方案审核 / 自动草案（solution-review 门禁）**：已有 `technical-solution.md` / `solution/` / `efe-input.json` 指定方案则直接审核、**不重写人类方案**；只有需求/业务流程/环境（`requirements.md`、`business-flows.md`、`environment.md`、`efe-input.json`）时自动起草 `efe-output/technical-solution.draft.md`（明确标记“AI 草案，需人类审核”，含范围/非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境要求、迁移/回滚、人工审批点、待确认问题），不得当已批准。输出 `solution-review.md/json`（通过/不通过/待补）；**缺方案、方案不完整、与现有代码/约束冲突、未通过门禁或未 `human_approved` 确认时停在 `BLOCKED`/待人工，不生成 worker-plan、不开始开发**。
2. **自动生成多 worker 分工调度方案**：门禁通过并人工确认后运行 `tools/efe_plan.py`，自动产出 `efe-output/worker-plan.md` + `worker-plan.json`：按实际栈裁剪 lane/worker 角色（backend、pc、miniapp、performance/API、测试验证、集成、独立审核）、负责范围与文件所有权（一个文件一个 owner、实现与审核分离）、依赖与可并行波次、分支/worktree 建议、必须运行的 gate/profile/证据、汇合交叉回归 owner、人工审批点、风险与未确定项、建议并行上限。默认不自动批量开线程/不消耗额度；Capy 原生仅在具备 crew/thread 权限且用户明确确认后才可按方案创建 worker；非 Capy 使用 brief 文件与通用 harness/人工串行。门禁通过并生成 worker-plan 后，可运行 `tools/efe_swarm.py`（`$efe-swarm`）产出 `efe-output/swarm-dispatch.md/json` 与 `efe-output/swarm-workers/<lane>.md`：每个 worker 的 brief、独占文件范围、禁止修改项、验收命令、报告路径、依赖/波次、停止条件、人工审批边界、并行上限；`--harness auto|capy|generic|manual` 选择协议，`--no-worker-briefs` 跳过写出 brief；缺门禁/人工确认/worker-plan 时停在 `pending_human`/`BLOCKED`，不生成 worker brief。
3. 识别项目根/技术栈与适用 profiles → 生成或校验 `fence-profiles.json` → 运行可用的静态/行为/API-3S/performance/UI 对比/流程验证检查 → 生成 O01–O10 交付输出草稿与证据索引 → 在授权范围内运行项目已有测试命令 → 汇总最终输出物到 `efe-output/` → 对可逆静态问题自动修复并重跑；遇失败/缺测/缺证/缺方案/未人工确认/凭据/真实外部系统/不可逆或合并发布则停在 `BLOCKED` 并写明原因。

确定性部分可用辅助脚本执行（只运行工具仓可信脚本，**不执行目标项目命令**）：

```bash
python3 tools/efe_activate.py --root <项目根> [--status] [--install-rules] [--no-rules] [--targets all|capy,cursor,agents,claude] [--json]
python3 tools/efe_preflight.py --root <项目根> --out efe-output [--stack backend,pc] [--json]
python3 tools/efe_solution_review.py --root <项目根> --out efe-output [--solution technical-solution.md] [--human-approved --approved-by <确认人>] [--json]
python3 tools/efe_plan.py --root <项目根> --out efe-output [--json]
python3 tools/efe_swarm.py --root <项目根> --out efe-output [--harness auto|capy|generic|manual] [--no-worker-briefs] [--json]
python3 tools/efe_run.py --root <项目根> --out efe-output [--human-approved --approved-by <确认人>] [--require-acceptance] [--json]
```

输出（默认 `efe-output/`）：

```text
efe-output/
├── efe-active.json                       # 激活标记（后续自动接续/阶段检测；无凭据/敏感数据）
├── preflight.md / preflight.json         # 工具前置检查表（可用/不可用/未检测到/可选或平台限制/需平台确认）
├── solution-review.md / solution-review.json  # 技术方案审核门禁结论（通过/不通过/待补）
├── technical-solution.draft.md           # 仅在无人类方案且有需求输入时生成（AI 草案，需人类审核）
├── worker-plan.md / worker-plan.json     # 仅在门禁通过且 human_approved=true 后生成（多 worker 分工调度）
├── swarm-dispatch.md / swarm-dispatch.json  # 门禁通过且 worker-plan 就绪后生成（worker brief/所有权/验收命令/波次/并行上限；harness-neutral 派发协议；不自动开线程）
├── swarm-workers/<lane>.md         # 每个 worker 的自包含 brief（非 Capy 通用 harness/人工串行派发与回收；--no-worker-briefs 可跳过）
├── efe-summary.md                  # 中文汇总：结论 / 工具检查 / 技术方案 / worker 计划 / profile 表 / 阻塞 / 待人工 / 下一步
├── efe-results.json                # 机器可读结果（pipeline_status / preflight / solution_review / worker_plan / selected / profiles / blocked / pending_human）
├── fence-profiles.json             # 仅在项目无 manifest 时自动生成，需复核
├── profiles/<name>.json            # 各 profile 原始输出
├── delivery-outputs.draft.json     # O01–O10 草稿（全部 not_run，不填 pass）
├── QUALITY_GATE_REPORT.draft.md    # 质量门报告草稿（需补 D1–D15/三路审查）
├── QUALITY_GATE_DECISION.draft.json# 草稿恒为 pass=false
└── pending-human.md                # 未完成 / 待人工清单（含缺失工具、方案确认、worker 调度待补输入）
```

**边界**：自动完成 ≠ 自动审批。`$efe` / `efe_run.py` 不得伪造 pass、不得自动合并/发布/改生产/写库/绕过人类签认；最终输出必须分列已通过、失败、未测、模拟、待人工。`quality-gate` 草稿恒为 `pass=false`，`production_acceptance` 固定 `not_determined`。AI 草案不得当已批准；未通过 solution-review 门禁或未 `human_approved` 不生成 worker-plan、不开始实现；工具缺失记 `BLOCKED_TOOL`/降级，不是业务失败；worker-plan 默认不自动开线程/不消耗额度；swarm 调度默认只产出 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`，不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度；Capy 原生创建 worker 需用户明确确认与 Captain 权限，非 Capy 使用通用 agent harness 或人工串行（如实标注串行、不依赖 Capy 工具、无 Capy 权限绝不声称已创建线程/worker）；一个文件一个 owner、实现与测试/审核分离、测试 worker 独立于实现 worker，不自动合并/发布/写生产。

输入与人工确认文件（可选）：

- `efe-input.json`（项目根，或 `--input` 指定）：`requirements` / `business_flows` / `environment`（相对路径或内联文本）、`technical_solution`（人类方案路径）、`human_approved` / `approved_by` / `approved_at` / `solution_sha256`、`trust_stage`、`parallelism_cap`。
- `solution-approval.json`（项目根或 `efe-output/`，或 `--approval` 指定）：`{"human_approved": true, "approved_by": "<确认人>", "solution_sha256": "<方案/草案 SHA-256>"}`；带 `solution_sha256` 可防止确认过期，哈希不一致时需重新审核确认。

### 3.2 手动五步

1. **选 profile**：按项目技术栈选择 `fence-profiles.json` 中的 profile（见下表）。
2. **写 manifest**：在项目根写 `fence-profiles.json`（模板 [`templates/fence-profiles.json`](./templates/fence-profiles.json)），显式声明 `profiles` 与可选 `profile_roots`、`require_acceptance`、`decision`、`expected_head`。
3. **跑检查**：

   ```bash
   # 只看材料（决策/报告/合同/交接/台账/所有权/证据/head）
   python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <sha> --json

   # 统一入口：预检（acceptance_satisfied=false）
   python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --json

   # 正式验收：显式 --require-acceptance（必跑 profiles + 材料门）
   python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance \
     --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <sha> --json
   ```

4. **交 O01–O10**：按 [`docs/09-delivery-outputs.md`](./docs/09-delivery-outputs.md) 准备 `delivery-outputs.json`、真实证据与索引；正式验收必须选择并通过 `delivery`，选择 `backend` 时还必须选择并通过 `api_latency`。
5. **人工审核**：负责人按 8 条清单 + 独立视觉复审，零缺陷才提交人类验收；合并/发布/凭据/全局变量/真实外部对接/不可逆动作需人类审批。

退出码：`0` pass（仅表示材料/所跑检查通过，可进入人工审核）；`1` fail；`2` error/配置/路径/缺包；`3` not_applicable（**不是通过**）。

### 3.3 上游回馈：`$efe-feedback`（O10）

把本项目发现的通用围栏改进脱敏回馈公开仓 `pjki100/engineeringfence`：

```bash
# 生成脱敏回馈包并停在待人工（默认；不调用 gh、不 push、不开 PR、不合并、不改 main）
python3 tools/efe_feedback.py --root <项目根> --json
```

- **输入**：项目根 `feedback-input.json`（模板 [`templates/feedback-input.json`](./templates/feedback-input.json)）或 `lessons-ledger.tsv`；字段覆盖发现、根因、最小复现/回归用例、通用规则/模板/检查器改动、复验结果与可选 `patch_path`/`change_files`。
- **输出**（`efe-output/feedback/`）：`feedback.md`、`feedback.json`（含可直接填入 O10 `details.patch` 的 `o10_patch`）、`minimal-repro.md`、`regression-case.md`、`patch-summary.md`、可选 `patch.diff`、`pr-body.md`、`pending-human.md`。
- **脱敏/越界检查**：拒绝私有/绝对路径与路径穿越、内网地址、内部编号/代号、真实项目/客户/人员数据、凭据、原始业务数据、越界 patch 路径、二进制/无效 patch；无法确认脱敏时只写 `rejected.json`，不生成可提交内容。
- **无改动可回馈**：`no_upstream_change=true` + `rationale` → `status=no_upstream_change`（退出码 `3`），不伪造 patch/PR。
- **授权提交**：默认停在待人工；只有人类复核并显式传入 `--authorized-submit --human-confirmed`，才调用已登录 `gh` 向 `pjki100/engineeringfence` 发公开 PR；无主仓写权限走 fork；失败保留本地 patch 并标待提交；PR 已提记 `open`（已提≠已合并），不自动合并/不改 main；可先 `--dry-run` 演练。详见 [`docs/09-delivery-outputs.md`](./docs/09-delivery-outputs.md) §4.3 与 [`$efe-feedback`](./skills/efe-feedback/SKILL.md)。

## 4. 工程围栏图示

### 4.1 精简流程

```mermaid
flowchart LR
  S[切片与验收合同] --> P[开工前 S0–S8 快照]
  P --> D[开发 + 静态检查<br/>backend/pc/miniapp]
  D --> T[测试三件套<br/>ui_compare / flow_verify / performance+api_latency]
  T --> G[交付前 D1–D15 + 质量门<br/>报告 / 决策 JSON]
  G --> O[O01–O10 交付输出<br/>delivery 核对]
  O --> R[独立审核<br/>8 条清单 + 视觉复审]
  R -->|有缺陷| D
  R -->|零缺陷| H[人类验收 → 合并/发布]
```

### 4.2 六个页签图示（与交互图同版本）

交互版：[`fence-diagram.html`](./fence-diagram.html)（6 个页签：围栏全景 / 多端与并行 / 交付产物 / 信任与自循环 / 约束分层 / 工具与取证；支持 `#页签名` 深链；下方截图与交互图同版本）。

![多端与并行：八项正式 profile、PC 并行与小程序并行专题](docs/assets/fence-diagram/02-multi-end-parallel.png)

*图 2 · 多端与并行：八项 profile 随包；PC 与小程序并行隔离、汇合交叉回归。*

![交付产物：O01–O10 交付输出与机器核对](docs/assets/fence-diagram/03-delivery-outputs.png)

*图 3 · 交付产物：O01–O10 清单、delivery 机器核对与 CI/插件状态（材料校验 ≠ 真实验收）。*

![信任与自循环：信任曲线、阶梯升级与自循环四环](docs/assets/fence-diagram/04-trust-self-loop.png)

*图 4 · 信任与自循环：信任来自可复核结果；升级需人类确认，禁止跳级。*

![约束分层：优先投资能让 CI 变红的硬约束](docs/assets/fence-diagram/05-constraint-layers.png)

*图 5 · 约束分层：①代码库结构 / ②静态分析 > ③rules / ④skills / ⑤style guide。*

![工具与取证：人机通道、执行工具与 BLOCKED_TOOL 规则](docs/assets/fence-diagram/06-tools-evidence.png)

*图 6 · 工具与取证：computer use / Ego / Orca / OpenSkyDrive / automation / 飞书 / 模型路由；工具失败记 `BLOCKED_TOOL`。*

## 5. 工程节点工具清单

| 阶段 / 节点 | 工具 / 脚本命令 | 输出 / 退出码 | 人工审批 / 限制 |
| --- | --- | --- | --- |
| 开工前 S0–S8 | 读文档、贴快照、写验收合同；`templates/acceptance-contract.md` | 开工快照 + 合同 | 无合同不开工；范围/基线变更需人类确认 |
| backend 静态检查 | `python3 profiles/backend/check.py --root <根> --json` | `0/1/2/3`；findings 是待核查线索 | 严格 MVC；手写/自定义 SQL 只在 Mapper XML，单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery）；禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；新业务表八字段（含 `del_flag`/`tenant_id NOT NULL`）；不连接数据库/不执行 SQL；不替代接口与人工验收 |
| pc 静态检查 | `python3 profiles/pc/check.py --root <根> --json`（可 `--baseline`） | `0/1/2/3`；14 条硬规则 | 静态预检 ≠ 完整验收；baseline 不掩盖新增违规；并行见 `profiles/pc/README.md` §2.3 |
| miniapp 静态检查 | `python3 profiles/miniapp/check.py --root <根> --json [--dist <产物>]` | `0/1/2/3`；仅 uni-app→mp-weixin | 不传 `--dist` 时开发目录估算≠真实包体；不替代真机/开发者工具 |
| performance | `python3 profiles/performance/check.py --root <根> --json` | `0/1/2/3`；`baseline_established` 不是验收 | 只读预算/样本/结果，不发流量；正式验收只接受 `pass/pass` |
| api_latency（API-3S） | `python3 profiles/api_latency/check.py --root <根> --json` | `0/1/2/3`；逐接口中文报告 | 方案优先 > 人类逐接口授权 > 单次 ≤3000ms 兜底；不发请求；单次超限不可被均值/重跑抵消 |
| delivery（O01–O10） | `python3 profiles/delivery/check.py --root <交付目录> --json` | `0/1/2/3`；核对索引/状态/证据/审核 | 材料校验 ≠ 真实验收；正式验收必选；O10 已提 PR≠已合并 |
| ui_compare（UI 对比 / O03） | `python3 profiles/ui_compare/check.py --root <根> --json` | `0/1/2`；真实 PNG 逐像素差异 + 显式阈值 + 签认区域 | 不启动浏览器/不生成截图；图片一致 ≠ 业务流程通过；截图由 Ego/computer use 采集 |
| flow_verify（流程验证 / O04） | `python3 profiles/flow_verify/check.py --root <根> --json` | `0/1/2`；校验计划/结果/证据/hash；失败缺测模拟分列 | 不执行目标项目代码；真实流程由 Ego/Playwright/computer use/API 脚本执行；人工审核业务含义 |
| 材料门 | `python3 tools/fence_gate.py --root . --decision <JSON> --expected-head <sha> --json` | `0/1/2/3`；`business_acceptance=not_determined` | 只看材料；退出 0 不等于验收/合并批准 |
| 统一入口 | `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json [--require-acceptance] --json` | `0/1/2/3`；固定白名单 8 profiles | 工具仓与目标根必须分离；不执行目标项目命令 |
| 工具前置检查（preflight） | `python3 tools/efe_preflight.py --root <根> --out efe-output [--stack backend,pc] [--json]` | `preflight.md/json` 表格；退出码 `0` ready/degraded、`1` blocked（工具能力阻塞，非业务失败）、`2` 参数错误 | 离线只读；不执行目标项目代码、不联网、不安装、不打印凭据；缺失必需/按栈需要工具提醒并建议回退；computer use/automation 标需平台/人工确认；OpenSkyDrive 标 macOS 实验性，不编造可用 |
| 技术方案审核 / AI 草案 | `python3 tools/efe_solution_review.py --root <根> --out efe-output [--human-approved --approved-by <确认人>] [--json]` | `solution-review.md/json`；按需 `technical-solution.draft.md`；退出码 `0` 通过且 human_approved、`1` 待补/不通过、`2` 参数错误 | 不重写人类方案；只有需求时自动起草“AI 草案，需人类审核”；缺方案/不完整/冲突/未确认停在待人工，不生成 worker-plan、不开始开发；不替代人类技术决策 |
| worker 分工调度 | `python3 tools/efe_plan.py --root <根> --out efe-output [--json]` | `worker-plan.md/json`（lanes/所有权/波次/证据/审批/风险/并行上限）；退出码 `0` 已生成、`2` 参数错误 | 自动生成，用户无需手写；不执行目标代码；一个文件一个 owner、实现与审核分离；默认不自动创建线程/不消耗额度，需权限+用户确认 |
| `/swarm` 自动分工调度 | `python3 tools/efe_swarm.py --root <根> --out efe-output [--harness auto\|capy\|generic\|manual] [--no-worker-briefs] [--json]` | `swarm-dispatch.md/json` + `swarm-workers/<lane>.md`（worker brief、独占文件、禁止修改项、验收命令、报告路径、波次/批次/顺序、停止条件、人工审批边界、并行上限、harness-neutral 派发协议与非 Capy 运行手册）；退出码 `0` ready、`1` pending_human/blocked（仍写清单但无 worker brief/不写 brief 文件）、`2` 参数错误 | 仅 solution-review 通过且 `human_approved=true`、worker-plan 已生成/结构合法时 ready；缺任一停在 pending_human/BLOCKED，不自动生成/批准方案；离线只读、不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度；Capy 原生需用户确认+权限才用 `tools.thread.create`/`tools.message.agent`；非 Capy 通用 harness/人工串行不依赖 Capy 工具、如实标注串行、无权限绝不声称已创建 worker；实现与测试/审核分离；不自动合并/发布/写生产 |
| `$efe` 默认流水线 | `python3 tools/efe_run.py --root <项目根> --out efe-output [--human-approved --approved-by <确认人>] [--require-acceptance]` | `efe-output/` 汇总/结果/草稿；退出码同统一入口；技术方案门禁未通过/未确认时退出 `1`（空项目无 profile 时仍为 `3`） | 只跑可信工具脚本；不执行项目命令；preflight → solution-review →（通过且人工确认后）worker-plan → profiles；草稿恒 `pass=false`；不自动审批/合并；工具缺失不伪造 PASS |
| 上游回馈（O10） | `python3 tools/efe_feedback.py --root <项目根> --json`（提交需 `--authorized-submit --human-confirmed`；可 `--dry-run`） | `efe-output/feedback/feedback.md`、`feedback.json`、可选 patch/待人工；退出码 `0/1/2/3` | 默认不 push/开 PR/合并/改 main；自动扫描后仍需人工复核；无权限走 fork；待提交不得写成已提交 |
| 项目验证 skill + feature map | `$efe-verify`；模板 `templates/verify-skill.md`、`verify-feature.md`、`verify-features-index.md` | `verify-<app>/SKILL.md`（Launch/Doctor/Drive/Evidence/Cleanup）、`features/README.md` + `features/*.md`、证据路径 | 必须端到端实跑一次并确认清理后证据仍在；不改产品代码；只读/合成数据；对接 `flow_verify`（O04）/`ui_compare`（O03）；不替代人工验收 |
| 代码理解与架构批判 | `$efe-how`；`skills/efe-how/references/{critique-rubric,prompts}.md` | 解释（Overview/Key Concepts/How It Works/Where Things Live/Gotchas）、批判裁决（Act on/Consider/Noted/Dismissed）、blast radius（安全事实 + 运行证明或 `unproven`） | 只读；简单单代理/复杂 2–4 只读角度并行（无权限串行并注明）；每条结论带真实 file:line；不编造 caller/API |
| 对抗与属性验证（可选工具） | `$efe-adversarial`；`references/{pbt-review-checklist,bombadil-optional}.md` | 风险面覆盖清单、属性测试/探索结果、trace/复现/收缩证据、独立对抗审查报告 | Bombadil/Hegel 可选、不随附二进制、不全局安装；缺失记 `BLOCKED_TOOL`/未运行；不弱化失败属性、不加宽容度 hack；不替代真实驱动与人工验收 |
| 场景 playbooks | `$efe-playbooks`；`references/playbooks.md` | 任务型步骤与验收/反例；决策日志、基线→对比、失败→通过、等价性证明等证据 | 映射现有门禁/命令/worker 分工；**不自动合并、不自动发布、不夜间自动部署**；人工审批不可绕过 |
| 审核与验收把关 | `$efe-review`（`references/ui-quality-checklist.md`）；`docs/03-three-gates.md` §4 | 8 条清单/独立视觉复审、UI 对照/布局实测、流程/可用性/风险审核、缺陷单与裁决、UI 质量清单、注释与约束审计 | 不承担 RSI 学习与信任评估；不替代人类验收、像素门禁与签认；独立审核者从零审核 |
| RSI 自循环与学习 | `$efe-rsi`（`references/learning-loop.md`）；`docs/02-trust-curve.md`、`docs/04-self-loop.md`、`docs/10-engineering-principles.md` | 信任曲线（Stage 0–5，不自动升权）、reflect/ruminate/meditate/correct、`lessons-ledger.tsv` 唯一台账、O08/O09 建议、规则表/原则维护 | 不执行代码/视觉审核；不另起台账；信任升级/公开 PR/合并发布需人类审批；与 `$efe-feedback`/`$efe-delivery` 分工 |
| 环境补齐 | `$efe-env-setup` | preflight 缺口表、用户确认记录、安装命令/版本证据、复检前后 preflight/profile 输出、剩余 `BLOCKED_TOOL`/降级说明 | **安装前必须向用户说明将安装什么/包管理器/影响范围并取得确认**（明确“帮我装好”可视为同意）；未确认不得静默安装或改全局环境；不打印凭据、不执行目标项目未知脚本、不盲目装可选工具；失败不伪造 PASS |
| 浏览器/桌面取证 | Ego Lite、computer use、Orca CLI、OpenSkyDrive（macOS 实验性） | 截图/断言/布局 JSON/日志 | 工具失败记 `BLOCKED_TOOL`；截图脱敏；同页动作串行；Ego 仅浏览器工具，Space ≠ 登录隔离 |
| 自动化与人机通道 | automation / incoming webhook / 飞书 / 应用内消息 / 模型路由 | 巡检记录、脱敏摘要、决策留痕 | 不得绕过门闸自动合并；只传脱敏摘要；模型路由不改变红线 |
| CI | `.github/workflows/fence-ci.yml` | 统一测试 + 8 profile 自测 + `all-profiles` 正式验收正例 | 只用公开合成示例；不联网业务/私有数据、不部署、不付费 |

## 6. 技能清单（`$efe`）

| 技能 | 调用 | 覆盖 |
| --- | --- | --- |
| 入口/默认流水线 | `$efe` | 默认全自动流水线（preflight 工具检查 → 技术方案审核/AI 草案门禁 + human_approved → 自动 worker 分工调度 → profiles/交付）、全流程地图、最小步骤、必须运行的脚本与人工审批边界；**已激活项目后续自动接续**（标记 `efe-output/efe-active.json` + 真实产物阶段检测；Capy hooks `sessionStart`/`userPrompt`/`beforeCompact`；`tools/efe_activate.py --install-rules` 安装 Cursor/Claude Code/Codex/AGENTS.md 常驻规则；可逆自动步骤 vs 人工门禁；不自动合并/发布/写生产） |
| 自动分工调度（`/swarm`） | `$efe-swarm` | 门禁通过 + `human_approved=true` + worker-plan 就绪后生成 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`（worker brief/独占文件/禁止修改/验收命令/证据/报告路径/波次/批次/顺序/停止条件/人工审批边界/并行上限）；开发/测试/审核/集成编排、编排纪律（lead 编排/fresh worker/一次一个计划/失败时间盒）；harness-neutral：Capy 原生分波次创建与派发/回收、通用 agent harness（Cursor/Claude Code/Codex 等）、人工/单 agent 串行（如实标注）；排队/重试、证据汇总；缺门禁停在 pending_human/BLOCKED；不自动合并/发布/写生产 |
| 项目验证 skill 与 feature map | `$efe-verify` | 生成/维护 `verify-<app>`（Launch/Doctor/Drive/Evidence/Cleanup/Helpers）与行为级 feature map（四问 + sweep 顺序）；端到端证明、维护通道（clean/changed/blocked）、源码只读波 + 单实例 live pass；对接 `flow_verify`（O04）、`ui_compare`（O03）、`feature-map.tsv` 与 O03–O05 |
| 代码理解与架构批判 | `$efe-how` | 解释/批判/放置/blast radius；简单单代理、复杂 2–4 并行只读探索；批判 rubric 六镜头 + Act on/Consider/Noted/Dismissed；安全事实运行证明或 `unproven`；适配 Capy 子代理/线程与模型路由 |
| 对抗与属性验证 | `$efe-adversarial` | 风险面枚举、accept/reject 与定值属性、生成器全定义域、随机/组合 UI 探索、失败 trace 复现/收缩/台账分诊、独立对抗审查（fresh agent 不看测试）；Bombadil/Hegel 可选工具与 PBT 审查清单；不设强制依赖 |
| 场景 playbooks | `$efe-playbooks` | feature / bug-fix / investigation / refactor / perf / visual parity / multi-phase-plan / opening-a-PR / shipping / overnight / session pickup / pause safely / authoring-a-skill / no-comments / figure-it-out；映射现有门禁/命令/worker 分工；不自动合并/发布/夜间自动部署 |
| 六项基础 profiles | `$efe-profiles` | backend / pc / miniapp / performance / api_latency / delivery（另含 ui_compare / flow_verify 入口）；不新增 profile |
| 交付闸门与 O01–O10 | `$efe-delivery` | S0–S8、D1–D15、质量门、O01–O10、上游回馈；衔接验证 skill/feature map、how、adversarial、playbooks 与学习循环证据 |
| 接口与性能 | `$efe-api-performance` | API-3S（方案优先/逐接口授权/3s 兜底）、性能测试与原始样本 |
| 测试三件套 | `$efe-testing` | UI 对比（`ui_compare` + O03）、流程验证（`flow_verify` + O04）、性能（`performance` + `api_latency` + O02）；配合 `$efe-verify` 真实驱动与 `$efe-adversarial` 可选对抗验证 |
| PC 并行 | `$efe-pc-parallel` | 独立 worktree/端口/缓存/浏览器会话、共享文件单写端、汇合交叉回归与 UI 同状态对比；UI/交互质量清单与 visual parity |
| 小程序并行 | `$efe-miniapp-parallel` | 并行隔离/汇合交叉回归、uni-app 静态门禁、合成 PoC 复跑；小程序 UI 质量（触摸目标/安全区/胶囊避让/reduced-motion）与 visual parity |
| 工具/执行层 | `$efe-tools` | computer use、Ego Lite、Orca CLI、OpenSkyDrive、automation/incoming webhook、飞书、模型路由、可选 Bombadil/Hegel 与只读子代理/线程路由及 `BLOCKED_TOOL` 约束 |
| 审核与验收把关 | `$efe-review` | 8 条清单 + 独立视觉复审、UI 对照/布局实测、流程验证审核、功能可用性/风险评估、缺陷单与裁决、UI/交互质量清单、注释与约束审计（no-comments）；不承担 RSI 学习/信任评估 |
| RSI 自循环与学习 | `$efe-rsi` | 信任曲线（Stage 0–5，不自动升权）、RSI 自循环四环、reflect/ruminate/meditate/correct、`lessons-ledger.tsv` 唯一台账、O08 RSI 建议/O09 人类优化建议、规则表/工程原则维护；与 `$efe-feedback`/`$efe-delivery` 分工 |
| 环境补齐 | `$efe-env-setup` | 读取 `efe-output/preflight.md/json` 列出缺口与推荐安装方式；先向用户说明安装内容/包管理器/影响范围并取得确认后再安装；覆盖 Windows/macOS/Linux 常见 Node/Python/Java/Maven/Docker/浏览器；用户级/项目级优先、不静默安装/不改全局环境/不打印凭据；安装后重跑 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；失败/拒绝保留 `BLOCKED_TOOL`/降级，不伪造 PASS |
| 上游回馈 | `$efe-feedback` | O10 脱敏 RSI 回馈包、私有内容/越界拒绝、`no_upstream_change`、待人工与授权公开 PR（direct/fork）；与学习循环衔接 |

## 7. 参考来源

| 来源 | 采用内容 | 边界 |
| --- | --- | --- |
| [pstack](https://github.com/backnotprop/pstack)（[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack)，作者 Lauren Tan / Poteto；MIT） | 工程原则与 skills 风格（`show-me-your-work`、`correct`、`no-prose`、`blast-radius`、`create-verification-skill` / `maintain-verification-skill`、`interrogate`、`figure-it-out`、`no-comments`、`swarm` 等）与任务 playbooks（feature/bug-fix/investigation/refactor/perf/visual-parity/multi-phase-plan/opening-a-pr/shipping/autonomous/session-pickup/pause-safely/authoring-a-skill）；本仓库插件/技能布局参考其根 `plugin.json` + `skills/<name>/SKILL.md` | 中文改写并映射 EFE 门禁/红线；不照搬 pstack 原文、Cursor 专属工具/模型 slug、自动合并或夜间自动发布；不安装也可用（已整合为 `$efe-verify`/`$efe-how`/`$efe-adversarial`/`$efe-playbooks` 与 `docs/10`） |
| [brainmaxxing](https://github.com/poteto/brainmaxxing)（Lauren Tan；MIT） | 持久记忆与学习循环（reflect / ruminate / meditate）、高信号/高频/高影响质量门槛、纠正→结构强制路由、工程原则 | 融入 `$efe-rsi` 学习循环与 `docs/04-self-loop.md` §1.1（复用 `lessons-ledger.tsv`/信任曲线/O08/O10，不另起台账）；不采用 Obsidian vault/hooks 作为强制依赖 |
| [how](https://github.com/poteto/how)（Lauren Tan；MIT） | 代码解释（简单单代理/复杂 2–4 并行探索）与多视角架构批判 rubric | 中文改写为 `$efe-how`；适配 Capy 子代理/线程；只读，不替代审核与验收 |
| [verification-skill-example](https://github.com/poteto/verification-skill-example)（**无 LICENSE 文件**） | 项目本地验证 skill + 行为级 feature map（四问、sweep 顺序、proof bar、随代码维护）的结构与做法 | **只学结构与做法，未复制原文、示例应用名/虚构内容或脚本**；独立改写为 `$efe-verify` 与 `templates/verify-*.md` |
| [bombadil](https://github.com/antithesishq/bombadil)（Antithesis；MIT）与 hegel / hegel-review | Web/终端 UI 属性测试与随机探索（属性/动作生成器、trace 复现/收缩/检查）、PBT 审查清单与独立对抗审查 | 改写为 `$efe-adversarial` 与 `references/`；**可选能力**，不随附二进制、不设强制依赖、不全局安装；缺失记 `BLOCKED_TOOL`/未运行 |
| [noodle](https://github.com/poteto/noodle)（Lauren Tan；MIT） | 多 agent 编排/角色分工/失败时间盒、plan/execute/quality/refine/review/adversarial-review/testing/debugging、skill authoring、UI/交互打磨原则 | 融入 `$efe-swarm`、`$efe-playbooks`、`$efe-review/references/ui-quality-checklist.md` 与 PC/小程序技能；不引入 Noodle 运行时、自动合并或绕过人工确认 |
| [Lauren Tan / Poteto 信任曲线](https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/) 与 [信任阶梯图解](http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html) | 信任曲线、三根支柱、Stage 0–5 信任阶梯、约束分层、skill eval、纠正固化、园丁 | 信任升级需人类确认，不自动放权 |
| WorkBuddy 三个行为级技能 | `preflight-no-false-start`（S0–S8）、`delivery-no-pseudoblock`（D1–D12）、`delivery-quality-gate`（G1–G12）；G 已并入 **D1–D15**（只跑一遍） | 原文收录在 [`skills/workbuddy/`](./skills/workbuddy/README.md)，**版权归原作者，不在本仓库 MIT 范围**；本方案只做通用化整合 |
| Boris Cherny《This is how I use Claude Code today》（X 长帖 2135821781680509089） | 目标式验收、verify 负例、显式非目标、量化巡检、独立复现（映射见 `docs/01` §7） | 不照搬放权/自动合并等做法 |
| [RuoYi-TDesign](https://gitee.com/yixiacoco/ruoyi-tdesign)、[RuoYi-Vue-Plus](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home)、[unibest](https://unibest.tech/base/2-start) | 新项目默认使用本地 RuoYi-TDesign 和 unibest 包 | [版本和差异](scaffold/README.md)；通用规则仍兼容已有栈 |
| [mp-headless-runtime](https://www.npmjs.com/package/mp-headless-runtime) 1.6.0 | 可选无头小程序运行时（合成 PoC 使用；非微信官方） | 不随仓库分发第三方源码/二进制；许可见 PoC `THIRD_PARTY_NOTICES.md` |
| 其他公开实践 | GitHub required checks、Anthropic evals、OpenAI Harness、Google SRE 有界重试、OWASP Complete mediation | 只采用与现有门闸兼容的增量 |

> 外部来源的版权/许可归属、改编边界与“未复制无许可内容”声明统一见 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)；详细采用清单见 [`docs/06-reference-tools.md`](./docs/06-reference-tools.md) §3。

## 8. 目录结构（精简）

```text
.
├── plugin.json                   # Agent Plugins 清单（name: efe，v1.8.0；extensions["ai.capy"].hooks 指向 hooks/efe-auto-trigger.js）
├── THIRD_PARTY_NOTICES.md        # 外部来源、MIT 版权归属与改编边界
├── scaffold/README.md            # 本地原包校验与离线初始化
├── fence-diagram.html            # 6 页签交互图示（与 docs/assets/fence-diagram/*.png 同版本）
├── docs/
│   ├── 01–10 专题文档            # 约束分层 / 信任曲线 / 三道闸 / 自循环 / 工具 / 参考 / 使用 / profile / 交付输出 / 工程原则与规则强制
│   ├── 11-auto-trigger-matrix.md # 生命周期自动触发矩阵（激活信号/阶段检测/Capy hooks/非 Capy 常驻规则/人工门禁）
│   ├── performance-testing.md    # 性能测试与 API-3S 规范
│   ├── standards/                # PC、后端、数据库、小程序代码规范
│   └── assets/fence-diagram/     # README 6 张图示截图
├── hooks/
│   ├── efe-auto-trigger.js       # Capy 原生 hooks（sessionStart/userPrompt/beforeCompact；静态字面量、fail-open）
│   └── efe-auto-trigger-core.js  # 纯逻辑：激活/阶段检测、prompt 路由、上下文构建（本地可测）
├── tools/
│   ├── efe_init.py               # 新项目默认脚手架（本地双包，显式执行）
│   ├── efe_activate.py           # 激活标记 + 可移植规则安装 + 生命周期阶段检测（--status/--install-rules；离线幂等）
│   ├── efe_layout.py             # 前置检查、方案、分工、流水线共用的项目探测
│   ├── fence_gate.py             # 材料门校验器（只看材料）
│   ├── fence_profiles.py         # 统一 profile 入口（固定白名单 8 profiles）
│   ├── efe_preflight.py          # 工具前置检查表（Markdown + JSON；离线只读、不安装、不打印凭据）
│   ├── efe_solution_review.py    # 技术方案审核门禁 + 仅需求时生成 AI 草案（需人类审核确认）
│   ├── efe_plan.py               # 自动多 worker 分工调度方案（lanes/所有权/波次/证据/审批）
│   ├── efe_swarm.py              # /swarm 调度清单（门禁核对/worker brief/swarm-workers 自包含 brief/harness-neutral 派发协议/非 Capy 运行手册；离线只读）
│   ├── efe_run.py                # $efe 默认流水线辅助脚本（preflight → solution-review → worker-plan → profiles；不执行项目命令）
│   └── efe_feedback.py           # O10 脱敏上游回馈包（默认停在待人工，不自动发 PR）
├── profiles/                     # backend / pc / miniapp / performance / api_latency / delivery / ui_compare / flow_verify
├── skills/                       # efe 及 16 个 efe-* 技能（共 17 个；含 review/rsi/env-setup 与 references）+ 第三方 workbuddy（不在 MIT）
├── templates/                    # 验收合同、质量门、O01–O10、manifest、台账、feedback-input、verify-skill/verify-feature/verify-features-index、efe-guard 常驻规则模板等
├── examples/
│   ├── all-profiles/             # 8 profile 合成正例（复制到工具仓外运行）
│   └── miniapp-parallel-poc/     # 合成双 worker 并行 PoC 源码（产物本地复跑生成）
├── tests/                        # 统一测试、profile 集成测试、efe_run / preflight / solution_review / plan / swarm / feedback 测试、技能文档/frontmatter/链接/来源一致性测试
└── .github/workflows/fence-ci.yml
```

## 9. CI（GitHub Actions）

[`.github/workflows/fence-ci.yml`](./.github/workflows/fence-ci.yml)：`pull_request`、`push`（`main`）与 `workflow_dispatch` 触发；`permissions: contents: read`；Python 3.12；`concurrency` 取消同分支旧运行。执行：

1. 统一测试：`python -m unittest discover -s tests -v`（覆盖 `fence_gate` / `fence_profiles` / `efe_run` / `efe_preflight` / `efe_solution_review` / `efe_plan` / `efe_swarm` / `efe_feedback`：swarm 严格门禁/调度契约/离线边界、harness-neutral 执行模式与选择、`swarm-workers/<lane>.md` 自包含 brief、`--harness`/`--no-worker-briefs`/`--no-write`、无 Capy 不伪造与旧输出兼容，脱敏回馈包、拒绝场景、`no_upstream_change`、`--dry-run` 与模拟 `gh` 的 direct/fork 提交，不真实发 PR；以及 `test_efe_skill_docs.py` 检查 17 个技能 frontmatter/命名/关键契约、review/rsi 职责分离、旧合并技能名无残留、env-setup 先确认再安装/复检/失败不伪造契约、相对链接、plugin.json v1.7.0 版本与关键词、`THIRD_PARTY_NOTICES.md` 来源归属与模板四问；`test_efe_auto_trigger.py` 覆盖激活检测、生命周期阶段检测/不漏触发/不误触发、Capy hook 静态契约与执行、prompt 路由（审核/RSI/环境补齐拆分）、标记/规则幂等、技能 description ≤1024 字符/触发词与文档一致性）
2. 八个 profile 各自测试：`profiles/{backend,pc,miniapp,performance,api_latency,delivery,ui_compare,flow_verify}` 的 `test_check.py`
3. `examples/all-profiles` 正式验收正例（复制到工具仓外运行 `--require-acceptance`）

只用公开合成示例，不联网业务/私有数据，不引入付费或部署。

## 10. 边界与未完成项

- **skills 不能自动强制门禁**：门禁由脚本退出码、CI 与人工审批共同执行；退出码 0 只表示材料/检查通过，不等于业务验收、合并批准或生产放行。
- **静态检查 ≠ 完整验收**：backend / pc / miniapp / ui_compare / flow_verify 均为离线证据/静态门禁；真实接口测试、性能压测/发流量、浏览器回归、真机/微信开发者工具验收需独立执行环境。
- **`$efe` 自动流水线边界**：自动完成 ≠ 自动审批；不伪造 pass，不自动合并/发布/改生产/写库；遇失败/缺测/缺证/凭据/真实外部系统/不可逆动作停在 `BLOCKED` 并输出原因；`quality-gate` 草稿恒 `pass=false`。
- **工具前置检查边界**：`efe_preflight.py` 只检测当前环境可见命令/标准路径/本地包，不执行目标项目代码、不联网、不安装、不打印凭据；缺失必需/按栈需要工具记 `BLOCKED_TOOL`/降级说明并提醒安装或回退，不把工具缺失当业务失败，不伪造 PASS；`computer use`/`automation` 标需平台/人工确认，OpenSkyDrive 标 macOS 实验性；缺失工具时按 `$efe-env-setup` 先向用户说明并取得确认后安装、复检，不静默安装或改全局环境。
- **技术方案门禁边界**：`efe_solution_review.py` 不替代人类技术决策；人类方案不重写；只有需求时自动生成的 `technical-solution.draft.md` 是“AI 草案，需人类审核”，未通过门禁或未 `human_approved=true` 不生成 worker-plan、不开始实现。
- **worker 调度边界**：`efe_plan.py` 自动生成多 worker 分工调度方案（lanes/所有权/波次/证据/审批/风险/并行上限），默认不自动创建线程/不消耗平台额度；Capy 原生创建 worker 需具备 crew/thread 权限且用户明确确认；非 Capy 使用 `swarm-workers/<lane>.md` 通用 harness 或人工串行；一个文件一个 owner、实现与审核分离。
- **swarm 调度边界**：`$efe-swarm` / `tools/efe_swarm.py` 只读取已通过门禁且人工确认的 `solution-review.json` 与 `worker-plan.json`，产出 `swarm-dispatch.md/json` 与 `swarm-workers/<lane>.md`；缺任一条件停在 `pending_human`/`BLOCKED`、不生成 worker brief、不写出 brief 文件；离线只读、不调用平台 API、不自动启动外部 CLI/agent、不创建线程/不消耗额度；Capy 原生创建 worker 需用户明确确认与 Captain 权限；非 Capy（Cursor/Claude Code/Codex/其他 harness）使用单个 brief 文件，无并行能力时按 `dispatch_batches`/`run_order` 人工串行并如实标注，不依赖 Capy 工具、无 Capy 权限绝不声称已创建线程/worker；测试/审核独立于实现、一个文件一个 owner；不自动合并/发布/写生产。
- **上游回馈（`$efe-feedback`）边界**：默认停在待人工；自动脱敏扫描通过仍需人工复核，只有人类确认并授权才调用 `gh` 发公开 PR（无权限走 fork），不自动合并/不改 main；无改动时输出 `no_upstream_change` + rationale，不伪造 patch/PR。
- **PoC 边界**：`examples/miniapp-parallel-poc/` 只收录可复跑源码与脚本，不含 `node_modules`、`dist`、`workers`、`results` 或预生成截图/证据；为无头合成验证，不代表微信真机/开发者工具验收，本分支仅做语法校验，运行方式见其 `README.md`。
- **验证 skill / feature map 边界**：`$efe-verify` 生成/维护项目本地 `verify-<app>` 与行为级 feature map；必须实跑并保留证据，清理不删证据；不修改产品代码让验证变绿；产品回归只报告；维护通道只提交已证明修正（clean/changed/blocked）；不替代 `flow_verify`/`ui_compare` 门禁、8 条清单、视觉复审与人工验收。
- **理解/批判/对抗边界**：`$efe-how` 只读，不替代真实运行证据；`$efe-adversarial` 的 Bombadil/Hegel 等工具为可选能力（不随附二进制、不全局安装、缺失记 `BLOCKED_TOOL`/未运行，不设强制依赖）；不得弱化/删除失败属性或加宽容度 hack；独立对抗审查者不得是实现者本人。
- **playbooks / overnight 边界**：`$efe-playbooks` 与 figure-it-out 只映射流程与纪律，不新增绕过人工审批的自动合并、自动发布、夜间自动部署或生产写入；overnight/autonomous 只推进到 verified + CI 绿 + 待人工审批；合并/发布仍需人类批准。
- **审核 / RSI / 环境补齐边界**：`$efe-review` 只做审核/验收执行、视觉复审、UI 质量清单与注释审计，`$efe-rsi` 只做自循环、学习循环、信任曲线与 `lessons-ledger.tsv` 唯一台账（不另起重复台账，不执行代码/视觉审核），两者与 `$efe-feedback`（O10 脱敏上游回馈）/`$efe-delivery` 分工；`$efe-env-setup` 安装或修改环境前必须向用户说明将安装什么/包管理器/版本管理器/影响范围并取得确认（明确授权“帮我装好”可视为同意；未确认不得静默安装或改全局环境），优先官方/受信任包管理器与用户级/项目级安装，避免未经批准的 sudo/admin/curl|sh/未知脚本，不打印凭据、不执行目标项目未知脚本，安装后重跑 `tools/efe_preflight.py` 与相关 profile 复检并记录证据，失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，不伪造 PASS，不改变现有门禁/退出码/人工审批边界；原则见 `docs/10-engineering-principles.md`，规则表“规则 → 由什么强制”须随纠正维护。
- **第三方范围**：`skills/workbuddy/` 原文不在 MIT 范围；PoC 依赖的第三方许可见 `THIRD_PARTY_NOTICES.md`。本轮整合的 MIT 来源（pstack、brainmaxxing、how、noodle、bombadil/hegel）版权归属与许可文本见根 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)；`verification-skill-example` 无 LICENSE，只学结构与做法、未复制原文；外部仓库未提交进本仓库，Bombadil/Hegel/Noodle 运行时未分发。
- **自动接续边界**：激活标记 + 真实产物阶段检测 + Capy hooks/常驻规则只提供上下文与路由指引（软约束），不能替代门禁脚本/CI/人工审批；非 EFE 项目与闲聊不注入；Capy hooks fail-open、只读固定产物、不联网、不执行目标项目代码、不读敏感内容；配对设备升级插件版本后需重新批准 hooks；非 Capy 仅覆盖真实读取规则文件并已安装技能的 harness，不夸大自动能力；不自动合并/发布/写生产/伪造 PASS。
- **待人工**：合并/发布审批、真实外部对接/设备签认、凭据/TLS、全局变量与范围变更、信任阶段升级、人类验收。

## License

本项目采用 [MIT License](./LICENSE)，版权归 Yang Chen 所有（包括根 `plugin.json` 与 `skills/efe*/` 插件技能）。

`skills/workbuddy/` 下收录的 WorkBuddy 三个技能为第三方作品，版权归原作者所有，**不在本仓库 MIT 许可范围内**；详见 [`skills/workbuddy/README.md`](./skills/workbuddy/README.md)。本轮整合的外部来源（pstack、brainmaxxing、how、noodle、bombadil/hegel 等）版权与 MIT 许可归属见 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)；`verification-skill-example` 无 LICENSE，仅学习结构与做法、未复制原文。
