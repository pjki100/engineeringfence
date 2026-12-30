# PC 前端代码规范 · RuoYi-TDesign

**工作根 `ruoyi-tdesign/ruoyi-ui/`。** 按本地原包 `package.json`：`@tencent/tdesign-vue-next-starter` 0.13.1，Node ≥22，Vue ~3.5.32、TypeScript ~5.8.3、Vite 6.3.4、TDesign Vue Next 1.19.1、Pinia ~3.0.4、Vue Router ~4.6.4、Axios ~1.15.0；包管理使用 `yarn.lock`（v1），不要套用另一个前端的依赖、Element 组件或 `src/views` 路由约定。本文覆盖新业务页面、组件、API 封装、类型、交互/状态、响应式、权限与验收，结合本地脚手架真实路径与上一版代码/UI 规范重写。

## 0. 约束来源、优先级与兼容边界

| 层级 | 内容 | 本项目的处理 |
| --- | --- | --- |
| 用户硬约束 | PC 端按上一版代码规范与 UI 交互规范重新整理，并兼容当前脚手架；给出清晰正反例与验收边界 | 最高优先级；旧规范中通用的状态/交互/权限/证据要求必须保留，路径/依赖/命令以本包为准 |
| 仓库/项目规范 | 本文、[后端契约](backend.md)、[数据库规范](database.md)、[PC profile](../../profiles/pc/README.md) | 新业务必须执行；与用户要求冲突以用户要求为准 |
| 本地脚手架事实 | `ruoyi-ui` 目录结构、`@/utils/request` 返回完整响应体、`src/pages/**` 动态路由、`v-hasPermi` 指令、TDesign 组件与 `yarn` 脚本；原包 `test` 脚本是占位命令 | 决定真实路径、请求/响应形状、命令与组件写法；**原包中的不安全/不完善写法（如直接 `v-html` 后端内容、详情加载无 `finally`）不作为新代码模板** |
| 上一版规范 | 原链接工作区 v1.0.2 `02-代码规范.md`（NO/TEST/HC 等）、`03-UI交互规范.md`（LAYOUT/DIALOG/STATE/RESP/INT/SHOT）、`01-全局约束与通用约束.md`（写集/回读/不伪造成功/最小改动/脱敏） | 吸收通用且可迁移的硬约束；旧项目的具体模块目录、入口组件、旧库/CS 对照对象、个人敏感字段与私有路径不照搬 |
| 通用工程建议 | Vue 3 官方风格指南/安全指南/路由懒加载、Vite 性能、TypeScript、OWASP XSS、MDN 等 | 吸收与正确性/安全/性能相关部分；格式细节服从本包 ESLint/Prettier/Stylelint 配置 |

**新旧与场景区别：**

- **新业务页面/组件/API**：全部执行本文硬规则；不允许“旧页面也这样”作为豁免。
- **存量页面**：原包已有页面（如 `src/pages/system/notice/index.vue`）只作为目录/组件/接口写法参考；其中直接 `v-html` 展示后端富文本、详情加载失败未关闭 loading、未做请求竞态保护等问题，新代码必须修正，不能复制。
- **有旧端/设计基线对照的项目**：按第 6 节 UI 交互规范做 1:1 布局/焦点/状态/响应式与同状态截图对比；**无旧端的新项目**：保留同样的状态区分、弹窗焦点、响应式、脱敏与证据要求，对照设计稿/验收基线执行，不凭空伪造“旧端截图”。
- **不同 UI 库/目录**：`profiles/pc/check.py` 的 14 条规则不绑定具体组件库，Element Plus/Ant Design Vue 等也可用；但本文路径、请求层与示例以本包 TDesign 为准，换库时保持同等契约并单独评审。

## 1. 脚手架真实结构与契约

| 职责 | 真实路径 | 约定 |
| --- | --- | --- |
| 页面 | `src/pages/system/notice/index.vue` | 按 `src/pages/<模块>/<功能>/index.vue`；`<script lang="ts" setup>` + `defineOptions({ name: 'Notice' })`，组件名稳定唯一 |
| 路由/菜单 | `src/permission.ts`、`src/store/modules/permission.ts`、`src/router/**` | `import.meta.glob('./../../pages/**/*.vue')` + `loadView` 动态懒加载；菜单组件值如 `system/notice/index`，不带 `/` 前缀或 `.vue`；不得在 store/路由静态引入页面 |
| 领域 API | `src/api/system/notice.ts` | 只放接口函数；统一 `import { request } from '@/utils/request'`；页面/组件只调用这里导出的函数 |
| 类型模型 | `src/api/system/model/noticeModel.ts`、`src/api/model/resultModel.ts` | 区分 `XxxQuery`（查询）、`XxxForm`（新增/编辑提交）、`XxxVo`（展示/详情）；通用响应 `R<T>`、`TableDataInfo<T>`、`BaseEntity`、`BasePageQuery` |
| 请求层 | `src/utils/request/index.ts`（`Axios.ts`/`AxiosTransform.ts` 同目录） | 统一 baseURL、token 注入、重复提交拦截（POST/PUT 1 秒内同 URL+同数据）、可选 AES 加密、错误码提示、401 重登、下载；**不要绕过它直接 `axios/fetch`** |
| 权限指令 | `src/directive/permission/hasPermi.ts`、`hasRole.ts` | `v-hasPermi="['system:notice:add']"`、`v-hasRole="[...]"` 必须是非空数组；指令在无权限时移除元素，前端隐藏不替代后端 `@SaCheckPermission` |
| 公共能力 | `src/components/**`、`src/hooks/**`、`src/store/**`、`src/layouts/**`、`src/style/**` | 公共组件/hooks/store 复用；页面专属子组件/工具放当前业务目录；全局样式只放全局入口 |
| 脚本 | `package.json` | `dev`/`dev:linux`、`build:type`（`vue-tsc --noEmit`）、`lint`（eslint `--max-warnings 0`）、`stylelint`、`build`（vite release）；`test`/`test:coverage` 在本包仅输出占位文本，**不得记为测试通过** |

**响应契约（必须按本包真实行为理解）：**

