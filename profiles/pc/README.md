# PC Web 前端开发规范门禁（profile: pc）

自包含、离线、仅依赖 Python 3.10+ 标准库的 PC Web 前端静态门禁。面向 **Vue 3 + TypeScript 的 PC 管理端**（新项目默认 [ruoyi-ui](../../docs/standards/pc.md)：Vue 3 + Vite + TypeScript + Pinia + Axios + TDesign Vue Next；规则本身不绑定具体 UI 组件库，Element Plus / Ant Design Vue 等同样适用）。

本模块只做“可客观静态判定”的硬约束；类型检查、ESLint/Prettier/Stylelint、构建体积、运行时性能、表单/加载/空态/权限联调、性能压测等单列为人工或实测项，不靠 grep 冒充已覆盖。

已集成到通用仓 `profiles/pc/`；统一入口 `tools/fence_profiles.py` 与 manifest（含可选 `profile_roots`）见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)。

**非目标**：uni-app/小程序、Vue 2、React/Angular、后端/数据库、纯静态页、运行时/压测/真实接口联调。这些场景返回 `not_applicable`（exit 3）或由其他模块/人工负责。

> 本目录全部为通用原创内容：不含任何私有仓库名、路径、客户代码、业务数据或凭据；测试与示例均为原创合成夹具。

## 1. 目录内容

| 文件/目录 | 说明 |
| --- | --- |
| `check.py` | 门禁 CLI（Python 3.10+ 标准库，离线，只读扫描） |
| `test_check.py` | 自包含正/反例测试，`python -m unittest -v` 运行 |
| `README.md` | 本指南 |
| `examples/compliant/` | 最小合规样例（应 exit 0） |
| `examples/violating/` | 最小违规样例（覆盖全部 14 条规则，应 exit 1） |

## 2. 快速开始

```bash
# 在仓库根目录执行（--root 指向含 package.json 与 src/ 的 PC 前端工程根）
python profiles/pc/check.py --root <PC前端工程根目录> --json

# 人类可读输出
python profiles/pc/check.py --root <PC前端工程根目录>

# 只运行部分规则（调试/分阶段接入）
python profiles/pc/check.py --root <PC前端工程根目录> --rules PC-API-001,PC-VUE-003 --json

# 冻结存量债务（按 rule + path 计数抑制，不抑制新增违规）
python profiles/pc/check.py --root <PC前端工程根目录> --baseline baseline.json --json

# 运行测试（在 profiles/pc/ 目录内）
python -m unittest -v

# 运行示例（在仓库根目录）
python profiles/pc/check.py --root profiles/pc/examples/compliant --json   # exit 0
python profiles/pc/check.py --root profiles/pc/examples/violating --json   # exit 1，覆盖 14 条规则
```

### 2.1 `--root` 应指向哪里

- **推荐**：指向 PC Web 前端工程根目录，即同时包含 `package.json` 和 `src/` 的目录（`src/` 下存在 `.vue` 文件）。
- **也支持**：指向包含多个 PC 子工程的父目录（如多系统仓库根目录）。门禁会自动发现根目录、一级子目录、二级子目录中的 Vue 3 PC 工程（例如 `apps/pc-admin`），并跳过 uni-app/小程序与 Vue 2 工程。
- 输出中的 `path` 始终是相对 `--root` 的 POSIX 路径；不会输出绝对路径。
- 如果 `--root` 指向小程序/uni-app、Vue 2、空目录、或没有 `.vue` 的目录，返回 `not_applicable`（exit 3），不会假绿。
- 如果 `--root` 指向的目录缺少 `package.json` 但 `src/` 下有 `.vue`，返回 `not_applicable` 并说明无法确认 PC 技术栈；请把 `--root` 指向真正的 PC 工程根目录。

### 2.2 退出码与 JSON 契约

