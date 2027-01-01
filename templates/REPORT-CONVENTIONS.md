# 人类可读报告约定（REPORT-CONVENTIONS）

> 适用：所有“给人看的” EFE 交付物与测试报告——O01–O10 交付输出（`delivery-outputs.md` 及各 O 项报告）、质量门报告（`QUALITY_GATE_REPORT.md`）、UI 对比/视觉复审报告（O03 / `ui_compare`）、流程验证报告（O04）、接口/性能/API-3S 报告（O02）、验证 skill 报告、冒烟/功能验证报告、swarm / 集成 / worker handoff 报告，以及内置输入之外的自定义报告（`report-manifest.json`）。
> 一句话：**给人看的必须显性、可视、自包含、直接能看懂；机器 JSON 原样保留，但人类版本不能只给路径。**

## 1. 两条并行产物：机器 JSON vs 人类报告

| | 机器 JSON（agent / 门禁内部用） | 人类报告（给人看） |
| --- | --- | --- |
| 目的 | 门禁判定、字段核对、可追溯 | 人直接打开就能看懂结论与证据 |
| 形态 | `delivery-outputs.json`、`ui-compare/manifest.json`、`flow-verification/*.json`、`QUALITY_GATE_DECISION.json`、profile 结果 JSON | 单文件自包含 HTML（`efe-output/human-report.html`）或随附同目录图片的 Markdown |
| 路径 | 保留相对路径字段（如 `evidence/o03-shot.png`） | 路径只能作为“可追溯”旁注，**不得**代替图片本身 |
| 改动原则 | 字段语义与机器校验不变 | 由 `tools/efe_report.py` 从机器 JSON 生成，不手工编造结论 |

> 不要在 `delivery-outputs.json` 里删路径或改字段名来“修好看问题”。人类可读是展示层：机器数据不动，另外生成/更新人类版本。

## 2. 截图必须显性渲染（硬规则）

1. **HTML 人类报告**：图片以 base64 `data:image/...;base64,...` **内联嵌入**（`tools/efe_report.py` 自动完成），带图注（标题、状态、视口）与点击放大；禁止 `<img src="evidence/xxx.png">` 这类相对/绝对路径引用。
2. **Markdown 人类报告**：若保留 `.md` 版本，图片必须是同一目录/相对可解析的 `![图注](shots/home.png)` 且**文件真实存在并随附**；禁止只写路径、禁止 `![x](/abs/path.png)`、禁止外链图片当作唯一证据。
3. **缺失截图**：显示明确占位（“缺失 / 未采集”或“无法内嵌（过大）”），写明期望路径与原因；**禁止**生成坏链接、禁止静默省略、禁止把缺失写成“通过”。
4. **消息/交付渠道**：向人汇报时，主要截图用附件内联展示（Capy `files` 附件），并说明“附件可直接打开”；附件说明里不要只贴路径。
5. **路径只能作追溯**：允许在图片旁标注 `来源（可追溯）：evidence/o03-shot.png`，但必须同时有可渲染的图片或明确缺失占位。

## 3. 状态可视化与分列

- 通过 / 失败 / 阻塞 / 未测 / 模拟 / 不适用 / 待判定 **分开统计与展示**，每项一个文字徽标（不只靠颜色），不能只写一个总数。
- 任何 `fail` / `blocked` / `not_run` / `simulated` / `not_applicable` 必须写原因（`blocked` 还要 owner）。
- 报告头部写清：项目、版本、被测 HEAD、生成时间、owner、独立审核者、报告阶段（stage/acceptance）、审核状态；
- 结论措辞不得把草稿、阶段报告、待审核写成“验收通过”；机器自洽 ≠ 业务验收 ≠ 合并批准。

## 4. 自包含与离线

- HTML **无外部依赖**（无 CDN、无外链字体/脚本/图片），离线双击即可打开；PC 与小程序常见截图（PNG/JPEG/GIF/WebP）都支持。
- 单图默认上限 4MB、总内嵌默认上限 40MB；超限显示“无法内嵌”占位并说明原因，不生成失效图片。
- 表格、流程图、清单直接用 HTML 呈现，不要求读者会看 JSON。

## 5. 脱敏

- 只放脱敏证据：无真实姓名、证件/业务标识明文、凭据/令牌/私钥、内网地址、真实客户数据。
- 文本证据会被扫描常见敏感模式（密码/令牌赋值、Bearer、私钥、内网 IP、JDBC URL）；命中时报告会提醒（不回显原值）并要求人工复核。
- **图片内容无法自动扫描**：对外分享前必须人工确认截图已脱敏；公开 PR 只含脱敏内容。

## 6. 无法渲染时的替代做法

| 情况 | 做法 |
| --- | --- |
| 截图文件缺失/空文件 | 明确“缺失 / 未采集”占位 + 期望路径 + 原因；在 O 项/流程步骤写明缺口与 owner |
| 截图过大/格式不支持 | “无法内嵌”占位 + 原因；可压缩/转存后再生成 |
| 非图片二进制证据（如 patch.diff 之外的二进制） | 列大小、SHA-256 摘要与可追溯路径，不宣称“已展示内容” |
| 文本证据（md/txt/log/csv/json） | 以转义文本摘要折叠展示；只给摘要与路径 |
| UI 对比/自定义报告只给了相对路径 | 内置 `ui-compare/manifest.json` 直接渲染并排对比图；其余先转写为 `report-manifest.json`（截图路径 + 图注 + 状态分列 + 表格），再用 `tools/efe_report.py` 生成自包含 HTML |

## 7. 生成与校验命令

```bash
# 从现有证据生成人类可读单文件 HTML（默认输出 efe-output/human-report.html）
python3 tools/efe_report.py --root <项目根> --out efe-output/human-report.html

# 校验报告里没有未内嵌图片、坏链接或裸路径代替图
python3 tools/efe_report.py --check-report efe-output/human-report.html
python3 tools/efe_report.py --check-report verification/<lane>/<slice>/report.md

# 自定义报告用通用清单输入（内置交付索引、UI 对比、流程验证、profile 结果自动探测）
python3 tools/efe_report.py --root <项目根> --manifest report-manifest.json --out efe-output/human-report.html
```

- 退出码：`0` 生成成功 / 校验通过；`1`（生成时带 `--strict` 且证据缺失）或校验发现问题；`2` 用法 / IO / JSON / 路径越界错误。
- 输入清单模板：[`templates/report-manifest.json`](./report-manifest.json)；详细说明见 [`docs/12-human-readable-reports.md`](../docs/12-human-readable-reports.md)。
