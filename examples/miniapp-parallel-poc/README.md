# 合成演示小程序 · 双 worker 并发与隔离 PoC（mp-headless-runtime）

本目录是一个**纯合成、可复跑**的最小验证工程：用独立 Node 进程驱动原创合成微信小程序的两个模块（列表筛选 / 详情保存），验证 `mp-headless-runtime@1.6.0` 在本机 Windows 上作为「Ego 类可编程无头驱动」的并发与隔离能力，并验证两个不同开发版本的模块可以**并行构建 + 各自无头自测**。

> 全部数据、文案、接口域名（`https://mock.demo.invalid`）均为原创合成内容，不包含任何真实业务、真实账号、真实 appid、私有代码或内部路径。本 PoC 不连接微信开发者工具、不登录微信账号、不访问真实网络业务。
>
> 仓库版本只收录可复跑源码、脚本与文档，不附带预生成截图、`results/`、`workers/` 或封签证据；验证结果与截图由使用者在本地按第 4 节复跑生成并核对。

## 1. 结论摘要（本机实测）

- **可用**：`mp-headless-runtime@1.6.0` 可在 Windows x64 + Node v22.22.0 上本地运行，使用 `browser-visual` provider 与本地 Chrome 无头模式，完成真实渲染、点击、输入、路由跳转/返回、本地 `wx.request` mock、Storage 读写、Toast、截图与布局检查。
- **双进程并发**：两个独立 Node 进程（不同 PID）同时运行，测试执行窗口实际重叠（原始原生场景进程窗口重叠约 3.8s，测试体窗口重叠约 2.4s；合并 uni-app 场景进程窗口重叠约 5.9s，测试体窗口重叠约 4.3s）。
- **隔离**：两个 worker 使用同名 Storage key（`demo_session` / `demo_cache`）但各自注入不同的假登录态与缓存，运行后互不污染；本地 mock 网络数据互不串扰；路由栈（列表 depth=1 → 详情 depth=2 → 返回 depth=1）各自独立；产物目录各自独立副本且运行前后 SHA-256 不变（只读）。
- **失败隔离**：一个 worker 故意断言失败时，其进程退出码为 1、门禁 `ok=false`；另一个 worker 仍退出 0、门禁通过、Storage 与产物未被污染；聚合门禁为非零。
- **合并功能全 case 汇总**：合并后的 uni-app 包含「列表筛选结果数」与「详情备注字数」两个新功能。`verify-uni-app.mjs` 不再只看 `results[0]`，而是汇总全部 `results` case 并断言无 `SKIPPED`、无缺失 case、每 case 断言全过：
  - 列表 worker：`SPEC-01-worker-list` 18 断言 + `SPEC-02-uni-app` 21 断言，共 39 断言；
  - 详情 worker：`SPEC-01-worker-detail` 17 断言 + `SPEC-02-uni-app` 16 断言，共 33 断言。
- **负例门禁**：故意打坏其中一个补充功能并重建后，被打坏一侧的补充用例失败、原有用例仍通过，另一侧两个用例继续全部通过，聚合门禁非零；`verify-uni-app.mjs --negative --break list|detail` 按预期退出 1 并写入 `pocExpectationsMet=true`。
- **不同开发版本并行构建 + 各自自测**：`parallel-replay.mjs` 将两个真实开发结果分别放入独立副本（`list-dev`：仅列表结果数；`detail-dev`：仅详情字数），同时启动两套 uni-app 构建（实测构建窗口重叠约 4.3s），再同时启动两套无头自测（实测测试窗口重叠约 4.4s）；两边源码/产物哈希不同、各自只含本模块特性、缓存与输出互不串扰、全部 case 通过。
- **重跑清理**：连续两轮运行使用新的 runId，Storage 每轮从种子重新注入（不会继承上一轮写入的缓存），输出目录每次只包含本次 run。
- **边界**：这是无头合成环境验证，**不是微信开发者工具/真机验证**，也不代表微信原生渲染、真实登录、支付、原生组件或 Skyline 的兼容性；并行重放证明的是「两个不同开发版本的构建与自测可并行执行且互不干扰」，不声称两个原始开发任务在墙钟时间上同时进行。