| 退出码 | `status` | 含义 |
| --- | --- | --- |
| 0 | `pass` | 确实扫描了文件（`checked > 0`）且无违规 |
| 1 | `fail` | 至少一条违规 |
| 2 | `error` | 参数/配置/解析错误（如 `--root` 不存在、`package.json` 非法 JSON、baseline 非法） |
| 3 | `not_applicable` | 不适用或无可检查目标（小程序/uni-app、Vue 2、空目录、无 `.vue`、全部被跳过等） |

`--json` 时 stdout **只输出一个 JSON 对象**（错误与不适用也一样），至少包含：

```json
{
  "profile": "pc",
  "status": "pass|fail|error|not_applicable",
  "checked": 14,
  "findings": [
    {
      "rule": "PC-VUE-003",
      "path": "src/pages/orders/index.vue",
      "line": 12,
      "message": "v-for 元素必须提供 :key（稳定唯一值），避免复用错误和渲染性能问题"
    }
  ]
}
```

附加字段（稳定、可忽略）：`version`、`rules_checked`、`suppressed`、`skipped`、`projects`（每个工程的相对路径与识别出的技术栈）、`message`。

- `checked`：实际读取并扫描的 `.vue` / `.ts` / `.tsx` / `.js` / `.jsx` 文件数。
- `findings`：按 `(path, line, rule)` 排序并去重；`line` 为 1 起始行号；`message` 为简洁修复建议，不回显源码。
- 不输出源码片段、绝对路径、环境变量、凭据或个人/客户敏感数据。

### 2.3 并行模式（多 agent 隔离与汇合交叉回归）

多个 agent 并行开发/验证 PC 管理端时：

- **工作区与所有权**：每个 agent 使用独立 `git worktree` 与独立分支，遵守 `ownership.tsv` 与单写端；页面/模块按 owner 划分，同一文件只能有一个 owner。`src/router/**`、API client（`src/utils/request/**`、公共 `src/api/**` 入口）、共享 `types`、公共组件、公共 hooks/utils、样式主题、`package.json` 与依赖锁文件等共享文件必须**单写端/串行协调**，约定修改顺序与集成人，不得各自并发修改后强行合并。
- **独立服务与构建**：每个 agent 分配独立 dev server 端口并启用严格端口模式（如 Vite `server.strictPort: true` + 固定 `--port`），禁止端口占用时自动漂移；使用独立构建输出目录（`outDir`）与 Vite 缓存目录（`cacheDir` / `node_modules/.vite` 隔离）；不得共用构建目录、缓存或 dev server。
- **浏览器会话与测试数据**：每个 agent 使用独立浏览器 profile/上下文（独立 `user-data-dir` 或隔离上下文）与独立测试账号或 mock 数据；不得共用登录态、Cookie、Storage 或 mock 状态。Ego 仅作浏览器自动化工具；**不同 Space 不等于登录/Profile 隔离（官方不保证）**，不能据此宣称已隔离；测试账号与数据必须脱敏/合成，不写真实账号或私有地址。
- **各自检查与证据**：每个 agent 运行 `pc/check.py`、typecheck（如 `vue-tsc --noEmit`）、lint（如 `eslint .`）、单测、构建与浏览器截图/回归，并保存各自日志、输出与截图（可按 agent/runId 区分，互不覆盖）。
- **汇合与交叉回归**：汇合后必须重建同一版本（同一集成提交与锁文件），再跑全量 `pc/check.py`、typecheck、lint、单测、构建、浏览器回归与 UI 同状态对比（同页签/同状态/同弹窗、正常业务流、实测布局）；任一失败整体不通过，不能以单个 agent 局部通过代替汇合结果；集成期间不并行重启服务或跑写用例。
- **静态预检边界**：`pc/check.py` 是离线静态预检（14 条硬规则），不替代 typecheck/lint/构建/真实接口联调/浏览器回归/性能验收；`--baseline` 只冻结已识别存量债务，**不得把新增违规写入 baseline 掩盖**；不能把静态 `pass` 当作真实接口、浏览器或性能验收通过。
- **工具能力边界**：上述为工程规范，不声称 Ego 或任何工具已实测支持多 agent 并发多账号/多会话隔离；具体能力以实际验证为准，未验证项如实标注。

