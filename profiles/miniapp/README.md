# 小程序端工程围栏检查器（profile=miniapp）

离线、只读、仅依赖 Python 3.10+ 标准库的静态门禁，面向 **uni-app（Vue 2/3）编译到微信小程序（mp-weixin）** 的工程。它把小程序端可机器判定的高置信规范落成硬失败，把需要真机/联调/人工判断的事项单列为 `manual_checks`，不把静态扫描冒充成完整验收。

已集成到通用仓 `profiles/miniapp/`；统一入口 `tools/fence_profiles.py` 与 manifest（含可选 `profile_roots`）见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)。

## 1. 适用栈与边界

- **默认 [unibest](../../docs/standards/miniapp.md)**：根目录为 `unibest/`。检测 `pages.config.ts`、`manifest.config.ts`、uni-app 依赖、unibest 名称或 UniPages 插件与微信目标。没有生成 JSON 也检查 `src/`，配置缺失必须重建后复验，不执行 TypeScript 配置。`src/http/http.ts` 与 `src/http/httpRequest.ts` 是该栈的请求封装；不豁免整个 `http`、`hooks` 或页面目录。

- **适用**：`pages.json` + `manifest.json` 结构的 uni-app 工程，且目标包含 `mp-weixin`（`manifest.json` 有 `mp-weixin` 配置，或 `package.json` 有 `mp-weixin` 脚本，或存在 `project.config.json`）。
- **不适用（exit 3）**：微信原生小程序（`app.json`/`app.js`）、其他小程序平台单独工程、纯 H5/App 工程、uni-app x、空目录或无法识别的目录。
- **只读**：不执行被扫文件里的任何指令，不联网，不写 `--root`，不读取 `.env*`、`project.private.config.json`、`*.pem`、`*.key` 等敏感文件。
- **脱敏**：输出只含相对路径、行号、规则编号和修复建议；不输出源码片段、密钥值、完整 URL 或 base64 内容。
- **不替代**：真机验证、接口联调、隐私协议配置、业务验收、性能实测、视觉验收。

### 1.1 并行模式（多 agent 隔离与汇合交叉回归）

多个 agent 并行开发/验证小程序时：

- 每个 agent 使用**隔离工作区**、独立构建输出、独立无头运行时、独立模拟登录及存储、独立网络 mock 与各自证据；不得共用构建目录、登录态、存储或 mock 状态。
- 汇合后必须**重建同一版本**并做交叉回归；任一失败整体不通过，不能以单个 agent 的局部通过代替汇合结果。
- `mp-headless-runtime@1.6.0` 是**可选**工具（非微信官方）；合成 uni-app Vue 2 → mp-weixin 双进程已跑通，但不等于真实客户工程或微信验收。
- 原生能力、真实渲染、登录支付等仍在开发者工具和真机另验；无头运行时结果不能替代真机/开发者工具验收。
- 不新增默认依赖或必须使用该工具的硬要求；不引入内部路径和项目资料；不修改 ego（ego 继续用于浏览器，并非替换）。
- 可复跑合成 PoC 源码：[`examples/miniapp-parallel-poc/`](../../examples/miniapp-parallel-poc/README.md)（纯合成双 worker 并发/隔离/负例/并行重放，`npm run poc:all`）。仓库只收录源码与脚本，不含 `node_modules`、`dist`、`workers`、`results` 或预生成截图；结果与截图由本地复跑生成并核对，不能冒充微信真机/开发者工具验收。

## 2. 文件说明

| 文件 | 说明 |
| --- | --- |
| `check.py` | 自包含 CLI，`profile="miniapp"` |
| `test_check.py` | 自包含正/反例与误报控制测试，`python -m unittest -v test_check.py` |
| `README.md` | 本指南 |
| `examples/compliant/` | 最小合规 uni-app 样例（exit 0） |
| `examples/violating/` | 合成违规样例（exit 1，覆盖大部分规则） |

## 3. 命令与参数

