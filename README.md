# 工程围栏（Engineering Fence）

> 让 AI agent 在多人、多线程、大规模并行开发里默认做对的一套通用工程围栏方案。

**一句话价值**：围栏 = 让 agent 默认做对的结构（硬约束）+ 让 agent 知道怎么做的引导（软约束）+ 让 agent 能证明自己做对了的验证 + 让机制自我完善的自循环。

这套方案来自一个真实的企业级客户端 1:1 重构打样项目：旧 C/S 客户端迁移到 B/S，多智能体并行开发，人类负责决策与验收。项目在打样阶段暴露了报告假阳性、证据过期、替代截图、布局偏差无签认、伪阻断等问题；我们把纠正沉淀成约束、门闸、模板和自循环，并吸收了 pstack 的工程原则与 WorkBuddy 三道闸技能，整理成项目无关的通用版本。

## 它解决什么问题

- **agent 说「做完了」，但证据不可信**：用验收合同、交付物清单、三路审查和门控 JSON 把「完成」变成可核对的证据。
- **并行越多越乱**：用文件所有权、单写端、信任阶梯和并行上限控制规模，不信任一个 agent 就不要开一百个。
- **同一个错误反复出现**：用纠正固化台账把每次纠正落到代码库结构、CI 硬约束、rules、skills 或模板，而不是只口头提醒。
- **软约束靠不住**：优先投资能让 CI 变红的硬约束；rules / skills / style guide 只是补充。

## 安装为 Capy 插件 / Agent Skills（EFE）

本仓库是标准 Agent Plugins 布局：根目录 [`plugin.json`](./plugin.json)（`name: "efe"`）+ 根 `skills/<name>/SKILL.md`。**真正使用的调用名是 `efe`（`$efe`）**，Engineering Fence 是全称说明。

- **Capy 插件（从 GitHub 仓库安装）**：打开 <https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence>，或在 Settings → MCP & plugins → Add your own → GitHub repository 粘贴仓库 URL；安装后调用 `$efe`。
- **分支预览（插件开发分支）**：<https://capy.ai/settings/mcp?github=https://github.com/pjki100/engineeringfence/tree/feat/capy-plugin>
- **skills.sh CLI（Claude Code / Codex / Cursor / Pi / OpenCode / Antigravity 等）**：

  ```bash
  npx skills add pjki100/engineeringfence
  ```

- **技能一览（短小、可单独调用，覆盖完整开发测试流程，不只是小程序）**：

| 技能 | 调用 | 覆盖内容 |
| --- | --- | --- |
| 入口/索引 | `$efe` | 全流程地图、最小步骤、必须运行的脚本与人工审批边界 |
| 六项 profiles | `$efe-profiles` | backend（Java/RuoYi/Mapper XML/DB）、pc（Vue 3+TS）、miniapp（uni-app→mp-weixin）、performance、api_latency、delivery |
| 交付闸门与 O01–O10 | `$efe-delivery` | S0–S8、D1–D15、质量门、O01–O10 交付输出、上游回馈 |
| 接口与性能 | `$efe-api-performance` | API-3S（适用方案优先/逐接口授权/3s 兜底）、性能测试与原始样本 |
| 测试三件套 | `$efe-testing` | UI 对比（O03，ui_compare 模块集成中）、流程验证（O04，flow_verify 模块集成中）、性能（performance + api_latency / O02） |
| PC 并行 | `$efe-pc-parallel` | 独立 worktree/端口/缓存/浏览器会话、共享组件与锁文件串行协调、汇合交叉回归与 UI 同状态对比 |
| 小程序并行 | `$efe-miniapp-parallel` | 并行隔离/汇合交叉回归、uni-app 静态门禁、合成 PoC 复跑 |
| 工具/执行层 | `$efe-tools` | computer use、Ego Lite、Orca CLI、OpenSkyDrive、automation/incoming webhook、飞书人机通道、模型路由及 BLOCKED_TOOL/脱敏/串行/人工审批约束 |
| 审核与 RSI | `$efe-review-rsi` | 8 条清单+视觉复审、UI 对照、流程/可用性/风险、信任曲线、RSI、人类优化建议 |

> 边界：这些 skill 是流程指引，**不能自动强制门禁**；真正拦截靠 `tools/fence_gate.py`、`tools/fence_profiles.py`、CI 与人工审批。`skills/workbuddy/` 为第三方技能原文（不在 MIT 范围），不是本插件技能。

