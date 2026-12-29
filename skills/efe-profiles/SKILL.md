---
name: efe-profiles
description: "EFE 静态门禁 profiles：用统一入口检查后端（Java/RuoYi、SQL 只在 Mapper XML、建表迁移）、PC 前端（Vue 3 + TypeScript）、小程序（uni-app→mp-weixin）、性能预算与结果、API-3S 接口延迟、O01–O10 交付输出；区分预检与 --require-acceptance 正式验收。用户要跑工程围栏检查、配置 fence-profiles.json、查看某个 profile 规则或排查退出码 0/1/2/3 时使用。"
---

# EFE · 六项 profiles 静态检查

仓库：https://github.com/pjki100/engineeringfence 。所有 `check.py` 只读、离线、仅 Python 3.10+ 标准库；**不执行目标项目命令、不联网、不发流量**。

## 适用场景

- 项目要接入或运行 `tools/fence_profiles.py`；配置 `fence-profiles.json` / `profile_roots`。
- 需要知道某类工程该跑哪个 profile、退出码含义、预检与正式验收的差别。
- 不适用：真实接口测试、真机/浏览器实测、性能压测——profile 只做静态证据核对或预算/结果判定，findings 是待核查线索。

## 六个 profile

| profile | 适用 | 关键边界 | 文档 |
| --- | --- | --- | --- |
| `backend` | RuoYi 风格 Java / Mapper XML / 建表迁移静态检查 | SQL 只放 Mapper XML；历史表/非 MySQL 方言自动跳过并说明；正式验收时必须同时选 `api_latency` 与 `delivery` | `profiles/backend/README.md` |
| `pc` | Vue 3 + TypeScript PC 前端（API 分层/组件/权限/性能/安全 14 条） | 支持 `--baseline` 冻结存量；不替代 `vue-tsc`/ESLint/构建/浏览器实测；并行模式见 `profiles/pc/README.md` §2.3 与 `$efe-pc-parallel` | `profiles/pc/README.md` |
| `miniapp` | uni-app（Vue 2/3）→ `mp-weixin` | 不适用原生/其他平台/H5/uni-app x（退出 3）；不传 `--dist` 时开发目录估算≠真实发布包体 | `profiles/miniapp/README.md` |
| `performance` | 性能预算 + 结果离线门禁 | 不发流量；`baseline_established` 不是验收，正式验收只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass` | `profiles/performance/README.md` |
| `api_latency` | API-3S 后端接口延迟硬门 | 方案优先 > 人类逐接口授权 > 3s 兜底；不发请求；逐接口报告；`backend` 正式验收必选 | `profiles/api_latency/README.md` |
| `delivery` | O01–O10 交付输出清单（非 D16） | 核对索引/状态分列/证据路径/独立审核/O10 回馈；正式验收必选 | `profiles/delivery/README.md` |

## 命令

```bash
# 只跑项目显式声明的必跑 profile（预检；acceptance_satisfied=false）
python3 tools/fence_profiles.py --root <目标根> --manifest fence-profiles.json --json

# 正式验收：必跑 profiles + 材料门（显式 --require-acceptance）
python3 tools/fence_profiles.py --root <目标根> --manifest fence-profiles.json \
  --require-acceptance --decision <QUALITY_GATE_DECISION.json> --expected-head <sha> --json

# 单独运行某个 profile
python3 profiles/<name>/check.py --root <只读目标目录> --json

# 六 profile 合成示例（先复制到工具仓之外；工具仓与目标根必须分离）
cp -R examples/all-profiles /tmp/all-profiles
python3 tools/fence_profiles.py --root /tmp/all-profiles --require-acceptance --json
```

`fence-profiles.json` 字段：`schema_version: 1`、`profiles`（白名单子集，空数组退出 3）、可选 `profile_roots`（键须为已选 profile，值为 `--root` 内相对子目录）、`require_acceptance`、`decision`、`expected_head`、`notes`。未知字段/越界/缺目录退出 2。模板见 `templates/fence-profiles.json`，示例见 `examples/fence-profiles.example.json`。

## 退出码与硬边界

- `0` pass（`checked > 0` 且无 findings；仅表示所跑检查通过）；`1` fail（有 findings 或声明与结果矛盾）；`2` error/参数/路径越界/缺可信模块；`3` not_applicable（**不是通过**）。
- 工具仓固定白名单，只从工具仓加载 `profiles/<name>/check.py`；`--root` 不得等于、包含或被包含于工具仓。
- 预检退出 `0` 不等于正式验收：未开启 `require_acceptance` 时顶层 `acceptance_satisfied=false`，未要求的 `api_latency_satisfied`/`delivery_satisfied=false`；正式验收必须显式 `--require-acceptance` 或 manifest `require_acceptance: true`。
- 正式验收强制：必须选并通过 `delivery`；选 `backend` 时必须选并通过 `api_latency`。
- 静态检查不替代真实接口测试、构建、浏览器/真机实测、业务正确性与人工签认；发现项按修复建议处理，不得手改通过。

## 必须运行脚本与人工审批

- 必须运行 `tools/fence_profiles.py`（以及需要时 `tools/fence_gate.py`）；CI 示例见 `.github/workflows/fence-ci.yml` 与 `docs/08-profile-entry.md`。
- 规则调整、豁免、baseline 冻结与验收放行须人工确认；不能靠省略 manifest 字段或删除 profile 降级。
- 细则：`docs/08-profile-entry.md`、`profiles/README.md`、各 profile `README.md`。