可复跑命令模板（按项目实际脚本替换；`<fence-repo>` 为工具仓检出路径）：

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

配套技能：[`skills/efe-pc-parallel/SKILL.md`](../../skills/efe-pc-parallel/SKILL.md)。

## 3. 规范摘要（硬门禁 vs 人工/实测）

| 主题 | 有依据的要求 | 本模块处理 |
| --- | --- | --- |
| 目录与分层 | 页面放 `src/pages`（已有项目兼容 `src/views`），接口放 `src/api`，公共组件放 `src/components`，组合式函数放 `src/hooks`/`src/composables`，状态放 `src/store`/`src/stores`，路由放 `src/router`；页面专属组件/工具放当前业务目录 | 硬门禁：`PC-API-001/002/003`、`PC-PERF-001`；目录命名/放置由人工评审 |
| 组件 | SFC 使用 TypeScript；`<script setup>` 优先；样式 `scoped`；`v-for` 带 key；不同元素同时用 `v-if` 与 `v-for` | 硬门禁：`PC-VUE-001/002/003/004`；组件命名、props/emits、公共组件抽取由人工评审 |
| 类型 | 使用 TypeScript，不整文件 `@ts-nocheck`；API 入参/返回类型清晰（`VO/Query/Form` 等） | 硬门禁：`PC-VUE-001`、`PC-TS-001`；`any`/`@ts-ignore`/类型精度由 `vue-tsc` 与人工评审 |
| API 封装 | 页面只调用 `src/api/**` 接口函数；API 模块统一走 `@/utils/request` 的 `request` 封装；不在页面直接 axios/fetch/request | 硬门禁：`PC-API-001/002/003`；响应码/错误提示/重试/幂等/取消由人工与契约测试 |
| 状态与权限 | 使用 Pinia 等集中状态；按钮/操作使用 `v-hasPermi`/`v-hasRole` 且传入非空权限数组；路由/菜单权限与后端一致 | 硬门禁：`PC-PERM-001`；权限覆盖、角色/菜单配置、越权测试由人工/联调 |
| 表格与分页 | 列表页统一 `pageNum`/`pageSize`、`total`、loading、空态、查询/重置、分页切换；导出/导入与列表参数一致 | 人工/实测：分页与空态行为需真实接口/浏览器验证；本模块不做语义判断 |
| 输入校验 | 表单 `rules` 覆盖必填、长度、格式、范围；提交前校验；服务端二次校验 | 人工/实测：校验规则完整性需业务评审与用例验证 |
| 错误/加载/空态 | 请求期间 loading；失败有可读错误提示；空数据有空态；`finally` 关闭 loading；避免未处理 Promise 拒绝 | 人工/实测：需真实接口与浏览器回归；本模块只检查静态模式 |
| 资源与事件释放 | `setInterval` 配 `clearInterval`；`window/document` 监听配 `removeEventListener`；图表 `dispose`、WebSocket 关闭、watch 清理 | 硬门禁：`PC-PERF-002`（同文件清理启发式）；图表/WebSocket/watch 清理由人工评审 |
| 性能 | 路由页面懒加载；ECharts 按需引入；Lodash 按方法路径/`lodash-es`；`v-for` 稳定 key；避免模板内重计算/大列表全量渲染 | 硬门禁：`PC-PERF-001/002/003/004`、`PC-VUE-003`；包体/Lighthouse/Web Vitals/长列表/虚拟滚动/防抖节流由实测与性能测试规范负责 |
| 安全 | 禁止 `eval`/`new Function`/`document.write`/直接 `innerHTML` 赋值/`insertAdjacentHTML`；`v-html` 内容需可信或净化；不硬编码凭据 | 硬门禁：`PC-SEC-001`；`v-html` 审核、密钥扫描、依赖审计、CSP 由人工/安全工具 |
| 样式与格式 | 业务页面/组件样式 `scoped`；Prettier/ESLint/Stylelint/commitlint 按项目配置执行 | 硬门禁：`PC-VUE-002`；格式/导入排序/提交信息由项目工具链与 CI 负责 |

