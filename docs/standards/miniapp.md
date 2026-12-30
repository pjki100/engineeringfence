# 小程序端代码规范 · unibest（uni-app → mp-weixin）

**工作根 `unibest/`。** 按本地原包 `package.json`：unibest 4.0.0，Vue ^3.4.21、TypeScript ~5.8.0、Vite 5.2.8、Pinia 2.0.36、UnoCSS 66.0.0、`@dcloudio/uni-app` 与 `@dcloudio/uni-mp-weixin` 3.0.0-4070620250821001、`tdesign-miniprogram` ^1.11.1、`tdesign-mobile-vue` ^1.11.0；Node ≥20，`packageManager` 为 `pnpm@10.10.0`，`preinstall` 强制 `only-allow pnpm`；包内同时存在 `pnpm-lock.yaml` 与 `package-lock.json`，以 pnpm 为准。本文面向微信小程序（mp-weixin）新业务页面/组件/API/请求/隐私/分包/验收，吸收上一版代码与 UI 交互规范中可迁移的硬约束，并结合微信官方与 uni-app 文档核验。

## 0. 约束来源、优先级与兼容边界

| 层级 | 内容 | 本项目的处理 |
| --- | --- | --- |
| 用户硬约束 | 小程序端同样参考原代码规范重写，整理全网通用规范并兼容当前脚手架；给出清晰正反例与验收边界 | 最高优先级；旧规范中的状态/错误/权限/证据/脱敏要求必须保留，路径/依赖/命令以 unibest 实际包为准 |
| 仓库/项目规范 | 本文、[后端契约](backend.md)、[数据库规范](database.md)、[小程序 profile](../../profiles/miniapp/README.md) | 新业务必须执行；与用户要求冲突以用户要求为准 |
| 本地脚手架事实 | unibest 4.0.0 的 `pages.config.ts`/`manifest.config.ts` 生成 `src/pages.json`/`src/manifest.json`；`src/http/http.ts`、`httpRequest.ts`、`interceptor.ts`；`src/api/**`、`src/store/**`、`src/tabbar/**`；原包缺少生成后的 `src/pages.json`/`src/manifest.json`，`src/hooks/useUpload.ts` 直接调用 `uni.uploadFile`，`src/api/login.ts` 的 logout 是 GET 而本包 Java 后端是 POST | 决定目录、命令、组件与请求写法；**原包缺陷（业务错误仍 resolve、uploadFile 绕过请求层、GET/POST 不一致、生成文件缺失）不作为新代码模板，也不能整体豁免** |
| 上一版规范 | 原链接工作区 v1.0.2 `02-代码规范.md`（NO/TEST/HC 等）、`03-UI交互规范.md`（LAYOUT/DIALOG/STATE/RESP/INT/SHOT）、`01-全局约束与通用约束.md`（写集/回读/不伪造成功/最小改动/脱敏） | 吸收通用且可迁移的硬约束；PC 专用五档视口、旧库/CS 对照对象、旧项目模块目录、个人敏感字段与私有路径按小程序场景适配，不照搬 |
| 通用工程建议与平台规则 | 微信小程序官方文档（分包、网络、隐私、运行环境、JS 支持、性能诊断、全局配置）、uni-app 文档、Vue 3/TypeScript、unibest 文档、OWASP | 吸收与正确性/安全/性能/合规相关部分；平台规则优先于通用建议，未核验内容不写死 |

**新旧与场景区别：**

- **新页面/组件/API/请求改造**：全部执行本文硬规则；不允许“模板本来如此”作为豁免。原包 `useUpload.ts` 直接 `uni.uploadFile` 会被 `MINI-REQ-01` 报出，新代码必须走 `api/`/`utils/` 或经评审的请求封装，不能把 `hooks` 加进 `--allow-network-dirs` 来掩盖。
- **存量代码**：原包 `http.ts` 在 HTTP 2xx 且业务码非 `Success0(0)/Success200(200)` 时 toast 后仍 `resolve(responseData.data)`，即 **Promise resolve 不等于业务成功**；`httpRequest.ts` 返回 `[err, data]` 元组且捕获 `http` reject。新业务必须显式处理业务码/错误，不能只凭 `await` 未抛错判断成功。原包 `api/login.ts` 的 `logout()` 使用 `GET /auth/logout`，本包 Java `AuthController` 为 `POST /auth/logout`，新代码要按后端真实方法修正并验证。
- **生成文件**：`src/pages.json`、`src/manifest.json` 由 `@uni-helper/vite-plugin-uni-pages` / `uni-manifest` 从 `pages.config.ts`、`manifest.config.ts`、`src/tabbar/config.ts` 生成；原包未生成时 `MINI-GEN-01` 会报错。不要手改生成 JSON 作为长期方案，应改源配置并在获准后运行构建生成；生成文件是否提交按项目约定。
- **多请求库**：本包同时带 `src/http/http.ts`、`httpRequest.ts`、`alova.ts`、`vue-query.ts` 示例与文档。**新业务默认只选一条链路**（推荐 `http.ts`；需要业务加密/统一错误弹窗时用 `httpRequest.ts`），不要混用；已有项目已选 alova/vue-query 的，保持单一链路并按人工复核。`MINI-REQ-01` 对 unibest 仅跳过 `http/http.ts`、`http/httpRequest.ts`，其余页面/hooks 不得直接发起网络请求。
- **非 mp-weixin 目标**：本文以微信小程序为验收目标；H5/App 代码用条件编译隔离，不能把 H5 的 DOM/BOM、Cookie、localStorage 写法带进小程序逻辑层。

## 1. 脚手架真实结构与契约

| 职责 | 真实路径 | 约定 |
| --- | --- | --- |
| 页面 | `src/pages/index/index.vue`（主包首页）、`src/pages-sub/me/me.vue`（分包示例） | 主包页面放 `src/pages/**`；分包根目录由 `vite.config.ts` 的 UniPages `subPackages: ['src/pages-sub']` 配置，分包页面放 `src/pages-sub/**`，**分包不能放在 `src/pages` 下**；页面用 `<script lang="ts" setup>` + `definePage({...})` |
| 路由生成 | `pages.config.ts`、`vite.config.ts`、`src/pages.json`（生成） | `pages.config.ts` 配 `globalStyle.usingComponents`、`easycom`、`tabBar`；页面路径由文件约定与 `definePage` 生成；`src/pages.json`/`src/manifest.json` 缺失时先按授权构建生成，不手写假 JSON 绕过门禁 |
| 应用清单 | `manifest.config.ts`、`src/manifest.json`（生成） | `mp-weixin.appid` 来自环境变量 `VITE_WX_APPID`；`setting.urlCheck=false` 仅开发用，发布前关闭跳过域名校验；`optimization.subPackages: true`、`usingComponents: true`；`requiredPrivateInfos`/`permission`/`requiredBackgroundModes` 按真实接口声明 |
| 底部导航 | `src/tabbar/config.ts`、`src/tabbar/index.vue`、`src/tabbar/store.ts` | 策略由 `selectedTabbarStrategy` 选择；`nativeTabbarList`/`customTabbarList` 的 `pagePath` 必须指向主包页面；`tabBar.list` 2–5 项，图标本地且 ≤40KB |
| API | `src/api/foo.ts`、`src/api/login.ts`、`src/api/types/**` | 接口函数集中放 `src/api/**`；页面只调用领域 API；类型放 `src/api/types/**` 或同模块模型文件；不要把请求散落在页面/hooks/components |
| 请求层 | `src/http/http.ts`、`src/http/httpRequest.ts`、`src/http/interceptor.ts`、`src/http/types.ts`、`src/http/tools/enum.ts` | `interceptor.ts` 统一拼接 baseUrl/query、超时 60s、`Authorization: Bearer <token>`，并拦截 `uni.request`/`uni.uploadFile`；`http.ts` 是默认简单封装；`httpRequest.ts` 是带业务加密/错误弹窗/重复请求白名单的二次封装 |
| 状态 | `src/store/token.ts`、`src/store/user.ts`、`src/store/index.ts` | Pinia store；token 持久化/过期判断/双 token 刷新；登录/退出/用户信息集中管理；页面不直接读写敏感 token 存储键 |
| 路由拦截 | `src/router/interceptor.ts`、`src/router/README.md` | 对 `navigateTo/reLaunch/redirectTo/switchTab` 做路径规范化、页面存在性检查、tabbar 索引同步；登录拦截按项目黑白名单扩展，不在页面重复写跳转逻辑 |
| 工具/钩子 | `src/utils/**`、`src/hooks/**`、`src/components/**`、`src/layouts/**` | 通用工具/上传/格式化放 `utils`；组合式逻辑放 `hooks`；组件 PascalCase；`useUpload.ts` 直接网络调用是原包缺陷，不作为新代码路径 |
| 构建/脚本 | `package.json`、`vite.config.ts`、`env/**`（本地环境配置，不提交敏感值） | 使用 pnpm；`dev:mp`/`build:mp`/`build:mp:prod`/`type-check`/`lint`；环境变量经 `env/` 与 `import.meta.env` 注入，不硬编码域名/appid/密钥 |