## 2. 环境与前置条件

- 操作系统：Windows x64（本机实测 Windows + Git Bash；脚本本身为跨平台 Node 脚本）。
- Node.js：`>= 22`（本机实测 `v22.22.0`）。注意：上游 `@mpcore/simulator@1.3.7` / `@mpcore/test@1.2.8` 声明 `engines.node = ^22.23.4 || ^24.22.1 || >=26.12.1`，在 v22.22.0 上 `npm ci` 会打印 `EBADENGINE` 警告，但本 PoC 实测可正常运行；生产使用建议升级到 Node 22.23.4+ 或 24.22.1+。
- 本地 Chrome 或 Edge 可执行文件（`browser-visual` 通过 `playwright-core` 启动本机浏览器，不下载浏览器、不连接已有浏览器会话）。脚本会按以下顺序自动探测，也可用环境变量 `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` 显式指定：
  - `%LOCALAPPDATA%\Google\Chrome\Bin\chrome.exe`
  - `%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe`
  - `C:\Program Files\Google\Chrome\Application\chrome.exe`
  - `C:\Program Files (x86)\Google\Chrome\Application\chrome.exe`
  - `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`
  - `C:\Program Files (x86)\Microsoft\Edge\Application\Microsoft Edge.exe`
  - `C:\Program Files\Microsoft\Edge\Application\msedge.exe`
- 不需要：微信开发者工具、微信账号、小程序 appid、任何真实业务凭据。

## 3. 安装（锁定依赖，禁用生命周期脚本）

在包根目录执行：

```bash
npm ci --ignore-scripts --no-audit --no-fund
```

再进入 `uni-app/` 安装编译依赖：

```bash
cd uni-app
npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund
cd ..
```

- 两个 `package-lock.json` 均锁定版本（lockfileVersion 3），`resolved` 指向官方 `https://registry.npmjs.org/`，并带 `integrity` 校验。
- 使用 `--ignore-scripts` 禁止安装期生命周期脚本；本 PoC 未执行任何第三方安装脚本。
- `uni-app` 使用 `--legacy-peer-deps`：Vue 2 / uni-app 生态的 peer 依赖与 npm 7+ 严格模式不兼容。
- 本目录**不包含** `node_modules`、`dist`、`workers` 或 `results`；请按上面命令本地安装与生成。

### 直接依赖与许可（上游元数据核查）

| 包 | 版本 | 许可 | 说明 |
|---|---|---|---|
| `mp-headless-runtime` | 1.6.0 | MIT | 主包；npm 发布带 SLSA Provenance（GitHub Actions OIDC）；仓库 `Wangjian-damon/mp-headless-runtime` |
| `@mpcore/simulator` | 1.3.7 | MIT | 无头小程序运行时内核（`weapp-vite/weapp-vite` 生态） |
| `@mpcore/test` | 1.2.8 | MIT | 测试辅助（`weapp-vite/weapp-vite` 生态） |
| `playwright-core` | 1.66.1 | Apache-2.0 | 启动本机 Chromium/Chrome/Edge 做 DOM 投影与截图 |
| `miniprogram-automator` | 0.13.0 | MIT | 微信官方自动化 SDK；仅 `official-ide` / `hybrid` provider 使用，本 PoC 未使用 |

uni-app 编译依赖（`uni-app/package.json` 锁定）：`@dcloudio/*@2.0.2-5030920261208001`（Apache-2.0）、`@vue/cli-service@4.5.19` / `@vue/cli-plugin-babel@4.5.19`（MIT）、`vue@2.6.14` / `vue-template-compiler@2.6.14`（MIT）、`core-js@3.38.1`（MIT）等；详见 `uni-app/BUILD.md`。

> 说明：`mp-headless-runtime` 是独立开源项目，与腾讯/微信无官方关联；它不包含微信闭源运行时或开发者工具二进制。

## 4. 运行

### 4.1 一键复跑（推荐）

完成第 3 节两次 `npm ci` 后，在包根目录执行：

```bash
npm run poc:all
```

`run-all.mjs` 会依次执行：

