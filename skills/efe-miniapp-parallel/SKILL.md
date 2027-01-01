---
name: efe-miniapp-parallel
description: "EFE 小程序端并行开发与测试：uni-app→mp-weixin 静态门禁与多 agent 隔离规范（独立工作区/构建输出/无头运行时/登录态存储/网络 mock/证据，汇合后重建同版本交叉回归，任一失败整体不通过），以及 mp-headless-runtime 合成双 worker PoC 的复跑入口；并衔接项目验证 skill/feature map、visual parity playbook 与 UI/交互质量清单（触摸目标、安全区、胶囊避让、减弱动效）。用户要并行开发/测试小程序、检查 uni-app 规范或复跑小程序并行 PoC 时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“小程序/uni-app 并行开发/页面/真机/包体/小程序验证”时使用。"
---

# EFE · 小程序端检查与并行模式

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`profiles/miniapp/README.md`（§1.1 并行模式）、`docs/08-profile-entry.md`。小程序并行是 EFE 的一个专题，不替代后端/PC/性能/交付流程（总入口见 `$efe`）。

## 适用场景

- uni-app（Vue 2/3）→ `mp-weixin` 工程静态门禁；多 agent 并行开发/测试小程序时的隔离与汇合规范。
- 复跑合成双 worker PoC，验证无头运行时并发、隔离、负例门禁与并行构建/自测。
- 不适用：微信原生小程序、其他小程序平台、纯 H5/App、uni-app x（`miniapp` profile 返回 not_applicable，退出 3）。

## 静态检查（必须运行）

新项目使用 `unibest/`，见 `docs/standards/miniapp.md`。根 `pages.config.ts`、`manifest.config.ts` 是配置源；缺生成 JSON 时先保留 `MINI-GEN-01`，不手写占位配置。获准并审计脚本后，按包内 pnpm 版本执行 `pnpm type-check`、`pnpm lint`、`pnpm build:mp` 并重跑门禁；`pnpm dev:mp` 用于微信调试。下方 Vue 2 合成 PoC 仅验证隔离机制，不能作为新项目模板。

```bash
python3 profiles/miniapp/check.py --root <uni-app 项目根> --json
python3 profiles/miniapp/check.py --root <项目根> --dist <dist/build/mp-weixin> --json
python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --json
```

- 退出码 `0/1/2/3` = pass/fail/error/not_applicable；`pass` 只是静态规则通过，不是真机/业务验收。
- 不传 `--dist` 时 `MINI-RES-01` 只是开发目录估算，**不能当作真实发布包体**；真实包体构建后用 `--dist` 复测。
- 规则与人工项见 `profiles/miniapp/README.md`；静态检查不替代真机验证、接口联调、隐私协议配置、业务/性能/视觉验收。

## 并行模式（多 agent）

- 每个 agent 使用**隔离工作区**、独立构建输出、独立无头运行时、独立模拟登录及存储、独立网络 mock 与各自证据；不得共用构建目录、登录态、存储或 mock 状态。
- 汇合后必须**重建同一版本**并做交叉回归；任一失败整体不通过，不能用单个 agent 的局部通过代替汇合结果。
- `mp-headless-runtime@1.6.0` 是**可选**工具（非微信官方）；无头结果不能替代微信开发者工具、真机、真实登录/支付/原生组件验收。
- 不新增默认依赖或必须使用该工具的硬要求；不引入内部路径和项目资料；不修改 ego（ego 继续用于浏览器）。

## UI / 交互质量（小程序与视觉复审配合）

按 [`skills/efe-review-rsi/references/ui-quality-checklist.md`](../efe-review-rsi/references/ui-quality-checklist.md) 检查并保留证据（不替代真机/开发者工具验收、像素门禁与人工审核）：

- 触摸命中区 ≥40×40px、间距不误触；安全区/胶囊按钮避让正确；不同机型宽度下无溢出/遮挡/操作不可达；
- 空态/加载态/错误态/禁用态齐全；加载不跳布局；错误可恢复；文案与术语一致；无占位/调试残留；
- 动效只过渡会变的属性，优先 `transform`/`opacity`，尊重 `prefers-reduced-motion`；不把不同 Space/无头运行时当登录隔离；
- 正常/取消/错误/空/持久化路径用项目验证 skill（`$efe-verify`）真实驱动；UI 对照同状态截图对接 `ui_compare`（O03）；视觉迁移按 `$efe-playbooks` 的 visual parity（基线即规格，非零差异即 fail）。
- 边界：Bombadil 等 Web/终端 UI 属性测试工具只覆盖其支持的表面，不声称覆盖微信小程序原生渲染/真机；未验证项如实标注（`$efe-adversarial` 为可选能力）。

## 合成 PoC 复跑

源码在仓库 `examples/miniapp-parallel-poc/`（说明见该目录 `README.md`、`uni-app/BUILD.md`、`THIRD_PARTY_NOTICES.md`）；仓库只收录可复跑源码，`node_modules`、`dist`、`workers`、`results` 与截图由本地运行生成。

```bash
cd examples/miniapp-parallel-poc
npm ci --ignore-scripts --no-audit --no-fund
cd uni-app && npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund && cd ..
npm run poc:all
```

- 前置：Node.js `>= 22`（建议 22.23.4+ 或 24.22.1+）；本机 Chrome 或 Edge（不下载浏览器、不连真实网络业务）；全部数据为合成内容（域名 `https://mock.demo.invalid`）。
- 覆盖：原生合成小程序 happy/failure 双进程并发与隔离、合并 uni-app 全 case 汇总、负例 `--break list|detail`、`list-dev`/`detail-dev` 并行构建+各自自测；`npm run poc:all` 全部符合预期退出 0。
- 边界：PoC 只证明无头合成环境下的并发/隔离/负例/并行重放能力，不代表真实客户工程、微信原生渲染或真机验收；仓库不附带预生成截图/运行产物作为验证证据，结果以使用者本地复跑生成并核对为准。

## 必须运行脚本与人工审批

- 必须运行 `profiles/miniapp/check.py`（或统一入口）与需要时的 PoC 脚本；构建、真机与发布验收由项目负责人/人类确认。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本退出码、CI 与人工审批执行。相关技能：`$efe-verify`、`$efe-playbooks`、`$efe-review-rsi`、`$efe-testing`、`$efe-delivery`。