### 3.1 与上一版规范和本地 `ruoyi-ui` 的兼容落点（人工/文档约束）

- **本地包事实**：`ruoyi-ui` 为 `@tencent/tdesign-vue-next-starter` 0.13.1，Node ≥22，`yarn.lock`（v1）；页面在 `src/pages/system/notice/index.vue`，API 在 `src/api/system/notice.ts`，模型在 `src/api/system/model/noticeModel.ts`，响应类型 `R<T>`/`TableDataInfo<T>` 在 `src/api/model/resultModel.ts`；`src/utils/request/index.ts` 的 transform 返回完整响应体（列表读 `response.rows/total`，详情读 `response.data`）；`src/store/modules/permission.ts` 用 `import.meta.glob('./../../pages/**/*.vue')` + `loadView`；`v-hasPermi` 在 `src/directive/permission/hasPermi.ts`；`yarn test` 是 echo 占位，不能记为测试通过。
- **原包不作为合规模板**：原 `src/pages/system/notice/index.vue` 直接 `v-html` 展示后端富文本、详情加载失败未收尾 loading，新代码需按 `docs/standards/pc.md` 修正（富文本净化/纯文本插值、`finally` 收尾、请求竞态保护、Long ID 按字符串/实际序列化契约处理）。
- **上一版规范吸收**：`docs/standards/pc.md` 已吸收原链接工作区 v1.0.2 `03-UI交互规范.md` 的 LAYOUT/DIALOG/STATE/RESP/INT/SHOT 规则（1:1 布局、弹窗焦点/阻塞、空/加载/错误/401 区分、禁止假成功、五档视口 1280×720/1366×768/1920×1080/2560×1440/768×1024 + 连续 resize、DPI/缩放如实标注、同页签/同状态/同弹窗截图、脱敏、最新 head 证据），以及 `02-代码规范.md` 的 NO/TEST/HC 可迁移要求。有旧端/设计基线时按 1:1 执行；新项目保留同样状态/响应式/脱敏/证据要求并对照设计稿。
- **自动 vs 人工**：`pc/check.py` 仍只做 14 条静态硬规则；请求契约/错误处理、状态/表单/分页、权限越权、`v-html` 净化、构建体积、Web Vitals、长列表/内存、五档视口/焦点/截图脱敏均需 `vue-tsc`/ESLint/Stylelint/build/浏览器/人工验收（详见 `docs/standards/pc.md` 第 5–7 节）。模块自测 43 个用例。

## 4. 硬门禁规则表

以下 14 条均为高置信、可客观判定的硬失败规则；默认全部启用。