1. `build-uni.mjs`：构建合并版 uni-app（`uni-app/dist/build/mp-weixin`，16 个文件）；
2. `run-poc.mjs`：原生合成小程序 happy 场景（2 轮并发 + 重跑清理）+ failure 场景（一个 worker 故意失败）；
3. `verify-uni-app.mjs`：合并版 uni-app 双 worker 正例（列表/详情各 2 个 case，全部 PASS、无 SKIPPED）；
4. `verify-uni-app.mjs --negative --break detail`：打坏详情字数补充功能，验证该侧补充用例失败、另一侧继续通过、聚合门禁非零；
5. `verify-uni-app.mjs --negative --break list`：打坏列表结果数补充功能，验证该侧补充用例失败、另一侧继续通过、聚合门禁非零；
6. `parallel-replay.mjs`：`list-dev` 与 `detail-dev` 两个开发版本并行构建 + 各自无头自测。

全部步骤符合预期时 `npm run poc:all` 退出 0；任一步骤不符合预期退出 1。结果汇总写入 `results/run-all-summary.json`。

### 4.2 分步运行

```bash
# 构建合并版 uni-app（源码在 uni-app/src，含两个新功能）
npm run build:uni

# 原生合成小程序：happy（2 轮并发）+ failure（故意失败）
npm run poc

# 合并版 uni-app 双 worker 正例（列表 18+21 断言，详情 17+16 断言）
npm run poc:uni

# 合并版 uni-app 负例：故意打坏某一侧补充功能
npm run poc:uni:negative:detail
npm run poc:uni:negative:list

# 两个开发版本并行构建 + 各自自测
npm run poc:parallel

# 清理运行时生成物（workers/、results/）
npm run clean
```

也可直接运行脚本并传参：

```bash
node verify-uni-app.mjs --artifact <编译产物目录>
node verify-uni-app.mjs --negative --break list|detail
node parallel-replay.mjs
node run-all.mjs
```

如果浏览器不在默认路径：

```bash
PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="C:\path\to\chrome.exe" npm run poc:all
```

退出码约定：

- `npm run poc`：两个原生场景都符合预期时退出 0；否则退出 1。
- `npm run poc:happy`：两个 worker 都通过且所有隔离/并发检查通过时退出 0。
- `npm run poc:failure`：**故意返回 1**，因为聚合门禁为非零（这正是失败场景要验证的结果）；同时写入 `results/failure-summary.json`，其中 `pocExpectationsMet=true` 表示失败隔离符合预期。
- `npm run poc:uni`：合并版正例所有检查通过（含全部 case 汇总、无 SKIPPED）时退出 0；否则退出 1；缺少编译产物时退出 2。
- `npm run poc:uni:negative:detail|list`：**故意返回 1**（被打坏一侧失败导致聚合门禁非零）；`pocExpectationsMet=true` 表示失败隔离与门禁符合预期；若预期未满足则退出 2。
- `npm run poc:parallel`：并行重放所有检查通过时退出 0；否则退出 1。
- `npm run poc:all`：所有步骤都符合预期时退出 0；否则退出 1。

## 5. 目录结构