```bash
# 基本用法（--root 指向 uni-app 项目根：包含 src/pages.json 或根 pages.json）
python check.py --root <项目根> [--json]

# 可选参数
python check.py --root <项目根> --src src
python check.py --root <项目根> --dist dist/build/mp-weixin
python check.py --root <项目根> --max-package-mb 2.0 --max-inline-base64-kb 10
python check.py --root <项目根> --allow-network-dirs utils,api,store
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--root` | 必填 | uni-app 项目根目录；自动识别 `<root>/src/pages.json`（CLI 工程）或 `<root>/pages.json`（HBuilderX 工程）。也可直接指向 `src/`。 |
| `--json` | 关 | stdout **只输出一个 JSON 对象**（UTF-8），不混入其他文本。 |
| `--src` | 自动 | 显式指定源码根目录；必须位于 `--root` 内且包含 `pages.json` 与 `manifest.json`。 |
| `--dist` | 无 | 已构建的 mp-weixin 产物目录（如 `dist/build/mp-weixin`）；必须位于 `--root` 内且含 `app.json`。提供后执行 `MINI-RES-03` 包体检查。 |
| `--max-package-mb` | `2.0` | 单包体积上限（MB），对齐微信官方“单个分包/主包不超过 2M”。 |
| `--max-inline-base64-kb` | `10` | 内联 base64 图片阈值（KB），对齐微信性能诊断标准“首页 WXSS 内联 base64 图片 > 10kB 不通过”。 |
| `--allow-network-dirs` | `utils,api,store` | 允许直接发起网络请求的目录名/文件名（逗号分隔）。 |

### 退出码

| 退出码 | `status` | 含义 |
| --- | --- | --- |
| `0` | `pass` | 规则实际执行且有覆盖（`checked > 0`），未检出违规 |
| `1` | `fail` | 检出违规，`findings` 非空 |
| `2` | `error` | 参数/配置/解析/路径越界/内部错误；`errors` 非空 |
| `3` | `not_applicable` | 未识别到适配的 uni-app mp-weixin 工程，或缺少 mp-weixin 目标配置 |

### JSON 输出

```json
{
  "profile": "miniapp",
  "version": "1.0.0",
  "status": "pass|fail|error|not_applicable",
  "checked": 18,
  "findings": [
    {
      "rule": "MINI-ROUTE-01",
      "path": "src/pages.json",
      "line": 22,
      "message": "页面文件不存在：src/pages/missing/missing.vue；请补齐 .vue 文件或修正 pages.json 路径"
    }
  ],
  "errors": [],
  "warnings": [],
  "manual_checks": ["MANUAL-01 ..."],
  "rules_run": ["MINI-ROUTE-01", "..."],
  "files_scanned": 187,
  "stack": {
    "framework": "uni-app",
    "target": "mp-weixin",
    "vue": "2",
    "source_root": "src",
    "layout": "src"
  }
}
```

- `checked`：实际执行的规则数（默认 18；提供 `--dist` 时 19）；`pass` 时必大于 0。
- `findings[].path`：相对 `--root` 的 POSIX 路径；`line` 为 1 起始整数。
- `manual_checks`：不计入 `findings` 的人工/实测项；`--dist` 未提供时包含 `MANUAL-11` 提示。
- 错误/不适用时 `findings` 为空，`errors` 说明原因。

### 1.2 与上一版规范和本地 `unibest` 的兼容落点（人工/文档约束）

