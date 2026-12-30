# 新项目：RuoYi-TDesign + unibest

EFE 负责准备和检查项目，**不分发应用源码**。新项目只认下列两份原包，不从浮动分支下载，不退回 `examples/`、并行 PoC 或 `profiles/*/examples/`。这些目录是回归夹具。已接入的项目沿用自身源码与显式 manifest，不运行初始化器覆盖。

## 1. 在本机准备原包

把 ZIP 原文件放在工具仓 `scaffold/`（已忽略），或让 `--archives` 指向**同时包含两包**的本地目录；无需复制到工具仓。文件名、SHA-256 和包内顶层目录均固定：

| 文件 | SHA-256 | 包内目录 → 项目内目录 |
| --- | --- | --- |
| `ruoyi-tdesign-main.zip` | `8233ad68d439447063ce71f25425cdffd4b2965fa00fc78c78b9b786440567c0` | `ruoyi-tdesign-main/` → `ruoyi-tdesign/` |
| `unibest.zip` | `dae131f9dbf1003c787073ad86f5ec0f05cd75c48818b54206b6e18d058b8502` | `unibest-main-master-1226a2559eac13bb7744a59d39f28abdbec4821b/` → `unibest/` |

第一包 ZIP 注释为 `a22d744bddab41fb15848074e8fdbd1a213f8589`，第二包为 `1226a2559eac13bb7744a59d39f28abdbec4821b`。注释仅供追溯，不代替字节校验。[Gitee 镜像](https://gitee.com/yixiacoco/ruoyi-tdesign)、[RuoYi-Vue-Plus 文档](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home)和 [unibest 快速开始](https://unibest.tech/base/2-start)用于理解上游，不保证重下或 CLI 创建得到同一份代码。缺包请向项目维护者索取这两份原件；升级需另行审查差异和敏感项，并同步更新固定指纹、结构、规范及回归。

## 2. 只做离线准备

使用 Python 3.10+，从 **EFE 工具仓根**执行。`../my-app` 必须在仓外、为空或不存在，建议用短路径。以下方式二选一：

```bash
python tools/efe_init.py --root ../my-app
python tools/efe_init.py --root ../my-app --archives ../local-archives
```

只解包并写入根 `.gitignore` 和 [fence-profiles.json 模板](../templates/ruoyi-unibest.json)，不安装依赖、不执行脚本、不初始化 Git、不连接业务系统。缺包、摘要不符、路径越界或非空目标退出 2，不用半套模板继续。

**先隔离再开发。** 目标含原包中的环境文件、示例账号/密钥配置、初始化数据和安装钩子；摘要相符不表示内容安全。两棵源码树初始均被根 `.gitignore` 隔离。先在私有环境审计 `.env*`、YAML、SQL、脚本、编辑器配置、包源和依赖钩子，移除/轮换敏感值，改为外部注入，保留各自 LICENSE。确认许可、配置与提交范围后，再将根忽略规则改为只忽略本地敏感文件、产物和依赖，核对 `git status --ignored` 和待提交差异。**未解除隔离时 Git 不会记录这两棵树的修改**，不可直接建分支分工或强制添加原包。

## 3. 选规范、审核和验证

| 工作面 | 项目内根 | 代码规范 |
| --- | --- | --- |
| PC | `ruoyi-tdesign/ruoyi-ui` | [Vue 3 + TDesign Vue Next](../docs/standards/pc.md) |
| 后端 | `ruoyi-tdesign`，不是单独的 `ruoyi-admin` | [Java / RuoYi-TDesign](../docs/standards/backend.md) |
| 数据库 | `ruoyi-tdesign/script/sql`，并入 backend 检查 | [MySQL 与迁移](../docs/standards/database.md) |
| 微信小程序 | `unibest`，不是 `unibest/src` | [unibest / uni-app](../docs/standards/miniapp.md) |

**原包是事实基线，不是合规模板。** 新业务必须按四份规范执行：后端严格 MVC（Controller → Service 接口 → ServiceImpl → Mapper 接口 → MyBatis-Plus 单表封装 / Mapper XML）、单表 CRUD/条件查询/分页/批量/逻辑删除使用脚手架 MyBatis-Plus 封装（BaseMapperPlus/IService/ServiceImpl/Wrapper/PageQuery），手写/自定义 SQL 只在 Mapper XML，禁止注解/Provider/字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除、新业务表八字段（`id bigint NOT NULL` 主键禁自增、`tenant_id varchar(20) NOT NULL` 默认强制、`create_dept/create_by/create_time/update_by/update_time`、`del_flag char(1) NOT NULL DEFAULT '0'`）；PC 按 `ruoyi-ui` 真实请求返回契约与 UI 交互规范；小程序按 unibest 真实请求层/分包/隐私规范，注意原包 `http.ts` 业务错误仍 resolve、RuoYi `TableDataInfo` 与原包取 `data` 的差异、`useUpload.ts` 直接 `uni.uploadFile` 会被 `MINI-REQ-01` 报出、`login.ts` logout 方法与后端 POST 不一致、缺生成 JSON 报 `MINI-GEN-01`。原包已有表/代码的违规只作存量记录，不复制、不豁免新业务。

在 `../my-app` 放需求、流程、环境说明或已有技术方案。按 [EFE 流程](../docs/07-how-to-use.md) 先审核；初始化不产生审批。以下命令从工具仓执行：

```bash
python tools/efe_run.py --root ../my-app --out efe-output --json
python tools/fence_profiles.py --root ../my-app --manifest fence-profiles.json --json
```

第一次不会自动变绿：方案未通过或未获人类确认时不生成实施计划；`miniapp` 缺生成的 JSON 报 `MINI-GEN-01`，两端及后端原包也可能命中静态规则。`api_latency` 证据放在 `ruoyi-tdesign/`，`delivery-outputs.json` 在项目根；缺证据不能删项求过。按实际范围补齐 performance、ui_compare、flow_verify。正式验收须显式 `--require-acceptance`、真实 decision 与被测 HEAD，开发目录扫描不等于构建、联调、真机验证或验收通过。