## 目录结构

```text
.
├── README.md                     # 本文件
├── LICENSE                       # MIT
├── plugin.json                   # Agent Plugins 清单（name: efe；skills/ 下为插件技能）
├── .github/workflows/fence-ci.yml # 仓库自身 CI：统一测试 + 六 profile 测试 + all-profiles 正式验收正例
├── fence-diagram.html            # 单文件 6 页签交互图示（浅/深色自适应；第六页签含 API-3S 与 O01–O10）
├── docs/
│   ├── 01-constraint-layers.md   # 约束分层：五层，优先投资硬约束
│   ├── 02-trust-curve.md         # 信任曲线与信任阶梯 Stage 0–5
│   ├── 03-three-gates.md         # 三道闸：开工前 / 交付前 / 审核
│   ├── 04-self-loop.md           # 自循环机制：四个环
│   ├── 05-agent-invocation.md    # 智能体调用与工具
│   ├── 06-reference-tools.md     # 参考工具与插件说明（pstack / WorkBuddy）
│   ├── 07-how-to-use.md          # 三种角色怎么用、新项目 7 步接入、FAQ
│   ├── 08-profile-entry.md       # 统一 profile 入口、显式适用清单、无数据库纯前端首用验收
│   ├── 09-delivery-outputs.md    # O01–O10 通用工程交付输出契约与上游回馈流程
│   └── performance-testing.md    # 性能测试实施与验收规范（预算/基线/验收/复测/API-3S）
├── tools/
│   ├── fence_gate.py             # 无依赖 Python 标准库门控校验器（只看材料，离线可跑）
│   └── fence_profiles.py         # 统一 profile 入口（执行显式声明的必跑项，可选联动材料门）
├── tests/
│   ├── test_fence_gate.py        # 材料门正反例回归（unittest，含真实 git 提交正例）
│   └── test_fence_profiles.py    # profile 入口集成测试（合成正反例、声明矛盾、隔离/安全、真实模块）
├── profiles/                     # 可信 profile 模块（固定白名单）
│   ├── README.md
│   ├── backend/                  # RuoYi 风格 Java / Mapper XML / 建表迁移静态检查
│   ├── pc/                       # Vue 3 + TypeScript PC 前端静态检查（支持 --baseline）
│   ├── miniapp/                  # uni-app → mp-weixin 静态检查（check.py / test_check.py / README.md）
│   ├── performance/              # 性能预算 + 结果离线门禁（不发流量）
│   ├── api_latency/              # API-3S 后端接口性能硬门（方案优先/3s 兜底/逐接口授权/中文报告）
│   └── delivery/                 # O01–O10 通用工程交付输出清单（非 D16，不改 D1–D15）
├── templates/                    # 13 个通用模板
│   ├── acceptance-contract.md
│   ├── quality-gate-report.md
│   ├── quality-gate-decision.json
│   ├── delivery-outputs.json
│   ├── delivery-outputs.md
│   ├── decision-log.tsv
│   ├── worker-handoff.md
│   ├── feature-map.tsv
│   ├── skill-eval-rubric.md
│   ├── verification-cli-contract.md
│   ├── ownership.tsv
│   ├── fence-profiles.json
│   └── lessons-ledger.tsv
├── examples/                     # 脱敏示例数据（非生产证据）
│   ├── README.md
│   ├── feature-map.example.tsv
│   ├── lessons-ledger.example.tsv
│   ├── ownership.example.tsv
│   ├── fence-profiles.example.json
│   ├── fence-profiles.performance.example.json
│   ├── all-profiles/             # 六 profile 统一入口合成示例（复制到工具仓外运行）
│   ├── miniapp-parallel-poc/     # 小程序双 worker 并发/隔离/并行重放合成 PoC 源码（产物本地复跑生成）
│   └── applicability.no-database-frontend.example.json
└── skills/                       # Agent Skills（根 skills/<name>/SKILL.md，插件技能）
    ├── efe/                      # 总入口（$efe）：全流程地图、脚本与人工审批边界
    ├── efe-profiles/             # 六项 profile 检查入口
    ├── efe-delivery/             # D1–D15、质量门与 O01–O10
    ├── efe-api-performance/      # API-3S 与性能验收
    ├── efe-testing/              # 测试三件套：UI 对比 / 流程验证 / 性能
    ├── efe-pc-parallel/          # PC 端并行开发隔离与汇合交叉回归
    ├── efe-miniapp-parallel/     # 小程序并行模式与 PoC 复跑
    ├── efe-tools/                # 工具与执行层：桌面/浏览器取证、自动化、人机通道、模型路由
    ├── efe-review-rsi/           # 审核、对比验证、信任曲线与 RSI
    └── workbuddy/                # 第三方技能原文收录（不在 MIT 许可范围）
        ├── README.md
        ├── delivery-quality-gate/    # G1–G12 行为级交付闸门 + 36 组改写库
        ├── delivery-no-pseudoblock/  # D1–D12 交付前闸门
        └── preflight-no-false-start/ # S0–S8 开工前闸门
```