- `request` 的 transform 返回 `res.data`，即**完整响应体**：列表接口 `request.get<TableDataInfo<T>>(...)` 返回 `{ rows, total, code, msg }`，页面读 `response.rows` / `response.total`；详情/写操作 `request.get<R<T>>(...)` / `request.post<R>(...)` 返回 `{ code, msg, data }`，页面读 `response.data`。不是 `response.data.rows`，也不再解一层 Axios 包装。
- 请求层已处理通用错误：业务 `code` 非 200（401 重登提示、500/601/其他错误通知）会提示并抛错；401 在已显示重登弹窗时返回响应体。页面不要重复弹全局错误、不要在日志打印 token/完整响应；只需处理本页 loading/空态/失败重试/表单保留。
- 列表分页使用 `pageNum/pageSize`（初始 `1/10`），排序用 `orderByColumn/isAsc`；字段名与服务端白名单一致，**前端不能把用户输入直接拼进排序字段**。
- 新增/编辑提交字段按 `Form` 白名单，不提交 `tenantId/createBy/updateBy/delFlag` 等由服务端补齐的字段；`GET` 用 `params`，`POST/PUT` 用 `data`，删除/导出走对应封装。
- **Long ID 契约**：原包 Jackson 将超出 JS 安全整数范围（`±9007199254740991`）的 `Long` 序列化为字符串；新接口的 ID 类型须按后端实际序列化契约声明（`string | number` 或统一 `string`），禁止 `Number(id)` 静默截断/比较失真；路由参数和接口参数原样传递。
- 字典通过 `proxy.useDict(...)`（如 `sys_notice_type`、`sys_notice_status`）取值，页面用 `dict-tag` 展示；不要在页面硬编码另一套字典语义。

## 2. 分层与职责（硬约束）

```mermaid
flowchart LR
  P["页面 src/pages/**<br/>交互/状态/校验展示"] --> A["领域 API src/api/**<br/>接口函数/入参出参类型"]
  A --> R["请求层 src/utils/request/**<br/>鉴权/错误/重试/下载"]
  P --> M["类型模型 src/api/**/model/**<br/>Query/Form/Vo"]
  P --> C["公共组件/hooks/store<br/>复用逻辑与状态"]
```

| 层 | 只负责 | 禁止 |
| --- | --- | --- |
| 页面/业务组件 | 模板、交互状态、表单校验、loading/空态/错误态、调用领域 API、展示 VO | 直接 `axios`/`fetch`/`XMLHttpRequest`；直接 import `request` 或 `@/utils/request` 的 `request`；直接拼接 URL 调后端；把 token/权限/业务规则写死在模板；用 `any` 透传接口数据 |
| 领域 API `src/api/**` | 定义 URL、HTTP 方法、Query/Form/Vo 类型、调用 `request.get/post/put/delete`；一个函数对应一个后端接口 | 直接 `axios/fetch/XMLHttpRequest`；绕过 `@/utils/request`；写业务状态/弹窗/路由跳转；在 API 文件里做页面数据转换 |
| 类型模型 `src/api/**/model/**` | `Query/Form/Vo`、字段注释、与后端 BO/VO 对应关系 | 大而全复用同一个类型；把敏感/服务端字段放进 Form；用 `any` 代替类型 |
| 请求层 `src/utils/request/**` | 统一 baseURL、token、重复提交、加密、错误码、401、下载、取消/超时 | 页面绕过或复制一份请求封装；在请求层写具体业务规则 |
| 状态/路由 | Pinia store、动态路由、菜单权限、标签页 | 在 store 静态 import 所有页面；在组件里直接改路由权限数据；绕过 `loadView` |
| 公共组件/hooks | 无业务或跨页面复用逻辑、纯展示组件、组合式函数 | 把页面专属状态塞进全局 store；公共组件依赖具体业务 API |

**正例：API 模块（`src/api/system/notice.ts`）**

```ts
import type { R, TableDataInfo } from '@/api/model/resultModel';
import type { SysNoticeForm, SysNoticeQuery, SysNoticeVo } from '@/api/system/model/noticeModel';
import { request } from '@/utils/request';

export function listNotice(query: SysNoticeQuery) {
  return request.get<TableDataInfo<SysNoticeVo>>({
    url: '/system/notice/list',
    params: query,
  });
}

export function getNotice(noticeId: string | number) {
  return request.get<R<SysNoticeVo>>({
    url: `/system/notice/${noticeId}`,
  });
}

export function addNotice(data: SysNoticeForm) {
  return request.post<R>({ url: '/system/notice', data });
}

export function updateNotice(data: SysNoticeForm) {
  return request.put<R>({ url: '/system/notice', data });
}

export function delNotice(noticeId: string | number | Array<string | number>) {
  return request.delete<R>({ url: `/system/notice/${noticeId}` });
}
```

**反例：**

```ts
// 反例 1：页面直接发请求/引 request
import axios from 'axios';
import { request } from '@/utils/request';
const res = await axios.get('/system/notice/list');
const bad = await request.get({ url: '/system/notice/list' });

// 反例 2：API 模块绕过统一封装
import axios from 'axios';
export function listNotice(query: any) {
  return axios.get('/system/notice/list', { params: query });
}

// 反例 3：页面用 any 把响应层层透传
const rows: any[] = (response as any).data.rows;
```

## 3. Vue SFC 与 TypeScript 规则

**硬规则：**

1. `.vue` 有脚本块时必须是 `<script setup lang="ts">`（或 `lang="tsx"`）；纯模板无脚本组件允许。新代码统一 Composition API + `<script setup>`，不用 Options API/`export default {}` 混写（根组件/既有基础设施除外）。
2. `defineOptions({ name: 'PascalCaseName' })` 组件名稳定唯一；文件名与组件名语义一致（`src/pages/system/notice/index.vue` → `Notice` 或模块前缀唯一名，避免与公共组件重名）。
3. **禁止整文件 `@ts-nocheck`**；禁止滥用 `any`、`as any`、`@ts-ignore`；确需局部抑制用 `@ts-expect-error` 并写明原因。接口入参/返回、props、emits、表单模型必须有明确类型；类型导入用 `import type`。
4. `v-for` 必须带稳定唯一 `:key`（优先业务 ID，不用数组下标/随机数）；禁止同一元素同时使用 `v-if` 与 `v-for`（用 `computed` 先过滤或外层容器拆分）；`<template v-for>` 的 key 由 ESLint 覆盖，不因门禁例外而省略。
5. 业务 SFC 的 `<style>` 必须 `scoped` 或 `module`；覆盖组件内部样式用局部 `:deep()`；全局样式只放 `src/App.vue`、`src/layouts/**`、`src/style/**` 等全局入口。
6. Props 用 `defineProps<Props>()` 类型声明，禁止运行时 `any` 兜底；`emit` 用 `defineEmits<{ (e: 'change', value: X): void }>()`；v-model 明确 `modelValue/update:modelValue` 类型。
7. 模板表达式保持简单：复杂条件/格式化放 `computed`/函数；不在模板内做重计算、循环内创建对象/调用接口；列表渲染大数据量按性能方案处理。
8. 路由页面懒加载：`src/router/**`、`src/store/**`、`src/stores/**`、`src/permission.ts` 中禁止静态 import 页面；`import.meta.glob` 禁止 `eager: true`；动态路由经 `loadView` 延迟解析。
9. 定时器/全局事件监听必须清理：`setInterval` 配 `clearInterval`，`window/document/globalThis/self.addEventListener` 配 `removeEventListener`；在 `onUnmounted`/`onBeforeUnmount` 或清理函数中释放；图表 `dispose`、WebSocket 关闭、watch 副作用清理。
10. 性能：ECharts 禁止整包引入，使用 `echarts/core` + 按需 `echarts/charts` + `echarts.use([...])`；Lodash 禁止 `import ... from 'lodash'`/`require('lodash')`，用 `lodash/merge` 等方法路径或 `lodash-es` 按需导入；类型导入用 `import type`。
11. 安全：禁止 `eval`、`new Function`、`document.write`、直接 `.innerHTML =`/`.outerHTML =` 赋值、`.insertAdjacentHTML`；`v-html` 仅用于可信/经白名单净化的内容，富文本（TinyMCE 等）必须服务端/客户端净化并评审；禁止在代码、日志、注释、提交信息写口令、token、内网地址、个人敏感信息。
12. 权限指令 `v-hasPermi`/`v-hasRole` 必须传入非空数组表达式（如 `['system:notice:add']` 或 `[row.hasPermi]`），不能写裸字符串/空数组；权限标识三段式，与菜单、按钮、后端注解逐字一致。

