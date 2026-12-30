# profiles 目录

[新项目默认基线](../scaffold/README.md) 使用 `ruoyi-tdesign`、其下 `ruoyi-ui` 以及 `unibest`；SQL 属于 backend。`examples/` 仅为规则测试夹具。开发与验收分别见 [PC](../docs/standards/pc.md)、[后端](../docs/standards/backend.md)、[数据库](../docs/standards/database.md)、[小程序](../docs/standards/miniapp.md)。

本目录存放 `tools/fence_profiles.py` 可加载的**可信 profile 模块**。每个模块目录必须同时包含：

```text
profiles/<name>/
├── check.py       # 必跑检查入口：python check.py --root <只读目标目录> --json
├── test_check.py  # 模块自身正反例回归
└── README.md      # 规则 ID、检查范围、边界与运行说明
```

固定白名单：`backend` / `pc` / `miniapp` / `performance` / `api_latency` / `delivery` / `ui_compare` / `flow_verify`。模块只读离线，不执行目标项目的命令或脚本，不联网；`performance` 是预算 + 结果，不是发流量；`api_latency` 是 API-3S 离线证据判定，不发请求；`delivery` 是 O01–O10 交付输出清单核对；`ui_compare` 做真实 PNG 像素对比与签认差异门禁（不启动浏览器）；`flow_verify` 校验流程计划/结果/证据一致性（不执行目标项目代码）。多模块项目可在 manifest 用可选 `profile_roots` 为各 profile 指定 `--root` 内相对子目录（默认 `.`）。

## 当前状态

| 目录 | 状态 | 说明 |
| --- | --- | --- |
| `backend/` | 已集成 | RuoYi 风格 Java / Mapper XML / 建表迁移静态检查；SQL 只放 Mapper XML 是更严约束；历史表/非 MySQL 方言不强行套新库 DDL 规则（`--db-mode legacy` 或自动跳过并在 `rules_skipped` 说明） |
| `pc/` | 已集成 | Vue 3 + TypeScript PC 前端静态检查（14 条硬规则）；支持 `--baseline` 冻结识别后的存量债务，但不替代 `vue-tsc` / ESLint / 构建 / 浏览器实测；并行模式见 `profiles/pc/README.md` §2.3 |
| `miniapp/` | 已集成 | 仅适用 uni-app → mp-weixin；默认不传 `--dist` 时开发目录估算不能当作真实发布包体积；并行模式见 `profiles/miniapp/README.md` §1.1 |
| `performance/` | 已集成 | 预算 + 结果离线门禁；`baseline_established` 仅建立基线，不是验收；正式验收（`require_acceptance=true` 或 `--require-acceptance`）时只接受 `actual_conclusion=pass` 且 `expected_conclusion=pass` |
| `api_latency/` | 已集成 | API-3S 后端接口性能硬门：适用性能方案优先（范围/阈值/比较符/统计口径/条件）、3s 兜底、逐接口人类授权、逐接口中文报告；选择 `backend` 且正式验收时必须同时选择并通过 |
| `delivery/` | 已集成 | O01–O10 通用工程交付输出清单（非 D16，不改 D1–D15）：状态分列、证据路径、独立审核、O10 上游回馈 patch/PR 索引；正式验收时必须同时选择并通过 |
| `ui_compare/` | 已集成 | UI 对比像素门禁（O03）：读取 `ui-compare/manifest.json`，真实解码 PNG 逐像素比较、显式阈值（无隐式默认）、可追溯签认差异；不启动浏览器/不生成截图；退出 `0/1/2` |
| `flow_verify/` | 已集成 | 流程验证证据门禁（O04）：读取 `flow-verification/plan.json`+`results.json` 或 `flow-evidence.json`，校验步骤齐全、证据有效、hash/size 与声明一致、失败/缺测/模拟分列；不执行目标项目代码；退出 `0/1/2` |

入口契约、manifest 字段（含 `profile_roots` / `require_acceptance`）、输出与安全边界见 [`docs/08-profile-entry.md`](../docs/08-profile-entry.md)；性能测试实施与验收规范见 [`docs/performance-testing.md`](../docs/performance-testing.md)；O01–O10 交付输出契约见 [`docs/09-delivery-outputs.md`](../docs/09-delivery-outputs.md)；八 profile 合成示例见 [`examples/all-profiles/`](../examples/all-profiles/README.md)。