- **本地包事实**：unibest 4.0.0，Vue ^3.4.21、TS ~5.8.0、Vite 5.2.8、Pinia 2.0.36、UnoCSS 66.0.0、`@dcloudio/uni-app`/`uni-mp-weixin` 3.0.0-4070620250821001、`tdesign-miniprogram` ^1.11.1、`tdesign-mobile-vue` ^1.11.0；Node ≥20、`pnpm@10.10.0`（`preinstall` 强制 pnpm）；`pages.config.ts`/`manifest.config.ts` 生成 `src/pages.json`/`src/manifest.json`，原包缺少生成文件会报 `MINI-GEN-01`；`vite.config.ts` 的 UniPages `subPackages: ['src/pages-sub']`；`src/http/interceptor.ts` 统一 baseUrl/query/60s 超时/Bearer token 并拦截 `request`/`uploadFile`。
- **原包请求层/示例缺陷（新代码必须修正，不整体豁免）**：
  - `src/http/http.ts` 成功 resolve `responseData.data`，但 HTTP 2xx 且业务码非 `Success0(0)/Success200(200)` 时只 toast 后仍 resolve——**Promise resolve ≠ 业务成功**；`httpRequest.ts` 返回 `[err, data]` 元组并捕获 reject，但同样受 `http.ts` 业务码缺陷影响。
  - 本包 Java 后端列表返回 `TableDataInfo`（顶层 `rows/total/code/msg`，无 `data`），详情/写操作返回 `R<T>`；原包取 `responseData.data` 会使列表得到 `undefined`。新项目需在请求层按真实契约适配（`rows/total` 返回完整 `TableDataInfo` 或归一化；`data` 返回业务数据；业务码非成功 reject），不能前后端各猜一套。
  - `src/hooks/useUpload.ts` 直接调用 `uni.uploadFile`，会被 `MINI-REQ-01` 报出；上传应走 `src/api/**` 或 `src/utils/uploadFile.ts`（默认允许目录 `utils,api,store`），不得把 `hooks` 加入允许目录掩盖。
  - `src/api/login.ts` 的 `logout()` 使用 `GET /auth/logout`，本包 Java 后端为 `POST /auth/logout`，联调前修正并验证。
  - 原包同时带 `http.ts`/`httpRequest.ts`/`alova.ts`/`vue-query.ts` 示例；新业务只选一条请求链路，默认 `http.ts`（需要业务加密/统一弹窗时用 `httpRequest.ts`），不要混用。
- **上一版规范吸收**：`docs/standards/miniapp.md` 已吸收原链接工作区 v1.0.2 `03-UI交互规范.md` 的 LAYOUT/DIALOG/STATE/RESP/INT/SHOT 规则并按小程序/PC 微信适配（同页面/同状态/同弹窗对比、空/加载/错误/401 区分、禁止假成功、五档视口在 PC 微信/平板覆盖并补移动端宽度/横竖屏/安全区/键盘、截图脱敏、最新构建/head 证据）；吸收 `02-代码规范.md` 的 NO/TEST/HC 与 `01-全局约束与通用约束.md` 的写集/回读/不伪造成功/最小改动/脱敏要求。隐私/分包/包体/HTTPS/AppSecret 等以微信官方与 uni-app 文档核验为准。
- **自动 vs 人工**：`miniapp/check.py` 默认 18 条（`--dist` 时 19 条）静态规则 + `MANUAL-01..11` 人工项；登录/授权/刷新/退出、请求封装与业务码、`httpRequest` 元组、隐私指引与同意时机、真机基础库、富文本净化、越权/脱敏、启动/渲染性能、总包体积、UI 交互/响应式/截图证据等需人工/开发者工具/真机验收（详见 `docs/standards/miniapp.md` 第 4–6 节）。模块自测 50 个用例。

## 4. 规则表

> 规则编号唯一；默认全部执行（`MINI-RES-03` 仅在提供 `--dist` 时执行）。所有规则只做静态检查，不执行被扫代码。