**正例：列表页（查询/分页/详情/提交/删除/权限）**

```vue
<template>
  <t-card>
    <t-form v-show="showSearch" :data="queryParams" layout="inline" @submit="handleQuery">
      <t-form-item label="公告标题" name="noticeTitle">
        <t-input v-model="queryParams.noticeTitle" clearable placeholder="请输入公告标题" @enter="handleQuery" />
      </t-form-item>
      <t-form-item>
        <t-button theme="primary" type="submit">搜索</t-button>
        <t-button theme="default" @click="resetQuery">重置</t-button>
      </t-form-item>
    </t-form>

    <t-button v-hasPermi="['system:notice:add']" theme="primary" @click="openAdd">新增</t-button>

    <div v-if="loadError" class="load-error">
      <t-alert theme="error" :message="loadError" />
      <t-link theme="primary" @click="getList">重试</t-link>
    </div>
    <t-table
      :loading="loading"
      :data="noticeList"
      :columns="columns"
      row-key="noticeId"
      :pagination="pagination"
    >
      <template #empty>{{ loading ? '加载中...' : '暂无公告数据' }}</template>
      <template #status="{ row }">
        <dict-tag :options="sys_notice_status" :value="row.status" />
      </template>
      <template #operation="{ row }">
        <my-link v-hasPermi="['system:notice:query']" @click="openDetail(row)">详情</my-link>
        <my-link v-hasPermi="['system:notice:edit']" @click="openEdit(row)">修改</my-link>
        <my-link v-hasPermi="['system:notice:remove']" theme="danger" @click="handleDelete(row)">删除</my-link>
      </template>
    </t-table>

    <t-dialog
      v-model:visible="open"
      :header="dialogTitle"
      destroy-on-close
      :close-on-overlay-click="false"
      :confirm-btn="{ loading: submitting || editLoading, disabled: editLoading }"
      @confirm="noticeRef?.submit()"
    >
      <t-loading :loading="editLoading" size="small">
        <t-form
          ref="noticeRef"
          :data="form"
          :rules="rules"
          label-align="right"
          @submit="submitForm"
        >
          <t-form-item label="公告标题" name="noticeTitle">
            <t-input v-model="form.noticeTitle" placeholder="请输入公告标题" />
          </t-form-item>
          <t-form-item label="公告类型" name="noticeType">
            <t-select v-model="form.noticeType" placeholder="请选择公告类型">
              <t-option v-for="dict in sys_notice_type" :key="dict.value" :label="dict.label" :value="dict.value" />
            </t-select>
          </t-form-item>
        </t-form>
      </t-loading>
    </t-dialog>

    <t-dialog v-model:visible="openView" header="公告详情" :footer="false">
      <t-loading :loading="detailLoading" size="small">
        <div v-if="detailError" class="load-error">
          <t-alert theme="error" :message="detailError" />
          <t-link theme="primary" @click="retryDetail">重试</t-link>
        </div>
        <div v-else-if="detail" class="detail-grid">
          <div>公告标题：{{ detail.noticeTitle }}</div>
          <!-- 纯文本插值展示；若确需富文本，必须经白名单净化后再渲染，禁止直接 v-html 后端原文 -->
          <div>公告内容：{{ detail.noticeContent }}</div>
        </div>
      </t-loading>
    </t-dialog>
  </t-card>
</template>

<script lang="ts" setup>
defineOptions({ name: 'Notice' });

import type { FormInstanceFunctions, FormRule, PageInfo, PrimaryTableCol, SubmitContext } from 'tdesign-vue-next';
import { computed, getCurrentInstance, onMounted, ref } from 'vue';
import type { SysNoticeForm, SysNoticeQuery, SysNoticeVo } from '@/api/system/model/noticeModel';
import { addNotice, delNotice, getNotice, listNotice, updateNotice } from '@/api/system/notice';

const { proxy } = getCurrentInstance()!;
const { sys_notice_status, sys_notice_type } = proxy.useDict('sys_notice_status', 'sys_notice_type');

const loading = ref(false);
const loadError = ref('');
const noticeList = ref<SysNoticeVo[]>([]);
const total = ref(0);
const queryParams = ref<SysNoticeQuery>({ pageNum: 1, pageSize: 10 });
const showSearch = ref(true);

let listSeq = 0;

async function getList() {
  const seq = ++listSeq;
  loading.value = true;
  loadError.value = '';
  try {
    const response = await listNotice(queryParams.value);
    if (seq !== listSeq) return;
    noticeList.value = response.rows ?? [];
    total.value = response.total ?? 0;
  } catch {
    if (seq !== listSeq) return;
    noticeList.value = [];
    total.value = 0;
    loadError.value = '公告列表加载失败，请重试';
  } finally {
    if (seq === listSeq) loading.value = false;
  }
}

function handleQuery() {
  queryParams.value.pageNum = 1;
  getList();
}

function resetQuery() {
  queryParams.value = { pageNum: 1, pageSize: 10 };
  handleQuery();
}

const pagination = computed(() => ({
  current: queryParams.value.pageNum,
  pageSize: queryParams.value.pageSize,
  total: total.value,
  showJumper: true,
  onChange: (pageInfo: PageInfo) => {
    queryParams.value.pageNum = pageInfo.current;
    queryParams.value.pageSize = pageInfo.pageSize;
    getList();
  },
}));

const columns: PrimaryTableCol<SysNoticeVo>[] = [
  { title: '公告标题', colKey: 'noticeTitle', ellipsis: true },
  { title: '公告类型', colKey: 'noticeType' },
  { title: '状态', colKey: 'status' },
  { title: '操作', colKey: 'operation' },
];

const open = ref(false);
const openView = ref(false);
const editLoading = ref(false);
const detailLoading = ref(false);
const detail = ref<SysNoticeVo | null>(null);
const detailError = ref('');
const detailNoticeId = ref<string | number>();
const submitting = ref(false);
const dialogTitle = ref('新增公告');
const noticeRef = ref<FormInstanceFunctions>();
const form = ref<SysNoticeForm>({ status: '0' });

const rules: Record<string, FormRule[]> = {
  noticeTitle: [{ required: true, message: '公告标题不能为空', max: 50 }],
  noticeType: [{ required: true, message: '公告类型不能为空' }],
};

function resetForm() {
  form.value = { status: '0' };
  noticeRef.value?.reset();
}

function openAdd() {
  resetForm();
  dialogTitle.value = '新增公告';
  open.value = true;
}

async function openEdit(row: SysNoticeVo) {
  if (!row.noticeId) return;
  resetForm();
  dialogTitle.value = '修改公告';
  open.value = true;
  editLoading.value = true;
  try {
    const response = await getNotice(row.noticeId);
    form.value = response.data;
  } catch {
    // 请求层已统一提示；详情未取到时不展示空表单，避免误提交覆盖
    open.value = false;
  } finally {
    editLoading.value = false;
  }
}

async function loadDetail(noticeId: string | number) {
  detail.value = null;
  detailError.value = '';
  detailLoading.value = true;
  try {
    const response = await getNotice(noticeId);
    detail.value = response.data;
  } catch {
    // 请求层已统一提示；页面保留可重试的错误态，不显示成空成功
    detailError.value = '公告详情加载失败，请重试';
  } finally {
    detailLoading.value = false;
  }
}

async function openDetail(row: SysNoticeVo) {
  if (!row.noticeId) return;
  detailNoticeId.value = row.noticeId;
  openView.value = true;
  await loadDetail(row.noticeId);
}

async function retryDetail() {
  if (detailNoticeId.value == null) return;
  await loadDetail(detailNoticeId.value);
}

async function submitForm({ validateResult, firstError }: SubmitContext) {
  if (validateResult !== true) {
    proxy.$modal.msgError(firstError);
    return;
  }
  submitting.value = true;
  try {
    if (form.value.noticeId) {
      await updateNotice(form.value);
      proxy.$modal.msgSuccess('修改成功');
    } else {
      await addNotice(form.value);
      proxy.$modal.msgSuccess('新增成功');
    }
    open.value = false;
    await getList();
  } catch {
    // 请求层已统一提示；保留用户输入，弹窗不关闭，不提示成功
  } finally {
    submitting.value = false;
  }
}

async function handleDelete(row: SysNoticeVo) {
  if (!row.noticeId) return;
  proxy.$modal.confirm(`是否确认删除公告“${row.noticeTitle ?? ''}”？`, async () => {
    try {
      await delNotice(row.noticeId!);
      proxy.$modal.msgSuccess('删除成功');
      if (noticeList.value.length === 1 && (queryParams.value.pageNum ?? 1) > 1) {
        queryParams.value.pageNum = (queryParams.value.pageNum ?? 1) - 1;
      }
      await getList();
    } catch {
      // 请求层已统一提示；失败时不刷新、不提示成功
    }
  });
}

onMounted(getList);
</script>

<style scoped lang="less">
.load-error {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.detail-grid {
  display: grid;
  gap: 8px;
}
</style>
```