| 规则编号 | 规则 | 触发场景 | 失败定位与修复 | 依据 |
| --- | --- | --- | --- | --- |
| `PC-API-001` | 页面/组件禁止直接发起 HTTP 请求 | `src/pages`、`src/components`、`src/layouts`、`src/views`、`src/hooks`、`src/composables` 下直接 `import axios`、调用 `axios.*`、`fetch(...)`、`window.fetch(...)`、`new XMLHttpRequest()` | 定位到 `path:line`；改为在 `src/api/**` 定义接口函数，页面通过 `@/api/...` 调用；统一走 `@/utils/request` 的鉴权、错误提示、取消/重试/加密逻辑 | [RuoYi-TDesign 规范](../../docs/standards/pc.md)（API 目录与 request 封装）；[Vue 3 文档](https://vuejs.org/guide/introduction.html) |
| `PC-API-002` | API 模块必须使用统一请求封装 | `src/api/**` 下直接 `import axios`、`axios.*`、`fetch(...)`、`new XMLHttpRequest()`；或调用 `request(...)`/`request.get(...)` 等但未从 `@/utils/request`（或相对 `utils/request`）导入 `request` | 定位到 `path:line`；统一 `import { request } from '@/utils/request'`（或项目约定的默认导出），通过 `request.get/post/put/delete` 调用；不要在 API 模块里绕过封装 | [RuoYi-TDesign 规范](../../docs/standards/pc.md)（`src/api/system/notice.ts` + `request`） |
| `PC-API-003` | 页面/组件禁止直接引入 request 封装 | 页面/组件/布局/组合式函数直接 `import { request } from '@/utils/request'` 或 `import request from '@/utils/request'`（允许只导入 `download` 等非 request 工具） | 定位到 `path:line`；把请求下沉到 `src/api/**` 的接口函数，页面只调用接口函数 | [RuoYi-TDesign 规范](../../docs/standards/pc.md)（页面与 API 分层） |
| `PC-VUE-001` | SFC 脚本块必须使用 TypeScript | `.vue` 中存在 `<script>` 但未声明 `lang="ts"` 或 `lang="tsx"`（如 `<script setup>`、`<script lang="jsx">`）；纯模板 SFC（无 `<script>`）允许 | 定位到 `<script>` 标签行；改为 `<script setup lang="ts">` 或 `<script setup lang="tsx">`；纯展示组件可保留无脚本 | [Vue `<script setup>`](https://vuejs.org/api/sfc-script-setup.html)；[Vue TypeScript](https://vuejs.org/guide/typescript/overview.html)；[RuoYi-TDesign 规范](../../docs/standards/pc.md)（typed API） |
| `PC-VUE-002` | SFC 样式块必须 scoped | `src/pages/**`、`src/components/**` 等业务 SFC 的 `<style>` 未声明 `scoped` 或 `module`；`src/App.vue`、`src/layouts/**`、`src/views/layouts/**`、`src/style/**`、`src/styles/**` 作为全局入口例外 | 定位到 `<style>` 标签行；加 `scoped`（如 `<style scoped lang="less">`）；覆盖第三方组件内部结构用局部 `:deep()`；全局样式只放全局入口 | [Vue SFC CSS Features](https://vuejs.org/api/sfc-css-features.html)；[RuoYi-TDesign 规范](../../docs/standards/pc.md)（页面内聚样式、不要全局覆盖） |
| `PC-VUE-003` | `v-for` 必须提供 key | 模板中非 `<template>` 元素使用 `v-for` 但同一标签没有 `:key`、`v-bind:key` 或 `key` 属性 | 定位到标签行；加稳定唯一 `:key="item.id"`（不要用随机数/不稳定值）；`<template v-for>` 的 key 由 ESLint `vue/require-v-for-key` 覆盖，本静态规则为避免误报不检查 | [Vue Style Guide Priority A: Use keyed v-for](https://vuejs.org/style-guide/rules-essential.html) |
| `PC-VUE-004` | 禁止 `v-if` 与 `v-for` 同元素 | 同一标签（含 `<template>`）同时出现 `v-if` 与 `v-for` | 定位到标签行；用 `computed` 先过滤列表，或把 `v-if` 移到外层容器；不要依赖 `v-if` 优先级 | [Vue Style Guide Priority A: Avoid v-if with v-for](https://vuejs.org/style-guide/rules-essential.html) |
| `PC-PERF-001` | 路由页面必须懒加载 | `src/router/**`、`src/store/**`、`src/stores/**`、`src/permission.ts` 中静态 `import ... from '@/pages/...'` 或 `@/views/...`；或 `import.meta.glob`/`globEager` 对 `pages`/`views` 使用 `eager: true` | 定位到 `path:line`；改为 `component: () => import('@/pages/...')`，或 `import.meta.glob('./pages/**/*.vue')`（不要 `eager: true`）；页面级代码分割，避免首屏打包全部页面 | [Vue Router Lazy Loading](https://router.vuejs.org/guide/advanced/lazy-loading.html)；[Vite Performance](https://vite.dev/guide/performance.html) |
| `PC-PERF-002` | 定时器与全局事件监听必须清理 | 同一文件使用 `setInterval`（含 `window.setInterval`）但没有 `clearInterval`；或使用 `window/document/globalThis/self.addEventListener` 但没有对应 `removeEventListener` | 定位到首次 `setInterval`/`addEventListener` 行；在 `onUnmounted`/`onBeforeUnmount` 或返回的清理函数中调用 `clearInterval`/`removeEventListener`；避免组件卸载后定时器/监听器泄漏 | [Vue 生命周期](https://vuejs.org/guide/essentials/lifecycle.html)；[MDN removeEventListener](https://developer.mozilla.org/en-US/docs/Web/API/EventTarget/removeEventListener) |
| `PC-PERF-003` | ECharts 禁止整包引入 | `import * as echarts from 'echarts'`、默认导入 `echarts` 或 `import 'echarts'`；`import type` 与 `echarts/core` 按需引入允许 | 定位到 `path:line`；改为 `import * as echarts from 'echarts/core'`，按需 `import { LineChart } from 'echarts/charts'` 并 `echarts.use([...])`；类型用 `import type` | [ECharts NPM 引入](https://echarts.apache.org/handbook/en/basics/import/)；[Vite Performance](https://vite.dev/guide/performance.html) |
| `PC-PERF-004` | Lodash 禁止整包引入 | `import ... from 'lodash'`（值导入）、`import 'lodash'` 或 `require('lodash')`；`lodash/merge` 等按方法路径、`lodash-es` 按需导入、`import type` 允许 | 定位到 `path:line`；改为 `import merge from 'lodash/merge'` 或 `import { merge } from 'lodash-es'`；避免整包进入产物 | [Lodash 文档](https://lodash.com/docs/)；[Vite Performance](https://vite.dev/guide/performance.html) |
| `PC-SEC-001` | 禁止动态执行与直接 HTML 注入 | 代码中出现 `eval(...)`、`new Function(...)`、`document.write(...)`、`.innerHTML =`/`.outerHTML =` 赋值、`.insertAdjacentHTML(...)`；只读 `innerHTML` 不报 | 定位到 `path:line`；移除动态执行；用模板/文本节点/受控组件渲染；确需富文本时使用可信净化库并做白名单 | [Vue Security](https://vuejs.org/guide/best-practices/security.html)；[MDN eval](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/eval)；[OWASP XSS Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) |
| `PC-TS-001` | 禁止 `@ts-nocheck` | 文件顶部使用 `// @ts-nocheck` 或 `/* @ts-nocheck */` 整文件跳过类型检查；`// @ts-ignore` 不在本规则内（由人工/ESLint 评审） | 定位到 `path:line`；修复类型或使用局部 `@ts-expect-error` 并写明原因；不要把整文件类型检查关掉 | [TypeScript 3.7 `@ts-nocheck`](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-7.html#-ts-nocheck-in-typescript-files)；[Vue TypeScript](https://vuejs.org/guide/typescript/overview.html) |
| `PC-PERM-001` | 权限指令必须传入非空权限数组 | 模板中 `v-hasPermi`/`v-hasRole` 无值、值为空、为 `[]`/`[ ]`、或不是以 `[` 开头的数组表达式（如裸字符串 `'admin'`） | 定位到标签行；改为 `v-hasPermi="['system:user:add']"` 或 `v-hasPermi="[item.hasPermi]"`；权限标识使用冒号分段并与菜单/按钮权限配置一致 | [RuoYi-TDesign 规范](../../docs/standards/pc.md)（ruoyi-ui 权限指令约定）；[Vue 自定义指令](https://vuejs.org/guide/reusability/custom-directives.html) |

## 5. 人工/实测项（不在静态硬门禁内）

以下内容需要真实工具链、浏览器或业务环境，**不要**把本门禁的通过当作这些项已通过：

1. **项目自带静态工具**：`eslint`（含 `simple-import-sort`、`vue-scoped-css`、`no-var`、`prefer-const`、`no-unused-vars` 等）、`prettier`、`stylelint`、`commitlint`、`vue-tsc --noEmit`。本门禁不替代它们；建议 CI 同时执行项目脚本（如 `yarn lint`、`yarn stylelint`、`yarn build:type`、`yarn build`）。
2. **类型安全**：`any`、`@ts-ignore`、`as any`、接口返回类型、`VO/Query/Form` 命名、API 函数入参/返回类型；需 `vue-tsc` 与人工评审。
3. **构建与包体预算**：`vite build` 产物大小、chunk 拆分（`manualChunks`）、gzip/brotli、首屏 JS/CSS、Lighthouse/Web Vitals；需真实构建与浏览器测量。
4. **运行时性能**：首屏/路由切换耗时、长列表渲染、虚拟滚动、重复请求/防抖节流、内存与监听器泄漏、图表实例 `dispose`、大对象 `shallowRef` 等；需浏览器 Performance/Memory 实测。
5. **功能与体验**：表单校验规则、提交 loading、错误提示、空态/加载态、分页参数（`pageNum/pageSize`）、按钮权限、二次确认、失败回滚；需真实接口与人工/自动化回归。
6. **安全专项**：`v-html` 内容净化（项目可能因富文本业务显式放开 `vue/no-v-html`，本门禁不硬判）、密钥/令牌扫描、依赖漏洞审计、CSP、`target="_blank"` 的 `rel="noopener"`；需安全扫描与人工评审。
7. **接口契约与联调**：后端统一响应码、错误码、鉴权/刷新令牌、重复提交、取消请求、文件下载/上传；需真实后端或契约测试。
8. **性能测试规范**：负载/压力/稳定性/容量测试、基线阈值、环境与数据隔离、压测报告；属于独立性能测试规范，本模块不做外部压测、不启动服务、不触碰数据库。
9. **跨文件/语义约定**：目录命名、组件命名、`proxy` 使用迁移、导入排序、注释/文档、提交信息规范；由项目 ESLint/Prettier/commitlint 与人工评审覆盖。

## 6. 误报控制与限制

- **注释与字符串**：代码检查先用轻量词法屏蔽注释、字符串、模板字符串和正则字面量，再匹配；`import` 路径检查保留字符串内容。`<!-- -->` 注释在模板扫描前屏蔽。
- **`import type` 放行**：`import type { ... } from 'axios'/'echarts'/'lodash'` 不触发 API/性能规则。
- **`v-for` 规则**：只检查非 `<template>` 元素；`<template v-for>`（含动态插槽 `#[name]`）不检查 key，避免误报；由 ESLint `vue/require-v-for-key` 覆盖。
- **`PC-VUE-002` 例外**：`src/App.vue`、`src/layouts/**`、`src/views/layouts/**`、`src/style/**`、`src/styles/**` 允许全局样式；业务页面/组件仍要求 `scoped`/`module`。
- **`PC-PERF-002` 启发式**：只检查同一文件内是否出现清理调用，不分析条件分支/跨文件清理；若清理在独立 composable 或条件路径中，可能误报或漏报，需人工复核。
- **`PC-PERF-003`**：只拦截 `echarts` 整包命名空间/默认/副作用导入；`import { EChartsOption } from 'echarts'` 这类具名类型导入不拦截（建议写 `import type`）。
- **`PC-PERF-004`**：只拦截精确 `'lodash'` 值导入/`require('lodash')`；`lodash/xxx`、`lodash-es`、`lodash/fp` 放行。
- **`PC-API-001/003` 范围**：页面/组件/布局/视图/组合式函数；`src/utils/request/**` 与 `src/plugins/**` 作为基础设施不在此范围。
- **`PC-API-002` 范围**：`src/api/**`；类型模型文件（如 `src/api/model/*.ts`）不调用 `request` 时不会误报。
- **`PC-PERF-001` 范围**：`src/router/**`、`src/store/**`、`src/stores/**`、`src/permission.ts`；`import.meta.glob` 支持字符串或数组模式，支持 `eager: true` 与 `globEager`。
- **跳过项**：`node_modules`、`dist`、`build`、`coverage`、`.git`、`public`、`static`、`mock`、`docs`、测试目录/`*.spec.*`/`*.test.*`、`.d.ts`、`.min.*`、符号链接、二进制文件、超过 2 MB 的文件。若全部被跳过或没有源码文件，返回 `not_applicable`（exit 3），不会假绿；部分跳过会在 JSON 的 `skipped` 字段报告，接入方若要求零跳过可把 `skipped > 0` 视为告警或失败。
- **不是完整编译器**：基于词法/正则与模板标签扫描，不做 TypeScript 类型检查、AST 语义分析、跨文件依赖图、运行时验证；不执行被扫描文件中的任何指令，不联网，不写目标目录。
- **技术栈限制**：仅覆盖 Vue 3 PC Web；Vue 2、uni-app/小程序、React/Angular、纯静态页返回 `not_applicable`（exit 3）。`--root` 自动发现深度为 2 层（根、一级、二级子目录）；更深的 monorepo 请直接指向 PC 工程根目录。
- **路径与脱敏**：输出只含相对路径、行号、规则编号和固定修复建议；不输出源码片段、绝对路径、凭据或业务数据。

## 7. 存量债务与 baseline

参考的存量 PC 工程可能已有历史违规（例如历史页面未加 `scoped`、历史 `v-for` 未加 key、历史整包 lodash 导入）。门禁默认严格失败；接入时可用 baseline 冻结存量，只拦截新增：

```json
{
  "suppress": [
    { "rule": "PC-VUE-002", "path": "src/pages/orders/Legacy.vue", "count": 1 },
    { "rule": "PC-PERF-004", "path": "src/components/legacy/Table.vue", "count": 1 }
  ]
}
```

- 按 `(rule, path)` 计数抑制，最多抑制 `count` 条；同一文件新增同类违规仍会失败。
- baseline 文件路径相对 `--root`；格式非法或文件不存在返回 `error`（exit 2）。
- baseline 只是迁移工具，不应把新代码违规写入 baseline。

## 8. 示例

`examples/compliant/` 是 14 个文件的最小合规工程，`python profiles/pc/check.py --root profiles/pc/examples/compliant --json` 应返回 `status: pass`、`checked: 14`、`findings: []`、exit 0。

`examples/violating/` 在合规工程上叠加了 9 个违规文件，覆盖全部 14 条规则；`python profiles/pc/check.py --root profiles/pc/examples/violating --json` 应返回 `status: fail`、exit 1，且 `findings` 中 14 个规则编号全部出现。

## 9. 参考依据

- Vue 3 Style Guide（Priority A Essential：keyed `v-for`、避免 `v-if` 与 `v-for` 同元素）：<https://vuejs.org/style-guide/rules-essential.html>
- Vue 3 `<script setup>`：<https://vuejs.org/api/sfc-script-setup.html>
- Vue 3 SFC CSS Features（scoped CSS）：<https://vuejs.org/api/sfc-css-features.html>
- Vue 3 TypeScript：<https://vuejs.org/guide/typescript/overview.html>
- Vue 3 自定义指令：<https://vuejs.org/guide/reusability/custom-directives.html>
- Vue 3 安全指南：<https://vuejs.org/guide/best-practices/security.html>
- Vue Router 路由懒加载：<https://router.vuejs.org/guide/advanced/lazy-loading.html>
- Vite 性能指南：<https://vite.dev/guide/performance.html>
- RuoYi-TDesign：<https://gitee.com/yixiacoco/ruoyi-tdesign>
- [本地包的路由、类型、请求与验收规则](../../docs/standards/pc.md)
- ECharts NPM 按需引入：<https://echarts.apache.org/handbook/en/basics/import/>
- Lodash 文档：<https://lodash.com/docs/>
- MDN `removeEventListener`：<https://developer.mozilla.org/en-US/docs/Web/API/EventTarget/removeEventListener>
- MDN `eval`：<https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/eval>
- TypeScript 3.7 `@ts-nocheck`：<https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-7.html#-ts-nocheck-in-typescript-files>
- OWASP XSS Prevention Cheat Sheet：<https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html>
- web.dev Web Vitals（人工/实测项参考）：<https://web.dev/articles/vitals>