**请求契约（按本包源码，不按注释误解）：**

- `interceptor.ts` 会为 `uni.request`/`uni.uploadFile` 拼接 baseUrl（非 `http` 开头）、序列化 query、设置 `timeout = 60000`、加 `Authorization: Bearer <token>`；业务代码不要重复拼 baseUrl、重复加 token 或绕过拦截器直接调用底层 API。
- `http<T>(options)` 成功时 `resolve(responseData.data)`，即返回**业务数据本身**（不是完整 `{code,msg,data}`）；`http.get<T>(url, query?, header?, options?)`、`http.post<T>(url, data?, query?, header?, options?)`、`http.put`、`http.delete(url, query?, header?, options?)` 是别名（`http.Get/Post/Put/Delete` 同义）。注意：`http.get` 第一个参数是 URL 字符串，不是 `{ url }` 对象；`httpRequest(options)` 才接收对象配置。
- **与 RuoYi-TDesign 后端的响应契约差异（必须适配）**：本包 Java 后端列表接口返回 `TableDataInfo<T>`（顶层 `{ rows, total, code, msg }`，**没有 `data` 字段**），详情/写操作返回 `R<T>`（`{ code, msg, data }`）；原包 `http.ts`/`httpRequest.ts` 一律 `resolve(responseData.data)`，列表响应会得到 `undefined`。新项目必须在请求层统一适配后再写 API：业务成功且响应含 `rows/total` 时返回完整 `TableDataInfo<T>`（或显式归一化为 `{ rows, total }`），含 `data` 时返回 `data`；或前后端约定新接口统一返回 `R<PageResult<T>>`，但必须在接口契约与测试中固定一种，不能前后端各猜一套。适配层同时要把业务码非 `Success0(0)/Success200(200)` 转为 reject/明确错误对象。
- **缺陷警示**：`http.ts` 在 HTTP 2xx 且业务码不是 `ResultEnum.Success0(0)`/`Success200(200)` 时，只 toast 提示后仍 `resolve(responseData.data)`；因此 `await http.get(...)` 没有抛错不代表业务成功。新项目必须修正请求层（业务码非成功时 reject 或返回明确结果对象）或在 API/页面显式校验业务结果；不能把 toast 后的 `undefined` 当成功写入/跳转。
- `httpRequest<T>(options)` 内部 `try { const res = await http<T>(options); return [null, res] } catch (e) { return [e, {}] }`，返回 `[error, data]` 元组；业务错误在 `httpRequest.ts` 中大多会 reject 并被捕获为 `[e, {}]`，但 HTTP 2xx 业务错误仍受 `http.ts` 上述缺陷影响。调用方必须检查元组第一项并处理错误，不能只解构第二项。
- 401：`http.ts`/`httpRequest.ts` 在 HTTP 401 或业务码 401 时清理登录态并跳登录（双 token 模式尝试单飞刷新并重放队列）；页面不重复实现 token 刷新，但应保证跳转/重试期间 loading 收尾，避免死循环。
- 登录/退出：微信登录用 `uni.login` 取 code 后由服务端换取会话；`AppSecret` 只能存服务端，不能进入小程序包。`src/api/login.ts` 的 `logout()` 当前是 `GET /auth/logout`，与 Java 后端 `POST /auth/logout` 不一致，联调前修正为后端真实方法并测试。
- **Long ID 契约**：后端 `BigNumberSerializer` 将超出 JS 安全整数范围（`±9007199254740991`）的 `Long` 序列化为字符串；小程序模型按实际契约声明 `string | number`，或在请求层统一归一化为 `string`，路由/接口参数原样传递，禁止 `Number(id)` 截断或数字/字符串混比；示例按请求层已归一化为 `string` 的契约书写。
- 分页字段：后端 `TableDataInfo` 为 `{ rows, total, code, msg }`；按上一节适配后，列表 API 类型应显式声明 `TableDataInfo<INoticeVo>`（或项目归一化后的 `{ rows, total }`），不能假设所有接口都是 `list/records/rows`。`src/http/types.ts` 的 `PageResult` 只是通用兼容类型，以实际后端契约为准。
- 上传：上传走 `src/utils/uploadFile.ts` 或 `src/api/**` 的封装/请求层，不直接在页面/hooks 调 `uni.uploadFile`；上传需处理大小/类型校验、登录态、进度、失败重试/提示、隐私授权；`useUpload.ts` 的直接调用是原包缺陷，`MINI-REQ-01` 会报出，不得整体豁免 `hooks`。
- 响应/错误文案：不把堆栈、SQL、连接串、token、AppSecret、个人敏感信息返回或打印；`console.log` 在发布前清理（`MANUAL-09`）。

## 2. 分层与代码规范（硬约束）

```mermaid
flowchart LR
  P["页面/组件<br/>src/pages、src/pages-sub<br/>交互/展示/状态"] --> A["领域 API<br/>src/api/**<br/>接口函数 + 类型"]
  A --> H["请求层<br/>src/http/**<br/>鉴权/超时/错误/刷新"]
  P --> S["状态/路由<br/>src/store、src/router"]
  P --> C["公共组件/hooks/utils"]
```

**强制规则：**

