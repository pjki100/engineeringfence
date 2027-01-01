# 行为级 Feature Map 索引模板（features/README.md）

> 保存为项目本地 `skills/verify-<app>/features/README.md`。它是功能地图的入口、约定与**全量回归 sweep 顺序**。与 `feature-map.tsv` 配合：本目录是“怎么驱动 / 哪里骗人”的详细行为地图；TSV 是 `feature_id`、证据与用例索引。模板见 [`verify-feature.md`](./verify-feature.md)。

```markdown
# <app> Feature Map

## 约定

- 每个用户可感知功能一个文件；文件名小写连字符（如 `checkout.md`）。
- 每个文件固定四个 H2：`存在什么（Sub-features）`、`用户如何到达（How to get to it）`、`如何驱动（Driving it with <harness>）`、`哪里容易骗人（Gotchas）`。
- 行为级、短到不读源码也能执行；某节开始需要独立前置条件时拆分文件。
- 前置条件缺失时旅程报失败并把原因写进 Gotchas；**绝不弱化旅程让它通过**。
- 新增/修改功能与 UI 变更在同一 PR 更新对应文件；或走维护通道（源码核对 + live pass + 一个只含已证明修正的 PR）。
- 与 `feature-map.tsv` 同步：`feature_id`、证据路径、用例/流程名可互相追溯。

## 功能索引

| 文件 | feature_id | 用户入口 | 驱动方式 | 证据目录 | owner |
| --- | --- | --- | --- | --- | --- |
| `<checkout.md>` | `<SHOP-F01>` | `<购物车→结算>` | `<verify-shop + API 脚本>` | `<evidence/checkout/>` | `<lane>` |
| `<orders.md>` | `<SHOP-F02>` | `<订单列表>` | `<...>` | `<...>` | `<...>` |

## Sweep 顺序（全量回归从上到下）

1. `<先走基础/账号/导航等公共前置功能>`
2. `<按用户主旅程顺序逐功能驱动>`
3. `<最后走跨表面旅程（如 multi-surface-journeys）：登录→下单→支付→刷新/重进→回读>`

## 证据与门禁

- 证据目录：`<...>`；清理不删证据；截图脱敏；失败保留原始错误。
- 流程验证（O04）：`<flow-verification/plan.json 与 results.json 的对应方式>`；运行 `python3 profiles/flow_verify/check.py --root <项目根> --json`。
- UI 对照（O03）：`<ui-compare/manifest.json 与同状态截图约定>`；运行 `python3 profiles/ui_compare/check.py --root <项目根> --json`。
- 统一入口：`python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --json`（若项目配置）。
- 人类可读报告：`python3 tools/efe_report.py --root . --out efe-output/human-report.html` 生成自包含 HTML（截图 base64 内嵌、图注、状态分列）；`python3 tools/efe_report.py --check-report efe-output/human-report.html` 校验没有裸路径/坏链接。
- 未测 / 未取证 / 模拟 / `BLOCKED_TOOL` / 失败 / 通过分列；不替代人工验收。
```

## 维护检查

- [ ] 索引表与 `features/*.md` 一一对应，无缺失/多余/重复/死链
- [ ] sweep 顺序覆盖全部功能并包含跨表面旅程
- [ ] 每个 feature 文件的四问、证据路径、`feature_id` 与 `feature-map.tsv` 一致
- [ ] 新增/修改功能已登记；产品回归未被写进文档掩盖