## 30 秒快速开始

1. 打开 [`fence-diagram.html`](./fence-diagram.html) 看全景（6 个页签：围栏全景 / 自循环 / 信任曲线 / 约束分层 / 多智能体与工具 / 规范与门禁入口；第六页签含 API-3S 与 O01–O10）。
2. 读 [`docs/01-constraint-layers.md`](./docs/01-constraint-layers.md) 和 [`docs/02-trust-curve.md`](./docs/02-trust-curve.md)，判断你的团队现在处于哪个信任阶段。
3. 把 [`templates/`](./templates/) 和 [`tools/fence_gate.py`](./tools/fence_gate.py) 复制进你的项目，先启用最小闭环：**验收合同 + 门控报告 + 门控决策 JSON + 决策日志 + handoff + ownership.tsv + lessons-ledger**；需要项目规范 / 性能 / 接口性能 / 交付输出清单等必跑项时，再按 [`docs/08-profile-entry.md`](./docs/08-profile-entry.md) 配置 `fence-profiles.json` 与可信 `profiles/<name>/`，并按 [`docs/09-delivery-outputs.md`](./docs/09-delivery-outputs.md) 落实 O01–O10。
4. 按 [`docs/07-how-to-use.md`](./docs/07-how-to-use.md) 的「新项目 7 步接入」逐项配置；交付前运行 `python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json`（只看材料），或正式验收运行 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision <path> --json`（必跑项 + 材料门）。
5. 第一波只开 2–3 个 worker，按三道闸跑通一轮，再按信任阶梯决定是否放量。

## 最小可运行校验（fence_gate.py）

`tools/fence_gate.py` 把决策模板与文档中声称的硬门槛落成**机器可判事实**的校验，只依赖 Python 标准库，离线可跑，不执行输入中的命令，不读取 `--root` 之外的文件。

```bash
python3 tools/fence_gate.py --root . \
  --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json \
  --expected-head <被测 head>
```

- 退出码：`0` 材料自洽且声明 `pass=true`（**仅表示可进入人工审核，不代表业务验收/合并批准**）；`1` 门禁拒绝（缺证/占位/空文件/过期 head/计数矛盾/必需项被阻断/所有权冲突等）；`2` 输入/用法/路径越界；`3` 声明 `pass=false` 且材料自洽。
- 校验：`gate_list=D1-D15`、S0–S8/D1–D15 结论与证据、报告/合同/交接/决策日志/台账/所有权表一致性、证据存在且非空非占位、被测 head 与报告提交分离、acceptance MAJOR=0 / handoff MAJOR≤2 且有授权与 owner+修复计划、必需项不得 N/A、数值阈值（100%、10/10）、可复用 verify 正常+故意失败样例、复发闭环、多人同路径所有权。
- 显式适用性：默认 `strict` 保持原有严格策略；`no_database_frontend`（无数据库纯前端）可在 decision `applicability` 与验收合同 §2.4 一致声明时，对写集/事务/回读、DELETE 白名单、模拟标记、硬约束 HC-01～HC-14 填 `N/A` 并写明范围/理由；`generic`（通用模块）仅允许 HC-01～HC-14 填 `N/A`，避免与 HC 编号绑定；未声明或声明不一致仍拒绝。
- 不替代：8 条清单、视觉复审、业务正确性、模拟/真实对接判断与人工签认；详见 [`docs/03-three-gates.md`](./docs/03-three-gates.md) 第 3.6 节。
- 自测：`python -m unittest discover -s tests -v`（含真实 git 提交正例与反例）。

## 统一 profile 入口（fence_profiles.py）

`tools/fence_profiles.py` 读取项目显式声明的 `fence-profiles.json`，只运行工具仓固定白名单 `profiles/{backend,pc,miniapp,performance,api_latency,delivery}/check.py`；不执行目标项目的命令或脚本，工具仓与被扫根必须分离。每个 profile 目录必须含 `check.py`、`test_check.py`、`README.md`，调用契约为 `python check.py --root <只读目标目录> --json`，stdout JSON 至少含 `profile` / `status` / `checked` / `findings`，退出码 `0/1/2/3` 对应 `pass/fail/error/not_applicable`。多模块项目可在 manifest 用可选 `profile_roots` 为各 profile 指定 `--root` 内的相对子目录（默认 `.`），例如 `backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` 各自指向子目录。

```bash
# 只看材料（不执行必跑项）
python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --json