1. **页面与组件**：`<script lang="ts" setup>`（项目约定 script setup 作为第一个子元素、template 第二、style scoped 最后）；Composition API，不用 Options API 写新页面；组件文件 PascalCase；页面文件放 `src/pages/**`，分包放 `src/pages-sub/**`；局部组件放页面同级 `components/`，全局组件放 `src/components/`。
2. **页面配置**：页面用 `definePage({ style: {...} })` 配置标题/导航栏等；首页 `definePage({ type: 'home' })`；不要在页面里手改 `pages.json`，配置源是 `pages.config.ts`、`manifest.config.ts`、`src/tabbar/config.ts` 与 `definePage`。
3. **类型**：严格 TypeScript，避免 `any`；API 响应/入参定义 `interface`，联合/工具类型用 `type`；类型导入用 `import type`；禁止整文件 `@ts-nocheck`/滥用 `@ts-ignore`；`tsconfig.json` 已启用 `noImplicitThis` 等，以 `pnpm type-check` 为准。
4. **请求边界**：页面/组件/hooks 禁止直接调用 `uni.request`、`wx.request`、`uni.uploadFile`、`uni.downloadFile`、`fetch`、`axios`、`XMLHttpRequest`；所有网络请求在 `src/api/**` 或 `src/utils/**`/`src/store/**`（默认允许目录，需评审）内通过统一请求层发起；页面只调用 `src/api/**` 导出的函数。
5. **平台 API**：小程序逻辑层禁止 `document.`、`window.`、`localStorage`、`sessionStorage`、`navigator.`、`alert(`、`XMLHttpRequest`；使用 `uni.*`（跨端优先）或 `wx.*`（仅微信端且经评审）；H5 专用代码用 `#ifdef H5`/`#ifndef MP-WEIXIN` 条件编译隔离，不把 H5 运行时判断散落业务逻辑。
6. **动态执行**：禁止 `eval(`、`new Function(`（`new Function('return this')` 平台兼容例外除外）；禁止拼接字符串执行代码、动态加载未审核脚本。
7. **模板**：`v-for` 必须带稳定唯一 `:key`（不用 `index`）；`<template v-for>`/`<block v-for>` 的 key 放子元素；避免模板复杂表达式/高频计算；`v-if` 与 `v-for` 不混用；小程序组件使用 TDesign（`t-*`/`wxcomponents` 映射）或 uni-app 内置组件，按 `pages.config.ts` 的 `usingComponents`/easycom 约定，不凭空使用未注册组件。
8. **样式与资源**：优先 UnoCSS 原子类/项目样式变量，组件样式用 `scoped`；图片/图标压缩，避免大 base64 内联（>10KB 触发 `MINI-RES-02`，微信性能诊断也不通过）；主包静态资源计入 2MB 限制。
9. **状态与路由**：Pinia store 放 `src/store/**`；登录态/token 只在 store/请求层维护；页面通过 `uni.navigateTo/redirectTo/switchTab/reLaunch` 导航，路径与 `pages.json` 一致，遵循 `src/router/interceptor.ts` 的路径规范与页面存在性检查；页面栈最多 10 层，避免无限 `navigateTo`。
10. **代码卫生与脱敏**：禁止死代码、未使用页面/组件/静态资源、注释掉的旧逻辑、隐藏调试入口、`console.log` 残留（发布前）；禁止在源码/注释/日志/提交信息写 appid 私密配置、AppSecret、私钥、内网地址、真实用户数据；模拟数据/模拟登录必须 UI 可见标识且默认不伪装真实结果。

**正例：API 模块（`src/api/notice.ts`）**

```ts
import { http } from '@/http/http';

export interface INoticeQuery {
  pageNum: number;
  pageSize: number;
  noticeTitle?: string;
}

export interface INoticeVo {
  noticeId: string;
  noticeTitle: string;
  noticeType?: string;
  status?: string;
  createTime?: string;
}

export interface INoticeForm {
  noticeId?: string;
  noticeTitle: string;
  noticeType: string;
  noticeContent?: string;
  status?: string;
}

/** 与 Java TableDataInfo 对齐；需请求层先完成 rows/total 响应适配（见第 1 节） */
export interface TableDataInfo<T> {
  rows: T[];
  total: number;
  code: number;
  msg: string;
}

export function listNotice(query: INoticeQuery) {
  return http.get<TableDataInfo<INoticeVo>>('/system/notice/list', query);
}

export function getNotice(noticeId: string) {
  return http.get<INoticeVo>(`/system/notice/${noticeId}`);
}

export function addNotice(data: INoticeForm) {
  return http.post<void>('/system/notice', data);
}

export function updateNotice(data: INoticeForm) {
  return http.put<void>('/system/notice', data);
}

export function delNotice(noticeId: string) {
  return http.delete<void>(`/system/notice/${noticeId}`);
}
```

> 上面 `http.get` 的第二个参数是 query 对象、`http.post` 的第二个参数是 body 对象，符合本包 `http.ts` 签名。`TableDataInfo` 的返回以**请求层完成 RuoYi 列表响应适配**为前提（原包 `http.ts` 直接取 `responseData.data` 会得到 `undefined`）。若项目采用 `httpRequest`，调用形式是 `httpRequest<T>({ url, method, data, ... })`，并必须检查返回元组 `[err, data]` 的第一项。若后端响应仍包 `{code,msg,data}`，需要在项目请求层/API 中按真实契约解包并校验业务码，不能把 `http.ts` 的 resolve 当业务成功。

**正例：页面（`src/pages/notice/index.vue` 风格）**

```vue
<script lang="ts" setup>
import type { INoticeQuery, INoticeVo } from '@/api/notice';
import { getNotice, listNotice } from '@/api/notice';

defineOptions({ name: 'NoticeList' });
definePage({
  style: { navigationBarTitleText: '公告列表' },
});

const loading = ref(false);
const loadingMore = ref(false);
const finished = ref(false);
const loadError = ref('');
const list = ref<INoticeVo[]>([]);
const total = ref(0);
const query = ref<INoticeQuery>({ pageNum: 1, pageSize: 10 });
const detail = ref<INoticeVo | null>(null);
const detailLoading = ref(false);
const detailError = ref('');
const detailNoticeId = ref('');
let listSeq = 0;
let failedReset = true;

async function loadList(reset = true) {
  if (!reset && (loading.value || loadingMore.value || finished.value)) return;
  const seq = ++listSeq;
  const targetPage = reset ? 1 : query.value.pageNum + 1;
  failedReset = reset;
  loadError.value = '';
  if (reset) {
    loading.value = true;
    loadingMore.value = false;
  } else {
    loadingMore.value = true;
  }
  try {
    const res = await listNotice({ ...query.value, pageNum: targetPage });
    if (seq !== listSeq) return;
    const rows = res.rows ?? [];
    list.value = reset ? rows : [...list.value, ...rows];
    query.value.pageNum = targetPage;
    total.value = res.total ?? 0;
    finished.value = list.value.length >= total.value;
  } catch {
    if (seq !== listSeq) return;
    if (reset) {
      list.value = [];
      total.value = 0;
      finished.value = false;
    }
    loadError.value = reset ? '公告加载失败，请重试' : '加载更多失败，请重试';
  } finally {
    if (seq === listSeq) {
      loading.value = false;
      loadingMore.value = false;
    }
  }
}

function retryList() {
  loadList(failedReset);
}

async function loadDetail(noticeId: string) {
  detail.value = null;
  detailError.value = '';
  detailLoading.value = true;
  try {
    detail.value = await getNotice(noticeId);
  } catch {
    // 请求层已统一提示；页面保留可重试的错误态，不显示成空成功
    detailError.value = '详情加载失败，请重试';
  } finally {
    detailLoading.value = false;
  }
}

async function openDetail(noticeId: string) {
  detailNoticeId.value = noticeId;
  await loadDetail(noticeId);
}

async function retryDetail() {
  if (!detailNoticeId.value) return;
  await loadDetail(detailNoticeId.value);
}

onLoad(() => loadList(true));
onReachBottom(() => loadList(false));
</script>

<template>
  <view class="notice-page">
    <view v-if="loadError && list.length === 0" class="notice-error">
      <text>{{ loadError }}</text>
      <button size="mini" @tap="retryList">重试</button>
    </view>
    <view v-else-if="loading && list.length === 0" class="notice-state">加载中...</view>
    <view v-else-if="list.length === 0" class="notice-state">暂无公告</view>
    <view v-for="item in list" :key="item.noticeId" class="notice-item" @tap="openDetail(item.noticeId)">
      <text class="notice-title">{{ item.noticeTitle }}</text>
    </view>
    <view v-if="loadError && list.length > 0" class="notice-error">
      <text>{{ loadError }}</text>
      <button size="mini" @tap="retryList">重试</button>
    </view>
    <view v-if="loadingMore" class="notice-state">加载更多...</view>
    <view v-else-if="finished && list.length > 0" class="notice-state">没有更多了</view>
    <view v-if="detailLoading" class="notice-state">详情加载中...</view>
    <view v-else-if="detailError" class="notice-error">
      <text>{{ detailError }}</text>
      <button size="mini" @tap="retryDetail">重试</button>
    </view>
    <view v-else-if="detail" class="notice-detail">
      <text>{{ detail.noticeTitle }}</text>
      <text>{{ detail.noticeContent }}</text>
    </view>
  </view>
</template>

<style scoped>
.notice-page { padding: 24rpx; }
.notice-state { padding: 32rpx; text-align: center; color: #666; }
.notice-error { padding: 16rpx 0; color: #c00; display: flex; align-items: center; gap: 12rpx; }
.notice-item { padding: 24rpx 0; border-bottom: 1rpx solid #eee; }
</style>
```

