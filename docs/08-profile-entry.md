# 08 统一 profile 入口与适用性声明

> 本文定义项目规范 / 性能等「必跑 profile」的统一入口、项目显式适用清单、可信模块白名单，以及「无数据库纯前端」首用验收的显式 N/A 机制。
>
> 当前仓库已集成八个正式模块：`profiles/backend/`、`profiles/pc/`、`profiles/miniapp/`、`profiles/performance/`、`profiles/api_latency/`、`profiles/delivery/`、`profiles/ui_compare/`、`profiles/flow_verify/`；不以临时假实现替代。

## 1. 两个入口的分工

新建项目用 [双包清单](../templates/ruoyi-unibest.json)，由 [初始化器](../scaffold/README.md) 写入项目根。`backend` 和 `api_latency` 指向 `ruoyi-tdesign`，`pc` 指向 `ruoyi-tdesign/ruoyi-ui`，`miniapp` 指向 `unibest`，`delivery` 指向 `.`。数据库由 `backend` 检查，不新增 profile。通用空模板和合成示例不是应用脚手架。

| 入口 | 作用 | 是否执行必跑项 | 退出码 |
| --- | --- | --- | --- |
| [`tools/fence_gate.py`](../tools/fence_gate.py) | **只看材料**：校验 decision / report / contract / handoff / decision-log / ledger / ownership / evidence / head / 阈值 / 适用性声明 | 否；不执行任何 profile 或目标项目脚本 | `0` 材料自洽且声明 `pass=true`；`1` 门禁拒绝；`2` 输入/用法/路径越界；`3` 声明 `pass=false` 且材料自洽 |
| [`tools/fence_profiles.py`](../tools/fence_profiles.py) | **执行必跑项**：读取项目显式 manifest，按固定白名单运行选中的可信 `profiles/<name>/check.py`；若配置了 `decision`（manifest 或 `--decision`），同时运行材料门 | 是；只运行工具仓 `profiles/` 下的可信模块，不执行目标项目的命令或脚本 | `0` 全部选中 profile 通过且材料门（若配置）通过；`1` profile fail / 空扫 / 声明与结果矛盾 / 无效输出，或材料门拒绝/关闭；`2` 输入/配置/安全错误、缺可信模块、材料门输入错误；`3` 未声明适用 profile，或选中 profile 返回 `not_applicable` |

**边界**：

- `fence_gate.py` 退出 `0` 只表示材料自洽，不代表业务验收、合并批准或真实对接通过；`--json` 固定输出 `business_acceptance: not_determined`。
- `fence_profiles.py` 退出 `0` 只表示项目显式声明的必跑 profile（以及配置的材料门）通过；同样固定输出 `production_acceptance: not_determined`。预检（未开启 `require_acceptance` / `--require-acceptance`）可退出 `0` 并保留单 profile 的 `acceptance_ok` / `acceptance_status`，但顶层 `acceptance_satisfied=false`，未要求的 `api_latency_satisfied` / `delivery_satisfied` 也为 `false`；正式验收必须显式开启，不能靠省略字段降级。
- 没有项目数据 / 没有选中任何 profile 时不能记为生产通过：空 `profiles` 返回 `not_applicable`（退出 `3`）。
- 不修改真实 CI 配置；下面的 CI 片段只是调用示例，由项目 owner 决定是否接入。

## 2. 项目显式适用清单（manifest）

默认读取 `--root` 下的 `fence-profiles.json`，也可用 `--manifest` 指定（必须位于 `--root` 内，拒绝 `..` / 绝对路径 / 符号链接逃逸）。

