# 合成 uni-app (Vue 2) → mp-weixin 编译与验证说明

本目录是一个**原创最小合成 uni-app Vue 2 项目**（列表筛选 / 详情保存两个页面），仅用于验证 `mp-headless-runtime@1.6.0` 对 **uni-app Vue 2 编译产物**（`dist/build/mp-weixin`）的适配能力，以及合并功能后的双 worker 回归与不同开发版本并行构建/自测。不包含真实业务、真实 appid、私有代码或内部路径。

当前 `src/` 为合并版，包含两个新功能：

- 列表页（`src/pages/list/list.vue`）：`#result-count` 显示「筛选结果：{{ items.length }} 条」；
- 详情页（`src/pages/detail/detail.vue`）：`#note-count` 显示「字数：{{ noteCount }}」，`noteCount = this.note.length`。

对应的 uni-app 专用 spec 位于 `uni-app/specs/`（含原用例与补充用例）；包根目录 `specs/` 保留原生小程序原版 spec，不要求原生合成产物具备新功能。

## 1. 上游依赖（均为官方公开 npm 包）

| 包 | 版本 | 许可 |
|---|---|---|
| `@dcloudio/uni-app` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/uni-mp-weixin` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/vue-cli-plugin-uni` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/uni-cli-shared` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/uni-template-compiler` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/webpack-uni-mp-loader` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/webpack-uni-pages-loader` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/uni-cli-i18n` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/uni-i18n` | 2.0.2-5030920261208001 | Apache-2.0 |
| `@dcloudio/types` | 3.4.8 | Apache-2.0 |
| `@vue/cli-service` / `@vue/cli-plugin-babel` | 4.5.19 | MIT |
| `vue` / `vue-template-compiler` | 2.6.14 | MIT |
| `core-js` | 3.38.1 | MIT |
| `regenerator-runtime` | 0.14.1 | MIT |
| `postcss-comment` | 2.0.0 | MIT |
| `cross-env` | 7.0.3 | MIT |
| `babel-plugin-import` | 1.13.8 | MIT |

`package-lock.json` 锁定全部 1407 个传递依赖（lockfileVersion 3，`resolved` 指向 `https://registry.npmjs.org/`）。

## 2. 安装（禁用生命周期脚本）

```bash
cd uni-app
npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund
```

- `--ignore-scripts`：禁止安装期生命周期脚本。
- `--legacy-peer-deps`：Vue 2 / uni-app 生态的 peer 依赖与 npm 7+ 严格模式不兼容，需放宽。
- 本目录不包含 `node_modules`、`dist` 或构建日志。

## 3. 构建

### 3.1 在包根目录构建合并版（推荐）

```bash
npm run build:uni
```

`build-uni.mjs` 会设置 `UNI_CLI_CONTEXT`、`NODE_OPTIONS="--openssl-legacy-provider --require ./uni-build-fix.cjs"`、`NODE_ENV=production`、`UNI_PLATFORM=mp-weixin`，在 `uni-app/` 下执行 `vue-cli-service uni-build`，并将构建进程信息与产物哈希写入 `results/build-uni-summary.json`。

### 3.2 在 `uni-app/` 目录直接构建

Git Bash：

```bash
UNI_CLI_CONTEXT="$(pwd -W)" \
NODE_OPTIONS="--openssl-legacy-provider --require ./uni-build-fix.cjs" \
NODE_ENV=production UNI_PLATFORM=mp-weixin \
node node_modules/@vue/cli-service/bin/vue-cli-service.js uni-build
```

或使用已配置好的 npm 脚本（`cross-env` 负责跨平台设置环境变量）：

```bash
npm run build:mp-weixin
```

PowerShell：

```powershell
$env:UNI_CLI_CONTEXT = (Get-Location).Path
$env:NODE_OPTIONS = "--openssl-legacy-provider --require ./uni-build-fix.cjs"
$env:NODE_ENV = "production"
$env:UNI_PLATFORM = "mp-weixin"
node node_modules/@vue/cli-service/bin/vue-cli-service.js uni-build
```

构建产物：`dist/build/mp-weixin/`（本机实测 16 个文件，约 162 KB，SHA-256 `5fb4e3e4d7776b6ba5aa0ddb33d01c3930ed6d09ff38fc001a28c0e3f4a051c2`）。其中：

- `pages/list/list.wxml` 含 `result-count`（列表结果数）；
- `pages/detail/detail.wxml` 含 `note-count`（详情字数）。

## 4. 上游打包/兼容问题与本地规避（未修改 node_modules）

在 Node v22.22.0 + npm 10.9.4 下，官方 uni-app Vue 2 CLI 依赖组合存在以下问题，本 PoC 用环境变量/预加载脚本规避，未改动任何第三方包文件：

