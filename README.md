# 工程围栏（EFE · Engineering Fence）

EFE 是给 AI agent 用的工程围栏：用**硬门禁**（能让 CI 变红的检查）、**流程技能**（17 个 efe* 技能）和**可复核证据**，把“agent 说做完了”变成“有证据可验收”。覆盖后端（Java/RuoYi）、PC 前端（Vue 3 + TS）、小程序（uni-app → mp-weixin）、性能/API-3S、UI 对比、流程验证与 O01–O10 交付。当前 v1.8.0。

## 安装

| 方式 | 操作 |
| --- | --- |
| **Capy 插件（推荐）** | 打开 <https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence>，或 Settings → MCP & plugins → Add your own → GitHub repository 粘贴仓库 URL；安装后输入 `$efe`。v1.6.0 起插件带原生 hooks（v1.7.0 更新技能路由），**配对设备需在 Settings → Devices → Plugin hooks 重新批准**，云机器自动运行 |
| **skills.sh CLI** | `npx skills add pjki100/engineeringfence`（Claude Code / Codex / Cursor 等） |

> 技能是流程指引，不能自动强制门禁；真正拦截靠脚本退出码、CI 与人工审批（见文末边界）。

## 技能清单（17 个）

| 技能 | 一句话用途 |
| --- | --- |
| `$efe` | 总入口 + 默认全自动流水线：preflight → 方案审核/确认 → worker-plan → 检查 → 草稿；已激活项目自动接续 |
| `$efe-env-setup` | 缺工具时补齐环境：先说明装什么/影响范围并征得同意，再安装、复检 |
| `$efe-profiles` | 8 个静态与证据 profile 的选用与规则（backend / pc / miniapp / performance / api_latency / delivery / ui_compare / flow_verify） |
| `$efe-testing` | 测试三件套：UI 对比（ui_compare/O03）、流程验证（flow_verify/O04）、性能与 API-3S（O02） |
| `$efe-api-performance` | 接口测试与性能验收：API-3S 硬门（方案优先 / 逐接口授权 / 3s 兜底），逐接口报告 |
| `$efe-verify` | 生成项目本地验证 skill `verify-<app>` 与行为级 feature map，像用户一样端到端跑通并留证据 |
| `$efe-adversarial` | 属性/不变量验证、随机/组合探索、失败 trace 复现收缩、独立对抗审查（Bombadil/Hegel 可选） |
| `$efe-review` | 审核与验收把关：8 条清单 + 独立视觉复审、UI 对照/布局实测、流程与可用性/风险审核 |
| `$efe-rsi` | RSI 自循环与学习：缺陷固化台账 `lessons-ledger.tsv`、信任曲线（不自动升权）、O08/O09 建议 |
| `$efe-feedback` | O10 脱敏上游回馈包：默认停在待人工，人工确认授权后才发公开 PR |
| `$efe-swarm` | 门禁通过且人工确认后生成 swarm 派发清单与 worker brief（harness-neutral） |
| `$efe-delivery` | 交付闸门与 O01–O10：S0–S8、D1–D15、质量门、交付输出与上游回馈 |
| `$efe-playbooks` | 按任务类型（feature / bug-fix / refactor / perf / visual parity / PR 等）映射到现有门禁与命令 |
| `$efe-how` | 代码理解与架构批判：解释“X 怎么工作”、多视角找架构问题、blast radius 影响范围 |
| `$efe-pc-parallel` | PC 端多 agent 并行开发与测试的隔离/汇合规范（worktree、端口、缓存、会话、交叉回归） |
| `$efe-miniapp-parallel` | 小程序端并行开发与测试：uni-app → mp-weixin 静态门禁与并行隔离 |
| `$efe-tools` | 工具与执行层约束：computer use、Ego Lite、Orca、automation/飞书、模型路由、`BLOCKED_TOOL` |

## 整体过程

