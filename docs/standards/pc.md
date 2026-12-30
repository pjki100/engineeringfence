# PC 前端代码规范 · RuoYi-TDesign

**工作根 `ruoyi-tdesign/ruoyi-ui/`。** 按 [本地基线](../../scaffold/README.md) 的 `package.json`：`@tencent/tdesign-vue-next-starter` 0.13.1，Node ≥22，Vue ~3.5.32、TypeScript ~5.8.3、Vite 6.3.4、TDesign Vue Next 1.19.1、Pinia ~3.0.4、Vue Router ~4.6.4、Axios ~1.15.0。使用包内 `yarn.lock`（v1）；不要套用另一个前端的依赖、Element 组件或 `src/views` 路由约定。[Gitee 项目](https://gitee.com/yixiacoco/ruoyi-tdesign)为镜像，以本包代码为准。

## 从菜单到接口：以系统公告为例

| 职责 | 路径与约定 |
| --- | --- |
| 页面 | `src/pages/system/notice/index.vue`；按 `src/pages/<模块>/<功能>/index.vue` 放置，`<script lang="ts" setup>`、`defineOptions({ name: 'Notice' })`，组件名稳定且唯一。 |
| 路由 | `src/permission.ts`、`src/store/modules/permission.ts`；`loadView` 延迟解析 `pages/**/*.vue`。菜单组件值为 `system/notice/index`，不要带 `/` 前缀或 `.vue`，不要在 store 静态引入页面。 |
| 类型 | `src/api/system/model/noticeModel.ts` 区分 `SysNoticeQuery`、`SysNoticeForm`、`SysNoticeVo`。通用分页与响应在 `src/api/model/resultModel.ts`。禁止用大而全的 `any` 在筛选、表单、展示间透传。 |
| 请求 | `src/api/system/notice.ts` 暴露 `listNotice/getNotice/addNotice/updateNotice/delNotice`，统一从 `@/utils/request` 导入 `request`；拦截器在 `src/utils/request/index.ts`，Axios 适配在同目录。 |

**接口示例**（在 API 文件中，不在页面）：

```ts
import type { R, TableDataInfo } from '@/api/model/resultModel';
import type { SysNoticeQuery, SysNoticeVo } from '@/api/system/model/noticeModel';
import { request } from '@/utils/request';

export function listNotice(query: SysNoticeQuery) {
  return request.get<TableDataInfo<SysNoticeVo>>({ url: '/system/notice/list', params: query });
}

export function getNotice(noticeId: number) {
  return request.get<R<SysNoticeVo>>({ url: `/system/notice/${noticeId}` });
}
```

- 列表读 `response.rows/total`，详情读 `response.data`；不是 `response.data.rows`，也不再解一次 Axios 包装。POST/PUT 用 `data`，GET 用 `params`。导出走统一下载工具并核对文件响应，不能当 JSON 处理。与 Java `Long` 对接时先核实序列化；新接口超出 JS 安全整数范围的 ID 用十进制字符串贯穿，禁止 `Number(id)` 静默截断。
- 组件、布局、页面及 hooks 只调领域 API；禁止直接引入 `request`、Axios 或 `fetch`。鉴权、取消、重登、加密与通用错误在请求层单点处理。只在业务需要时提示，不重复弹错或在日志中输出令牌。

## 页面实现清单

1. `t-form` 绑定独立筛选状态，`t-table` 使用稳定的 `row-key="noticeId"`；`pagination.current/pageSize` 映射 `pageNum/pageSize`，初始 1/10。修改筛选回到第一页；排序字段与服务端白名单一致。快速切换筛选只接受最新响应，`finally` 关闭加载态。提供空态、失败重试、翻页及批量选择重置。
2. `t-dialog` 打开时重建 Form 与校验状态，编辑先读详情，按 BO 字段白名单提交；标题去空且 ≤50 字。提交期间禁用重复点击，失败保留输入，成功关闭并刷新。字典如 `sys_notice_type`、`sys_notice_status` 通过 `proxy.useDict` 取值；不要把其他表的字典语义硬编码过来。
3. 新增按钮 `v-hasPermi="['system:notice:add']"`，详情、编辑、删除、导出分别对应 `query/edit/remove/export`，与后端 `@SaCheckPermission`、菜单权限逐字对齐。隐藏按钮不等于服务端授权；删除需二次确认、授权和白名单。富文本使用审核过的净化方案，禁止动态执行后端字符串。
4. 样式局部 `scoped`，覆盖组件用局部 `:deep()`；公共主题放 `src/style/`。按需加载图表，定时器、监听器在卸载时释放。公共组件、路由、请求层、锁文件单写端；并行时独立端口、会话、缓存与输出。

## 验收

从工具仓跑 `python profiles/pc/check.py --root ../my-app/ruoyi-tdesign/ruoyi-ui --json`。依赖与脚本审计获准后，在 PC 根依次执行 `yarn install --frozen-lockfile`、`yarn build:type`、`yarn lint`、`yarn stylelint`、`yarn build`。`yarn test` 在本包仅输出占位文本，不得记为测试通过；新增自动化测试需记录实际用例数和失败路径。

用 `yarn dev` 在授权隔离环境核对：筛选后分页、慢请求乱序、空列表、详情回填、无权限及过期会话、重复提交、失败保留表单、删除末行、导出内容。对同状态截图、布局与网络结果分别留证。原包的动态函数、全量图表导入、事件清理等发现需逐项复核，不能直接冻结成通过。对照 [后端契约](backend.md) 和 [PC profile](../../profiles/pc/README.md)。