> 示例里的 `detail.noticeContent` 按纯文本插值展示；若公告内容确需富文本，应使用经服务端/可信白名单净化函数生成的 `safeContent`（占位命名）并仅对净化结果使用 `v-html`，同时补充 XSS/净化用例；没有净化链路时禁止直接 `v-html="detail.noticeContent"`。原包 `src/pages/system/notice/index.vue` 直接 `v-html` 展示后端内容，新代码不要照抄。

**反例：**

```vue
<!-- 反例 1：JS 脚本块、v-for 无 key、v-if 与 v-for 同元素、裸权限字符串 -->
<script setup>
const list = ref([]);
</script>
<template>
  <div v-for="item in list" v-if="item.visible">{{ item.name }}</div>
  <t-button v-hasPermi="system:notice:add">新增</t-button>
</template>
<style>
/* 反例 2：业务页面样式未 scoped，污染全局 */
.t-button { color: red; }
</style>
```

```ts
// 反例 3：整文件关闭类型检查 / any 透传 / 危险动态执行
// @ts-nocheck
const data: any = await listNotice(query as any);
eval(data.script);
document.getElementById('box')!.innerHTML = data.html;
```

## 4. 代码质量：正确性、可维护性、可测试性、日志与可观测性

静态门禁、构建成功和截图只能证明一部分事实；交付质量还要看行为是否正确、代码是否可维护、逻辑是否可测、出错是否可定位。以下规则与第 2/3/5/6/7/8 节共同执行，评审与验收时逐项核对。

### 4.1 正确性与边界

- **响应契约精确**：列表读 `TableDataInfo` 顶层 `rows/total`，详情/写操作读 `R.data`；只在请求层做一次解包/适配，页面不猜多层结构，不用 `any` 绕过类型。新增/修改提交按 Form 白名单，不提交 `tenantId/createBy/updateBy/delFlag` 等服务端字段。
- **Long ID 不丢精度**：后端超出 JS 安全整数范围的 `Long` 会序列化为字符串；模型声明 `string | number`（或按项目统一 `string`），比较用字符串/统一辅助函数，路由与接口参数原样传递，禁止 `Number(id)` 截断、禁止用 `==` 混比数字与字符串。
- **空值/0/false 语义**：用 `??` 而不是 `||` 兜底（`total=0`、`status='0'`、`selected=false` 都是有效值）；日期/金额/枚举按后端精度与字典展示，不擅自四舍五入或统一转空串。
- **异步状态不撒谎**：请求开始置 loading/清错，成功才更新数据/关闭弹窗/提示成功；失败保留输入并进入可重试错误态；`finally` 只关闭当前请求的 loading；快速筛选/分页用请求序号或取消，旧响应不得覆盖新结果；写操作失败不得提示成功或关闭弹窗。
- **表单与权限**：本地 `rules` 与服务端校验一致但不替代服务端；编辑先取详情再回填，取不到详情不打开空表单；删除/提交防重复点击；按钮权限与后端 `@SaCheckPermission` 逐字一致，隐藏按钮不替代越权测试。
- **正例（类型与安全比较）**：

```ts
// src/api/system/model/noticeModel.ts
import type { BasePageQuery } from '@/api/model/resultModel';

export type NoticeId = string | number;

export interface SysNoticeQuery extends BasePageQuery {
  noticeTitle?: string;
  noticeType?: string;
  status?: string;
}

export interface SysNoticeForm {
  noticeId?: NoticeId;
  noticeTitle: string;
  noticeType: string;
  status?: string;
}

export interface SysNoticeVo {
  noticeId: NoticeId;
  noticeTitle: string;
  noticeType: string;
  status: string;
  noticeContent?: string;
  createTime?: string;
}
```