```json
{
  "schema_version": 1,
  "profiles": ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"],
  "profile_roots": {
    "backend": "backend",
    "pc": "pc",
    "miniapp": "miniapp",
    "performance": ".",
    "api_latency": "api_latency",
    "delivery": "delivery",
    "ui_compare": ".",
    "flow_verify": "."
  },
  "require_acceptance": false,
  "decision": "verification/lane-a/slice-1/QUALITY_GATE_DECISION.json",
  "expected_head": "0123456789abcdef0123456789abcdef01234567",
  "notes": "项目显式声明八个 profile 及各自子目录；不是生产证据"
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `schema_version` | 是 | 固定整数 `1` |
| `profiles` | 是 | 项目显式声明的适用清单；元素只能是固定白名单 `backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`，不得重复；空数组表示未声明任何适用项（退出 `3`，非通过） |
| `profile_roots` | 否 | 对象，键必须是已选中的白名单 profile，值为 `--root` 内的相对子目录（默认 `.`）；用于多模块项目把 backend/pc/miniapp/performance/api_latency/delivery/ui_compare/flow_verify 分别指向各自工程根。拒绝绝对路径、盘符、UNC、`..`、NUL/换行与符号链接逃逸；目录不存在或不是目录退出 `2`（`E_PROFILE_ROOT`） |
| `require_acceptance` | 否 | 布尔，默认 `false`；项目硬门要求验收时设 `true`（或在命令行传 `--require-acceptance` 强制开启，覆盖 manifest `false` / 省略）。正式验收时只接受有明确 acceptance 预算与达标结果的 profile 通过（如 performance 的 `actual_conclusion=pass` 且 `expected_conclusion=pass`）；`baseline_established` 仅可运行、不算验收；没有 profile 报告 acceptance 结论也不能通过。**正式验收时必须同时选择并通过 `delivery`（O01–O10）；选择 `backend` 时还必须同时选择并通过 `api_latency`（API-3S）**，否则 `E_DELIVERY_REQUIRED` / `E_API_LATENCY_REQUIRED`，整体非零。预检（`false`/省略且未传 `--require-acceptance`）时 `backend` 仍可独立做代码静态预检，但统一入口明确警告“非接口验收”，且 `acceptance_satisfied=false`、未要求的 `*_satisfied=false` |
| `decision` | 否 | 材料门 `QUALITY_GATE_DECISION.json` 路径；提供后 `fence_profiles.py` 会同时运行 `fence_gate.py`；`--decision` 可覆盖 |
| `expected_head` | 否 | 非 git 目标根运行材料门时需要的被测 head SHA；`--expected-head` 可覆盖；提供 `expected_head` 必须同时有 `decision` |
| `notes` | 否 | 说明文字 |

- 未知字段、类型错误、未知 profile、重复 profile、`profile_roots` 含未知/未选中 profile、缺失 manifest、manifest 或 `profile_roots` 路径越界均退出 `2`。
- 项目不能通过 manifest 指定任意模块路径；模块路径由工具仓固定白名单决定；`profile_roots` 只能指向 `--root` 内的子目录，且每个子目录仍须与工具仓分离。
- 模板见 [`templates/fence-profiles.json`](../templates/fence-profiles.json)，示例见 [`examples/fence-profiles.example.json`](../examples/fence-profiles.example.json)、[`examples/fence-profiles.performance.example.json`](../examples/fence-profiles.performance.example.json) 与八 profile 合成示例 [`examples/all-profiles/`](../examples/all-profiles/README.md)。

## 3. 可信 profile 模块契约

每个白名单目录必须同时包含：

```text
profiles/<name>/
├── check.py       # 必跑检查入口
├── test_check.py  # 模块自身正反例回归
└── README.md      # 规则 ID、检查范围、边界与运行说明
```

`<name>` ∈ `backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`。`fence_profiles.py` 只从**工具仓**的 `profiles/<name>/` 加载，不读取目标项目里的同名目录；缺失任一文件即退出 `2`（缺包）。

### 3.1 调用方式

```bash
python check.py --root <该模块的只读目标目录> --json
```

- 只读、离线；不得修改 `--root` 下的文件，不得联网，不得发流量。
- 不执行目标项目的命令或脚本；`check.py` 自身是可信工具代码，只读取目标根下的文件。
- `fence_profiles.py` 以 `cwd=profiles/<name>/` 启动 `check.py`，清理 `PYTHONPATH` / `PYTHONHOME` / `PYTHONSTARTUP`，设置 `PYTHONDONTWRITEBYTECODE=1`、`PYTHONNOUSERSITE=1`，避免目标项目通过 Python 路径注入代码。
- `performance` 目录的职责是**预算 + 结果**（读取预算、采集结果、核对阈值），不是发流量、压测或调用目标项目命令。

### 3.2 stdout JSON 契约

stdout 必须是单个 JSON 对象，至少包含：

```json
{
  "profile": "pc",
  "status": "pass",
  "checked": 12,
  "findings": [
    {
      "rule": "PC-001",
      "path": "src/pages/login.tsx",
      "line": 42,
      "message": "修复建议：改为显式错误分支"
    }
  ]
}
```

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| `profile` | string | 必须等于被选中的白名单名 |
| `status` | string | `pass` / `fail` / `error` / `not_applicable` |
| `checked` | int | 非负整数；`pass` / `fail` 时不得为 `0`（空扫） |
| `findings` | array | 每项含 `rule`（非空规则 ID）、`path`（相对路径，拒绝绝对路径 / 盘符 / UNC / `..`）、`line`（非负整数；`0` 表示文件级）、`message`（非空修复建议） |

**退出码与 status 必须一致**：

| status | 退出码 | 附加约束 |
| --- | --- | --- |
| `pass` | `0` | `checked > 0` 且 `findings` 为空 |
| `fail` | `1` | `checked > 0` 且 `findings` 非空 |
| `error` | `2` | 执行异常；`checked` 可为 `0` |
| `not_applicable` | `3` | `findings` 为空；选中后整体仍非零 |

以下情况均视为**声明与结果矛盾**或无效输出，`fence_profiles.py` 退出 `1`（`declaration_consistent=false`）：`profile` 名不符、退出码与 status 不一致、`pass` 但 `checked=0` 或 `findings` 非空、`fail` 但 `checked=0` 或 `findings` 为空、`not_applicable` 但 `findings` 非空、findings 字段类型/路径非法、stdout 不是有效 JSON 等。

## 4. 安全边界与一键运行

- **固定可信模块白名单**：只允许 `backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`；manifest 不能引入其他名字或路径。
- **工具自身与被扫根分离**：`--root` 不得等于、包含或被包含于工具仓根目录；否则退出 `2`（`E_SEPARATION`）。`profile_roots` 指定的每个子目录也必须位于 `--root` 内且与工具仓分离。工具仓与目标项目应分开检出/部署。
- **不执行目标项目命令或脚本**：只读取目标根的 manifest JSON；只启动工具仓 `profiles/<name>/check.py` 与 `tools/fence_gate.py`；不执行目标根下的 `check.py`、`sitecustomize.py`、构建脚本或测试命令。
- **只读离线**：runner 不写目标根；profile 模块契约要求只读离线；`performance` 不发流量。
- **一键运行**：

```bash
# 1) 只看材料（不执行必跑项）
python3 tools/fence_gate.py --root /path/to/project \
  --decision verification/lane-a/slice-1/QUALITY_GATE_DECISION.json --json