# 只跑项目显式声明的必跑 profile（预检；未开启正式验收时 acceptance_satisfied=false，未要求的 *_satisfied=false）
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --json

# 正式验收 + 材料门（显式 --require-acceptance；不能靠省略 manifest 字段降级；manifest 内写 decision 时可省略 --decision）
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance \
  --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <被测 head> --json
```

- 选中后缺包、未跑、空扫、失败、不适用、异常或声明与结果矛盾均非零；空 `profiles` 返回 `not_applicable`（退出 `3`），不能记为通过。
- `--require-acceptance` 强制正式验收（覆盖 manifest `require_acceptance: false` 或省略）；预检退出 `0` 只表示所选 profile 预检通过，`acceptance_satisfied=false`，未要求的 `api_latency_satisfied` / `delivery_satisfied` 也为 `false`，但保留单 profile 的 `acceptance_ok` / `acceptance_status` 真实详情。需要完整验收必须显式开启（建议 manifest `require_acceptance: true` 且命令行带 `--require-acceptance`）。
- `profile_roots` 可选，键必须是已选中的 profile，值必须是 `--root` 内的相对目录（拒绝绝对路径、盘符、UNC、`..` 与符号链接逃逸）；未指定时默认 `.`。`examples/all-profiles/` 提供六 profile 合成示例（复制到工具仓之外运行）。
- `backend` 是 RuoYi 风格 Java / Mapper XML / 建表迁移静态检查：SQL 只放 Mapper XML 是更严约束；历史表/非 MySQL 方言不强行套新库 DDL 规则（`--db-mode legacy` 或自动跳过，非 MySQL 方言在 `rules_skipped` 说明）；静态 findings 是待核查线索，不替代运行、数据库或人工验收。选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `api_latency` 与 `delivery`；预检（未开启正式验收）时仅代码静态预检，统一入口明确警告“非接口验收”且 `acceptance_satisfied=false`。
- `pc` 是 Vue 3 + TypeScript PC 前端静态检查（API 分层、组件、权限、性能与安全等 14 条硬规则）；支持 `--baseline` 冻结识别后的存量债务，但 baseline 只是迁移工具，不把新增违规写入 baseline，也不替代 `vue-tsc` / ESLint / 构建 / 浏览器实测。
- `performance` 目录是预算 + 结果，不是发流量；`baseline_established` 仅建立基线、可运行，**不是验收**。项目硬门要求验收时在 manifest 设 `require_acceptance: true` 或传 `--require-acceptance`，只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`（明确 acceptance 预算 + 达标结果）；baseline 单独跑会被拒绝（`E_ACCEPTANCE_REQUIRED`）。
- `api_latency` 是 API-3S 后端接口性能硬门：先按已生效、可核对且适用的性能测试方案（范围/阈值/比较符/统计口径/条件，更严或更宽均照办），方案未规定响应时间且无人类逐接口授权时才按单次端到端 ≤3000ms；超时/HTTP 非 2xx/业务失败/漏测/待核实/例外分列，原始失败保留；逐接口中文报告。选择 `backend` 且正式验收时必须同时选择并通过。
- `delivery` 是 O01–O10 通用工程交付输出清单（非 D16，不改 D1–D15）：核对索引结构、状态分列、证据路径、独立审核与 O10 上游回馈 patch/PR 索引；正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过。O10 未授权公开只制本地 patch 并诚实标待提交，不是完成；PR 发出即可记录为 `open`，不需要假装已合并；无须把 PR 编号预先写进待开 PR 的代码。
- `miniapp` 只适用 uni-app → mp-weixin；默认不传 `--dist` 时开发目录估算不能当作真实发布包体积，真实包体需构建后用 `--dist` 复测。并行模式见 [`profiles/miniapp/README.md`](./profiles/miniapp/README.md) 第 1.1 节。
- 六个正式模块均已集成：`profiles/backend/`、`profiles/pc/`、`profiles/miniapp/`、`profiles/performance/`、`profiles/api_latency/`、`profiles/delivery/`；模块自身测试与统一入口回归见 `tests/` 与各模块 `test_check.py`。
- 输出固定 `production_acceptance: not_determined`；详见 [`docs/08-profile-entry.md`](./docs/08-profile-entry.md)、[`docs/performance-testing.md`](./docs/performance-testing.md) 与 [`docs/09-delivery-outputs.md`](./docs/09-delivery-outputs.md)。

