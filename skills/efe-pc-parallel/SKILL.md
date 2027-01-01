---
name: efe-pc-parallel
description: "EFE PC 端并行开发与测试：多个 agent 并行开发 Vue 3 + TypeScript PC 管理端时的隔离与汇合规范——独立 git worktree/分支与文件所有权、独立 dev server 端口与严格端口模式、独立构建缓存/输出、独立浏览器 profile/会话与测试账号或 mock、共享组件与依赖锁文件串行协调；各自运行 pc profile、vue-tsc/ESLint、单测与浏览器截图回归，汇合后重建同一版本跑全量检查、交叉回归与 UI 同状态对比，任一失败整体拒绝；并衔接项目验证 skill/feature map、visual parity playbook 与 UI/交互质量清单。用户要并行开发/测试 PC 前端或排查端口/缓存/登录态串扰时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“前端/PC 页面/Vue 并行开发/端口或登录态串扰/UI 对比”时使用。"
---

# EFE · PC 端并行开发与测试

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`profiles/pc/README.md`（§2.3 并行模式）、`docs/08-profile-entry.md`、`docs/05-agent-invocation.md`。PC 并行与小程序并行并列，均为 EFE 的一个专题，不替代后端/性能/交付流程（总入口见 `$efe`）。

## 适用场景

- 多个 agent 同时开发/验证 Vue 3 + TypeScript PC 管理端（列表页、详情页、公共组件、路由/权限等）。
- 需要避免并行时的端口冲突、构建缓存串扰、浏览器登录态/存储串扰、共享文件互相覆盖。
- 不适用：uni-app/小程序、Vue 2、React/Angular、后端/数据库（由其他 profile 或专题负责）；也不替代真实接口联调与人工验收。

## 并行隔离要求

1. **工作区与所有权**：每个 agent 使用独立 `git worktree` 与独立分支，遵守 `ownership.tsv` 与单写端；页面/模块按 owner 划分，同一文件只能有一个 owner。`src/router/**`、API client（`src/utils/request/**`、公共 `src/api/**` 入口）、共享 `types`、公共组件、公共 hooks/utils、样式主题、`package.json`/依赖锁文件等共享文件必须**单写端/串行协调**，约定修改顺序与集成人，不得各自同时修改后强行合并。
2. **dev server 端口**：为每个 agent 分配独立端口，并启用**严格端口模式**（如 Vite `server.strictPort: true` + 固定 `--port`，或等价配置），禁止端口占用时自动漂移到他人端口；在交接/日志中记录分配的端口，汇合前释放。
3. **构建缓存与输出**：每个 agent 使用独立构建输出目录（如 `dist` 指向各自工作区/独立 `outDir`）与独立缓存目录（如 `node_modules/.vite` / `cacheDir` 隔离）；不得共用同一构建目录或共享缓存。依赖安装/锁文件变更须串行协调并通知其他 agent 重新同步。
4. **浏览器会话与测试数据**：每个 agent 使用独立浏览器 profile / 会话（独立 `user-data-dir` 或隔离上下文）与独立测试账号或 mock 数据；不得共用登录态、Cookie、localStorage/sessionStorage 或 mock 状态。**Ego 仅作浏览器自动化工具**；不能把不同 Space 当作登录/存储隔离手段（官方不保证隔离），不得据此宣称已隔离。测试账号与数据必须脱敏/合成，不写入真实账号或私有地址。
5. **证据独立**：各 agent 在各自工作区/输出目录保存检查日志、单测结果、构建输出、截图与回归记录，文件名/路径可区分到 agent 与 runId；不覆盖他人证据。

## 每个 agent 必须运行

新项目按 `docs/standards/pc.md`，在 `ruoyi-tdesign/ruoyi-ui/` 使用 Node ≥22 和 Yarn。依赖及脚本须先审计并获授权。原包 `test` 脚本仅打印占位信息，须补实际单测并核对用例数；未补前记缺测，不得放行。

```bash
# PC 静态门禁（离线只读；--root 指向 PC 工程根）
python3 profiles/pc/check.py --root <PC工程根> --json

# 项目工具链（另跑项目实际单测）
yarn build:type
yarn lint
yarn stylelint
yarn build

# 浏览器实测/截图/回归（各自独立浏览器 profile 与端口，按项目实际工具执行）
```

- `pc` profile 退出码：`0` pass（实际扫描文件且无违规）；`1` 检出违规；`2` 参数/配置错误；`3` not_applicable（不是通过）。
- `pc` profile 是**静态预检**，只做 14 条高置信静态规则；不替代 `vue-tsc`、ESLint/Prettier/Stylelint、构建包体、运行时性能、真实接口联调与浏览器回归，也不等于真实接口/浏览器/性能验收。
- `--baseline` 只冻结已识别存量债务，**不得把新增违规写入 baseline 掩盖**；baseline 存在时仍须检查新增违规与真实测试证据。
- 浏览器截图必须同页签/同状态/同弹窗、正常业务流；布局以实测坐标/尺寸/列序/面板数据判定（见 `$efe-review-rsi` 与 `docs/03-three-gates.md` §4）。

