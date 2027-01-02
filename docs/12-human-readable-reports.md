# 12 人类可读报告：截图显性渲染、状态分列、自包含 HTML

> 文件：`docs/12-human-readable-reports.md`。起因：UI 对比（`ui_compare`，O03）报告曾只给相对路径/裸路径截图，人类打不开——常见阅读器/Capy/Slack/浏览器不渲染，人也无法顺着路径找文件。
>
> 结论：**机器 JSON 保持不变（agent / 门禁照用）；给人看的交付物必须显性、可视、自包含。** 由 `tools/efe_report.py` 从现有机器证据生成单文件 HTML（截图 base64 内联、图注、状态分列、缺失占位）。约定全文见 [`templates/REPORT-CONVENTIONS.md`](../templates/REPORT-CONVENTIONS.md)。

## 1. 审计：哪些“给人看”的报告曾只给路径

| 报告/产物 | 典型问题（v1.6.x 及之前） | 现在怎么做（人类版本） |
| --- | --- | --- |
| O01–O10 交付输出 `delivery-outputs.md` / `delivery-outputs.json` | 表格「证据路径」列只有 `evidence/o03-shot.png` 之类裸路径；截图不会渲染 | `tools/efe_report.py` 生成 `efe-output/human-report.html`：O03 截图/流程证据/UI 对比图内嵌渲染 + 状态徽标 + 原因/owner 分列；JSON 保留原字段 |
| UI 对比报告（O03 / `ui-compare/manifest.json`） | `reference`/`actual` 是相对路径，Markdown/JSON 里人看不到图 | 报告「UI 对比」章节：参考图与实装图并排渲染、图注含状态/视口、阈值与差异比例、签认区域、缺失明确占位 |
| 流程验证报告（O04 / `flow-verification/`） | 步骤证据是路径；`--json` 只有字段名，人看不懂 | 报告「流程验证」章节：逐流程/逐步骤展示动作、预期、实际、状态徽标与证据图/文本摘要 |
| 质量门报告 `QUALITY_GATE_REPORT.md` | 「证据路径」列是路径；没有统一的人类可读汇总 | 仍保留 Markdown 表格（机器校验用），另加 `human-report.html` 作为人读入口；`delivery-outputs.md` 顶部写一条“人类版本见 …” |
| 接口/性能/API-3S 报告（O02 / `profiles/*/README.md` 的 `--markdown`） | 表格本身可读，但无图片；证据是路径 | 机器校验输出不变；`efe_report.py` 统一下列各 profile 结果状态与摘要（不替代原报告） |
| 验证 skill 报告（`templates/verify-*.md`） | 证据采集写的是路径 | 模板要求「给人看时用 `efe_report.py` 生成自包含 HTML，截图随附件内联」 |
| worker handoff / swarm / 集成报告 | 交接表只有路径 | 模板加“人类可读入口”一行：指向 `human-report.html` 或随附附件 |
| UI 对比汇总/自定义报告（`report-manifest.json`） | 只给相对路径/截图路径，人类看不懂；或 UI 对比结论分散在多份文件 | 内置 `ui-compare/manifest.json` 已由「UI 对比」章节并排渲染；内置输入之外的补充/自定义章节用 `templates/report-manifest.json` + `--manifest` 汇总 |

> 说明：内置证据（交付索引、`ui-compare/manifest.json`、流程验证、profile 结果）自动探测；`report-manifest.json` 只用于内置输入之外的自定义章节/补充截图。

## 2. 生成器：`tools/efe_report.py`

离线、只读输入、仅用 Python 标准库、不执行目标项目代码、不联网。

```bash
# 默认：读取 --root 下的现有证据，写出 efe-output/human-report.html
python3 tools/efe_report.py --root <项目根>

# 指定输入（均可选；不指定时按固定路径自动探测）
python3 tools/efe_report.py --root <项目根> \
  --delivery delivery/delivery-outputs.json \
  --ui-compare ui-compare/manifest.json \
  --ui-result ui-compare/result.json \
  --flow-verification flow-verification \
  --profile-results efe-output/profiles \
  --manifest report-manifest.json \
  --out efe-output/human-report.html
```

自动探测顺序（相对 `--root`）：

| 输入 | 默认探测路径 | 说明 |
| --- | --- | --- |
| 交付索引 | `delivery-outputs.json` → `delivery/delivery-outputs.json` → `efe-output/delivery-outputs.draft.json` | 证据路径相对该文件所在目录解析（与 `profiles/delivery/check.py` 一致） |
| UI 对比清单 | `ui-compare/manifest.json` | 参考图与实装图并排渲染 |
| UI 对比结果 | `efe-output/profiles/ui_compare.json` → `ui-compare/result.json` | 没有结果时显示“待判定”，不冒充通过 |
| 流程验证 | `flow-verification/`（`plan.json`+`results.json` 或 `flow-evidence.json`） | 逐步骤展示 |
| Profile 结果 | `efe-output/profiles/*.json` | 状态 / checked / findings / 摘要 |
| 自定义报告清单 | `report-manifest.json`（或 `human-report-manifest.json`） | 内置输入之外的自定义章节/补充截图（如 UI 对比汇总） |

**输出内容**：

