# 微信小程序代码规范 · unibest

**工作根 `unibest/`，目标 `mp-weixin`。** [本地包](../../scaffold/README.md) 是 unibest 4.0.0，Vue ^3.4.21、TypeScript ~5.8.0、Vite 5.2.8、Pinia 2.0.36、UnoCSS 66.0.0，`@dcloudio/uni-app` 与 `@dcloudio/uni-mp-weixin` 同为 `3.0.0-4070620250821001`。Node ≥20、pnpm ≥9，依 `packageManager` 锁定 `pnpm@10.10.0` 和 `pnpm-lock.yaml`；不要因同时存在 `package-lock.json` 改用 npm。

[官方快速开始](https://unibest.tech/base/2-start) 介绍从 `base` 分支按需创建、追加 Feature；本包已有登录、两条 HTTP 链和 TDesign，不能按 CLI 默认模板重新生成覆盖。`pnpm dev` 是 H5，不是微信小程序验收。

## 页面和组件

1. `src/main.ts` 的 `createSSRApp` 注册 store、`routeInterceptor`、`requestInterceptor`；H5 条件分支使用 `tdesign-mobile-vue` 与样式。微信端使用 `src/wxcomponents/tdesign/` 下的原生组件，由 `pages.config.ts` 的 `globalStyle.usingComponents` 映射，如 `t-button` → `./wxcomponents/tdesign/button/button`。不要引入 PC 的 `tdesign-vue-next`，也不要假设 H5 插件会注册微信组件。新增原生组件核实文件、事件、属性、样式隔离与包体。
2. `src/pages/index/index.vue` 用 `definePage({ type: 'home', ... })` 声明首页；普通页按 `src/pages/<功能>/<页面>.vue` 放置，不再声明 `home`。分包示例 `src/pages-sub/me/me.vue`；`vite.config.ts` 的 `UniPages` 指定 `subPackages: ['src/pages-sub']`，不要把分包塞入主包页面目录。Tab 页在主包，配置关联 `src/tabbar/config.ts`。通用展示放 `src/components`，可复用逻辑放 `src/hooks`，样式放 `src/style` 或页面局部。
3. 路由和平台配置的**源文件**为根 `pages.config.ts`、`manifest.config.ts` 及页面 `definePage`；`UniPages`、`UniManifest` 生成 `src/pages.json`、`src/manifest.json`。不手改输出，不伪造空 JSON 过门。编译后核对 `app.json` 的路径、分包和组件引用，不能只看源文件。

```vue
<script lang="ts" setup>
definePage({ style: { navigationBarTitleText: '消息列表' } })
const items = ref<{ id: string; title: string }[]>([])
</script>

<template>
  <view v-for="item in items" :key="item.id">{{ item.title }}</view>
  <view v-if="!items.length">暂无消息</view>
</template>
```

示例使用包内自动导入；真实页面须区分首屏加载、空结果、失败重试、分页到底与离线。`onLoad` 校验参数，`onShow` 按失效状态刷新，`onUnload` 清理订阅和计时器。禁止依赖 DOM/BOM，平台专属逻辑使用 `#ifdef MP-WEIXIN` 或 `#ifdef H5`，列表键用稳定 ID。

## 请求与鉴权：先确定响应形状

| 路径 | 调用与实际行为 |
| --- | --- |
| `src/api/foo.ts` → `src/http/http.ts` | `http.get<T>(url, query)`、`http.post<T>(url, body, query)`；成功路径解析 `responseData.data`，不是完整响应。HTTP 2xx 且业务码非 0/200 的分支存在提示后仍 resolve 的情况，禁止只凭 Promise 完成判成功。 |
| `src/api/foo.ts` 的 `getlist` → `src/http/httpRequest.ts` | 包中另一条带业务处理的链；`httpRequest<T>(options)` 成功返回 `[null, res]`，捕获异常返回 `[e, {}]`，先判错误再用数据。不要只照示例注释推断返回类型。 |
| `src/http/interceptor.ts` | `uni.addInterceptor` 统一处理 `request`、`uploadFile` 的相对地址、query、超时和鉴权头；页面不直调网络 API，也不另写一套刷新逻辑。 |

新业务在 `src/api/<域>.ts`、`src/api/types/` 固定一种契约，组件只调用 API。对接 `R<T>` 可使用已确认的 `data` 解包方式；对接 [后端](backend.md) `TableDataInfo<T>` 顶层的 `rows/total` 必须在 HTTP 层保留分页结构或约定适配端点，不能套用只取 `data` 的封装。对业务失败建立显式错误分支并回归后才能交付。示例仅适用于已确认返回 `R<NoticeDetail>` 的详情端点：

```ts
import { http } from '@/http/http'

interface NoticeDetail {
  noticeId: string
  noticeTitle: string
}

export function getNotice(id: string) {
  return http.get<NoticeDetail>(`/system/notice/${encodeURIComponent(id)}`)
}
```

- `src/router/interceptor.ts` 拦截 `navigateTo/reLaunch/redirectTo/switchTab`；`src/store/token.ts` 的 `useTokenStore`、`src/store/user.ts` 和 `src/api/login.ts` 统一维护会话。未登录、令牌过期、并发刷新、拒绝授权、退出清理都要测试；客户端拦截不替代后端授权。
- 两包不是现成的联调环境。小程序示例有 `GET /auth/logout`、`/auth/wxLogin`，Java `AuthController` 为 `POST /auth/logout`，未据此确认微信登录路径。先核对方法、网关、登录参数、租户、ID 序列化、业务码、上传和加密契约；严禁猜接口或向真实环境试发。密钥仅在服务端，日志与证据不记录登录态、个人数据或环境值。

## 验收

1. 从工具仓跑 `python profiles/miniapp/check.py --root ../my-app/unibest --json`。尚无两份生成配置时仍执行源码规则并报 `MINI-GEN-01`，不等于已验路由、隐私、分包。`src/hooks/useUpload.ts` 的直连上传需复核，不把整个 hooks 加入豁免。
2. 获准并审计包源、`preinstall/prepare`、Husky 和初始化脚本后，在独立 Git 工作区的 `unibest/` 执行 `pnpm install --frozen-lockfile`、`pnpm dev:mp`（开发调试，完成后停止）、`pnpm type-check`、`pnpm lint`、`pnpm build:mp`。核对生成配置与实际产物，再从工具仓运行 `python profiles/miniapp/check.py --root ../my-app/unibest --dist dist/build/mp-weixin --json`。
3. 用微信开发者工具与授权真机验证首屏、主分包跳转、Tab、网络失败、拒绝授权、上传取消、退出重进及原生组件；对照合法域名、隐私声明、AppID 与包体。源码估算、H5 或无头模拟不替代真机。接口按 API-3S 取证；缺测、失败、模拟分列，见 [miniapp profile](../../profiles/miniapp/README.md)。