> 说明：`onLoad`/`onReachBottom` 由 uni-app 自动引入（`vite.config.ts` 的 AutoImport 配置），示例按纯文本展示 `detail.noticeContent`；若确需富文本，必须经白名单净化后使用 `<rich-text :nodes="safeNodes">`，不能直接渲染未净化 HTML。分页加载保留已加载列表：加载更多失败不重置页码、不清空已有数据，重试只重发失败的那一页；首次加载失败才显示整页错误态。页面生命周期按 `onLoad/onShow/onReady/onHide/onUnload` 管理，离开页面/卸载时清理定时器与事件监听。

**反例：**

```ts
// 反例 1：页面直接发起网络请求（MINI-REQ-01）
uni.request({ url: 'https://api.example.com/notice', success: (res) => console.log(res) });
wx.uploadFile({ url: 'http://api.example.com/upload', filePath, name: 'file' });

// 反例 2：错误使用 http.get 签名（本包 http.get 第一参是 URL 字符串）
http.get<INoticeVo>({ url: '/system/notice/1' });

// 反例 3：不检查业务结果，只凭未抛错判成功（http.ts 业务错误仍可能 resolve）
const data = await listNotice(query);
if (data) { /* 误判成功 */ }

// 反例 4：未适配 RuoYi TableDataInfo 就直接读 data.rows（原包 http.ts 会 resolve undefined）
const rows = (await http.get<any>('/system/notice/list', query)).rows;

// 反例 5：动态执行、DOM API、硬编码密钥/HTTP
eval(code);
document.getElementById('app');
const appSecret = 'synthetic-app-secret';
const url = 'http://api.example.com';
```

```vue
<!-- 反例 6：v-for 无 key、模板直接拼接危险内容、缺少状态区分 -->
<view v-for="item in list">{{ item.name }}</view>
<view v-html="rawHtml"></view>
```

## 3. 代码质量：正确性、可维护性、可测试性、日志与可观测性

静态门禁、构建和页面截图只能覆盖一部分事实；小程序还要面对业务码 resolve、网络弱网、页面栈、登录态刷新、分包与真机差异。以下规则与第 2、4、5、6、7 节共同执行，评审和验收逐项核对。

### 3.1 正确性与数据契约

- **请求结果必须显式判定成功**：原包 `http.ts` 在业务码失败时仍可能 resolve，新代码必须在请求层修正（非成功业务码 reject 或返回明确结果对象），或调用处显式校验业务码；不得凭 `await` 未抛错就更新数据/提示成功/跳转。`httpRequest` 返回 `[err, data]` 元组，必须检查 `err`；列表响应先由请求层适配 `TableDataInfo` 顶层 `rows/total`，再供页面读取。
- **调用签名与链路一致**：`http.get(url, query?, ...)` 第一参是 URL 字符串，不是 `{ url }` 对象；不重复拼 baseUrl、不重复加 token、不绕过拦截器；上传走封装；登录/退出按后端真实方法（本包 Java 后端 logout 为 `POST /auth/logout`）。
- **分页与竞态**：触底加载前检查 `loading/loadingMore/finished`，失败不清空已加载列表、不提前递增页码；重试只重发失败那一页；筛选/刷新用请求序号丢弃旧响应；`finally` 只关闭当前请求的 loading。
- **四态与写操作**：空态、加载态、错误态、401 态必须可见且可重试；详情/表单/上传失败保留输入并显示错误，不显示成空成功；提交防重，成功后才关闭/刷新/跳转；页面/组件卸载清理定时器、监听与未完成副作用。
- **Long ID 与空值**：模型按实际契约声明 `string | number`（或请求层归一化为 `string`），禁止 `Number(id)` 截断、数字/字符串混比；用 `??` 处理 `0`/空串/空数组，不把 `total=0` 或 `status='0'` 误判为无值；日期/金额按后端格式与精度展示。
- **正例（提交与 `httpRequest` 元组处理）：**

```ts
async function submitNotice() {
  if (submitting.value) return;
  submitting.value = true;
  try {
    await addNotice(form.value);
    uni.showToast({ title: '提交成功', icon: 'success' });
    await loadList(true);
  } catch {
    // 请求层已统一提示；保留用户输入，不跳转、不提示成功
  } finally {
    submitting.value = false;
  }
}

async function fetchDetail(noticeId: string) {
  const [err, data] = await httpRequest<INoticeVo>({
    url: `/system/notice/${noticeId}`,
    method: 'GET',
  });
  if (err) throw err;
  return data;
}
```

- **反例：**

```ts
// 反例 1：业务失败仍 resolve，误判成功
const data = await listNotice(query);
if (data) {
  list.value = data.rows;
}
// 反例 2：未适配 TableDataInfo / 用错 http.get 签名
const rows = (await http.get<any>('/system/notice/list', query)).rows;
http.get<INoticeVo>({ url: '/system/notice/1' });
// 反例 3：大整数 ID 转 Number、空值用 || 兜底
const id = Number(row.noticeId);
const total = res.total || 10;
// 反例 4：加载更多失败清空列表、页码提前自增导致跳页/重复请求
query.value.pageNum += 1;
await loadList();
```

**验收方式：** 与真实/模拟后端逐项验证：列表 `rows/total`（含空列表、`total=0`、最后一页）、详情/写操作业务码失败、401/403/超时/断网、`httpRequest` 元组错误；大整数 ID 原样传递；触底加载失败后重试不跳页、不丢已加载数据；快速刷新只接受最新结果；表单提交中不可重复点击、失败保留输入；退出登录使用 POST；上传失败可重试/提示。

### 3.2 可维护性