```text
.
├── package.json / package-lock.json
├── LICENSE                       # 本 PoC 原创代码 MIT 许可
├── THIRD_PARTY_NOTICES.md        # 第三方依赖与许可说明（不随包分发第三方源码/二进制）
├── .gitignore                    # 忽略 node_modules/dist/workers/results/日志
├── orchestrator.mjs              # 原生并发编排、隔离断言、门禁复核、汇总
├── run-poc.mjs                   # 原生入口（happy + failure）
├── build-uni.mjs                 # 构建合并版 uni-app
├── verify-uni-app.mjs            # 合并版 uni-app 正例 + 负例（全 case 汇总）
├── parallel-replay.mjs           # 两个开发版本并行构建 + 各自自测
├── run-all.mjs                   # 一键复跑入口（全部场景）
├── lib/common.mjs                # 公共工具：环境白名单、哈希、构建/测试封装、node_modules junction 隔离
├── fixtures/synthetic-mp/        # 原创合成原生小程序产物（app.json + 2 页面）
│   ├── app.json / app.js / app.wxss
│   ├── utils/store.js
│   └── pages/list/*  pages/detail/*
├── specs/                        # 原生小程序原版 spec（不含 uni-app 新功能断言）
│   ├── _timeline.mjs             # 记录 worker 进程内时间线（pid / test-start / test-end）
│   ├── list-filter.spec.mjs      # worker A：列表筛选 + 路由栈（18 断言）
│   ├── detail-save.spec.mjs      # worker B：详情加载 + 备注保存 + 路由栈（17 断言）
│   └── detail-save-fail.spec.mjs # worker B 故意失败版本
├── overlays/                     # 两个开发版本与基线的页面/spec 覆盖层
│   ├── base/uni-app/src/pages/list/list.vue     # 基线列表页（无结果数）
│   ├── base/uni-app/src/pages/detail/detail.vue # 基线详情页（无字数）
│   ├── list-dev/                 # 列表结果数开发版本（页面 + 补充用例 spec）
│   └── detail-dev/               # 详情字数开发版本（页面 + 补充用例 spec）
├── uni-app/                      # 合并版合成 uni-app Vue 2 源码 + 构建说明（BUILD.md）
│   ├── src/                      # 含列表结果数 + 详情字数两个新功能
│   ├── specs/                    # uni-app 专用 spec（含原用例 + 补充用例）
│   ├── uni-build-fix.cjs         # 构建期兼容/离线/上下文隔离补丁
│   └── package.json / package-lock.json / babel.config.js / postcss.config.js
├── workers/                      # 运行时生成：每 worker 独立源码/产物副本 / out / timeline / 构建日志
└── results/                      # 运行时生成：各场景 summary.json / logs/ / screenshots/
```

## 6. 验证内容与断言

每个测试 worker 都是独立的 `node` 进程，执行：

```bash
node node_modules/mp-headless-runtime/src/cli.mjs test \
  --artifact <worker 独立产物副本> \
  --spec <worker 专属 spec> \
  --provider browser-visual \
  --out <worker 独立输出目录>
```

### 6.1 并发窗口实际重叠

- 编排器同时 `spawn` 两个子进程，记录各自 `startedAt` / `endedAt` / `pid`。
- spec 内通过 `POC_TIMELINE_FILE` 写入 `test-start` / `test-end`（补充用例为 `count-test-start` / `count-test-end`、`note-count-test-start` / `note-count-test-end`）时间戳与 `process.pid`。
- 断言：PID 不同；进程窗口重叠 `min(endA,endB) - max(startA,startB) > 0`；测试体窗口（全部用例起止的最小/最大时间）重叠 `> 0`。
- 为拉宽重叠窗口，列表 `filter=todo` mock 响应延迟 1200ms，详情保存 POST mock 延迟 1500ms（均为本地 mock，不产生真实网络请求）。

### 6.2 同名 key 不同假登录态/缓存

- 两个 worker 都使用 Storage key `demo_session` 与 `demo_cache`：
  - 列表 worker：`demo_session = { nickname: '演示用户甲', role: 'list-worker' }`；`demo_cache` 初始 `{ owner: 'list-worker', lastFilter: 'all', savedCount: 0 }`；用例 0 结束后 `lastFilter='todo'`，用例 1 结束后 `lastFilter='all'`。
  - 详情 worker：`demo_session = { nickname: '演示用户乙', role: 'detail-worker' }`；`demo_cache` 初始 `{ owner: 'detail-worker', lastFilter: 'done', savedCount: 3 }`；保存后 `savedCount=4, lastSavedId='ITEM-101'`。
- 运行后读回 `results.json` 的 `storageFinal`：**逐个 case** 校验各自保持自己的值，且不包含对方的用户/角色/条目/缓存归属。

### 6.3 本地 mock 网络业务数据

- 所有请求指向 `https://mock.demo.invalid/...`（保留域名，不可解析），由运行时 `mockRequest` 规则在本地拦截并返回合成数据；spec 开启 `strictMocks: true`，任何未匹配请求都会导致失败。
- 同一 URL `/api/items?filter=...` 在两个 worker 中返回不同数据（甲视角 / 乙视角），各自断言只看到自己的数据。
- 校验每个 case 的 `networkLogs`：全部 `matched=true`、无 passthrough、URL 符合本模块白名单、响应中不含对方数据；`mockMissRejections` 与 `unhandledRejections` 均为空。
- 详情 worker 的保存请求断言 `POST /api/items/ITEM-101/save` 且请求体包含 `{ note: '已核验备注' }`。