1. **`UNI_CLI_CONTEXT` 未定义 / 依赖 junction 时上下文指向共享目录**：`@dcloudio/vue-cli-plugin-uni/lib/env.js` 在第 90 行调用 `plugin.init()`，但第 194 行才赋值 `UNI_CLI_CONTEXT`；它调用 `@dcloudio/uni-cli-shared/lib/util` 的 `getCLIContext()`，而后者通过 `__dirname` 向上推算项目根。直接安装时 `UNI_CLI_CONTEXT` 需显式传入；当 `node_modules` 顶层包使用 junction 指向共享安装目录时，`__dirname` 会落到共享目录，导致输入/输出上下文指向共享工程。规避：`uni-build-fix.cjs` 在预加载阶段覆写 `getCLIContext()` 返回 `__dirname`（即当前 `uni-app` 工程目录），使 `UNI_CLI_CONTEXT`、默认输入/输出目录始终指向当前 worker 自己的目录。
2. **未声明的必需依赖**：`@dcloudio/uni-i18n`、`regenerator-runtime` 未随插件自动安装。规避：在 `package.json` 显式声明并锁定版本。
3. **缺少 `postcss.config.js`**：补标准配置（`postcss-comment`、`postcss-import`、`autoprefixer`、`@dcloudio/vue-cli-plugin-uni/packages/postcss`）。
4. **`Export 'recyclableRender' is not defined`**：插件自带补丁版 `@vue/component-compiler-utils`（位于 `node_modules/@dcloudio/vue-cli-plugin-uni/packages/@vue/component-compiler-utils`）不在 Node 默认解析路径，`templateLoader.js` 解析到根目录上游 3.3.0。规避：`uni-build-fix.cjs` 通过 `module-alias` 将 `@vue/component-compiler-utils` 指向插件自带补丁版。
5. **Node 22 + webpack 4**：需要 `NODE_OPTIONS=--openssl-legacy-provider`。
6. **离线保护**：官方插件加载时会尝试向 `uniapp.dcloud.net.cn` 发送更新检查请求（仅随机构建 UUID 等，无业务数据）；`uni-build-fix.cjs` 在构建期拦截非 localhost 的 `https.request`，返回无操作的请求对象，构建保持离线且不刷错误栈。
7. **并行构建缓存隔离**：terser 缓存默认写入 `process.cwd()` 所属工程的 `node_modules/.cache/terser-webpack-plugin`。并行重放时每个 worker 的 `node_modules` 为独立目录且含独立 `.cache`，构建时以该 worker 的 `uni-app` 目录为 cwd，因此缓存不会写入共享安装目录。

## 5. 用 mp-headless-runtime 验证编译产物

先在包根目录完成根依赖安装（`npm ci --ignore-scripts --no-audit --no-fund`），再执行：

```bash
# 合并版正例：两个独立 Node 进程并发驱动编译产物副本
npm run poc:uni

# 负例：故意打坏某一侧补充功能并重建，验证该侧补充用例失败、另一侧继续通过
npm run poc:uni:negative:detail
npm run poc:uni:negative:list

# 两个开发版本并行构建 + 各自自测
npm run poc:parallel

# 一键复跑全部场景（含原生、合并正例、两个负例、并行重放）
npm run poc:all
```

`verify-uni-app.mjs` 默认读取 `uni-app/dist/build/mp-weixin`，也可用 `--artifact <路径>` 或环境变量 `UNI_APP_ARTIFACT` 指定。

脚本会启动两个独立 Node 进程，分别用 `uni-app/specs/list-filter.spec.mjs` 与 `uni-app/specs/detail-save.spec.mjs` 并发驱动编译产物副本，并**汇总全部 results case**（不只看 `results[0]`），验证：

- 每个 worker 2 个 case（原用例 + 补充用例）全部 `PASS`，无 `SKIPPED`、无缺失；
- 列表 18+21 断言、详情 17+16 断言均通过，门禁 `PASS_BROWSER_VISUAL`、`skippedCases=0`；
- 进程窗口与测试体窗口实际重叠；
- 同名 Storage key 不同假登录态/缓存按 case 逐一校验、互不污染；
- 本地 mock 网络数据、路由栈（列表 depth=1 → 详情 depth=2 → 返回 depth=1）正确；
- 产物目录只读（运行前后 SHA-256 不变）；
- 截图有效（PNG，8 张）。

结果写入 `results/uni-app-summary.json`，截图复制到 `results/screenshots/uni-positive-<worker>-<runId>-<画面>.png`；负例健康侧截图使用 `uni-negative-<target>-<worker>-<runId>-<画面>.png`，并行重放使用 `replay-<worker>-<runId>-<画面>.png`，互不覆盖。每个 summary 的截图条目均记录 `name`、`scenario`、`workerId`、`runId`、`sha256`、`bytes`，可用 SHA-256 核对文件；同一 run 内可能存在画面字节相同的重复图对（如待处理筛选态与计数待处理态、保存后与字数保存后）。

负例结果写入 `results/uni-app-negative-<target>-summary.json`（`pocExpectationsMet=true`、`aggregateGate.ok=false`，脚本按约定退出 1）；并行重放结果写入 `results/parallel-replay-summary.json`。

> 说明：本目录不随 zip 分发 `dist/` 编译产物（其中包含编译后的 uni-app 运行时代码，属 Apache-2.0 第三方代码）；请按上述步骤从本目录原创源码本地构建。`manifest.json` 中 `appid` 为空，编译器在 `project.config.json` 中写入占位符 `touristappid`，不含任何真实 appid。

## 6. 与并行重放的关系

包根目录 `overlays/` 保存两个真实开发结果与基线页面：

- `overlays/base/`：基线列表页与详情页（无新功能）；
- `overlays/list-dev/`：仅列表结果数版本（页面 + 列表补充 spec）；
- `overlays/detail-dev/`：仅详情字数版本（页面 + 详情补充 spec）。

`parallel-replay.mjs` 为每个开发版本创建独立 `uni-app` 副本（基线 + 对应开发覆盖层 + 原生基线 spec + 对应开发 spec），使用 junction 顶层包 + 独立 `.cache` 构造各自 `node_modules`，同时启动两套构建与两套无头自测，验证不同开发版本可以并行构建、各自模块自测且互不干扰。该脚本验证的是集成阶段对两个真实开发结果的并行重放，不代表两个原始开发任务在墙钟时间上同时执行。