```ts
// src/utils/id.ts：Long ID 安全比较/归一化，不把大整数转成 Number
export type EntityId = string | number;

export function idEquals(a: EntityId | null | undefined, b: EntityId | null | undefined): boolean {
  return a != null && b != null && String(a) === String(b);
}

export function idParam(value: EntityId | null | undefined): string | undefined {
  return value == null || value === '' ? undefined : String(value);
}
```

- **反例**：

```ts
// 反例 1：多解一层/用 any 掩盖契约错误
const rows = (response as any).data.rows;
// 反例 2：大整数 ID 转 Number 丢精度；total=0 被 || 兜底成错误值
const id = Number(row.noticeId);
const total = response.total || 10;
// 反例 3：吞异常假成功、失败仍关闭弹窗
try {
  await addNotice(form.value);
  open.value = false;
} catch {
  open.value = false;
  proxy.$modal.msgSuccess('新增成功');
}
// 反例 4：旧请求的 finally 关闭了新请求的 loading
loading.value = true;
const res = await listNotice(query);
list.value = res.rows;
loading.value = false;
```

**验收方式：** `yarn build:type` 通过；用真实/模拟响应核对列表（`rows/total`，含空列表、`total=0`、最后一页）、详情（`R.data`）、大整数 ID 原样传递与比较；断网/超时/401/500/业务错误时不出现假成功、不残留无限 loading；快速切换筛选只显示最新结果；编辑取详情失败不打开空表单；提交失败保留输入。

### 4.2 可维护性

- **单一职责与单一真相源**：API 函数、类型模型、权限码、字典、状态映射各有一处来源；页面专属逻辑留页面/同目录 composable，跨页面复用才进 `src/hooks`、`src/components`、`src/store`；不把页面临时状态塞进全局 store。
- **命名与结构**：组件/文件/函数名表达业务含义；组件 props/emits 类型明确、事件名稳定；页面过大时按查询/表单/详情/权限拆子组件或组合式函数；遵循现有 ESLint/Prettier/Stylelint 配置，不另起风格。
- **最小改动与代码卫生**：禁止死代码、注释掉的旧逻辑、未使用变量/组件/样式、隐藏调试入口、重复请求封装；不复制旧页面缺陷；新增依赖先评审体积/许可/漏洞并单写锁文件；不硬编码环境地址/账号/模拟成功；配置走环境变量并脱敏。
- **正例：** 查询状态/请求竞态抽成可复用组合式函数（如 `useLatestRequest`），页面只绑定状态与事件；API 类型与后端 BO/VO 对齐并在模型文件集中维护；权限码与菜单/后端一致。
- **反例：** 单文件同时塞列表、表单、弹窗、字典转换、直接请求；同一状态码在三个页面各写一份中文映射；为“复用”把页面弹窗状态提升到全局 store；保留注释掉的旧接口和 `console.log`。

**验收方式：** 代码评审检查职责、命名、类型、重复逻辑与死代码；`yarn lint`（`--max-warnings 0`）、`yarn build:type`、`yarn build` 通过；变更范围与需求一致，无无关重构/依赖/配置漂移；新增公共逻辑有明确复用方和测试/验收。

### 4.3 可测试性

- **让逻辑可测**：把纯转换、ID 比较、错误归一化、权限判断、状态组合抽成纯函数或组合式函数；API 调用通过模块 mock/依赖注入隔离；组件测试关注用户可见行为（输入/点击/请求/展示/跳转），不断言内部私有实现。
- **工具现状与补齐**：本包 `yarn test`/`yarn test:coverage` 只是占位 echo，**不得记为测试通过**；如项目批准引入测试框架，优先与 Vite/Vue 3 匹配的 Vitest + Vue Test Utils + MSW（或项目既定标准），提供真实脚本、用例数与失败输出；不跳过/不弱化既有测试来换通过。
- **必测矩阵**：响应契约（`TableDataInfo` 顶层字段、`R.data`、空/0/大整数 ID）；列表竞态与 loading/错误态；分页/筛选/重置；表单校验、提交防重、失败保留输入；删除末页回退；权限指令与越权后端拒绝；401/会话过期；富文本净化（若启用）；模拟数据可见标识。
- **测试数据**：使用合成/脱敏 fixture，不写真实账号、token、内网地址、个人敏感信息；测试输出与快照脱敏；不把真实接口返回原样提交到仓库。
- **正例（引入 Vitest 后示例）：**

```ts
import { describe, expect, it } from 'vitest';
import { idEquals, idParam } from '@/utils/id';

describe('id helpers', () => {
  it('按字符串比较大整数 ID，不丢精度', () => {
    expect(idEquals(9007199254740993, '9007199254740993')).toBe(true);
    expect(idParam(9007199254740993)).toBe('9007199254740993');
  });

  it('空值返回 undefined，不伪造 ID', () => {
    expect(idParam(null)).toBeUndefined();
    expect(idParam('')).toBeUndefined();
  });
});
```

- **反例：** 只写快照测试/只测“组件能挂载”；测试依赖真实后端和真实账号；断言私有变量；用 `it.skip` 掩盖失败；为了过测把业务错误改回“resolve 即成功”。

**验收方式：** 运行真实测试脚本并保留通过/失败输出（若尚未引入测试框架，明确记录未覆盖项与人工验收证据，不能写“测试通过”）；行为测试覆盖上述矩阵；测试数据脱敏且可在干净环境重复运行。

### 4.4 日志、异常与可观测性

- **错误处理分层**：请求层统一做业务码/HTTP 错误映射、401 重登与用户提示；页面只负责本页错误态/重试/保留输入，不重复弹全局错误；禁止空 `catch`、禁止把失败显示成空成功、禁止把堆栈/SQL/连接串/token 显示到页面或控制台。
- **日志脱敏**：不打印 token、完整请求/响应体、密码、证件/联系方式等个人敏感信息；调试日志发布前清理；确需记录诊断信息时只记动作、路由、错误码、请求 ID 等脱敏上下文。
- **错误上报与兜底**：项目启用前端监控时，通过 `app.config.errorHandler`、`router.onError` 等统一上报未捕获错误与路由/分包加载失败，并在上报前脱敏；提供路由级错误页/重试；不要静默吞掉 Promise 拒绝。
- **性能可观测性**：按项目方案记录 Web Vitals/首屏与关键操作耗时；构建产物与 chunk 体积可核对；不靠 `console.time` 留在生产代码里当监控。
- **正例：**

```ts
// main.ts（项目启用错误上报时）：统一上报脱敏上下文，不打印响应体/token
app.config.errorHandler = (err, _instance, info) => {
  reportClientError({
    info,
    route: router.currentRoute.value.fullPath,
    message: err instanceof Error ? err.message : 'unknown',
  });
};
```

- **反例：** `console.log(token, response)`；`catch (e) {}`；`proxy.$modal.msgError(error.stack)`；把异常详情直接写进 `localStorage`/URL；请求失败后只弹 toast 却继续关闭弹窗/跳转成功页。