### 6.4 路由栈 / 页面

- 列表 worker：初始列表 depth=1 → 点击条目进入详情 depth=2（query `id=ITEM-001`）→ 返回列表 depth=1。
- 详情 worker：初始列表 depth=1 → 进入详情 depth=2（query `id=ITEM-101`）→ 保存后返回列表 depth=1。
- 两个 worker 的路由栈与 query 断言分别通过。

### 6.5 合并版 uni-app 全 case 汇总

- 列表 spec（`uni-app/specs/list-filter.spec.mjs`）：原用例 `SPEC-01-worker-list`（18 断言）+ 补充用例 `SPEC-02-uni-app`（21 断言，校验 `#result-count` 文本随 `all/todo/done/all` 筛选变化）。
- 详情 spec（`uni-app/specs/detail-save.spec.mjs`）：原用例 `SPEC-01-worker-detail`（17 断言）+ 补充用例 `SPEC-02-uni-app`（16 断言，校验 `#note-count` 随输入变化及保存后保持正确）。
- `verify-uni-app.mjs` 对每个 worker 校验：
  - `results.length === 2`，无缺失 case，无 `SKIPPED`，两个 case 均 `PASS`；
  - 每个 case 断言数不低于阈值（列表 18/20、详情 17/15），且所有断言通过；
  - 门禁 `ok=true`、`gate` 复核退出 0、`skippedCases=0`、`cases=2`、`passedCases=2`、`assertions` 与 `passedAssertions` 等于全部 case 断言总和；
  - 每个 case 的 Storage 终值、mock 日志、截图名称均隔离；产物只读且哈希不变；8 张截图均为有效 PNG（>10KB）。
  - 截图文件按 `<场景前缀>-<worker>-<runId>-<画面>.png` 命名（正例前缀 `uni-positive`），每次运行/每个场景独立文件名，互不覆盖；正例 8 张中有 2 对画面字节相同（`list-filtered` 与 `list-count-todo` 同为待处理筛选态；`detail-saved` 与 `detail-note-count-saved` 同为保存后状态），按 SHA-256 去重为 6 张独立画面。

### 6.6 负例：打坏补充用例

`verify-uni-app.mjs --negative --break detail|list` 会：

1. 将合并版 uni-app 源码复制到独立构建目录（`workers/uni-app-negative-<target>/build/uni-app`），并对其应用 `node_modules` 隔离；
2. 在副本中故意打坏目标功能（不修改包内源码）：
   - `detail`：`computed noteCount` 从 `this.note.length` 改为 `this.note.length + 1`；
   - `list`：结果数文案从 `{{ items.length }}` 改为 `{{ items.length + 1 }}`；
3. 重新构建产物，并同时启动两个 worker 对打坏后的产物做无头自测；
4. 校验：
   - 被打坏一侧：进程非 0 退出、门禁失败、`results.length === 2`、**原有用例仍 PASS**、**补充用例 FAIL** 且错误信息包含预期文本（`字数` 或 `筛选结果`）、无 `SKIPPED`；
   - 另一侧：进程退出 0、门禁通过、两个用例均 PASS、无 `SKIPPED`、Storage/mock/截图隔离全部通过；
   - 聚合门禁 `ok=false`，`pocExpectationsMet=true`。
   - 负例健康侧截图使用 `uni-negative-<target>-<worker>-<runId>-<画面>.png` 独立命名，不会覆盖正例或另一负例的截图文件（健康侧运行在打坏后的产物上，部分画面会体现另一模块被破坏后的界面）。

### 6.7 不同开发版本并行构建 + 各自自测

`parallel-replay.mjs` 使用 `overlays/` 中的两个真实开发结果：

- `list-dev`：基线页面 + 列表结果数页面 + 列表补充 spec（18+21 断言）；
- `detail-dev`：基线页面 + 详情字数页面 + 详情补充 spec（17+16 断言）。

每个 worker 的隔离方式：

