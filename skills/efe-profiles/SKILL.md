---
name: efe-profiles
description: "EFE 静态与证据 profiles：用统一入口检查后端（Java/RuoYi、严格 MVC、单表使用脚手架 MyBatis-Plus 封装、手写/自定义 SQL 在 Mapper XML、新业务表八字段、建表迁移）、PC 前端（Vue 3 + TypeScript）、小程序（uni-app→mp-weixin）、性能预算与结果、API-3S 接口延迟、O01–O10 交付输出、UI 对比（ui_compare）与流程验证（flow_verify）；区分预检与 --require-acceptance 正式验收。用户要跑工程围栏检查、配置 fence-profiles.json、查看某个 profile 规则、排查退出码 0/1/2/3 或补齐前置工具时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“跑规范检查/静态检查/fence-profiles/前端/后端/小程序/性能 profile/缺工具/环境补齐”时使用。"
---

# EFE · 八项 profiles 检查

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。所有 `check.py` 只读、离线、仅 Python 3.10+ 标准库；**不执行目标项目命令、不联网、不发流量**。一键运行可用 `$efe`（`python3 tools/efe_run.py --root <项目根>`）。

## 适用场景

- 项目接入或运行 `tools/fence_profiles.py`；配置 `fence-profiles.json` / `profile_roots`。
- 需要知道某类工程该跑哪个 profile、退出码含义、预检与正式验收的差别。
- 不适用：真实接口测试、真机/浏览器实测、性能压测——profile 只做静态/证据核对或预算/结果判定，findings 是待核查线索。
- **前置工具缺失**：先运行 `tools/efe_preflight.py`；缺失必需/按栈需要工具时加载 `$efe-env-setup`，先向用户说明将安装什么/包管理器/影响范围并取得确认后再安装，安装后重跑 preflight 与相关 profile 复检并记录证据；**不得静默安装或改全局环境**，失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明并继续可执行的离线检查。

## 八个 profile（固定白名单）

新项目按 `scaffold/README.md` 初始化，使用 `templates/ruoyi-unibest.json`，不是空白 manifest。`backend` 扫 `ruoyi-tdesign`（含 `script/sql`），`pc` 扫 `ruoyi-tdesign/ruoyi-ui`，`miniapp` 扫 `unibest`。`MINI-GEN-01` 表示缺少构建生成的 JSON，不能改判不适用；新表另跑 `--db-mode new`。开发基线见 `docs/standards/` 四份规范。

| profile | 适用 | 关键边界 | 文档 |
| --- | --- | --- | --- |
| `backend` | RuoYi 风格 Java / 严格 MVC / MyBatis-Plus / Mapper XML / 新业务表八字段 / 建表迁移静态检查 | 单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery）；手写/自定义 SQL 只在 Mapper XML；禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除；新业务表 `id bigint NOT NULL` 主键、`tenant_id varchar(20) NOT NULL` 默认强制（`--allow-non-tenant` 显式例外）、审计五字段、`del_flag char(1) NOT NULL DEFAULT '0'`；历史表/非 MySQL 方言自动跳过但新增业务表不豁免；正式验收时必须同时选 `api_latency` 与 `delivery` | `profiles/backend/README.md` |
| `pc` | Vue 3 + TypeScript PC 前端（14 条硬规则） | 支持 `--baseline` 冻结存量、不掩盖新增违规；不替代 `vue-tsc`/ESLint/构建/浏览器实测、UI 交互/五档视口/截图脱敏人工复核；并行见 §2.3 | `profiles/pc/README.md` |
| `miniapp` | uni-app（Vue 2/3）→ `mp-weixin`（默认 unibest） | 不适用原生/其他平台/H5/uni-app x（退出 3）；缺生成 JSON 报 `MINI-GEN-01`；不传 `--dist` 时开发目录估算≠真实发布包体；请求契约/隐私/真机/人工项按规范复核 | `profiles/miniapp/README.md` |
| `performance` | 性能预算 + 结果离线门禁 | 不发流量；`baseline_established` 不是验收，正式验收只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass` | `profiles/performance/README.md` |
| `api_latency` | API-3S 后端接口延迟硬门 | 方案优先 > 人类逐接口授权 > 3s 兜底；不发请求；逐接口报告；`backend` 正式验收必选 | `profiles/api_latency/README.md` |
| `delivery` | O01–O10 交付输出清单（非 D16） | 核对索引/状态分列/证据路径/独立审核/O10 回馈；正式验收必选 | `profiles/delivery/README.md` |
| `ui_compare` | UI 对比像素门禁（O03） | 读取 `ui-compare/manifest.json`；真实 PNG 逐像素差异、显式阈值、签认区域；不启动浏览器/不生成截图；退出 `0/1/2` | `profiles/ui_compare/README.md` |
| `flow_verify` | 流程验证证据门禁（O04） | 读取 `flow-verification/plan.json`+`results.json` 或 `flow-evidence.json`；失败/缺测/模拟分列；不执行目标项目代码；退出 `0/1/2` | `profiles/flow_verify/README.md` |

## 与验证 skill / playbooks 的分层（不新增 profile）

- 八项 profiles 是**静态/证据门禁层**（只读、离线、固定白名单，不新增第九个 profile）；真实驱动与取证由项目本地验证 skill + 行为级 feature map 承担（`$efe-verify`，`templates/verify-*.md`），再交给 `ui_compare`/`flow_verify`/`performance`/`api_latency`/`delivery` 做证据门禁。
- 任务型工作流（feature / bug-fix / investigation / refactor / perf / visual parity / PR / overnight 等）按 `$efe-playbooks` 执行；理解与架构批判用 `$efe-how`；属性/对抗验证用 `$efe-adversarial`（可选工具）；原则见 `docs/10-engineering-principles.md`。这些都不改变 profiles 白名单、退出码与正式验收规则。
- `profiles/backend`、`pc`、`miniapp` 静态预检 ≠ 完整验收；`ui_compare`/`flow_verify` 只做证据门禁 ≠ 人工 O03/O04 审核；`$efe-verify`/playbooks 也不替代 `fence_profiles.py` 与人工审批。

## 命令

```bash
# 只跑项目显式声明的必跑 profile（预检；acceptance_satisfied=false）
python3 tools/fence_profiles.py --root <目标根> --manifest fence-profiles.json --json