- **单一请求链路与单一真相源**：项目选定 `http.ts` 或 `httpRequest.ts`（或既有 alova/vue-query）之一作为业务链路，不在同一页面混用；API 函数集中 `src/api/**`，类型放 `src/api/types/**` 或同模块模型；token/刷新/退出逻辑只在 store/请求层，不在页面重复实现。
- **页面/组件边界**：页面负责交互与展示，复杂逻辑抽到 `src/hooks/**` 或同目录 composable；公共组件放 `src/components/**`，props/emits 明确；全局状态只放跨页面共享的登录/token/用户/tabbar 等，不把页面弹窗/临时列表塞进全局 store。
- **生成文件与配置**：`pages.json`/`manifest.json` 由 `pages.config.ts`/`manifest.config.ts`/`src/tabbar/config.ts`/`definePage` 生成，改源配置后按授权构建生成，不手改生成文件作为长期方案；环境变量经 `env/` 与 `import.meta.env` 注入，不硬编码域名/appid/密钥；包管理统一 pnpm，锁文件单写端。
- **代码卫生与最小改动**：禁止死代码、未使用页面/组件/资源、注释掉的旧逻辑、隐藏调试入口、生产 `console.log`；不复制原包缺陷（`useUpload.ts` 直连上传、`logout` GET、业务错误 resolve）；新增依赖评审体积/许可/漏洞；改动范围与需求一致，不顺手重构无关模块。
- **正例：** 领域 API + 类型模型集中维护；列表加载/分页逻辑抽成可测试组合式函数；页面通过 `definePage` 声明标题；生成配置可复现。
- **反例：** 页面直接 `uni.request`/`uni.uploadFile`；同一页面同时用 `http.ts` 与 `httpRequest.ts`；多个页面各写一套 token 刷新；手改 `src/pages.json` 绕过 `pages.config.ts`；把页面弹窗状态放进 Pinia；保留调试按钮和 `console.log`。

**验收方式：** 代码评审检查分层、命名、类型、重复逻辑、生成文件来源与死代码；`pnpm type-check`、`pnpm lint`、`pnpm build:mp`（获准并审计依赖后）通过；生成文件与源配置一致；锁文件无冲突；改动范围可控。

### 3.3 可测试性

- **让逻辑可测**：请求适配/业务码归一化、分页状态、ID 比较、表单校验、错误映射抽成纯函数或组合式函数；页面通过 mock API/请求层测试行为，不依赖真实后端；组件测试关注用户可见行为，不断言私有实现。
- **工具现状与补齐**：原包没有默认单测脚本，`uni-automator` 等能力也未预配置；**不得把“未运行/无测试脚本”写成测试通过**。如项目批准引入测试，采用项目既定或与 uni-app/Vue 3 匹配的方案（纯函数/组合式函数用 Vitest + Vue Test Utils，页面/真机行为按需用 uni-automator/miniprogram-simulate；请求 mock 可用 MSW 或 mock 请求层），提供真实脚本、用例数与失败输出。
- **必测矩阵**：业务码成功/失败、`TableDataInfo` 适配、`httpRequest` 元组、401 刷新/重试、logout POST；列表竞态/触底加载/失败重试/空态/无更多；详情错误重试；表单校验/提交防重/失败保留输入；上传失败/取消/超限；token 存储与过期；路由/分包/隐私配置；大整数 ID/空值；模拟数据可见标识。
- **测试数据与隔离**：合成/脱敏 fixture，不写真实账号、token、appid 私密值、内网地址、个人敏感信息；不连接生产接口/生产存储；测试输出脱敏；不跳过/不弱化既有测试换通过。
- **正例（引入 Vitest 后示例）：**

```ts
// src/utils/page.ts：请求层/页面共用的分页归一化，空值不伪造数据
export interface PageData<T> {
  rows: T[];
  total: number;
}

export function normalizePage<T>(res: Partial<PageData<T>>): PageData<T> {
  return {
    rows: Array.isArray(res.rows) ? res.rows : [],
    total: Number.isFinite(res.total) ? Number(res.total) : 0,
  };
}
```

```ts
import { describe, expect, it } from 'vitest';
import { normalizePage } from '@/utils/page';

describe('normalizePage', () => {
  it('保留空列表与 0 总数，不伪造数据', () => {
    expect(normalizePage({ rows: [], total: 0 })).toEqual({ rows: [], total: 0 });
    expect(normalizePage({})).toEqual({ rows: [], total: 0 });
  });
});
```

- **反例：** 只写快照或“页面能打开”；测试依赖真实账号/真实后端；用 `it.skip` 掩盖失败；为通过测试把业务错误改回“resolve 即成功”；没有测试脚本却写“测试通过”。

**验收方式：** 运行真实测试脚本并保留输出（若尚未引入，明确记录未覆盖项与人工/真机验收证据，不能写“测试通过”）；行为测试覆盖上述矩阵；测试数据合成/脱敏且可重复运行；类型检查/lint/构建仍必须通过。

### 3.4 日志、异常与可观测性

- **错误处理分层**：请求层统一处理业务码/HTTP 错误、401 刷新/重登、用户提示；页面/组合式函数负责本页错误态/重试/保留输入，不重复弹全局错误；禁止空 `catch`、禁止失败提示成功、禁止把堆栈/SQL/连接串/token/AppSecret/个人敏感信息输出到页面、日志或错误上报。
- **日志与发布清理**：生产代码不保留 `console.log` 调试输出；不打印完整请求/响应、token、用户信息、文件路径/内容；确需诊断时只记录脱敏动作、页面路由、错误码、请求 ID 等上下文。
- **全局错误与兜底**：项目启用监控时，在 App 全局错误钩子/请求层统一上报未捕获错误、Promise 拒绝与关键接口失败，并先脱敏；页面级错误提供重试入口；登录失效避免死循环刷新/跳转。
- **性能与可观测性**：启动耗时、首屏渲染、长列表/图片、包体与分包体积按微信开发者工具/真机实测记录；关键操作/接口失败可通过脱敏日志或项目监控定位；不把 `console.time` 或假数据留在生产当监控。
- **正例：**

```ts
// App.vue 全局错误钩子（项目启用上报时）：只上报脱敏上下文
function onAppError(message: string) {
  const page = getCurrentPages().at(-1);
  reportClientError({
    route: page?.route ?? 'unknown',
    message: message.slice(0, 200),
  });
}
```

- **反例：** `console.log(res)`/`console.error(token)`；`catch {}`；接口失败仍 `uni.showToast({ title: '成功' })`；把完整文件路径/用户资料/响应体上报监控；登录 401 反复刷新形成死循环。

**验收方式：** 对业务码失败、401、403、500、超时、断网、上传失败逐项验证：页面状态可区分、提示可读、可重试、无假成功；控制台/日志/上报无 token/敏感数据；全局错误钩子/监控按项目方案验证；启动、渲染、包体证据来自开发者工具/真机而非静态门禁。

### 3.5 质量验收清单（小程序提交前）

- [ ] 分层与契约：页面不直接请求/上传；单一请求链路；API 类型与后端一致；业务码失败不 resolve 成功；`TableDataInfo` 适配；`httpRequest` 元组检查；logout 用 POST。
- [ ] 正确性：四态/分页/竞态/失败重试/详情错误/提交防重/失败保留输入/上传失败处理正确；大整数 ID 不截断；空值/0 语义正确；生命周期清理完整。
- [ ] 可维护性：无死代码/调试输出/重复逻辑；生成文件来自源配置；环境变量注入无硬编码密钥；pnpm 锁文件单写端；改动范围可控。
- [ ] 可测试性：测试脚本真实有效（无脚本不得写通过），行为测试覆盖契约/分页/错误/表单/上传/登录；测试数据合成脱敏；`pnpm type-check`/`pnpm lint`/`pnpm build:mp` 通过。
- [ ] 日志与可观测性：错误分层处理、无敏感日志/上报；全局错误与重试兜底可验证；启动/渲染/包体有开发者工具/真机证据。
- [ ] 平台与证据：第 5/6/7 节分包/隐私/安全/性能/UI/真机验收齐全，证据脱敏且对应当前构建/head；并行协作按独立工作区/输出/登录态/证据执行。

## 4. 状态、错误、登录与数据契约