- **源码隔离**：各自复制 `uni-app` 源码，先覆盖 `overlays/base` 回到基线，再复制各自开发覆盖层（页面 + spec）与原生基线 spec；
- **依赖隔离**：每个 worker 的 `node_modules` 是独立真实目录，顶层包以 junction 指向共享已安装包，`.cache` 为各自独立真实目录（terser 缓存互不共享）；
- **构建隔离**：`uni-build-fix.cjs` 将 uni-app CLI 的 `getCLIContext()` 固定到当前 worker 目录，构建输出写入各自 `dist/build/mp-weixin`，不会写到共享目录；
- **运行隔离**：各自独立产物副本、`out`、`timeline.jsonl`、日志与截图。

校验：

- 两个构建进程 PID 不同、构建窗口实际重叠、均退出 0；源码哈希不同、产物哈希不同；产物各 16 个文件；
- `list-dev` 产物含 `result-count`、不含 `note-count`；`detail-dev` 产物含 `note-count`、不含 `result-count`；
- 两个 worker 的 `.cache` 均有内容且哈希不同，共享 `uni-app/node_modules/.cache` 前后哈希不变；
- 两个测试进程 PID 不同、测试窗口实际重叠、均退出 0；各自 2 个 case 全 PASS、无 SKIPPED、断言阈值与门禁统计通过；
- 每个 case 的 Storage、mock 日志、截图隔离通过；`out` 目录中不含对方模块特性文本；产物只读；截图使用 `replay-<worker>-<runId>-<画面>.png` 独立命名。

> 口径说明：两个开发任务本身是**分别独立完成**的（其原始执行时间窗不重叠）；本脚本是在集成阶段对这两个真实开发结果做**并行重放**，证明不同开发版本可以同时构建、各自自测且互不干扰，不声称两个原始开发会话曾同时在墙钟时间上运行。

### 6.8 重跑清理

- 原生 happy 场景连续跑两轮：每轮先清理该轮 worker 目录，重新复制 artifact 副本，使用新的 out 目录。
- 断言：两轮 runId 不同；第二轮初始 Storage 断言仍为种子值（worker A `lastFilter='all', savedCount=0`；worker B `savedCount=3`），证明没有继承上一轮写入的缓存。
- uni-app 正例、负例、并行重放每次运行前都会清理对应 `workers/<scenario>/` 目录并重新生成独立产物/输出。

## 7. 输出与证据

- `results/build-uni-summary.json`：合并版 uni-app 构建进程、耗时、产物哈希（16 文件）。
- `results/happy-summary.json`：原生 happy 场景所有检查项、两轮并发窗口数据、各 worker 的 runDir、artifact 哈希、Storage 终值、网络日志、路由断言、截图哈希。
- `results/failure-summary.json`：原生失败场景检查项、聚合门禁、失败 worker 的错误信息与断言。
- `results/uni-app-summary.json`：合并版 uni-app 双 worker 正例：全部 case（`cases.list` / `cases.detail`）、每个 case 的断言数/通过数/跳过标记、门禁统计、Storage/mock 隔离、重叠窗口、8 张截图信息（含 `scenario`、`workerId`、`runId`、`name`、`sha256`）。
- `results/uni-app-negative-detail-summary.json` / `results/uni-app-negative-list-summary.json`：负例：被打坏侧原用例通过/补充用例失败的错误信息、健康侧全部 case、聚合门禁、`pocExpectationsMet`、健康侧截图信息（独立 `uni-negative-<target>-...` 命名）。
- `results/parallel-replay-summary.json`：两个开发版本并行重放：构建/测试窗口重叠、源码/产物/缓存哈希、特性存在/缺失校验、全部 case、隔离检查、8 张截图信息（独立 `replay-<worker>-<runId>-...` 命名）。
- `results/run-all-summary.json`：一键复跑各步骤退出码、预期、校验结果与耗时。
- `results/logs/`：`run-all` 各步骤的 stdout/stderr 日志。
- `results/screenshots/`：从各 run 复制出的合成页面截图（PNG），文件名包含场景/worker/runId，例如 `round1-list-filtered.png`（原生）、`uni-positive-list-<runId>-list-count-all.png`、`uni-positive-detail-<runId>-detail-note-count-saved.png`、`uni-negative-detail-list-<runId>-list-filtered.png`、`replay-list-dev-<runId>-list-filtered.png`、`replay-detail-dev-<runId>-detail-note-count-saved.png`。同一 run 内不同 case 可能产生相同画面字节（如筛选待处理态与计数待处理态），核对时以各 summary 中的 `name`/`sha256` 为准。
- `workers/<scenario>/<worker>/out/<runId>/`：运行时原始封签证据（`manifest.json`、`results.json`、`events.jsonl`、`assertions.csv`、`seal.json`、`report.html`、`gate.json`、`screenshots/` 等）。
- 复核门禁命令（对任意 run 目录）：