**验收方式：** 对 401/403/500/超时/断网/业务错误逐项验证：页面状态可区分、只提示一次、可重试、无假成功；控制台/网络日志无 token/敏感数据；未捕获异常进入统一处理（如启用上报）；构建/运行无未处理 Promise 拒绝告警；Web Vitals/体积证据按项目性能验收提供。

### 4.5 质量验收清单（PC 提交前）

- [ ] 分层：页面不直接发请求/引 request/拼 URL；API 只放接口函数与类型；类型模型与后端契约一致；无 `any` 透传/`@ts-nocheck`。
- [ ] 正确性：列表顶层 `rows/total`、详情 `R.data`、Long ID 不截断、`??` 处理 0/空值；筛选/分页/竞态/loading/错误态/表单失败保留输入/末页删除回退正确。
- [ ] 权限与安全：权限码与后端一致；无权限按钮隐藏且越权接口被后端拒绝；无 `eval`/危险 HTML 注入/敏感信息泄露；模拟数据有可见标识。
- [ ] 可维护性与测试：职责清晰、无死代码/重复逻辑；`yarn build:type`/`yarn lint`/`yarn build` 通过；测试脚本真实有效（占位脚本不得算通过），行为测试覆盖契约/竞态/表单/权限/脱敏。
- [ ] 日志与可观测性：无敏感 console/日志；错误处理分层、无未处理 Promise 拒绝/假成功；异常上报与性能指标按项目方案可验证。
- [ ] UI 与证据：第 6 节 UI 规则、五档视口/连续 resize、状态/弹窗/截图脱敏与最新 head 证据齐全（有基线时）；并行协作按单写端/独立端口/输出执行。

## 5. 交互状态、请求与权限验收规则

### 4.1 列表、分页、表单与弹窗

- **列表**：查询参数独立状态，初始 `pageNum=1/pageSize=10`；筛选/重置回到第一页；分页 `current/pageSize` 双向映射；排序字段白名单与服务端一致；快速切换筛选只接受最新响应（请求序号/取消），`finally` 关闭 loading；失败显示可读错误态并可重试，不能显示成空成功。
- **空态/加载态/错误态/未登录态**必须区分：无数据显示空态文案；请求中显示 loading；接口失败显示错误提示/重试；401/会话过期由请求层提示重登或跳转；不得用内存假数据/Mock 成功冒充真实结果，模拟数据必须 UI 可见标识。
- **表单**：打开新增重置表单与校验状态；编辑先读详情回填，按 Form 字段白名单提交；`rules` 覆盖必填/长度/格式/范围，提交前校验，服务端二次校验；提交期间禁用重复点击；失败保留用户输入，成功关闭并刷新列表；取消/关闭不产生写请求。
- **弹窗**：`destroy-on-close` 或显式重置，避免上次校验/状态残留；`close-on-overlay-click=false` 防止误关；标题/按钮语义明确；弹窗不得溢出视口，内容可滚动，确认/取消始终可达；关闭后焦点回到触发控件（若项目启用焦点验收）。
- **删除**：必须二次确认，展示足够识别对象的信息（脱敏）；确认后调用 API，成功刷新；删除末页最后一条时页码回退；批量删除明确选中项与失败项，不部分成功仍报整体成功。
- **详情**：独立详情请求有 loading 与 `finally` 收尾；失败有错误态，不能停在无限 loading；敏感字段按权限/脱敏展示。
- **导出/下载**：走统一 `download` 工具或请求层 blob 处理，核对文件名/类型/内容，不能把文件当 JSON 解析；导出条件与列表查询一致；导出也受权限控制。
- **错误处理**：请求层已统一提示的通用错误，页面不要重复弹错；表单校验错误在本地展示；未处理 Promise 拒绝必须消除；不吞异常返回成功。

### 4.2 权限、路由与安全

- 菜单/按钮权限与后端 `@SaCheckPermission`、数据库菜单配置逐字一致：新增 `system:notice:add`、详情 `system:notice:query`、编辑 `system:notice:edit`、删除 `system:notice:remove`、导出 `system:notice:export`；隐藏按钮不等于授权，必须做无权限/越权回归。
- 动态路由经 `loadView` 延迟加载；不要在 `permission.ts`/store 中静态 import 页面；`import.meta.glob` 不加 `eager: true`。
- 路由守卫/白名单、登录态、菜单渲染按原包 `src/permission.ts`、`src/store/modules/permission.ts`、`src/router/**` 约定实现；不绕过权限直接调后端。
- 富文本与 `v-html`：只允许可信/经白名单净化的 HTML；禁止拼接用户输入到 HTML/URL/`javascript:`；外链 `target="_blank"` 带 `rel="noopener noreferrer"`（安全评审项）；禁止在前端存明文密码/令牌到非约定位置或日志。
- 不在前端代码/测试/截图/提交信息写入凭据、真实账号、内网地址、个人敏感信息；截图与报告脱敏。

## 6. UI 交互与证据规则（吸收上一版 UI 交互规范）

以下规则在存在旧端/设计基线对照时按 1:1 口径执行；新项目无旧端时，除“与旧端像素/坐标对照”外同样适用（对照设计稿/验收基线），不得因为门禁只查静态规则而省略。

### 5.1 布局（LAYOUT-01..06）

- **LAYOUT-01/02**：功能区域归属、控件相对位置/顺序/分组/对齐、页签顺序、表格列序、面板位置与基线一致；不得把阻塞弹窗改成 Toast、不得擅自改导航/流程/自动保存；变更需人类确认。
- **LAYOUT-03**：默认可见列数/列序/列宽关系与基线一致，不擅自增加附加列；隐藏列按权限/列配置管理。
- **LAYOUT-04**：布局卡附实测数据（`getBoundingClientRect` 坐标/尺寸、列头数组、页签数组、面板位置），写入 evidence JSON 并在报告引用；不能只凭“元素存在”判一致。
- **LAYOUT-05/06**：旧端缺陷（越权、明文口令、SQL 拼接、System Error 等）不得复制，修复需差异单签认；不擅自把旧端行为改成未经确认的新交互。

### 5.2 弹窗与焦点（DIALOG-01..06）

- **DIALOG-01**：弹窗时机、阻塞/非阻塞、默认按钮、确认/取消顺序与基线一致；阻塞弹窗用遮罩/`aria-modal` 阻止背景操作。
- **DIALOG-02/03**：初始焦点落在对应控件；Tab/Shift+Tab 顺序一致；Enter 触发默认按钮、Esc 行为一致；关闭后焦点回到触发控件；取消不落写、不丢草稿（按基线行为）；未保存关闭确认的默认分支正确。
- **DIALOG-04**：弹窗不溢出视口，内容可滚动，确认/取消始终可达，窄视口按钮不被遮挡；五档视口 + 连续 resize 实测。
- **DIALOG-05**：复杂弹窗具备标题栏 + 关闭 + 提示区 + 结构化明细/表格 + 高亮 + 底部主按钮；主按钮可达，遮罩阻塞背景。
- **DIALOG-06**：浏览器占用快捷键（F5/F12 等）实测记录差异；候选快捷键逐项核对焦点与浏览器拦截，不静默改键。