- **四态区分**：空态（无匹配/无数据）、加载态（首次加载/加载更多/提交中）、错误态（网络失败/超时/接口错误，带重试）、401 未登录/会话过期（由请求层统一跳转或提示）；四态都必须可见，不能把失败/超时显示成空成功。
- **禁止假成功/内存假数据**：不得用前端内存 Mock 成功冒充真实结果；模拟数据、模拟登录、模拟支付/定位等必须 UI 可见标识（如“模拟数据，非真实对接”），且默认模拟状态可识别；接口失败保留错误态和重试入口。
- **请求竞态**：列表筛选/分页快速切换时，用请求序号或取消机制只接受最新响应；`finally` 收尾 loading，但不要用旧请求的 `finally` 关闭新请求的 loading（用序号判断）。
- **业务码校验**：修正或绕开 `http.ts` 业务错误仍 resolve 的缺陷；统一在请求层把非成功业务码转为 reject/明确错误对象，或在 API 函数中校验并抛出；`httpRequest` 元组必须检查 `err`；页面不重复弹全局错误，只处理本页错误态/保留输入。
- **登录/鉴权**：`uni.login` 获取 code 后交服务端换取 token；token 存 Pinia + `uni.setStorageSync` 约定键；双 token 刷新由请求层单飞队列处理；退出登录清理本地 token/用户信息并调用后端真实方法（本包后端为 `POST /auth/logout`，原包 `GET` 需修正）；拒绝授权/登录失败要有可读提示，不能死循环刷新。
- **权限与数据**：页面/按钮按角色/权限控制展示，但敏感操作必须后端鉴权；跨租户/越权用例必须验证；不在前端缓存敏感明文（证件、联系方式、财务等个人敏感信息），列表/详情按需脱敏。
- **表单与提交**：提交前本地校验（必填/长度/格式/范围），服务端二次校验；提交中禁用重复点击/显示 loading；失败保留输入并提示；成功后再关闭/刷新/跳转；写操作结果未知时显示明确状态，不自动重复提交造成重复写。
- **上传/下载**：上传走封装（`src/api/**` 或 `src/utils/uploadFile.ts`），处理大小/类型/隐私授权/进度/失败；下载/预览文件校验类型与来源，不打开不可信链接；`uni.uploadFile` 不得在页面/hooks 直接调用。
- **分页**：按后端真实字段映射 `pageNum/pageSize` 或 `page/pageSize` 与 `rows/total`（或项目契约），滚动加载/触底加载要防重复请求、处理无更多数据、失败可重试；列表项 `:key` 用业务 ID。

## 5. 页面、分包、配置与 UI 交互

### 4.1 路由与分包（硬规则）

- 主包页面放 `src/pages/**`；分包页面放 `src/pages-sub/**`（UniPages `subPackages: ['src/pages-sub']`，分包目录不能在 `pages` 内）；分包 `root` 不嵌套、不重复、不能是另一个分包子目录。
- `tabBar` 页面必须在主包 `pages` 中，`tabBar.list` 2–5 项；图标必须本地、路径存在且 ≤40KB，不支持网络地址；`tabBar` 配置从 `src/tabbar/config.ts` 生成。
- `preloadRule` 的 key 必须是有效页面，`packages` 只能是分包 `root`/`name`/`__APP__`，`network` 只能是 `all`/`wifi`。
- `globalStyle.usingComponents` 与页面 `style.usingComponents` 的本地组件路径必须存在；`plugin://`、网络地址、npm/easycom 裸路径不按本地路径误判，但需人工确认真实可解析；TDesign 组件映射在 `pages.config.ts` 的 `globalStyle.usingComponents`（`./wxcomponents/tdesign/...`），`easycom` 配 `fg-*` 与 `z-paging`。
- `manifest.json` 的 `mp-weixin.appid` 与 `project.config.json` 的 `appid` 不能同时为空；appid 按环境注入，不提交私有配置；`urlCheck=false` 仅开发用，发布前必须关闭并配置 HTTPS 合法域名。
- 页面路径与 `pages.json` 一致；导航使用 `uni.navigateTo`（保留页面栈）、`redirectTo`（替换当前页）、`switchTab`（tabBar 页）、`reLaunch`（清栈）；页面栈不超过 10 层；路由拦截统一在 `src/router/interceptor.ts`，页面不重复造轮子。

### 4.2 包体与资源

- 微信官方限制：主包/单个分包 ≤ **2MB**，总包 ≤ **30MB**（服务商代开发 ≤ **20MB**）；`tabBar` 必须在主包；分包 `root` 不嵌套。
- 源码静态资源（图片/音视频/字体）按主包/分包统计 ≤2MB（`MINI-RES-01` 是下界，不含 JS/CSS/wxcomponents/uni_modules）；构建产物用 `--dist dist/build/mp-weixin` 复测 `MINI-RES-03`（只测主包/单分包；总包需人工/开发者工具核对）。
- 内联 `data:image/...;base64,...` > **10KB** 不通过（`MINI-RES-02`，对齐微信性能诊断“首页 WXSS 内联 base64 图片 > 10kB 不通过”）；大图/图标放静态资源或 CDN，CDN 需 HTTPS/合法域名。
- `globalStyle.usingComponents` 的全局组件会进入主包/影响启动；按需使用全局组件，优先 easycom/分包异步组件；`optimization.subPackages` 已在 `manifest.config.ts` 开启；用分包预下载/按需注入优化启动。
- 长列表用分页/z-paging/虚拟列表，图片懒加载+压缩，避免模板复杂表达式/高频 `setData`；启动性能与渲染性能需真机/开发者工具实测（`MANUAL-05/06`）。

### 4.3 UI 交互与证据（吸收上一版 UI 交互规范并适配小程序）

上一版 UI 交互规范的 LAYOUT/DIALOG/STATE/RESP/INT/SHOT 规则在存在旧端/设计基线对照时执行 1:1 口径；新项目无旧端时，保留状态/焦点/响应式/脱敏/证据要求，对照设计稿与验收基线。PC 专属五档视口按小程序/PC 微信窗口适配，不照搬浏览器假设：