```bash
node node_modules/mp-headless-runtime/src/cli.mjs gate --run <runDir>
```

## 8. 能力与限制（实测口径）

**本 PoC 实际验证的能力（`browser-visual` provider）**

- 逻辑执行：页面/组件 JS、`Page`/`App` 生命周期、`setData`、事件绑定（`bindtap`、`bindinput`）。
- 交互：点击（`tap`）、输入（`fill`）、返回（`navigateBack`）、路由跳转（`navigateTo`）。
- 渲染与截图：Chromium DOM/WXSS 投影，375×812 视口、DPR=2 的 PNG 截图；布局能力标记为支持（`layout: true`、`actionabilityHitTest: true`）。
- 网络 mock：`wx.request` 本地拦截、延迟、请求日志、`strictMocks`。
- Storage：`wx.getStorageSync` / `wx.setStorageSync` 会话内读写；`getStorageSync` 缺失 key 返回 `""` 的行为补丁。
- 反馈：`wx.showToast` 断言；路由栈与 query 断言。
- 封签与门禁：`seal.json` 哈希封签、`gate` 只读复核、退出码 0/1/2。
- 不同开发版本并行构建与各自无头自测（独立源码/产物/out/timeline/缓存 + junction 依赖隔离）。

**本 PoC 未验证 / 上游声明但未在本机验证的能力**

- 真实微信运行时/微信开发者工具/真机渲染与原生组件（`camera`、`live-player`、`web-view`、`map`、`canvas` 等）；`doctor` 显示本机 `official-ide` 为 `OFFICIAL_IDE_BLOCKED`（未登录微信开发者工具，本 PoC 未使用）。
- 真实 `wx.login` / 支付 / 硬件 / 网络请求；本 PoC 全部使用本地 mock 与合成 Storage。
- 多端 UX 矩阵、视觉基线 Diff、MCP Server、`mp_reload`、`hybrid` 自动升舱、`--concurrency` 内置 worker pool 等上游功能未在本 PoC 中逐一验证。
- 上游 README 声称支持原生 / Taro 3&4 / UniApp Vue 2&3 编译产物；本 PoC 实测了原生合成产物与合成 uni-app Vue 2 → mp-weixin 编译产物（官方 `@dcloudio/*@2.0.2-5030920261208001` + `@vue/cli-service@4.5.19`，16 个文件、约 162 KB），不等于 Taro、uni-app Vue 3 或其他版本已验证。
- 无头 Chromium 投影不等于微信 WebView 真实渲染；截图仅用于合成演示的交互/布局自检，不能替代微信开发者工具或真机验收。
- 并行构建/测试的隔离在本机 Windows + 上述 Node/依赖版本上实测；未验证其他操作系统、其他 Node 版本或大规模并发下的表现。

**成本**：本 PoC 仅使用本机 Node、本机 Chrome 与 npm 公开包，无付费服务、无云资源、无 API 调用费用。

## 9. 安全与合规

- 仅在本目录写入；不修改系统设置、全局 npm 包、已有工具实例或仓库。
- 子进程环境变量采用白名单构造，不继承任何密钥/令牌类环境变量。
- 安装使用 `--ignore-scripts`；未执行第三方安装脚本。
- 所有请求域名为不可解析的 `mock.demo.invalid`，并由本地 mock 拦截；`strictMocks` 保证无未匹配请求。
- 构建期 `uni-build-fix.cjs` 拦截非 localhost 的 `https.request`，阻断上游插件的更新检查外联；构建保持离线。
- 不含真实 appid、账号、密钥、内部路径或私有代码；不向任何外部服务上传数据。