- 头部：项目、版本、被测 HEAD、生成时间、owner、独立审核者、报告阶段、审核状态、数据来源。
- 结论摘要：总体状态横幅 + 通过/失败/阻塞/未测/模拟/不适用/待判定 计数卡片 + 缺失/未内嵌/脱敏提醒。
- 章节：O01–O10 交付输出（每个 O 项：状态徽标、摘要、原因/owner、详情表、证据渲染）、UI 对比、流程验证、Profile 门禁结果、自定义报告章节。
- 证据索引：每条证据的类型、状态（已内嵌/文本摘要/二进制未内嵌/缺失）、说明；路径仅作可追溯。
- 危险：没有绝对路径写进报告；路径均相对 `--root`。

**图片规则**：`data:image/png;base64,...` 内嵌；单图 ≤4MB、总量 ≤40MB；缺失/空文件/不支持格式/超限 → 明确占位（`缺失 / 未采集` 或 `无法内嵌`），永不生成坏链接。支持 PC 与小程序常见截图格式（PNG/JPEG/GIF/WebP）。

**退出码**：`0` 生成成功（或校验通过）；`1` `--strict` 时证据缺失/未内嵌，或校验发现问题；`2` 用法/IO/JSON/路径越界错误。

## 3. 校验：`--check-report`

```bash
python3 tools/efe_report.py --check-report efe-output/human-report.html
python3 tools/efe_report.py --check-report verification/<lane>/<slice>/delivery-outputs.md
```

检查项（退出码 `1` 表示不通过）：

| 代码 | 含义 |
| --- | --- |
| `E_IMG_NOT_EMBEDDED` | HTML `<img>` 不是 `data:image/...;base64,...`（相对/绝对/外链路径） |
| `E_IMG_INVALID_DATA` | data URI 无法解码或不是受支持图片 |
| `E_LINK_IMAGE_NOT_EMBEDDED` | 链接指向图片路径但未渲染 |
| `E_LINK_MISSING` / `E_LINK_PATH_ESCAPE` | HTML `<a href>` 相对链接目标不存在（坏链），或使用绝对路径/越出报告目录 |
| `E_BARE_IMAGE_PATH` | 正文出现裸图片路径，但没有对应的内嵌渲染图 |
| `E_MISSING_PLACEHOLDER_UNCLEAR` | 缺失占位块没有写清“缺失/未采集/无法/未提供” |
| `E_IMG_MISSING` / `E_IMG_PATH_ESCAPE` / `E_IMG_EXTERNAL` / `E_IMG_NOT_IMAGE` | Markdown 图片文件不存在、绝对路径/越界、外链、非图片 |

> 允许的写法：`data-evidence-path` 追溯标注、`figcaption` 图注、占位块里的“期望路径”、折叠文本证据。禁止的写法：只给路径不给图、`<img src="相对路径">`、外链图片当唯一证据。

## 4. 自定义报告（report-manifest.json）适配

内置输入（交付索引、UI 对比 `ui-compare/manifest.json` + `ui_compare` 结果、流程验证、profile 结果）会自动读取；内置输入之外的自定义章节（例如按页面汇总 UI 对比结论、补充截图、额外检查表）用通用清单输入：

1. 把截图路径、状态、表格、说明整理成 [`templates/report-manifest.json`](../templates/report-manifest.json)（`sections[].figures[].path` 等），路径相对 `--root`。
2. 运行 `python3 tools/efe_report.py --root <项目根> --manifest report-manifest.json --out efe-output/human-report.html`。
3. 路径必须相对 `--root` 且文件真实存在；缺失时报告显示明确占位而不是坏链接。
4. 脱敏后再放：截图与文本证据不得含凭据、真实个人信息、内网地址。

## 5. 与其他门禁的关系（不改变语义）

- `profiles/delivery/check.py`、`profiles/ui_compare/check.py`、`profiles/flow_verify/check.py`、`profiles/api_latency/check.py`、`profiles/performance/check.py` 的字段、退出码与判定完全不变。
- `tools/fence_gate.py` 的报告校验不变；`QUALITY_GATE_REPORT.md` 等 Markdown 仍需按模板填。
- `tools/efe_run.py` 在写出摘要后自动调用 `efe_report.py` 生成 `efe-output/human-report.html`（失败不改变主流水线退出码，只记录提醒）。
- 人类报告是**展示层**：不重新判定通过/失败，不替代人工验收、独立审核、合并/发布审批。

## 6. 相关文件

- 约定：[`templates/REPORT-CONVENTIONS.md`](../templates/REPORT-CONVENTIONS.md)
- 生成器/校验：`tools/efe_report.py`
- 自定义输入模板：[`templates/report-manifest.json`](../templates/report-manifest.json)
- 测试：`tests/test_efe_report.py`
- 技能与模板更新：`skills/efe-delivery`、`skills/efe-testing`、`skills/efe-review`、`skills/efe-rsi`、`skills/efe-playbooks`、`skills/efe-swarm`、`skills/efe-verify`、`templates/delivery-outputs.md`、`templates/quality-gate-report.md`、`templates/worker-handoff.md`、`templates/verify-feature.md`、`templates/verify-features-index.md`
- 原则依据：[`docs/10-engineering-principles.md`](./10-engineering-principles.md)