- **布局（LAYOUT）**：区域归属、控件相对位置/顺序/分组、字段/按钮/列顺序、弹窗与操作区与基线一致；不擅自改变导航/流程/操作路径；旧端缺陷（越权、明文口令、SQL 拼接、System Error 等）不复制；变更需人类确认；布局卡附实测数据（坐标/尺寸/列序/面板位置）与截图，不只凭“元素存在”判一致。
- **弹窗/浮层与焦点（DIALOG）**：弹窗/抽屉/动作面板的时机、阻塞/非阻塞、默认按钮、确认/取消顺序与基线一致；阻塞浮层阻止背景操作；初始焦点/默认按钮、键盘/回车/Esc（如适用）、关闭后回焦/回滚、取消不落写、未保存关闭确认按基线；弹窗不溢出屏幕，内容可滚动，确认/取消可达，窄屏/键盘弹起不被遮挡；复杂弹窗具备标题栏+关闭+提示/明细/表格+主按钮，遮罩阻塞背景。
- **状态与错误（STATE）**：空态/加载态/错误态/401 必须区分且可见；禁止超时/失败显示空成功或内存 Mock 成功；接口不可达显示明确错误并保留重试；状态色语义不变；模拟数据/模拟对接必须 UI 标识；空值/NULL/空串/0/未选择按基线显示，日期/时间/精度格式一致。
- **响应式/适配（RESP）**：小程序按常见设备宽度、横竖屏、安全区、字体缩放、键盘弹起与 PC 微信窗口验证；若项目沿用上一版五档视口（**1280×720、1366×768、1920×1080、2560×1440、768×1024**），在 PC 微信/开发者工具/平板场景同样覆盖；移动端补充窄屏/大屏/横屏检查。区域随可用空间伸缩，保持主要区域相对方位、字段/按钮/列顺序与操作路径，必要组内换行、局部滚动；无整页横向溢出、无遮挡/截断、无操作不可达；resize/旋转不丢焦点/选中行/草稿；缩放/DPI 口径如实记录（CSS viewport 模拟不得冒充 OS 缩放）。
- **交互与输入（INT）**：初始焦点/默认按钮/Tab 顺序/Enter/Esc、点击/长按/双击/右键（PC 微信）、拖动、未保存提示、关闭重开按基线；输入方式分别测试原生键盘逐键、粘贴、程序填值、扫码枪（模拟需标记）；`fill()` 成功不等于覆盖键盘事件链；同一页面依赖动作串行，不同页面仅在数据/身份隔离后并行；页面生命周期切换/前后台切换不丢状态或重复提交。
- **截图与证据（SHOT）**：每张对比卡同一页面/同一状态/同一弹窗/同一浮层的基线截图与实现截图并排；不得用主界面代替目标页、空页/其他页/异常弹窗代替目标状态；未取证标“未取证”并写补采负责人，**不得判一致/通过**；正常业务流画面，旧端异常弹窗/崩溃不当作对比卡；布局卡附实测数据；截图脱敏（敏感字段模糊/遮盖，不含真实姓名、证件/条码等敏感明文、测试凭据、内网地址）；命名与路径可追溯（`shots/<case_id>-<state>-<viewport>-<baseline|new>.png` 等，具体按项目证据约定）；失败保留原始断言错误，不用旧截图/其他 head 截图冒充最新证据。

## 6. 安全、隐私与合规

| 主题 | 硬规则 | 核验方式 |
| --- | --- | --- |
| 位置/地址接口 | 调用 `getLocation/chooseLocation/getFuzzyLocation/onLocationChange/startLocationUpdate/startLocationUpdateBackground/choosePoi/chooseAddress` 前，必须在 `manifest.json` 的 `mp-weixin.requiredPrivateInfos` 声明对应接口；`permission.<scope>.desc` 非空且 ≤30 字符；后台定位还需 `requiredBackgroundModes` 包含 `location` | `MINI-PRIVACY-01/02/03`；人工核对小程序后台接口权限与隐私指引 |
| 隐私指引 | 按微信隐私保护指引配置并在用户同意后再调用相关接口；隐私弹窗/拒绝授权降级提示必须可用；不超范围收集/上传用户信息 | `MANUAL-03`；真机/开发者工具验证 |
| 网络与密钥 | 正式环境仅 HTTPS + 合法域名；禁止源码明文 `http://` 业务地址（localhost/内网开发地址除外）；AppSecret 只能存服务端，禁止进入小程序包；禁止 PEM 私钥、长 base64 密钥字面量、硬编码 token/密码 | `MINI-REQ-02`、`MINI-SEC-01`；人工密钥扫描/后台配置核对 |
| 运行环境与代码执行 | 小程序逻辑层禁用 DOM/BOM API；禁止 `eval`/`new Function`（平台 `new Function('return this')` 例外）；H5 专用代码条件编译隔离 | `MINI-API-01/02`；真机基础库兼容测试（`MANUAL-08`） |
| 请求边界 | 页面/组件/hooks 不直接网络请求；统一走 `api/`/请求层，集中鉴权、超时、错误、刷新、重复请求；上传走封装 | `MINI-REQ-01`；人工复核请求层完整性与越权测试 |
| 富文本/XSS | 优先纯文本/`<rich-text :nodes>`；确需渲染 HTML 必须经白名单净化并评审；禁止把用户输入拼进 HTML/URL/`javascript:`；外链/跳转校验目标 | 人工/安全评审；不把 `v-html` 直接当安全渲染 |
| 数据与日志 | 不把堆栈、SQL、连接串、token、AppSecret、个人敏感信息输出到页面/日志/错误上报；测试/截图/报告脱敏；模拟数据标识可见 | `MANUAL-07/09`、人工扫描与证据抽查 |
| 发布配置 | `project.config.json` 的 `urlCheck=false` 仅开发；发布前核对合法域名、隐私协议、版本号、appid；不提交私有配置/环境敏感值 | `MANUAL-03/10`；发布前检查清单 |

## 7. 性能与测试验收

**静态门禁（默认 18 条 + `--dist` 时 19 条；含人工项 `MANUAL-01..11`）：**

```bash
# 在工具仓根执行；--root 指向 unibest 根（含 pages.config.ts/manifest.config.ts/package.json）
python profiles/miniapp/check.py --root ../my-app/unibest --json
python profiles/miniapp/check.py --root profiles/miniapp/examples/compliant --json   # 期望 exit 0
python profiles/miniapp/check.py --root profiles/miniapp/examples/violating --json   # 期望 exit 1

# 生成/构建后（获准并审计依赖）复测包体
python profiles/miniapp/check.py --root ../my-app/unibest --dist dist/build/mp-weixin --json

# 可调阈值/允许目录（默认 utils,api,store；不要为掩盖违规扩大目录）
python profiles/miniapp/check.py --root ../my-app/unibest --max-package-mb 2.0 --max-inline-base64-kb 10 --allow-network-dirs utils,api,store --json
```

规则覆盖：`MINI-GEN-01`（unibest 未生成 `src/pages.json`/`src/manifest.json`）、`MINI-ROUTE-01..06`（页面文件、tabBar、preloadRule、分包 root/嵌套/重复、usingComponents、图标）、`MINI-CONFIG-01`（appid 为空）、`MINI-PRIVACY-01..03`（位置接口声明/用途/后台定位）、`MINI-API-01/02`（DOM/BOM、动态执行）、`MINI-REQ-01/02`（请求边界、明文 HTTP）、`MINI-SEC-01`（密钥）、`MINI-RES-01..03`（源码资源、内联 base64、构建产物包体）、`MINI-VUE-01`（`v-for` key）。误报边界、条件编译、跳过目录与参数见 [小程序 profile](../../profiles/miniapp/README.md)。

**构建与类型检查（获准并审计依赖后执行）：**

```bash
# 在 unibest 根执行；必须用 pnpm（preinstall only-allow pnpm）
pnpm install --frozen-lockfile
pnpm dev:mp          # 生成 pages.json/manifest.json 并开发预览；需微信开发者工具配合
pnpm build:mp        # 构建 mp-weixin 产物（dist/build/mp-weixin 等，按脚本/环境）
pnpm build:mp:prod   # 生产模式构建（按项目脚本）
pnpm type-check      # vue-tsc --noEmit
pnpm lint            # eslint
# 包内没有默认单测脚本；uni-automator 等能力按项目实际配置，不把未运行写成通过
```

> 原包缺少生成后的 `src/pages.json`/`src/manifest.json`，直接跑门禁会报 `MINI-GEN-01`；需先按授权运行 `pnpm dev:mp` 或 `pnpm build:mp` 生成后再检查路由/配置/隐私/分包。原包只读核对时不要修改其文件，也不要把生成文件当作手写配置绕过源配置。

**真机/开发者工具/人工验收必测：**