### 5.3 状态与错误（STATE-01..05）

- **STATE-01**：空态、加载态、错误态、401 未登录态必须区分且可见；逐状态截图/断言检查文案与 DOM。
- **STATE-02**：禁止超时/失败显示为空成功；禁止前端内存假数据/Mock 成功；接口不可达显示明确“请求失败/未连通”并保留重试入口。
- **STATE-03**：状态色语义（选中/禁用/警告/错误/危急等）不变，主题美化不降低可辨识性。
- **STATE-04**：模拟数据/模拟对接必须有 UI 可见标识，不能伪装真实结果。
- **STATE-05**：空值/NULL/空串/0/未选择按基线显示，不统一转空串；日期/时间/精度格式与基线一致。

### 5.4 响应式与缩放（RESP-01..06）

- **RESP-01**：五档视口必须覆盖 **1280×720、1366×768、1920×1080、2560×1440、768×1024**；另做连续 resize（如 1920→1366→1024→768→1920）。记录 `window.innerWidth/innerHeight`、`documentElement.clientWidth`、`devicePixelRatio`。
- **RESP-02**：区域随可用空间伸缩，保持主要区域相对方位、字段/按钮/列顺序与操作路径；必要时组内换行、表格/明细局部滚动；不隐藏关键操作；不整页缩放截图或固定大画布冒充适配。
- **RESP-03**：无整页横向溢出（局部滚动容器允许）、无遮挡/截断、无操作不可达；弹窗不出视口。
- **RESP-04**：resize 不丢焦点、选中行、草稿；滚动后能回到操作区。
- **RESP-05**：缩放/DPI 分开记录：100%/125%/150% 组合复核，记录物理分辨率、DPI、CSS viewport、浏览器缩放；工具只能设 CSS viewport/DPR 时如实标“CSS viewport 模拟，非 OS 缩放实测”，不得冒充完整 OS 缩放。
- **RESP-06**：同一视口对基线与实现核对结构与操作；跨视口不要求绝对坐标相同；位置/尺寸容差未签认前标“待确认”，不自行放宽。

### 5.5 交互与输入（INT-01..04）

- **INT-01**：初始焦点、全选、Tab/Shift+Tab、Enter、双击、右键、拖动、未保存提示、关闭与再次打开按基线行为一致并实测。
- **INT-02**：输入方式分别测试：原生键盘逐键、粘贴、程序填值、扫码枪（模拟需标记）；`fill()` 成功不等于覆盖键盘事件链；Enter 前确认焦点和页签。
- **INT-03**：同一页签 Enter 分派按基线分支执行，不能所有页签套用同一动作。
- **INT-04**：同一浏览器页面（Page）的依赖动作串行；不同 Page 仅在数据/身份隔离后并行；避免并发操作同一表单/弹窗造成证据污染。

### 5.6 截图与证据（SHOT-01..07）

- **SHOT-01/02**：每张对比卡放**同一页签/同一状态/同一弹窗**的基线截图与实现截图并排（左旧端、右新端，或按项目约定标注）；不得用主界面代替页签、空窗口/其他页签/异常弹窗代替目标状态；未取证必须标“未取证”并写补采负责人，**不得判一致/通过**。
- **SHOT-03**：截图必须是正常业务流画面；旧端异常弹窗/崩溃不作为对比卡，异常必须排查或写清“已尝试什么/缺什么/需要人做什么”。
- **SHOT-04**：布局卡附实测布局数据并写入 evidence；判定基于实测，不只看元素存在。
- **SHOT-05**：截图脱敏：表格行/敏感字段模糊或遮盖，不含真实姓名、证件/条码等敏感明文、测试凭据、内网地址；证据文件只存脱敏摘要。
- **SHOT-06**：截图命名与路径可追溯（如 `shots/<case_id>-<state>-<viewport>-<baseline|new>.png`、并排图 `compare/<case_id>.jpg`），报告引用相对路径且文件存在；具体目录按项目证据约定。
- **SHOT-07**：截图失败独立记录并保留原始断言错误；不得用旧截图/其他 head 截图冒充最新 head 证据。

## 7. 性能与安全（静态规则 + 人工实测）

| 主题 | 要求 | 自动/人工 |
| --- | --- | --- |
| 路由与代码分割 | 页面懒加载、`import.meta.glob` 不 eager、避免首屏打包全部页面 | `PC-PERF-001` 静态检查；chunk/首屏体积需构建实测 |
| 资源与事件 | `setInterval`/全局监听清理、图表 `dispose`、WebSocket 关闭、watch 清理 | `PC-PERF-002` 同文件启发式；跨文件/条件清理人工复核 |
| 图表/Lodash | ECharts 按需 `echarts/core`；Lodash 按方法路径/`lodash-es` | `PC-PERF-003/004` 静态检查 |
| 渲染性能 | `v-for` 稳定 key、避免模板重计算、长列表虚拟滚动/分页、防抖节流、`shallowRef` 按需 | `PC-VUE-003` 静态检查；渲染/内存需 Performance 实测 |
| 构建预算 | 记录 `vite build` 产物、gzip/brotli、首屏 JS/CSS、Lighthouse/Web Vitals | 人工/CI 实测；不靠静态门禁代替 |
| XSS/动态执行 | 禁止 `eval/new Function/document.write/innerHTML 赋值/insertAdjacentHTML`；`v-html` 仅可信/净化内容 | `PC-SEC-001` 静态检查；`v-html` 净化、CSP、依赖审计人工/安全工具 |
| 密钥与敏感信息 | 不硬编码凭据/token/内网地址/个人敏感信息；日志脱敏 | 人工/密钥扫描；`pc/check.py` 不替代扫描 |
| 依赖与许可 | 不引入未批准依赖；锁文件单写端；新增依赖评审体积/许可/漏洞 | 人工评审 + 依赖审计工具 |

## 8. 测试、验收与并行协作

**静态门禁（14 条硬规则）：**

```bash
# 在工具仓根执行，--root 指向 ruoyi-ui（含 package.json 与 src/）
python profiles/pc/check.py --root ../my-app/ruoyi-tdesign/ruoyi-ui --json
python profiles/pc/check.py --root profiles/pc/examples/compliant --json   # 期望 exit 0
python profiles/pc/check.py --root profiles/pc/examples/violating --json   # 期望 exit 1，覆盖 14 条规则

# 只跑部分规则 / 冻结存量（不得把新增违规写入 baseline）
python profiles/pc/check.py --root ../my-app/ruoyi-tdesign/ruoyi-ui --rules PC-API-001,PC-VUE-003 --json
python profiles/pc/check.py --root ../my-app/ruoyi-tdesign/ruoyi-ui --baseline baseline.json --json
```