# 正式验收：必跑 profiles + 材料门（显式 --require-acceptance）
python3 tools/fence_profiles.py --root <目标根> --manifest fence-profiles.json \
  --require-acceptance --decision <QUALITY_GATE_DECISION.json> --expected-head <sha> --json

# 单独运行某个 profile
python3 profiles/<name>/check.py --root <只读目标目录> --json

# 八 profile 合成示例（先复制到工具仓之外；工具仓与目标根必须分离）
cp -R examples/all-profiles /tmp/all-profiles
python3 tools/fence_profiles.py --root /tmp/all-profiles --require-acceptance --json
```

`fence-profiles.json` 字段：`schema_version: 1`、`profiles`（白名单子集，空数组退出 3）、可选 `profile_roots`（键须为已选 profile，值为 `--root` 内相对子目录）、`require_acceptance`、`decision`、`expected_head`、`notes`。未知字段/越界/缺目录退出 2。模板见 `templates/fence-profiles.json`，示例见 `examples/all-profiles/`。

## 退出码与硬边界

- `0` pass（`checked > 0` 且无 findings；仅表示所跑检查通过）；`1` fail（有 findings 或声明与结果矛盾）；`2` error/参数/路径越界/缺可信模块；`3` not_applicable（**不是通过**）。
- 工具仓固定白名单，只从工具仓加载 `profiles/<name>/check.py`；`--root` 不得等于、包含或被包含于工具仓。
- 预检退出 `0` 不等于正式验收：未开启 `require_acceptance` 时顶层 `acceptance_satisfied=false`，未要求的 `api_latency_satisfied`/`delivery_satisfied=false`；正式验收必须显式 `--require-acceptance` 或 manifest `require_acceptance: true`。
- 正式验收强制：必须选并通过 `delivery`；选 `backend` 时必须选并通过 `api_latency`。`ui_compare`/`flow_verify` 不强制选择，但选择后必须通过，且不能替代人工 O03/O04 审核。
- 静态检查不替代真实接口测试、构建、浏览器/真机实测、业务正确性与人工签认；发现项按修复建议处理，不得手改通过。

## 必须运行脚本与人工审批

- 必须运行 `tools/fence_profiles.py`（以及需要时 `tools/fence_gate.py` / `tools/efe_run.py`）；CI 见 `.github/workflows/fence-ci.yml` 与 `docs/08-profile-entry.md`。
- 规则调整、豁免、baseline 冻结与验收放行须人工确认；不能靠省略 manifest 字段或删除 profile 降级。
- 细则：`docs/08-profile-entry.md`、`profiles/README.md`、各 profile `README.md`、`docs/10-engineering-principles.md`、`skills/efe-env-setup/SKILL.md`。