1. **preflight（工具前置检查）**：检查当前环境工具可用性并输出表格；缺必需/按栈工具记 `BLOCKED_TOOL`，走 `$efe-env-setup`（先确认再安装、复检）。
2. **技术方案审核 + 人工确认**：审核人类方案或起草 AI 草案；`solution-review` 通过且 `human_approved=true` 才能继续。
3. **worker-plan**：自动生成分工方案（lane、文件所有权、波次、验收证据、审批点）。
4. **swarm 派发 / 开发**：`$efe-swarm` 生成派发清单与每个 worker 的 brief；按 lane 实现，实现与测试/审核分离。
5. **验证与证据**：静态 profiles + `$efe-verify`（验证 skill / feature map）+ UI 对比、流程验证、性能/API-3S 证据。
6. **O01–O10 / 质量门**：生成交付输出与质量门报告/决策草稿（草稿恒 `pass=false`）。
7. **审核**：`$efe-review` 按 8 条清单 + 独立视觉复审；有缺陷打回。
8. **RSI / 人类验收**：`$efe-rsi` 把缺陷固化进台账/规则；合并、发布、生产写入由人类审批。

## 截图与报告机制

**机器 JSON 与人类报告分离**：`delivery-outputs.json`、`ui-compare/manifest.json`、`flow-verification/*.json`、`QUALITY_GATE_DECISION.json` 等给 agent 与门禁使用，字段和退出码不变；给人看的必须显性、可视，不能只丢路径。

- **生成人类报告**：`python3 tools/efe_report.py --root <项目根>` → `efe-output/human-report.html`（单文件自包含 HTML，离线可开）。
  - 截图以 base64 内联，带图注/点击放大；缺失显示“缺失 / 未采集”占位，不生成坏链接。
  - 状态用文字徽标分列：通过 / 失败 / 阻塞 / 未测 / 模拟 / 不适用 / 待判定；草稿不会被写成验收通过。
  - 自动读取交付索引、UI 对比（`ui-compare/manifest.json` + `ui_compare` 结果）、流程验证、profile 结果；内置输入之外的补充/自定义章节用 `report-manifest.json` + `--manifest` 汇总。
- **校验人类报告**：`python3 tools/efe_report.py --check-report <报告>`，拦截未内嵌图片、裸路径、坏链接和不清楚的缺失占位。
- 约定见 [`templates/REPORT-CONVENTIONS.md`](templates/REPORT-CONVENTIONS.md) 与 [`docs/12-human-readable-reports.md`](docs/12-human-readable-reports.md)。

**截图/图示**（[`docs/assets/fence-diagram/`](docs/assets/fence-diagram/)，与交互版 [`fence-diagram.html`](fence-diagram.html) 同版本）说明的是机制而不是某个项目：

![工程围栏全景](docs/assets/fence-diagram/01-overview.png)

| 图 | 讲什么机制 |
| --- | --- |
| [01-overview.png](docs/assets/fence-diagram/01-overview.png) | 全景：切片 → 开工前 S0–S8 → 开发与静态检查 → 验证 → 交付质量门 → O01–O10 → 独立审核 → 人类验收 |
| [02-multi-end-parallel.png](docs/assets/fence-diagram/02-multi-end-parallel.png) | 多端与并行：8 个 profile 随包；PC/小程序并行的隔离、单写端与汇合交叉回归 |
| [03-delivery-outputs.png](docs/assets/fence-diagram/03-delivery-outputs.png) | 交付产物：O01–O10 清单与 delivery 机器核对（材料校验 ≠ 真实验收） |
| [04-trust-self-loop.png](docs/assets/fence-diagram/04-trust-self-loop.png) | 信任与自循环：信任曲线 Stage 0–5、升级需人类确认；缺陷→台账→固化→复验 |
| [05-constraint-layers.png](docs/assets/fence-diagram/05-constraint-layers.png) | 约束分层：优先投资能让 CI 变红的硬约束（代码结构/静态分析 > rules > skills） |
| [06-tools-evidence.png](docs/assets/fence-diagram/06-tools-evidence.png) | 工具与取证：computer use / Ego / Orca / automation / 飞书 / 模型路由；失败记 `BLOCKED_TOOL` |

## 场景怎么用