### 可复跑命令模板（按项目实际脚本替换）

```bash
# 每个 agent：各自 worktree、固定端口、独立 outDir/cacheDir、独立 browser profile
python3 <fence-repo>/profiles/pc/check.py --root . --json > evidence/<agent>/pc-check.json
yarn build:type > evidence/<agent>/typecheck.log 2>&1
yarn lint > evidence/<agent>/eslint.log 2>&1
yarn stylelint > evidence/<agent>/stylelint.log 2>&1
# 另跑项目真实单测并记录断言数；原包 test 是占位命令，不算通过
yarn build > evidence/<agent>/build.log 2>&1
# 浏览器回归/截图：独立 profile/上下文与固定端口，输出到 evidence/<agent>/shots/

# 汇合后：同一集成提交与锁文件，重建同一版本并跑全量检查
python3 <fence-repo>/profiles/pc/check.py --root . --json
yarn build:type && yarn lint && yarn stylelint && yarn build
# 全量浏览器回归 + UI 同状态对比；任一失败整体拒绝
```

### 检查清单

- [ ] 独立 worktree/分支与页面/模块所有权；router、API client、共享 types、`package.json`/锁文件单写端或已串行协调
- [ ] 独立 dev server 端口 + 严格端口模式；独立构建输出与 Vite 缓存；独立 browser profile/上下文与测试账号或 mock
- [ ] 未把不同 Space 当作登录/Profile 隔离，未把 Ego 当作隔离机制
- [ ] 各 agent 已跑 `pc/check.py`、typecheck、lint、单测、build、浏览器回归并保留独立证据
- [ ] 汇合后重建同一版本，全量检查 + 交叉回归 + UI 同状态对比全部通过；无失败才可交付
- [ ] 未用 `--baseline` 掩盖新增违规；未把静态预检当作真实接口/浏览器/性能验收

## UI / 交互质量（与视觉复审配合）

并行开发 PC 管理端时，每个 agent 在提交前按 [`skills/efe-review-rsi/references/ui-quality-checklist.md`](../efe-review-rsi/references/ui-quality-checklist.md) 自查并保留截图/布局证据（不替代像素门禁、布局实测与人工视觉复审）：

- 同心圆角（外 = 内 + padding）、图标光学居中、阴影代替硬边框、动态数字 `tabular-nums`、标题 `text-wrap: balance`、图片细 outline；
- 只过渡会变的属性（禁止 `transition: all`）；优先 `transform`/`opacity`；`will-change` 只用于可合成属性且确有卡顿时；尊重 `prefers-reduced-motion`；
- 空态/加载态/错误态/禁用态齐全；焦点态可见且 Tab 顺序合理；命中区 ≥40×40px；对比度可读且不只靠颜色表达状态；
- 正常/取消/错误/空/持久化路径用项目验证 skill（`$efe-verify`）真实驱动；同状态截图与布局实测对接 `ui_compare`（O03）；视觉迁移按 `$efe-playbooks` 的 visual parity（基线即规格，非零差异即 fail，不改基线让差异通过）。

## 汇合与交叉回归

- 汇合后必须**重建同一版本**（同一集成提交/依赖锁），再跑全量检查：`pc` profile、`vue-tsc`/ESLint、单测、构建、全量浏览器回归与 UI 同状态对比。
- 交叉回归：不只验证各 agent 自己的页面，还要验证共享组件、路由/权限、公共样式与相邻模块；任一失败**整体拒绝**，不能以单个 agent 局部通过代替汇合结果。
- 集成期间不并行重启服务或跑写用例；失败回退/修复后重走全量检查；缺陷与纠正记入 `lessons-ledger.tsv`。

## 边界（不夸大工具能力）

- 本技能定义的是并行隔离与汇合的工程规范，**不声称**任何浏览器自动化工具、Ego 或平台已实测支持多 agent 并发多账号/多会话隔离；具体工具能力以实际验证结果为准，未验证项如实标注。
- 本 skill 只是流程指引，**不能自动强制门禁**；门禁由 `profiles/pc/check.py`、项目工具链、CI 与人工审批执行。
- 人类审批：凭据/TLS、真实账号、范围/基线变更、真实外部对接、发布/合并；不得由 agent 自签。相关技能：`$efe-verify`、`$efe-playbooks`、`$efe-review-rsi`、`$efe-testing`、`$efe-delivery`。