| 规则 ID | 触发场景 | 失败定位 | 修复建议 | 依据 |
| --- | --- | --- | --- | --- |
| `MINI-GEN-01` | unibest 源工程尚未生成 `src/pages.json` 与 `src/manifest.json` | `pages.config.ts` | 审核并授权后在项目根构建 mp-weixin，再查路由、配置、隐私与分包；只生成一份视为配置错误 | [小程序规范](../../docs/standards/miniapp.md) |
| `MINI-ROUTE-01` | `pages[]` 或 `subPackages[]/subpackages[]` 声明的页面没有对应 `.vue` 文件（mp-weixin 不编译 `.nvue`） | `pages.json` 对应 `path` 行 | 补齐 `.vue` 页面文件，或修正 `pages.json` 路径 | [uni-app pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html)、[微信分包](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html) |
| `MINI-ROUTE-02` | `tabBar.list` 缺失/不是数组/数量不在 2–5；`tabBar.list[].pagePath` 不在主包 `pages` 中 | `pages.json` 的 `tabBar` 或 `pagePath` 行 | tabBar 页面放主包；`list` 配置 2–5 项 | [微信分包打包原则](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html)、[uni-app pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html) |
| `MINI-ROUTE-03` | `preloadRule` 的 key 不是有效页面；`packages` 不是分包 `root`/`name`/`__APP__`；`network` 不是 `all`/`wifi` | `pages.json` 对应 key/值行 | 修正预下载页面、分包名或网络条件 | [微信分包预下载](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/preload.html)、[uni-app pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html) |
| `MINI-ROUTE-04` | 分包 `root` 为空/含 `..`/绝对路径/重复/是另一分包子目录；页面路径重复；主包页面落在分包 `root` 内 | `pages.json` 对应行 | 调整分包根目录与页面归属，保证路径唯一且不嵌套 | [微信分包打包原则](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html)、[uni-app pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html) |
| `MINI-ROUTE-05` | `globalStyle.usingComponents` 或页面 `style.usingComponents` 的本地组件路径找不到文件（`plugin://`、网络地址、npm/easycom 裸路径不判） | `pages.json` 组件路径行 | 补齐组件文件或修正路径；确认 `wxcomponents`/组件目录存在 | [uni-app pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html)、[微信自定义组件](https://developers.weixin.qq.com/miniprogram/dev/framework/custom-component/) |
| `MINI-ROUTE-06` | `tabBar` 的 `iconPath`/`selectedIconPath` 文件不存在、使用网络地址或超过 40KB | `pages.json` 图标路径行 | 使用本地图标并压缩到 40KB 以内 | [uni-app pages.json tabBar](https://uniapp.dcloud.net.cn/collocation/pages.html) |
| `MINI-CONFIG-01` | `manifest.json` 的 `mp-weixin.appid` 与 `project.config.json` 的 `appid` 都为空 | `manifest.json` 的 `mp-weixin` 行 | 配置真实小程序 appid（不要提交到公开仓库） | [uni-app manifest](https://uniapp.dcloud.net.cn/collocation/manifest.html)、[微信全局配置](https://developers.weixin.qq.com/miniprogram/dev/reference/configuration/app.html) |
| `MINI-PRIVACY-01` | 源码调用 `getLocation`/`chooseLocation`/`getFuzzyLocation`/`onLocationChange`/`startLocationUpdate`/`startLocationUpdateBackground`/`choosePoi`/`chooseAddress`，但 `manifest.json` 的 `mp-weixin.requiredPrivateInfos` 未声明 | 首次调用的源码文件与行 | 在 `mp-weixin.requiredPrivateInfos` 声明对应接口，并在小程序后台开通接口权限 | [微信 requiredPrivateInfos](https://developers.weixin.qq.com/miniprogram/dev/reference/configuration/app.html)、[wx.getLocation](https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.getLocation.html) |
| `MINI-PRIVACY-02` | 使用位置接口但 `mp-weixin.permission.<scope>.desc` 缺失/为空/超过 30 字符（`getLocation`/`chooseLocation`/`onLocationChange`/`startLocationUpdate`/`choosePoi` → `scope.userLocation`；`getFuzzyLocation` → `scope.userFuzzyLocation`；`startLocationUpdateBackground` → `scope.userLocationBackground`） | `manifest.json` 权限行 | 配置非空且不超过 30 字符的用途说明 | [微信 permission](https://developers.weixin.qq.com/miniprogram/dev/reference/configuration/app.html)、[微信授权 scope](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/authorize.html) |
| `MINI-PRIVACY-03` | 调用 `startLocationUpdateBackground` 但 `mp-weixin.requiredBackgroundModes` 未包含 `location` | 首次调用的源码文件与行 | 在 `mp-weixin.requiredBackgroundModes` 声明 `location` | [wx.startLocationUpdateBackground](https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.startLocationUpdateBackground.html) |
| `MINI-API-01` | 小程序逻辑层使用 `document.`、`window.`、`localStorage`、`sessionStorage`、`navigator.`、`alert(`、`XMLHttpRequest`（注释/字符串/`#ifdef H5`/`#ifndef MP-WEIXIN`/`renderjs`/`typeof` 守卫/运行时 H5 分支/`static alert` 方法定义除外） | 源码文件与行 | 改用 `uni.*` API；H5 专用代码用 `#ifdef H5` 条件编译隔离 | [微信运行环境](https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/env.html)、[微信小程序简介](https://developers.weixin.qq.com/miniprogram/dev/framework/quickstart/)、[uni-app 条件编译](https://uniapp.dcloud.net.cn/tutorial/platform.html) |
| `MINI-API-02` | 使用 `eval(` 或 `new Function(` 动态执行 JS（`new Function('return this')` 除外） | 源码文件与行 | 改为静态代码或服务端计算 | [微信 JavaScript 支持情况](https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/js-support.html) |
| `MINI-REQ-01` | 页面/组件直接调用 `uni.request`/`wx.request`/`uploadFile`/`downloadFile`/`fetch`/`axios`/`new XMLHttpRequest`，未走 `utils/`、`api/`、`store/`（可用 `--allow-network-dirs` 调整） | 源码文件与行 | 统一走请求封装，集中处理 baseURL、鉴权、超时、错误提示与重复请求 | 工程约定（请求边界）；[微信网络能力](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html) |
| `MINI-REQ-02` | 源码（模板/脚本/样式/SCSS）存在明文 `http://` 地址（注释、`localhost`/`127.0.0.1`/`0.0.0.0`/局域网 IP/`www.w3.org`、`#ifdef H5` 除外） | 源码文件与行 | 改为 `https://` 或集中配置；正式环境小程序要求 HTTPS | [微信网络能力](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html) |
| `MINI-SEC-01` | 源码出现 PEM 私钥块、`privateKey(s)` 附近的超长 base64 字面量、或 `appSecret` 字面量 | 源码文件与行（不回显值） | 移至服务端或安全配置注入，禁止进入小程序包 | [微信网络能力（AppSecret 保存到后台）](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html) |
| `MINI-RES-01` | 主包或单个分包的源码静态资源（图片/音视频/字体）合计超过 `--max-package-mb`（默认 2MB；不含 JS/CSS/`wxcomponents`/`uni_modules`） | `pages.json` 对应行 | 压缩资源、移入分包或 CDN；完整包体请用 `--dist` 复测 | [微信分包大小限制](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages.html)、[代码包体积优化](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start_optimizeA.html) |
| `MINI-RES-02` | 源码内联 `data:image/...;base64,...` 超过 `--max-inline-base64-kb`（默认 10KB） | 源码文件与行（只报大小） | 改为静态资源或 CDN URL | [微信性能诊断标准](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/perf_diagnostic_rules.html)、[代码包体积优化](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start_optimizeA.html) |
| `MINI-RES-03` | 提供 `--dist` 时，构建产物主包或单个分包超过 `--max-package-mb`（默认 2MB） | `dist` 下 `app.json` 行 | 压缩资源、拆分分包、减少全局组件/插件 | [微信分包大小限制](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages.html)、[代码包体积优化](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start_optimizeA.html) |
| `MINI-VUE-01` | `.vue` 模板中元素/组件上的 `v-for` 缺少 `:key`/`v-bind:key`/`key`（`<template>`/`<block>` 上的 `v-for` 不判；注释与 `#ifdef H5` 块不判） | `.vue` 文件与标签起始行 | 使用稳定唯一键值，避免用 `index` 作为 key | [Vue 2 列表渲染 key](https://v2.vuejs.org/v2/guide/list.html#Maintaining-State) |

## 5. 人工/实测项（`manual_checks`）

以下事项无法靠静态扫描可靠判定，输出中固定列出，不计入 `findings`：

- `MANUAL-01` 登录与授权：`uni.login` 换取服务端会话、token 过期/失效处理、拒绝授权后的降级提示。
- `MANUAL-02` 请求封装：统一 baseURL、超时、鉴权头、错误提示、重复请求取消；确认所有页面请求均走封装。
- `MANUAL-03` 隐私合规：小程序后台《用户隐私保护指引》、隐私弹窗与接口调用时机；`requiredPrivateInfos` 仅覆盖位置/地址接口。
- `MANUAL-04` 包体实测：构建后主包/单个分包 ≤ 2MB、总包 ≤ 30MB（服务商代开发 20MB）；可用 `--dist` 或微信开发者工具静态依赖分析。
- `MANUAL-05` 启动性能：按需注入、分包预下载、避免非必要全局自定义组件/插件；关注 `globalStyle.usingComponents` 数量与体积。
- `MANUAL-06` 渲染性能：长列表分页/虚拟列表、图片懒加载与压缩、避免模板复杂表达式与高频 setData。
- `MANUAL-07` 错误处理：网络失败/超时/登录过期/授权拒绝（fail 回调）均有用户可感知提示与重试路径。
- `MANUAL-08` 真机兼容：iOS/Android/PC 微信基础库差异、`wx.*` 与 `uni.*` 跨端差异、条件编译 `#ifdef MP-WEIXIN` 是否完整。
- `MANUAL-09` 代码卫生：清理生产代码 `console.log`、未清理的 `setInterval`/`setTimeout`、未使用页面/组件/静态资源。
- `MANUAL-10` 发布设置：`project.config.json` 的 `urlCheck=false` 仅用于开发；发布前关闭跳过域名校验并核对 HTTPS 合法域名。
- `MANUAL-11` 构建产物包体大小未测量（未提供 `--dist`）；构建后使用 `--dist <dist/build/mp-weixin>` 复跑 `MINI-RES-03`。

## 6. 合规 → 违规对照复跑

```bash
# 合规样例：exit 0
python check.py --root examples/compliant --json

# 违规样例：exit 1，覆盖路由/配置/隐私/平台 API/请求边界/明文 HTTP/密钥/内联 base64/v-for key
python check.py --root examples/violating --json

# 自测（50 个用例，含正例、反例、误报控制、退出码、路径安全）
python -m unittest -v test_check.py
```

`examples/violating` 故意不包含 2MB 大文件；`MINI-RES-01`/`MINI-RES-03` 由 `test_check.py` 用临时夹具覆盖。复跑 `MINI-RES-03` 示例：

```bash
python check.py --root <项目根> --dist dist/build/mp-weixin --json
```

## 7. 误报控制与已知限制

- **注释/字符串**：JS/TS/Vue 脚本先做轻量词法掩码（注释与字符串内容替换为空格，保留行号），不会把注释或字符串里的 `wx.request`、`document`、`http://` 当作违规；`http://` 规则保留字符串内容以检出真实 URL。
- **条件编译**：支持 `#ifdef`/`#ifndef`/`#endif`、`||`、`&&`、`!`、`MP-WEIXIN`、`MP`、`H5`/`WEB`、`APP*`、`VUE2`/`VUE3`；按 mp-weixin 目标求值，未识别平台名按 uni-app 文档视为 `#ifdef` 不生效。支持 JS/CSS/Vue 模板注释写法。
- **H5 运行时分支**：`if/else if` 中带 `H5`/`isH5`/`platform === 'H5'` 且同行有 `{` 的块会被跳过；更复杂的运行时判断可能仍被报出，建议用 `#ifdef H5` 条件编译。
- **renderjs**：`<script ... lang="renderjs">` 不参与小程序逻辑层扫描。
- **第三方/构建目录**：跳过 `node_modules`、`uni_modules`、`wxcomponents`、`dist`、`unpackage`、`miniprogram_npm`、`.git` 等；`*.min.js`、`*.umd.js`、`*.bundle.js`、`*.min.css`、`*.d.ts` 不扫描。`usingComponents` 解析仍会检查 `wxcomponents` 内文件是否存在。
- **敏感文件**：跳过 `.env*`、`project.private.config.json`、`*.pem`、`*.key`、`*.p12`、`*.pfx`、`*.keystore`、`*.jks`、`*.cer`、`*.crt`。
- **`v-html` 不判违规**：uni-app 在微信小程序端会把 `v-html` 编译为 `rich-text` 节点；从性能角度仍建议优先使用 `<rich-text :nodes>`（人工项）。
- **`wx.*` 不整体禁用**：uni-app 工程可能直接面向微信端；跨端代码优先 `uni.*` 属于人工审查项。
- **`MINI-VUE-01`**：不检查 `:key="index"` 这类不稳定 key；`<template v-for>`/`<block v-for>` 不判（key 应放在子元素上）。
- **`MINI-REQ-01`**：属于团队请求边界约定，不是微信平台硬性限制；可用 `--allow-network-dirs` 调整允许目录。
- **`MINI-RES-01`**：只统计源码静态资源（图片/音视频/字体），不含 JS/CSS/`wxcomponents`/`uni_modules`，是包体下界而非完整构建体积；完整体积用 `--dist` 或微信开发者工具测量。
- **`MINI-RES-02`**：阈值默认 10KB，对齐微信性能诊断标准；小图标 base64 低于阈值不报。
- **`MINI-SEC-01`**：只识别 PEM 私钥块、`privateKey(s)` 附近超长 base64、`appSecret` 字面量；不覆盖所有可能的密钥形态（如分散拼接、环境变量误提交）。
- **词法限制**：不解析完整 AST；模板字符串 `${...}` 表达式整体按字符串掩码；正则字面量做启发式识别；SCSS 只移除 `/* */` 与整行 `//` 注释（避免误删 `url(http://...)`）。
- **配置解析**：`pages.json`/`manifest.json` 支持 `//`、`/* */` 注释与尾随逗号；必须是 UTF-8；解析失败 exit 2。
- **超大文件**：单个源码文件超过 5MB 时跳过扫描并在 `warnings` 中提示，不会静默当作通过。
- **路径安全**：`--src`/`--dist` 必须在 `--root` 内；跳过符号链接；不跟随越界路径。
- **不适用**：微信原生小程序、其他小程序平台、纯 H5/App、uni-app x 返回 exit 3；不会对未适配栈做阻断。

## 8. 参考依据（公开文档）

- 微信小程序全局配置（`pages`、`subpackages`/`subPackages`、`tabBar`、`preloadRule`、`requiredPrivateInfos`、`permission`）：<https://developers.weixin.qq.com/miniprogram/dev/reference/configuration/app.html>
- 微信小程序分包加载（主包/单分包 ≤ 2M、tabBar 必须在主包、分包 root 不能嵌套）：<https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages.html>、<https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html>
- 微信小程序分包预下载：<https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/preload.html>
- 微信小程序代码包体积优化（图片/base64/全局组件建议）：<https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start_optimizeA.html>
- 微信小程序性能诊断标准（首页 WXSS 内联 base64 > 10kB 不通过）：<https://developers.weixin.qq.com/miniprogram/dev/framework/performance/perf_diagnostic_rules.html>
- 微信小程序 JavaScript 支持情况（禁止 `eval`、`new Function`，`new Function('return this')` 除外）：<https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/js-support.html>
- 微信小程序运行环境与简介（逻辑层不能直接使用 DOM/BOM API）：<https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/env.html>、<https://developers.weixin.qq.com/miniprogram/dev/framework/quickstart/>
- 微信小程序网络能力（HTTPS、合法域名、AppSecret 保存到后台）：<https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html>
- 微信小程序授权 scope 列表：<https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/authorize.html>
- 微信位置接口：<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.getLocation.html>、<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.getFuzzyLocation.html>、<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.chooseLocation.html>、<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.choosePoi.html>、<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.onLocationChange.html>、<https://developers.weixin.qq.com/miniprogram/dev/api/location/wx.startLocationUpdateBackground.html>
- uni-app `pages.json`（页面路由、tabBar、subPackages、preloadRule、usingComponents）：<https://uniapp.dcloud.net.cn/collocation/pages.html>
- uni-app `manifest.json`：<https://uniapp.dcloud.net.cn/collocation/manifest.html>
- uni-app 条件编译：<https://uniapp.dcloud.net.cn/tutorial/platform.html>
- uni-app `rich-text`：<https://uniapp.dcloud.net.cn/component/rich-text.html>
- uni-app 模板语法（微信小程序端 `v-html` 转为 `rich-text`）：<https://uniapp.dcloud.net.cn/tutorial/vue-basics.html>
- Vue 2 列表渲染 key：<https://v2.vuejs.org/v2/guide/list.html#Maintaining-State>