| 场景 | 用什么 | 要点 |
| --- | --- | --- |
| 新项目接入（只有需求） | `$efe 按 requirements.md / business-flows.md / environment.md 执行` | 先 preflight，起草 AI 技术方案草案；`human_approved=true` 后才生成 worker-plan 并开发 |
| 已有技术方案 | `$efe 读取 technical-solution.md 做 solution-review，我确认后继续` | 只审核不重写；未通过/未确认停在待人工 |
| 只跑静态检查 | `python3 profiles/<name>/check.py --root <项目根> --json` 或统一入口 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --json` | 退出码 `0` 通过 / `1` 失败 / `2` 错误 / `3` 不适用（不是通过） |
| UI 对比 / 流程 / 性能 / API 测试 | `$efe-testing`、`$efe-api-performance`、`$efe-profiles` | 真实截图/样本 + 阈值/方案；缺测、模拟不算通过；API-3S 方案优先、3s 兜底 |
| 审核与视觉复审 | `$efe-review` | 8 条清单 + 独立视觉复审；独立审核者从零审核，零缺陷才交人类验收 |
| RSI 学习 / 上游回馈 | `$efe-rsi`、`$efe-feedback` | 台账唯一；回馈默认停在待人工，人工确认授权才发公开 PR |
| 环境补齐（缺工具） | `$efe-env-setup` | 先说明安装内容/包管理器/影响范围并征得同意，再安装并复检 |
| swarm 并行 | `$efe-swarm` / `python3 tools/efe_swarm.py --root <项目根> --out efe-output --harness auto\|capy\|generic\|manual --json` | harness-neutral：Capy 原生 / 通用 agent harness / 人工串行（如实标注）；派发需人工确认 |
| 人类报告 | `python3 tools/efe_report.py --root <项目根>` | 自包含 HTML；`--check-report` 校验；给同事直接发报告文件 |
| 自动触发 / 续做 | 首次 `$efe` 后直接说“继续做前端 / 修这个 bug / 跑测试” | 按真实产物自动接续阶段；人工门禁不变 |
| 代码理解 / 对抗测试 / 按任务走流程 | `$efe-how`、`$efe-adversarial`、`$efe-playbooks` | 只读解释；属性/随机探索；feature / bug-fix / refactor / perf 等 playbook |

## 关键节点单独怎么用

| 节点 | 什么时候用 | 命令 / 技能 | 产物 |
| --- | --- | --- | --- |
| preflight | 开工前先看环境缺什么工具 | `python3 tools/efe_preflight.py --root . --out efe-output` | `efe-output/preflight.md/json` |
| 环境补齐 | preflight 缺必需/按栈工具 | `$efe-env-setup`（先征得同意再装，装完复检） | 安装证据 + 复检前后结果 |
| 技术方案审核 | 有方案，或只有需求 | `python3 tools/efe_solution_review.py --root . --out efe-output [--human-approved --approved-by <确认人>]` | `solution-review.md/json`；仅需求时生成 `technical-solution.draft.md` |
| worker 分工 | 方案通过且 `human_approved=true` | `python3 tools/efe_plan.py --root . --out efe-output` | `worker-plan.md/json` |
| swarm 派发 | worker-plan 就绪后 | `$efe-swarm` / `python3 tools/efe_swarm.py --root . --out efe-output [--harness auto\|capy\|generic\|manual]` | `swarm-dispatch.md/json`、`swarm-workers/<lane>.md` |
| 静态检查 | 开发中 / 交付前 | `python3 profiles/<name>/check.py --root <根> --json`；统一入口 `tools/fence_profiles.py --root . --manifest fence-profiles.json --json` | `efe-output/profiles/<name>.json` |
| 验证 skill + feature map | 开发开始后 | `$efe-verify` | `verify-<app>/SKILL.md`、`features/`、`feature-map.tsv` |
| UI 对比 / 流程 / 性能 / API | 有 UI、流程、接口改动 | `$efe-testing`、`$efe-api-performance`；`profiles/{ui_compare,flow_verify,performance,api_latency}/check.py` | `ui-compare/manifest.json`、`flow-verification/plan.json+results.json`、`performance/plan.json+result.json`、`api-inventory.csv+api-samples.csv` |
| 交付 O01–O10 / 质量门 | 功能完成、准备验收 | `$efe-delivery`；`python3 profiles/delivery/check.py --root <交付目录> --json`；`python3 tools/fence_gate.py --root . --decision <JSON> --json` | `delivery-outputs.json`、`QUALITY_GATE_REPORT.md`、`QUALITY_GATE_DECISION.json` |
| 人类报告 | 交付/审核前给人看 | `python3 tools/efe_report.py --root <根>`；`--check-report <报告>` 校验 | `efe-output/human-report.html` |
| 独立审核 | 质量门通过后 | `$efe-review` | `verification/review/review-report.md`、缺陷单与裁决 |
| RSI 学习 | 有缺陷/纠正后 | `$efe-rsi` | `lessons-ledger.tsv`、O08/O09 建议 |
| 上游回馈 | 发现通用围栏改进 | `$efe-feedback` / `python3 tools/efe_feedback.py --root <根> --json` | `efe-output/feedback/feedback.md/json`（默认待人工） |
| 激活 / 查当前阶段 | 首次接入或看下一步 | `python3 tools/efe_activate.py --root <根> --status --json`；`--install-rules` 安装常驻规则 | `efe-output/efe-active.json`、常驻规则 |
| 一键流水线 | 一次跑完确定性步骤 | `python3 tools/efe_run.py --root <根> [--human-approved --approved-by <确认人>]` | `efe-output/` 汇总与草稿 |

## 自动触发与人工门禁

- **首次 `$efe` 后自动激活**：写入 `efe-output/efe-active.json` 并安装常驻规则（`tools/efe_activate.py --install-rules`）；之后对话无需重复输入 `$efe`，按真实产物自动接续当前阶段。`--status` 可随时查看阶段与下一步。
- **Capy 原生 hooks**：`sessionStart`（含压缩后）、`userPrompt`、`beforeCompact` 读取固定产物，注入当前阶段、下一步与人工门禁；fail-open、不 block 用户、不联网、不执行目标项目代码。v1.6.0 引入 hooks，配对设备升级到 v1.7.0 或任何更新版本后需重新批准 hooks。
- **非 Capy**：`tools/efe_activate.py --install-rules` 幂等写入带标记的常驻规则——`.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md`、`CLAUDE.md`，覆盖 Cursor、Claude Code、Codex 与通用 harness；规则是软指引，不夸大自动能力。
- **自动可做（可逆、离线、可复核）**：preflight、方案审核/AI 草案、worker-plan、swarm 清单与 brief、静态检查、证据与草稿、台账更新、脱敏回馈包。
- **必须人工确认**：方案 `human_approved=true`、创建 worker/并行派发、缺工具安装、凭据/TLS/真实外部系统、合并/发布/生产写入、公开 PR 授权、信任升级。不自动合并、不自动发布、不自动写生产、不伪造 PASS。
- 完整 12 节点矩阵与触发条件见 [`docs/11-auto-trigger-matrix.md`](docs/11-auto-trigger-matrix.md)。

## 边界与目录

- **边界**：skills 只是流程指引，门禁由 `tools/fence_gate.py`、`tools/fence_profiles.py`、各 profile 检查、CI 与人工审批执行；退出码 `0` 只表示材料/检查通过，不等于业务验收或合并批准（`3` = 不适用，不是通过）。静态检查不替代真实接口/性能/浏览器/真机验收。
- **目录**：`tools/`（脚本）、`profiles/`（8 个 profile）、`skills/`（17 个 efe* 技能；`skills/workbuddy/` 为第三方技能原文，不在 MIT 范围）、`templates/`、`docs/`（01–12 专题与规范）、`hooks/`、`examples/`、`tests/`、`.github/workflows/fence-ci.yml`。
- **更多**：[`docs/07-how-to-use.md`](docs/07-how-to-use.md)（详细用法）、[`docs/03-three-gates.md`](docs/03-three-gates.md)（三道闸）、[`docs/09-delivery-outputs.md`](docs/09-delivery-outputs.md)（O01–O10）、[`docs/12-human-readable-reports.md`](docs/12-human-readable-reports.md)（人类报告）、[`scaffold/README.md`](scaffold/README.md)（新项目脚手架）、[`examples/all-profiles/README.md`](examples/all-profiles/README.md)（八 profile 正例）。
- **来源与许可**：外部来源、MIT 归属与改编边界见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) 与 [`docs/06-reference-tools.md`](docs/06-reference-tools.md)。