# 2) 只跑项目显式声明的必跑 profile（预检；不校验材料门，不声称正式验收）
python3 tools/fence_profiles.py --root /path/to/project \
  --manifest fence-profiles.json --json

# 3) 正式验收：必跑 profile + 材料门（显式 --require-acceptance；manifest 里也写了 decision 时可省略 --decision）
python3 tools/fence_profiles.py --root /path/to/project \
  --manifest fence-profiles.json --require-acceptance \
  --decision verification/lane-a/slice-1/QUALITY_GATE_DECISION.json \
  --expected-head <被测 head> --json

# 4) 八 profile 合成示例（先复制到工具仓之外；工具仓与被扫根必须分离）
cp -R examples/all-profiles /tmp/all-profiles
python3 tools/fence_profiles.py --root /tmp/all-profiles --require-acceptance --json
```

目标项目的 CI 调用示例（由项目 owner 决定是否接入；**本仓库自身测试 CI** 见 `.github/workflows/fence-ci.yml`，只跑公开合成示例，不联网业务/私有数据）：

```yaml
# 示例片段：由项目 owner 决定是否接入
- name: engineering-fence
  run: |
    python3 tools/fence_profiles.py \
      --root . \
      --manifest fence-profiles.json \
      --require-acceptance \
      --decision verification/lane-a/slice-1/QUALITY_GATE_DECISION.json \
      --expected-head "$TESTED_HEAD" --json