1. **登录与授权**：`uni.login` 换会话、token 过期/刷新、退出登录方法（POST `/auth/logout`）与清理、拒绝授权/未登录降级提示。
2. **请求与错误**：统一 baseURL/超时/鉴权头/错误提示/重复请求；业务码失败不 resolve 成功；网络失败/超时/401/403/500 有可读提示与重试；`httpRequest` 元组错误处理；上传失败/超限/取消/重试。
3. **页面与状态**：空态/加载态/错误态/401/无更多数据/分页防重/下拉刷新/触底加载/返回刷新；表单校验/提交防重/失败保留输入；弹窗/浮层/键盘弹起/安全区/横竖屏；页面栈不超限。
4. **分包与配置**：主包/分包页面路径、tabBar 主包与图标、preloadRule、usingComponents 解析、appid/隐私声明、`urlCheck` 发布前关闭；构建产物 `--dist` 包体检查与微信开发者工具体积分析。
5. **隐私与安全**：位置/地址接口声明与用途说明 ≤30 字符、后台定位声明、隐私弹窗同意时机；无 AppSecret/私钥/明文 HTTP/敏感日志；无 `eval`/`new Function`/DOM API；富文本净化；截图/证据脱敏。
6. **UI 交互与证据**：有旧端/设计基线时按 LAYOUT/DIALOG/STATE/RESP/INT/SHOT 做同页面/同状态/同弹窗对比、五档视口（PC 微信/平板）与移动端常见宽度/横竖屏/键盘弹起、实测布局 JSON、脱敏截图、当前构建/head 证据；不得用替代截图或未取证判通过。
7. **性能与包体**：主包/单分包 ≤2MB、总包 ≤30MB（服务商 ≤20MB）、无 >10KB 内联 base64、长列表分页/虚拟列表、图片懒加载/压缩、启动与渲染耗时实测；无头运行时/模拟工具结果不能替代开发者工具/真机验收。

**并行开发/验证（多 agent）：** 每个 agent 独立工作区/构建输出/无头运行时/登录态存储/网络 mock/证据；汇合后重建同一版本并做交叉回归，任一失败整体不通过；`mp-headless-runtime@1.6.0` 是可选工具（非微信官方），合成 PoC 不等于真实工程/微信验收；原生能力、真实渲染、登录支付等仍在开发者工具和真机另验。详见 [`skills/efe-miniapp-parallel/SKILL.md`](../../skills/efe-miniapp-parallel/SKILL.md) 与 [miniapp-parallel-poc](../../examples/miniapp-parallel-poc/README.md)。

**自动检查 vs 人工复核边界：**

| 可自动检查（`profiles/miniapp/check.py`） | 需人工/实测复核 |
| --- | --- |
| 生成文件缺失、路由/页面文件/tabBar/preloadRule/分包 root/usingComponents/图标、appid 为空、位置隐私声明/用途/后台定位、DOM/BOM、`eval/new Function`、页面/hooks 直接网络请求、明文 HTTP、密钥字面量、源码资源/内联 base64/构建产物包体、`v-for` key | 登录/授权/刷新/退出、请求封装与业务码处理、`httpRequest` 元组、真实接口联调、错误/空/加载/401 状态、表单校验/防重、上传/下载、页面栈/导航、隐私指引与同意时机、真机基础库差异、富文本净化、越权/脱敏、启动/渲染性能、包体总包与微信开发者工具分析、UI 交互/响应式/截图证据、代码卫生/console 清理、发布设置 |

## 8. 来源与取舍说明

- **本地包事实（已只读核对 `unibest-main-master-1226a2559eac13bb7744a59d39f28abdbec4821b`）**：`package.json` 版本/脚本/pnpm/Node；`pages.config.ts`（`globalStyle.usingComponents`、easycom、tabBar）、`manifest.config.ts`（`mp-weixin` appid/urlCheck/optimization/usingComponents）、`vite.config.ts`（UniManifest/UniPages `subPackages: ['src/pages-sub']`）；`src/pages/index/index.vue` 与 `src/pages-sub/me/me.vue`；`src/http/http.ts`/`httpRequest.ts`/`interceptor.ts`/`types.ts`/`tools/enum.ts`；`src/api/foo.ts`/`login.ts`；`src/store/token.ts`、`src/router/interceptor.ts`、`src/tabbar/config.ts`、`src/hooks/useUpload.ts`、`src/utils/uploadFile.ts`、`.trae/rules/project_rules.md`；原包缺少生成后的 `src/pages.json`/`src/manifest.json`。以上只作事实/兼容依据，原包缺陷不复制。
- **上一版规范吸收**：原链接工作区 v1.0.2 `03-UI交互规范.md` 的 LAYOUT-01..06、DIALOG-01..06、STATE-01..05、RESP-01..06、INT-01..04、SHOT-01..07（1:1 布局/焦点/状态/响应式/截图脱敏/最新 head 证据；小程序按移动端/PC 微信适配）；`02-代码规范.md` 的 NO-01..08（无死代码、不吞异常/不伪造成功、单一真相源、敏感信息、最小改动）、TEST-01..06（行为测试、必测项、隔离、不弱化、脱敏）、HC-01..14 中可迁移的构建/敏感扫描/模拟标识/报告脱敏要求；`01-全局约束与通用约束.md` 的写集/回读/不伪造成功/最小改动/证据分层。旧项目模块目录、入口组件、旧库/CS 对照对象、个人敏感字段与私有路径不照搬；旧规范中浏览器专用视口/快捷键在纯小程序场景按第 4.3 节适配并注明人工项。
- **官方/通用资料（已查证内容）**：微信官方 [分包加载](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages.html)、[分包基础/限制](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html)（主包/单分包 ≤2MB、tabBar 必须在主包、root 不嵌套）、[分包预下载](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/preload.html)、[全局配置 app.json](https://developers.weixin.qq.com/miniprogram/dev/reference/configuration/app.html)（`requiredPrivateInfos`、`permission`、`subpackages`、`preloadRule`）、[网络能力](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html)（HTTPS/合法域名/AppSecret 存后台）、[运行环境](https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/env.html)、[JavaScript 支持情况](https://developers.weixin.qq.com/miniprogram/dev/framework/runtime/js-support.html)（禁 `eval`/`new Function`，`new Function('return this')` 例外）、[性能诊断标准](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/perf_diagnostic_rules.html)（首页 WXSS 内联 base64 >10kB 不通过）、[代码包体积优化](https://developers.weixin.qq.com/miniprogram/dev/framework/performance/tips/start_optimizeA.html)、[用户隐私保护指引](https://developers.weixin.qq.com/miniprogram/dev/framework/user-privacy/PrivacyAuthorize.html)、[授权 scope](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/authorize.html)；uni-app [pages.json](https://uniapp.dcloud.net.cn/collocation/pages.html)、[manifest.json](https://uniapp.dcloud.net.cn/collocation/manifest.html)、[条件编译](https://uniapp.dcloud.net.cn/tutorial/platform.html)、[请求](https://uniapp.dcloud.net.cn/api/request/request.html)、[rich-text](https://uniapp.dcloud.net.cn/component/rich-text.html)；[unibest 文档](https://unibest.tech/base/2-start) 与 [请求章节](https://unibest.tech/base/8-request)；[OWASP XSS Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)。
- **待项目确认**：选哪条请求链路（`http.ts`/`httpRequest.ts`/alova/vue-query）及是否统一修正业务码 resolve 缺陷、是否提交生成后的 `pages.json`/`manifest.json`、是否启用自定义 tabbar 策略、appid/合法域名/隐私指引配置、位置接口是否实际使用、上传域名与大小限制、分包划分与预下载策略、是否引入单测/uni-automator、旧端/设计基线对照范围与五档视口验收脚本、包体总包预算。未确认前按本文保守实现并留测试/说明。

对照 [后端契约](backend.md)、[数据库规范](database.md)、[PC 规范](pc.md) 与 [小程序 profile](../../profiles/miniapp/README.md)。