## CI（GitHub Actions）

仓库自带 [`.github/workflows/fence-ci.yml`](./.github/workflows/fence-ci.yml)：`pull_request`、`push`（`main`）与 `workflow_dispatch` 触发，`permissions: contents: read`，Python 3.12，带 `concurrency` 取消同分支旧运行，依次执行：

1. 统一测试：`python -m unittest discover -s tests -v`
2. 六个 profile 各自测试：`profiles/{backend,pc,miniapp,performance,api_latency,delivery}` 的 `test_check.py`
3. `examples/all-profiles` 正式验收正例：复制到工具仓之外后运行 `python tools/fence_profiles.py --root <tmp>/all-profiles --require-acceptance --json`

只用公开合成示例，不联网业务/私有数据，不引入付费或部署。本地验证：统一测试 135 通过；六个 profile 测试全部通过；`all-profiles --require-acceptance` 退出 `0`（`acceptance_satisfied=true`）；CI 实际结果以 GitHub Actions 为准。

## 怎么用（按角色）

| 角色 | 先读 | 日常动作 |
| --- | --- | --- |
| 团队负责人 / Captain | [信任曲线](./docs/02-trust-curve.md)、[三道闸](./docs/03-three-gates.md)、[如何使用](./docs/07-how-to-use.md) | 定范围与验收合同、派发 worker、按 8 条清单审核、决定是否升级信任阶段 |
| Worker（实现 / 验证） | [约束分层](./docs/01-constraint-layers.md)、[三道闸](./docs/03-three-gates.md)、[智能体调用](./docs/05-agent-invocation.md) | 开工前贴 S0–S8 快照、按小单元实现、交付前过 D1–D15 与质量门、写交接与决策日志 |
| 审核者 / 独立验证 | [三道闸](./docs/03-three-gates.md)、[自循环](./docs/04-self-loop.md)、[如何使用](./docs/07-how-to-use.md) | 从零复审、核对证据与最新 head、写缺陷单、推动纠正固化 |

完整说明见 [`docs/07-how-to-use.md`](./docs/07-how-to-use.md)。

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [01 约束分层](./docs/01-constraint-layers.md) | 五层约束（代码库结构 / 静态分析 / rules / skills / style guide），哪些能让 CI 变红，如何投资 |
| [02 信任曲线与信任阶梯](./docs/02-trust-curve.md) | 信任曲线、三根支柱、Stage 0–5 升级条件与证据、并行规模上限 |
| [03 三道闸](./docs/03-three-gates.md) | 开工前 S0–S8、交付前 D1–D15（D1–D12 与 G1–G12 去重合并）、交付质量门流水线（本方案自建：验收合同 / 交付物清单 / 三路审查 / 分级 / 修复复审）、审核清单与视觉复审 |
| [04 自循环机制](./docs/04-self-loop.md) | 纠正固化环、信任阶梯环、机制评审环、园丁巡检环 |
| [05 智能体调用与工具](./docs/05-agent-invocation.md) | crew 线程、subagent、automation、incoming webhook、飞书通道、computer use、Ego Lite、Orca、OpenSkyDrive、模型路由 |
| [06 参考工具与插件说明](./docs/06-reference-tools.md) | pstack 每个被采用的 skill / principle 做什么、怎么装、对应围栏哪条；WorkBuddy 三个技能（S0–S8 / D1–D12 / G1–G12）说明、G↔D 对照、采用/改写/舍弃清单与来源核实 |
| [07 如何使用这套围栏](./docs/07-how-to-use.md) | 三种角色操作手册、新项目 7 步接入、最小可用路径、常见问题 |
| [08 统一 profile 入口与适用性声明](./docs/08-profile-entry.md) | 材料门 vs 必跑 profile 入口、manifest 显式适用清单与 `profile_roots`、可信模块白名单、profile check.py 契约、无数据库纯前端首用验收、`require_acceptance`、六模块集成状态 |
| [09 O01–O10 通用工程交付输出契约](./docs/09-delivery-outputs.md) | 任何接入项目默认执行的 O01–O10 交付清单、状态分列与不可绕过规则、O10 上游回馈流程（脱敏最小反例/回归用例→改规则/模板/检查器→复验→patch+公开 PR/fork→审核/版本/吸收）、模板与正反例 |
| [性能测试实施与验收规范](./docs/performance-testing.md) | 性能预算、测试协议、原始样本、结果、基线、复测、报告与独立验收；API-3S 适用性能方案优先/3s 兜底；基线不等于验收 |