```

### 4.1 `fence_profiles.py` 输出

`--json` 输出包含：

```json
{
  "schema_version": 1,
  "entry": "fence_profiles",
  "root": "/path/to/project",
  "manifest": "fence-profiles.json",
  "selected": ["pc"],
  "profile_roots": {"pc": "."},
  "profiles": [
    {"profile": "pc", "root": ".", "status": "pass", "exit_code": 0, "checked": 12, "findings": [], "consistent": true, "errors": [],
     "acceptance_ok": null, "acceptance_status": "not_reported", "acceptance_errors": []}
  ],
  "gate": {"status": "not_checked", "exit_code": null, "errors": [], "warnings": []},
  "declaration_consistent": true,
  "status": "pass",
  "exit_code": 0,
  "production_acceptance": "not_determined",
  "scope": "profiles_only",
  "acceptance_required": false,
  "acceptance_satisfied": false,
  "api_latency_required": false,
  "api_latency_satisfied": false,
  "delivery_required": false,
  "delivery_satisfied": false,
  "errors": [],
  "warnings": [
    "未配置 decision，仅执行 profile 检查，未校验材料门；不能据此声称材料门通过",
    "未开启 require_acceptance：仅执行预检，acceptance_satisfied=false；正式验收必须设置 require_acceptance=true 或使用 --require-acceptance，并同时选择并通过 delivery（选择 backend 时还需 api_latency）"
  ]
}
```

- `gate.status`：`not_checked` / `pass` / `fail` / `error` / `closed`（材料门 `pass=false`）。
- `profile_roots`：本次每个选中 profile 实际使用的相对根目录（默认 `.`）；每个 profile 结果也带 `root` 字段。
- `scope`：`profiles_only`（未配置 decision）或 `profiles_and_material_gate`（同时校验材料门）。
- `production_acceptance` 固定 `not_determined`；任何入口都不能把机器检查结果写成业务验收/生产通过。
- `declaration_consistent` 为 `false` 时表示 profile 声明与结果矛盾或输出无效。
- `acceptance_required` 来自 manifest `require_acceptance` 或命令行 `--require-acceptance`（任一为真即正式验收；CLI 可覆盖 manifest `false` / 省略）。`acceptance_satisfied` 仅在 `acceptance_required=true`、选中 profile 中至少一个报告 `actual_conclusion=pass` 且 `expected_conclusion=pass`、所有报告结论的 profile 都达标，且必需的 `delivery`（以及选择 `backend` 时的 `api_latency`）也通过时为 `true`。预检（未开启正式验收）恒为 `false`；`baseline_established`、`stage_only` 不算验收。
- `api_latency_required` / `api_latency_satisfied`：仅正式验收且选择 `backend` 时 `required=true`，必须同时选择并通过 `api_latency`；否则 `E_API_LATENCY_REQUIRED`。未要求/未跑时 `satisfied=false`，不得把未跑读成满足。
- `delivery_required` / `delivery_satisfied`：仅正式验收时 `required=true`，必须同时选择并通过 `delivery`（O01–O10）；否则 `E_DELIVERY_REQUIRED`。未要求/未跑时 `satisfied=false`，不得把未跑读成满足。
- 每个 profile 结果含 `acceptance_ok`（`true`/`false`/`null`）、`acceptance_status`（`accepted`/`baseline_only`/`not_accepted`/`missing`/`not_reported`）与 `acceptance_errors`。

### 4.2 已集成模块的关键语义

#### backend（RuoYi 风格 Java / MyBatis-Plus / Mapper XML / 建表迁移）

- 只读静态检查 Spring Boot + MyBatis / MyBatis-Plus 风格后端工程：严格 MVC 单向分层（`BE-LAYER-001..008`，含禁止 Controller 依赖 ServiceImpl）、BO/VO、参数校验、Sa-Token 鉴权、统一响应、分页、事务、实体、SQL 位置与参数化、Mapper XML、MySQL 新表 DDL 与迁移安全。
- **用户硬约束**：单表 CRUD、条件查询、分页、批量、逻辑删除直接使用脚手架 MyBatis-Plus 封装（`BaseMapperPlus`、`IService`/`ServiceImpl`、`LambdaQueryWrapper`/`Wrappers`、`PageQuery`）；复杂/自定义 SQL 与所有手写 SQL 放 Mapper XML。禁止注解/Provider SQL、Java 字符串 SQL、JDBC/SqlSession（`BE-SQL-001`）、Wrapper 原始 SQL 片段（`BE-SQL-002`）、无条件 Wrapper 更新/删除（`BE-SQL-003`）、Mapper XML 内 DDL（`SQL-XML-005`）；`SQL-XML-006` 只要求手写 Mapper 方法在 XML 有语句，继承/覆盖的 `BaseMapperPlus`/`IService` 内置方法不要求 XML。
- 新业务表八字段：`id bigint NOT NULL` 主键（禁自增、主键必须为 `id`，`DB-DDL-014`）、`tenant_id varchar(20) NOT NULL`（`DB-DDL-011`，默认强制，仅 `--allow-non-tenant` 显式例外且需人工确认；`--require-tenant` 为兼容旧参数）、审计五字段（`DB-DDL-002/015`）、`del_flag char(1) NOT NULL DEFAULT '0'`（`DB-DDL-009`）；表/列注释、`datetime`、`utf8mb4`/InnoDB 等同时检查。`examples/minimal` 与 `examples/all-profiles/backend` 已按严格规范更新为合规样例；`examples/violating` 覆盖 28 条规则；模块自测 62 个用例。
- 历史表/非 MySQL 方言不强行套新库 DDL 规则：`--db-mode legacy` 跳过 `DB-DDL-*` 设计规则；`auto` 检测到 MySQL `ALTER TABLE` 时推断为 legacy，但仍检查 `script/sql/update/mysql/` 增量新表；Oracle/PostgreSQL/SQL Server 方言文件跳过 DDL 规则并在 `rules_skipped["DB-DIALECT"]` 说明。`--exclude` 可排除历史脚本/生成目录。新增业务表不因历史表豁免。
- 静态 findings 是待核查线索，不是全部已证实缺陷；不启动应用、不连接数据库、不执行 SQL、不做压测，不替代 `MANUAL-01`～`MANUAL-06` 与人工验收（含租户拦截器实际 SQL、逻辑删除/恢复与唯一键、物理删除白名单、非 MySQL 方言等价性）。
- 选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `api_latency`（API-3S）与 `delivery`（O01–O10）；预检时 `backend` 仍可独立做代码静态预检，但统一入口明确警告“非接口验收”且 `acceptance_satisfied=false`。

#### pc（Vue 3 + TypeScript PC 前端）

- 只读静态检查 Vue 3 + TypeScript PC 管理端：API 分层（页面不直接发请求、API 模块统一走 `@/utils/request`、页面不直接引入 request）、SFC 脚本 TypeScript、样式 scoped、`v-for` key、`v-if` 与 `v-for` 互斥、路由懒加载、定时器/监听清理、ECharts/Lodash 按需引入、禁止动态执行与直接 HTML 注入、禁止 `@ts-nocheck`、权限指令非空数组等 14 条硬规则。
- 支持 `--baseline <baseline.json>` 按 `(rule, path)` 计数冻结识别后的存量债务，只拦截新增违规；baseline 是迁移工具，不应把新代码违规写入 baseline，也不能替代 `vue-tsc`、ESLint/Prettier/Stylelint、构建包体、浏览器性能与真实接口联调。`docs/standards/pc.md` 已按 `ruoyi-ui` 真实目录/版本/请求返回契约与上一版 UI 交互规范（LAYOUT/DIALOG/STATE/RESP/INT/SHOT）重写，明确静态 14 条与人工/实测边界（含五档视口、焦点/状态、截图脱敏、请求层错误与 Long ID 契约）。
- `--root` 可指向单个 PC 工程根，或包含 PC 子工程的父目录（自动发现深度 2 层）；根目录本身是 uni-app/小程序、Vue 2 或无法识别时返回 `not_applicable`（退出 `3`），不会假绿。多模块项目建议用 manifest `profile_roots` 明确指向 PC 工程根。
- **并行模式**：多个 agent 并行时，每个 agent 使用独立 `git worktree`/分支与页面/模块所有权；`src/router/**`、API client、共享 `types`、`package.json` 与依赖锁文件等共享文件单写端或串行协调；独立 dev server 端口与严格端口模式、独立构建输出与 Vite 缓存、独立浏览器 profile/上下文与测试账号或 mock（Ego 仅作浏览器工具，不同 Space 不等于登录/Profile 隔离）；各自运行 `pc/check.py`、typecheck、lint、单测、build 与浏览器回归并保留独立证据；汇合后重建同一版本跑全量检查、交叉回归与 UI 同状态对比，任一失败整体不通过。`pc/check.py` 是静态预检，`--baseline` 只冻结存量、不能掩盖新增违规，不等于真实接口/浏览器/性能验收。详见 [`profiles/pc/README.md`](../profiles/pc/README.md) 第 2.3 节与 [`skills/efe-pc-parallel/SKILL.md`](../skills/efe-pc-parallel/SKILL.md)。

#### performance（预算 + 结果，不发流量）

- 模块只读取 `performance/` 下的预算、计划、原始样本、结果、基线、复测与报告；不发起负载、不联网、不执行被扫文件中的命令。
- `--root` 可指向项目根（其下有 `performance/`）或直接指向包含 `plan.json` 的 `performance/` 目录。
- **`status=pass` / 退出码 `0` 不等于验收**：`baseline` 模式会返回 `status=pass`、`actual_conclusion=baseline_established`，这只是建立基线、可运行，不是验收通过。
- 项目硬门要求正式验收（`require_acceptance=true` 或 `--require-acceptance`）时，只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass`（对应 `plan.mode=acceptance`、明确 acceptance 预算/阈值与达标结果）；`baseline_established`、`fail`、`invalid`、`insufficient_evidence` 或缺少结论字段均非零（`E_ACCEPTANCE_REQUIRED`）。
- 预检（未开启正式验收）时，baseline 结果可作为「可运行」通过 profile 检查，但 `acceptance_satisfied=false`、未要求的 `*_satisfied=false` 并输出警告，仍不得当作验收；`production_acceptance` 固定 `not_determined`。
- 正式验收时还必须同时选择并通过 `delivery`（O01–O10）；选择 `backend` 时还必须同时选择并通过 `api_latency`（API-3S）；不得靠省略字段降级。
- 性能测试实施与验收规范见 [`docs/performance-testing.md`](./performance-testing.md)。

#### api_latency（API-3S 后端接口性能硬门）

- 独立硬门，不是 D16；覆盖全量后端 API 盘点（`api-inventory.csv` 的 `method,route,owner`）与逐接口原始样本（`api-samples.csv` 的 `method,route,sample_id,elapsed_ms,http_status,business_ok,timed_out`）；不发起请求、不连库、不联网。
- **3s 是通用兜底，不是不可覆盖的叠加上限**：先按已生效、可核对且适用于该接口/场景的性能测试方案，严格采用其范围、阈值、比较符、统计口径与条件（更严或更宽均照办，例如明确只按 P95 验收时不再按逐次 3s 否决）；方案未规定响应时间且无人类逐接口授权时，才按单次端到端 `<=3000ms`（原始精度十进制毫秒；恰好 3000 通过）。
- 放宽只能来自可追溯的人类确认方案或逐接口人类授权；不能由 worker 自填、不能把示例当批准；业务正确性、HTTP 2xx、超时、漏测不能放宽；适用方案无效/无法验证/证据不足/要求冲突列待核实，不退回 3s 判通过。
- 逐接口中文报告列判定依据、版本/出处、实际结果、超限、失败、漏测、例外、打回理由与同场景复测要求；原始失败保留。
- 选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `api_latency`；预检时 `backend` 仍可独立做代码静态预检，但统一入口明确警告“非接口验收”且 `acceptance_satisfied=false`。
- 细则见 [`profiles/api_latency/README.md`](../profiles/api_latency/README.md) 与 [`docs/performance-testing.md`](./performance-testing.md)。

#### delivery（O01–O10 交付输出清单）

- 独立交付清单，不是 D16，不修改 D1–D15；核对 `delivery-outputs.json` 的 O01–O10 顺序、状态分列、证据路径、独立审核与 O10 上游回馈字段。
- 未测、模拟、不适用（说明理由）、失败与通过分列；`fail`/`blocked`/`not_run`/`simulated` 或 `review_status != approved` 时不得宣称验收通过；对确实不存在的对象仍保留该行并写可复核依据，不能以 N/A 随意整组跳过；O01 不得 N/A；O10 N/A 仅允许 `no_upstream_change=true` + `rationale`。
- `report_stage=stage` 材料自洽时 `actual_conclusion=stage_only`，不是验收通过；`report_stage=acceptance` 要求 O10 已提交公开 PR（`open`/`merged`/`closed`），本地 patch 不是已提 PR，已提交 PR 不等于已合并。
- 正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `delivery`；否则 `E_DELIVERY_REQUIRED`。细则、模板与 O10 上游回馈流程见 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md) 与 [`profiles/delivery/README.md`](../profiles/delivery/README.md)。

#### ui_compare（UI 对比像素门禁 / O03）

- 读取 `<root>/ui-compare/manifest.json`，真实解码 PNG（8-bit RGB/RGBA/灰度，非隔行）并逐像素比较 `reference` 与 `actual`；按**显式阈值**判定（用例级 `max_diff_ratio` 或 `defaults.max_diff_ratio`，无隐式默认阈值）；支持可追溯的 `approved_differences` 矩形签认（`id/region/reason/approved_by/approved_at`，禁止整图豁免/伪签认/越界）。
- 输出逐用例中文摘要 `summary_zh` 与统一入口契约字段 `profile` / `status` / `checked`（用例数）/ `findings`；退出码 `0` pass / `1` fail（含缺图/尺寸不一致/超阈值/声明矛盾/空 cases 等）/ `2` error（清单/参数/路径错误）。
- 不启动浏览器、不生成截图、不执行目标项目代码；截图由 Ego / computer use 等在同一页签、同一状态、同一视口、正常业务流下采集并脱敏；像素一致不等于业务流程/交互/权限通过，O03 仍需人工核对布局、列序、面板位置与流程。
- 不强制选择；选择后必须通过。细则见 [`profiles/ui_compare/README.md`](../profiles/ui_compare/README.md)。

#### flow_verify（流程验证证据门禁 / O04）

- 读取 `<root>/flow-verification/plan.json` + `results.json`（或单一文件 `flow-evidence.json`），校验流程/步骤齐全、required 步骤全部 `pass`、无 `fail/blocked/skipped/not_run/模拟`、证据存在且非空非占位、声明 `sha256`/`size_bytes` 与实际一致、声明结果与实际明细一致，并按失败/阻塞/跳过/未测/模拟/缺证/占位/hash 不一致/矛盾分列。
- 输出中文摘要 `summary_zh` 与统一入口契约字段 `profile` / `status` / `checked`（步骤数）/ `findings`；退出码 `0` pass / `1` fail / `2` error（计划/结果/参数/JSON 错误）。
- 不启动浏览器、不调用目标系统 API、不执行目标项目代码；真实流程由 Ego / Playwright / computer use / API 脚本按 `plan.json` 执行并产出结果与证据；流程覆盖与证据业务含义仍需人工审核。
- 不强制选择；选择后必须通过。细则见 [`profiles/flow_verify/README.md`](../profiles/flow_verify/README.md)。

#### miniapp（仅 uni-app → mp-weixin）

- 适用 `mp-weixin` 目标的 uni-app 工程。常规入口为 `pages.json` + `manifest.json`；[unibest](standards/miniapp.md) 原包只有 `pages.config.ts` + `manifest.config.ts` 时运行源码检查，缺生成配置报 `MINI-GEN-01`（退出 1），授权构建后须重跑全部规则。微信原生、纯 H5/App、其他平台、uni-app x 或无法识别的目录退出 `3`，不是通过。
- 默认 18 条静态规则 + 提供 `--dist` 时 19 条（含 `MINI-REQ-01/02`、`MINI-PRIVACY-01..03`、`MINI-SEC-01`、`MINI-RES-01..03`、`MINI-VUE-01` 等）与 `MANUAL-01..11` 人工项；`docs/standards/miniapp.md` 已按 unibest 4.0.0 真实路径/版本/请求层与上一版规范重写，明确 `http.ts` 业务错误仍 resolve、RuoYi `TableDataInfo` 与原包取 `data` 的响应契约差异、`httpRequest` 元组、`useUpload.ts` 直接 `uni.uploadFile` 被 `MINI-REQ-01` 报出、`login.ts` logout 方法与 Java 后端 POST 不一致、生成 JSON 缺失等兼容事实与修正要求。
- 默认调用 `python check.py --root <项目根> --json` 不传 `--dist`：`MINI-RES-01` 只是开发目录静态资源估算，**不能当作真实发布包体积**；`MINI-RES-03` 需要构建产物 `--dist <dist/build/mp-weixin>` 才会执行，`MANUAL-11` 会提示未测量构建产物包体。
- `fence_profiles.py` 对 miniapp `pass` 会输出警告，提醒未提供 `--dist` 时开发目录估算不能当作真实发布包体积；真实发布包体需由项目在构建后用 `--dist` 复测。
- 静态检查不替代真机验证、接口联调、隐私协议配置、业务验收、性能实测与视觉验收。
- **并行模式**：多个 agent 并行时，每个 agent 使用隔离工作区、独立构建输出、独立无头运行时、独立模拟登录及存储、独立网络 mock 与各自证据；汇合后必须重建同一版本做交叉回归，任一失败整体不通过。`mp-headless-runtime@1.6.0` 是可选工具（非微信官方），合成 uni-app Vue 2 → mp-weixin 双进程已跑通，但不等于真实客户工程或微信验收；原生能力、真实渲染、登录支付仍在开发者工具和真机另验。不新增默认依赖或必须使用该工具的硬要求，不引入内部路径和项目资料，不修改 ego（ego 继续用于浏览器，并非替换）。可复跑合成 PoC 源码见 [`examples/miniapp-parallel-poc/`](../examples/miniapp-parallel-poc/README.md)（仓库只收录源码与脚本，运行产物与截图由本地复跑生成）。详见 [`profiles/miniapp/README.md`](../profiles/miniapp/README.md) 第 1.1 节。

## 5. 无数据库纯前端首用验收（显式 N/A）

默认 `strict` 策略不变：所有必需指标不得以 `N/A` 作为通过。只有**显式声明**且 decision 与验收合同一致时，才允许对确实不涉及的领域项填 `N/A`。

### 5.1 允许的 profile 与 N/A 范围

| `applicability.profile` | 允许声明为 N/A 的项 | 适用场景 |
| --- | --- | --- |
| `strict`（默认） | 无 | 原有项目严格策略；所有必需项必须通过 |
| `generic` | `硬约束 HC-01～HC-14` | 通用模块未定义 HC-01～HC-14 约束集，避免与 HC 编号绑定 |
| `no_database_frontend` | `写集 / 事务 / 回读`、`DELETE 白名单`、`模拟标记`、`硬约束 HC-01～HC-14` | 无数据库的纯前端（纯 PC / 小程序等），确实无写集、无 DELETE、无模拟对接、未定义 HC 约束集 |

- `no_database_frontend` 的 `scope` 必须明确写明「无数据库 / 无 DB / 不连接数据库 / 不涉及数据库」等范围，并至少声明一个无数据库领域项（写集 / DELETE / 模拟标记）为 N/A。
- `脱敏`、`feature map 覆盖`、`覆盖率`、`构建 / 单测`、`BLOCKER`、`MAJOR` 等仍为必需项，不能借 `no_database_frontend` 填 N/A。
- 未声明 `applicability` 或声明为 `strict` 时，任何必需项 N/A 仍被拒绝；不能靠随意 N/A 绕过。
- `硬约束 HC-01～HC-14` 声明 N/A 时，decision 的 `hard_constraints_green` 不再强制为 true；报告 §7.1 的 HC 行必须写明范围/理由（不能只填「不适用」/「无」）。

### 5.2 decision JSON 与合同 §2.4 必须一致

decision JSON 增加可选对象 `applicability`：

```json
{
  "applicability": {
    "profile": "no_database_frontend",
    "scope": "纯 PC 前端，无数据库、无写集、无 DELETE、无模拟对接",
    "na_items": [
      {"item": "写集 / 事务 / 回读", "reason": "无数据库写入"},
      {"item": "DELETE 白名单", "reason": "无数据库删除"},
      {"item": "模拟标记", "reason": "无第三方模拟对接"},
      {"item": "硬约束 HC-01～HC-14", "reason": "通用前端项目未定义 HC-01～HC-14 约束集"}
    ]
  }
}
```

验收合同 §2.4 必须写同样的项目类型、适用范围、不适用项与理由：

```markdown
### 2.4 适用性与不适用项（仅显式声明时生效）

- 项目类型：`no_database_frontend`
- 适用范围：`纯 PC 前端，无数据库、无写集、无 DELETE、无模拟对接`

| 不适用项 | 理由 |
| --- | --- |
| 写集 / 事务 / 回读 | 无数据库写入 |
| DELETE 白名单 | 无数据库删除 |
| 模拟标记 | 无第三方模拟对接 |
| 硬约束 HC-01～HC-14 | 通用前端项目未定义 HC-01～HC-14 约束集 |
```

校验器会核对：

- decision `applicability.profile` 与合同 §2.4 项目类型一致；
- 适用范围一致；不适用项集合与逐项理由一致；
- 报告 §4 对应行判定为 `N/A`，且证据列写明范围/理由（不能只填「不适用」）；
- 报告 §7.1 HC 行（若声明 HC N/A）写明范围/理由；
- 未声明的必需项仍不得 N/A；声明了 N/A 但报告判定不是 N/A 也会拒绝。

示例对象见 [`examples/applicability.no-database-frontend.example.json`](../examples/applicability.no-database-frontend.example.json)；首用验收正反例见 `tests/test_fence_gate.py` 的 `test_no_database_frontend_first_use_acceptance`、`test_no_database_frontend_requires_explicit_applicability`、`test_generic_profile_allows_hc_na` 等。

## 6. 八模块集成状态

- 已集成八个正式模块：`profiles/backend/`、`profiles/pc/`、`profiles/miniapp/`、`profiles/performance/`、`profiles/api_latency/`、`profiles/delivery/`、`profiles/ui_compare/`、`profiles/flow_verify/`；性能规范见 [`docs/performance-testing.md`](./performance-testing.md)，交付输出契约见 [`docs/09-delivery-outputs.md`](./09-delivery-outputs.md)。
- 每个模块均带 `check.py`、`test_check.py`、`README.md` 与合成正反例，满足本文第 3 节契约；模块自身回归：backend 62、pc 43、miniapp 50、performance 46、api_latency 85、delivery 42、ui_compare 45、flow_verify 50 个用例。
- 统一入口回归：`python -m unittest discover -s tests -v`（材料门 + profile 入口 + `efe_*` 系列 + 技能文档/链接/来源一致性 + 新增 `test_efe_auto_trigger.py` 自动触发/阶段检测；以实际运行输出为准）；八 profile 合成示例 [`examples/all-profiles/`](../examples/all-profiles/README.md) 覆盖 backend/pc/miniapp/performance/api_latency/delivery/ui_compare/flow_verify 同时通过、各自违规失败、空目录零覆盖不通过、缺包/缺根失败、performance baseline-only 在正式验收下拒绝、backend 正式验收缺 api_latency 拒绝、缺 delivery 拒绝、delivery 阶段报告/待提交 PR 拒绝；并覆盖“省略 require_acceptance / 删除 delivery 的 perf-only 与 perf+backend 预检不误报验收”及 `--require-acceptance` 防降级正反例。
- 选中模块缺包、未跑、空扫、失败、不适用、异常或声明与结果矛盾均非零；不得把未跑/缺包写成通过。
- 仓库自身 CI：[`.github/workflows/fence-ci.yml`](../.github/workflows/fence-ci.yml) 在 `pull_request`、`push`（`main`）与 `workflow_dispatch` 下用 Python 3.12 运行统一测试、八个 profile 各自测试与 `examples/all-profiles` 的 `--require-acceptance` 正式验收正例；权限 `contents: read`，只用公开合成示例，不联网业务/私有数据、不部署。
- 小程序并行合成 PoC 源码见 [`examples/miniapp-parallel-poc/`](../examples/miniapp-parallel-poc/README.md)；仓库不附带预生成截图或运行产物，证据由本地复跑生成。
- 并行模式说明：PC 端见 [`profiles/pc/README.md`](../profiles/pc/README.md) 第 2.3 节与 [`skills/efe-pc-parallel/SKILL.md`](../skills/efe-pc-parallel/SKILL.md)；小程序端见 [`profiles/miniapp/README.md`](../profiles/miniapp/README.md) 第 1.1 节与 [`skills/efe-miniapp-parallel/SKILL.md`](../skills/efe-miniapp-parallel/SKILL.md)。
- 测试三件套已集成：UI 对比（O03）`profiles/ui_compare/`（45 项自测）、流程验证（O04）`profiles/flow_verify/`（50 项自测）、性能与接口延迟（O02）`profiles/performance/` + `profiles/api_latency/`；配套技能 [`skills/efe-testing/SKILL.md`](../skills/efe-testing/SKILL.md)。`ui_compare`/`flow_verify` 只做像素/证据门禁，不启动浏览器、不执行目标项目代码，不替代人工 O03/O04 审核。
- 验证层分工（不新增 profile）：项目本地验证 skill + 行为级 feature map 由 [`skills/efe-verify/SKILL.md`](../skills/efe-verify/SKILL.md) 生成/维护（模板 [`templates/verify-skill.md`](../templates/verify-skill.md)、[`templates/verify-feature.md`](../templates/verify-feature.md)、[`templates/verify-features-index.md`](../templates/verify-features-index.md)），负责真实驱动与取证；`flow_verify`/`ui_compare` 负责证据一致性/像素门禁；审核/验收执行与视觉复审见 `$efe-review`，RSI 学习与 `lessons-ledger.tsv` 固化见 `$efe-rsi`，缺失工具补齐见 `$efe-env-setup`（先确认再安装复检）；`$efe-adversarial` 提供可选属性/对抗验证；`$efe-how` 提供只读理解/批判/blast radius；`$efe-playbooks` 提供任务型工作流；原则见 [`docs/10-engineering-principles.md`](./10-engineering-principles.md)。profiles 白名单仍固定为 8 项，退出码与正式验收规则不变。
- 最小合成正反例见 [`tests/test_fence_profiles.py`](../tests/test_fence_profiles.py)：覆盖 pass/fail/error/not_applicable、空扫、声明矛盾、缺包、未知 profile、路径越界、`profile_roots` 路由/越界/缺目录、工具与目标分离、目标脚本不执行、超时、材料门集成、`require_acceptance` / `--require-acceptance`、预检不误报验收与未跑 `*_satisfied=false`、performance baseline 不算验收、backend 正式验收强制 api_latency、delivery O01–O10 强制、miniapp 适用栈/开发目录估算边界、backend/pc/api_latency/delivery/ui_compare/flow_verify 真实模块集成与八 profile 组合等。

## 7. 与激活标记/自动接续的关系（不改变 profile 语义）

- `efe-output/efe-active.json` 是**激活标记**（供 Capy hooks、`tools/efe_activate.py --status` 与可移植常驻规则识别已激活项目），**不是** profile manifest，也不被 `fence_profiles.py` 或任何 `profiles/<name>/check.py` 读取；它不改变 profile 选择、`require_acceptance`、退出码 `0/1/2/3`、`acceptance_satisfied` 或 `production_acceptance=not_determined` 语义。
- `fence-profiles.json`（根或 `efe-output/`）既是项目显式适用清单，也是自动接续阶段检测的信号之一：阶段检测据此判断应补齐哪些测试证据（`ui_compare` → `ui-compare/manifest.json`、`flow_verify` → `flow-verification/`、`performance` → `performance/plan.json+result.json`、`api_latency` → `api-inventory.csv+api-samples.csv`、`delivery` → `delivery-outputs.json`），并尊重 manifest 的 `profile_roots` 与 `decision` 路径。检测只读取安全字段（`profiles`、`profile_roots`、`decision`），不修改 manifest，不执行目标项目代码，不替代 `fence_profiles.py` 的正式校验。
- `tools/efe_activate.py --install-rules` 只写激活标记与常驻规则（`.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md`/`CLAUDE.md` 标记块；`--status` 只读），不写 `fence-profiles.json`、不改 profile 输出、不改门禁/退出码；规则/hooks 只做阶段提示与技能路由（软约束），真正门禁仍由 `fence_gate.py`、`fence_profiles.py`、profile `check.py`、CI 与人工审批执行。
- 前置工具缺失时：`$efe-env-setup` 读取 `efe-output/preflight.md/json` 列出缺口/必要性/影响，先向用户说明将安装什么/包管理器/版本管理器/影响范围并取得确认后再安装（未确认不得静默安装或改全局环境，不静默安装），安装后重新运行 `tools/efe_preflight.py` 与相关 profile 复检并记录证据；失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明，不改变 profile 语义/退出码/正式验收规则。审核执行见 `$efe-review`、RSI 学习与信任曲线见 `$efe-rsi`（职责分离）。
- 完整生命周期自动触发矩阵与人工门禁边界见 [`docs/11-auto-trigger-matrix.md`](./11-auto-trigger-matrix.md)；profile 相关阶段检测与技能路由见该文 §2、§5。