规则：`PC-API-001/002/003`（页面/API 请求分层）、`PC-VUE-001..004`（TS 脚本/scoped/`v-for` key/`v-if` 与 `v-for` 分离）、`PC-PERF-001..004`（懒加载/清理/ECharts/Lodash）、`PC-SEC-001`（动态执行与 HTML 注入）、`PC-TS-001`（禁止 `@ts-nocheck`）、`PC-PERM-001`（权限指令非空数组）。规则细节与误报边界见 [PC profile](../../profiles/pc/README.md)。

**工具链与浏览器验收（获准并审计依赖后执行）：**

```bash
# 在 ruoyi-ui 根执行（Node ≥22、yarn.lock v1）
yarn install --frozen-lockfile
yarn build:type     # vue-tsc --noEmit
yarn lint           # eslint --max-warnings 0
yarn stylelint
yarn build          # vite build --mode release
# yarn test 在本包只是 echo 占位，不得记为测试通过；新增自动化测试须记录真实用例数与失败路径
yarn dev            # 在授权隔离环境核对真实接口/浏览器行为
```

**浏览器/人工验收必测场景：**

1. 查询/筛选/重置/分页/排序：筛选后回第一页、慢请求乱序、空列表、末页删除、跨页选择重置、导出条件一致。
2. 表单与弹窗：新增重置、编辑详情回填、必填/长度/格式校验、重复提交、失败保留输入、取消不落写、关闭重开无残留、焦点/Esc/默认按钮。
3. 权限与会话：无权限按钮隐藏且直接调接口仍被后端拒绝；未登录/过期会话提示重登；跨角色菜单一致；越权/跨租户用例（按项目数据权限）。
4. 状态与错误：加载态、空态、错误态、401 态、接口超时/失败、模拟数据标识；不得出现假成功。
5. 响应式与 UI 对照：五档视口 + 连续 resize、弹窗不溢出、无整页横向滚动、关键操作可达；有旧端/设计基线时按第 6 节同状态截图/布局实测/脱敏留证。
6. 安全与性能：`v-html` 内容净化验证、无敏感信息泄露、首屏/长列表/图表/内存与监听器释放实测。

**并行开发/验证（多 agent）：** 使用独立 `git worktree`/分支、`ownership.tsv` 单写端、独立 dev 端口且 `strictPort`、独立 `outDir`/`cacheDir`、独立浏览器 profile/会话与测试数据；共享路由/请求层/公共组件/锁文件串行协调；汇合后以同一集成提交与锁文件重建并跑全量检查/浏览器回归，任一失败整体不通过。详见 [`skills/efe-pc-parallel/SKILL.md`](../../skills/efe-pc-parallel/SKILL.md)。

**自动检查 vs 人工复核边界：**

| 可自动检查（`profiles/pc/check.py`） | 需人工/实测复核 |
| --- | --- |
| 页面/API 请求分层、TS 脚本、scoped、`v-for` key、`v-if+v-for`、路由懒加载、清理启发式、ECharts/Lodash 整包、动态执行/HTML 注入、`@ts-nocheck`、权限指令数组 | 组件/目录命名与职责、props/emits/类型精度、`any`/`@ts-ignore`、接口契约与错误码、状态/加载/空态/分页/表单校验、权限覆盖与越权、`v-html` 净化、密钥/依赖审计、CSP、构建体积/Web Vitals/长列表/内存、浏览器 UI 对照与五档响应式、截图脱敏 |

## 9. 来源与取舍说明

- **本地包事实（已只读核对 `ruoyi-tdesign-main.zip` 的 `ruoyi-ui/`）**：`package.json` 版本/脚本/Node ≥22；`src/pages/system/notice/index.vue` 与 `src/api/system/notice.ts`、`noticeModel.ts`、`resultModel.ts`；`src/utils/request/index.ts` 的 transform 返回 `res.data`、错误码/重登/重复提交逻辑；`src/store/modules/permission.ts` 的 `import.meta.glob('./../../pages/**/*.vue')` + `loadView`；`src/directive/permission/hasPermi.ts`；`yarn test` 为占位 echo。
- **上一版规范吸收**：原链接工作区 v1.0.2 `03-UI交互规范.md` 的 LAYOUT-01..06、DIALOG-01..06、STATE-01..05、RESP-01..06、INT-01..04、SHOT-01..07（1:1 布局/焦点/状态/五档视口/连续 resize/截图脱敏/证据最新 head）；`02-代码规范.md` 的 NO-01..08（无死代码、不吞异常/不伪造成功、单一真相源、敏感信息、最小改动）、TEST-01..06（行为测试、隔离、不弱化、脱敏）、HC-02/07/12/13（前端构建、敏感扫描、模拟标识、报告脱敏）与 `01-全局约束与通用约束.md` 的写集/回读/不伪造成功/最小改动/证据分层。旧项目的模块目录、入口组件、旧库/CS 对照对象、个人敏感字段与私有路径不照搬；`src/views` 只在旧项目或 `PC-VUE-002` 布局例外中兼容，本包新页面统一 `src/pages`。
- **官方/通用资料（已查证内容）**：[Vue 3 Style Guide Essential Rules](https://vuejs.org/style-guide/rules-essential.html)（keyed `v-for`、避免 `v-if` 与 `v-for` 同元素）、[`<script setup>`](https://vuejs.org/api/sfc-script-setup.html)、[SFC CSS Features](https://vuejs.org/api/sfc-css-features.html)、[Vue TypeScript](https://vuejs.org/guide/typescript/overview.html)、[Vue 安全指南](https://vuejs.org/guide/best-practices/security.html)、[Vue 自定义指令](https://vuejs.org/guide/reusability/custom-directives.html)、[Vue Router 懒加载](https://router.vuejs.org/guide/advanced/lazy-loading.html)、[Vite 性能](https://vite.dev/guide/performance.html)、[TypeScript `@ts-nocheck`](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-7.html#-ts-nocheck-in-typescript-files)、[ECharts 按需引入](https://echarts.apache.org/handbook/en/basics/import/)、[Lodash 文档](https://lodash.com/docs/)、[MDN `removeEventListener`](https://developer.mozilla.org/en-US/docs/Web/API/EventTarget/removeEventListener)、[MDN `eval`](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/eval)、[OWASP XSS Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)、[Gitee RuoYi-TDesign](https://gitee.com/yixiacoco/ruoyi-tdesign)。
- **待项目确认**：是否启用 `v-html` 富文本及其净化库/CSP 策略、五档视口与截图目录的验收脚本、权限码与菜单配置映射、Long ID 序列化契约（字符串/数值范围）、构建体积/Web Vitals 预算、是否需要新增自动化测试框架（本包 `test` 为占位）、并行开发端口/输出目录约定。未确认前按本文保守实现并留证据/说明。

对照 [后端契约](backend.md)、[数据库规范](database.md)、[小程序规范](miniapp.md) 与 [PC profile](../../profiles/pc/README.md)。