## 来源与致谢

这套方案不是凭空设计的，主要吸收了以下公开实践：

- **Lauren Tan（@poteto）的信任曲线、三根支柱、信任阶梯、约束分层、skill eval、纠正→固化与园丁实践**：公开演讲与社区整理材料启发了本方案的信任模型与自循环设计。相关中文整理见 [信任曲线演讲全文中文版](https://blog.hyperindex.org/poteto-2000-prs-a-month-trust-agents/) 与 [信任阶梯图解](http://haolijie.yryc.wang/LaurenTan_TrustLevelToAgent_WithGrokBot.html)。
- **[pstack](https://github.com/backnotprop/pstack)**（[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack) 的独立镜像，作者 Poteto / Lauren Tan）：提供 `principle-*` 工程原则与 `show-me-your-work`、`correct`、`no-prose`、`blast-radius`、`create-verification-skill`、`swarm` 等 skills。安装方式：`npx skills add backnotprop/pstack`。详见 [06 参考工具与插件说明](./docs/06-reference-tools.md)。
- **WorkBuddy 技能市场三个行为级闸门技能**：
  - `preflight-no-false-start`（AI开工前全自动自检技能，S0–S8 起飞快照，skillId `skill_2104111224655753216`，version 1.0.0，agent_created true，pay_mode 0）；
  - `delivery-no-pseudoblock`（AI交付前全自动自检技能，D1–D12 闸门快照，skillId `skill_2095070772061040640`，version 1.0.0，agent_created true，pay_mode 0）；
  - `delivery-quality-gate`（AI交付质量闸门，G1–G12 行为级交付闸门 + 36 组「反例→正例」改写库，skillId `skill_2118168090122452992`，version 1.0.0，agent_created true，pay_mode 0）。
  三个技能的原文已收录在 [`skills/workbuddy/`](./skills/workbuddy/README.md)（第三方作品，仅作参考，版权归原作者，不在本仓库 MIT 许可范围内）。本方案把 D1–D12 与 G1–G12 去重合并为 **D1–D15**（保留 D1–D12，新增 D13–D15 吸收 G 的非重叠细节与豁免边界）。公开镜像参考：[080115l/preflight-no-false-start-skill](https://github.com/080115l/preflight-no-false-start-skill)、[smiling66652/workbuddy-skill-toolkits](https://github.com/smiling66652/workbuddy-skill-toolkits)、[skills.sh/seawork-labs/delivery-no-pseudoblock](https://skills.sh/seawork-labs/delivery-no-pseudoblock)。详见 [06 参考工具与插件说明](./docs/06-reference-tools.md)。
- **交付质量门流水线（本方案自建）**：验收合同 → 交付物清单（RUN / RESULT / VISUAL / DOC / MODEL / PACKAGE）→ 三路审查 → BLOCKER / MAJOR / MINOR 分级 → 修复-复审 → 门控报告 / 决策 JSON。这条流水线源自真实项目打样沉淀，**不是** WorkBuddy `delivery-quality-gate` 的内容；后者是 G1–G12 行为级交付闸门。

## License

本项目采用 [MIT License](./LICENSE)，版权归 Yang Chen 所有（包括根 `plugin.json` 与 `skills/efe*/` 插件技能）。

`skills/workbuddy/` 下收录的 WorkBuddy 三个技能（`delivery-quality-gate`、`delivery-no-pseudoblock`、`preflight-no-false-start`）为第三方作品，版权归原作者所有，**不在本仓库 MIT 许可范围内**；详见 [`skills/workbuddy/README.md`](./skills/workbuddy/README.md)。
