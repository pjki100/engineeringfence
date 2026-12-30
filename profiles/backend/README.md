# 后端 MVC / Mapper SQL / 数据库设计硬门禁（profile=backend）

默认根为 `ruoyi-tdesign/`，按 [Java 规范](../../docs/standards/backend.md) 与 [数据库规范](../../docs/standards/database.md) 开发。原包版本以根 POM 为准，下方上游资料不决定版本。`script/sql/{mysql,postgres,oracle}/` 及 `script/sql/update/` 下相同方言目录优先按路径区分，其他 SQL 按内容判断；MySQL `sysdate()` 不等于 Oracle `SYSDATE`。含历史 ALTER 的全仓还要对新建表脚本单独运行 `--db-mode new`。

本目录是一个**离线、只读、仅依赖 Python 3.10+ 标准库**的静态门禁模块，面向 Spring Boot + MyBatis / MyBatis-Plus 风格的后端工程（尤其参考 RuoYi-Vue-Plus 的 MVC 分层、BO/VO、统一响应、Sa-Token、分页与数据库约定）。它只检查**机器可判的高置信事实**，不启动应用、不连接数据库、不执行 SQL、不做压测。

- `check.py`：门禁 CLI，`profile="backend"`。
- `test_check.py`：自包含正/反例与误报控制测试（`python -m unittest -v`）。
- `examples/minimal/`：可直接复跑的合规最小样例。
- `examples/violating/`：可直接复跑的违规对照样例。
- 本模块只负责**后端与数据库**；PC 端、小程序端、性能测试规范由其他模块负责。
- 已集成到通用仓 `profiles/backend/`；统一入口 `tools/fence_profiles.py` 与 manifest（含可选 `profile_roots`）见 [`docs/08-profile-entry.md`](../../docs/08-profile-entry.md)。
- **正式接口验收**：选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时，必须同时选择并通过 `api_latency`（API-3S 后端接口性能硬门）与 `delivery`（O01–O10 交付输出清单）；本模块的静态检查不能替代接口测试、性能验收或业务验收。预检时 `backend` 仍可独立执行代码静态预检，但统一入口会明确警告“非接口验收”且 `acceptance_satisfied=false`。

## 1. 快速开始

```bash
# 在仓库根目录
python profiles/backend/check.py --root profiles/backend/examples/minimal --json
python profiles/backend/check.py --root profiles/backend/examples/violating --json

# 或在本目录（profiles/backend/）
python check.py --root ./examples/minimal --json
python check.py --root ./examples/violating --json
python -m unittest -v
```

### `--root` 应该指向哪里

`--root` 指向**后端工程根目录**，推荐：

- 单个后端 Maven/Gradle 模块（包含 `src/main/java`、`src/main/resources/mapper`、`script/sql` 或 `sql/`）；或
- 包含全部后端子模块的仓库根（例如多模块 Maven 工程的根目录）。

不要指向纯前端目录或整个多仓根目录。若只指向 `src/main/resources`（没有 Java 文件），`SQL-XML-004`（namespace 匹配接口）会跳过并在 `rules_skipped` 中说明；若指向单个子模块，跨模块的 Mapper 接口可能不在扫描范围内，建议指向包含 Java 与 Mapper XML 的共同根。

### 常用选项

| 选项 | 说明 |
| --- | --- |
| `--root PATH` | 必填，只读扫描根目录 |
| `--json` | stdout 只输出一个 JSON 对象（错误时也输出 JSON） |
| `--db-mode auto\|new\|legacy` | 数据库检查模式，默认 `auto` |
| `--require-tenant` | `new` 模式下要求新建表包含 `tenant_id` |
| `--exclude GLOB` | 排除相对路径 glob，可重复，例如 `--exclude 'legacy/**'`、`--exclude 'script/sql/**'` |
| `--max-file-bytes N` | 单文件大小上限，默认 2000000；超限按解析错误退出 2 |
| `--debug` | 异常时向 stderr 输出堆栈（不改变 stdout JSON） |

### 退出码与 JSON 契约

| 退出码 | `status` | 含义 |
| --- | --- | --- |
| `0` | `pass` | 实际扫描到可检查目标、至少执行了一条规则、未发现违规 |
| `1` | `fail` | 发现至少一条违规 |
| `2` | `error` | 参数/配置/解析异常（root 不存在、XML 不合法、Java 解析失败、文件不可读/超限等） |
| `3` | `not_applicable` | 空目录、未识别为后端工程、或没有可执行规则的目标（例如只有普通 POJO、只有非 MySQL DDL、legacy 模式只有历史建表且无迁移规则） |

`--json` 时 stdout **只**包含一个 JSON 对象，至少包含：

```json
{
  "profile": "backend",
  "status": "pass|fail|error|not_applicable",
  "checked": 9,
  "findings": [
    {"rule": "BE-LAYER-001", "path": "src/main/java/...", "line": 12, "message": "..."}
  ]
}
```

附加字段（便于集成与审计）：`db_mode`、`db_dialect`、`stack`、`files`、`rules_evaluated`、`rules_skipped`、`manual_checks`；错误时还有 `message`。`checked` 是实际读取并分析的文件数（Java + Mapper XML + SQL）；`findings` 只包含相对路径、行号和固定修复建议，不输出源码片段、配置值或绝对路径。

## 2. 规则表

规则 ID 全局唯一。性质列区分：

- **官方**：RuoYi-Vue-Plus 官方文档/官方仓库规则；
- **项目硬约束**：本项目要求，可能严于上游通用规则；
- **项目规范**：从实际项目样例与常见 MySQL 工程约定提炼，不是上游通用硬规定；
- **通用性能**：常见性能/安全工程规范，需结合实测。

### 2.1 后端分层与 MVC

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-LAYER-001` | Controller 直接 import/字段/方法参数/返回值依赖 `*Mapper` | 定位到 import 或字段行；改为通过 Service 接口访问数据层 | 官方分层 + 项目硬约束 |
| `BE-LAYER-002` | Controller 方法体出现 `JdbcTemplate`、`SqlSession`、`QueryWrapper`、`LambdaQueryWrapper`、`QueryBuilder`、`Wrappers` 等数据访问类型 | 定位到首次出现行；把查询/更新逻辑下沉到 Service/Mapper | 官方分层 + 项目硬约束 |
| `BE-LAYER-003` | Service 依赖 Controller（import 或字段/参数/返回值） | 定位到依赖行；保持 Controller → Service → Mapper 单向依赖 | 官方分层 |
| `BE-LAYER-004` | Mapper 接口依赖 Service/Controller | 定位到依赖行；Mapper 只做数据访问 | 官方分层 |
| `BE-LAYER-005` | `@TableName` 实体依赖 Web/Servlet/Service/Mapper | 定位到 import 或字段行；实体只表达表结构 | 官方分层 + 项目硬约束 |
| `BE-LAYER-006` | Controller 入参或返回值（含泛型参数）直接使用 `@TableName` 实体类 | 定位到方法行；改用 BO/DTO 接参、VO 返回 | 官方 BO/VO 分离 |
| `BE-LAYER-007` | Controller 类或方法声明 `@Transactional`/`@DSTransactional` | 定位到注解行；事务放到 Service 层 | 官方分层 |

### 2.2 参数校验、鉴权、响应、分页

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-VAL-001` | 写接口（POST/PUT/PATCH，非 `list/query/get/export` 等读语义方法名）的 `@RequestBody` 参数缺少 `@Valid`/`@Validated` | 定位到参数行；在参数上加 `@Validated`（可带 `AddGroup`/`EditGroup`）或 `@Valid` | 官方参数校验 |
| `BE-VAL-002` | 写接口 `@RequestBody` 的 BO/DTO 类字段没有任何 Bean Validation 约束 | 定位到参数行；在字段上添加 `@NotBlank`/`@NotNull`/`@Size` 等，并按新增/修改分组 | 官方参数校验 |
| `BE-VAL-003` | 写接口 `@RequestBody` 使用 `Map`/`Object`/`String`/`JsonNode` 等无类型入参 | 定位到参数行；定义 BO/DTO 并声明校验约束 | 官方参数校验 + 项目硬约束 |
| `BE-AUTH-001` | 检测到 Sa-Token 时，写接口（POST/PUT/PATCH/DELETE）方法及类上都没有 `@SaCheckPermission`/`@SaCheckRole`/`@SaCheckLogin`/`@SaIgnore` 等鉴权注解 | 定位到方法行；补权限注解；公开接口显式标注 `@SaIgnore` | 官方权限控制 |
| `BE-AUTH-002` | `@SaCheckPermission` 的权限码不是 `module:business:action` 三段格式（允许 `*` 通配，允许驼峰业务段） | 定位到注解行；改为三段式权限标识，并与菜单/前端按钮保持一致 | 官方权限控制 |
| `BE-RESP-001` | Controller 映射方法返回裸 `List`/`Map`/`Object`/实体/基本类型等非统一响应 | 定位到方法行；改为 `R<T>`、`TableDataInfo<T>`、`PageResult<T>`（或 `void`/`ResponseEntity`/流式响应）；`String` 与 `*Result`/`*Response` 自定义统一响应不报 | 官方统一响应 |
| `BE-PAGE-001` | 业务代码直接调用 `PageHelper.startPage(...)` | 定位到调用行；统一使用 `PageQuery`/`Page` 分页并返回 `TableDataInfo`/`PageResult`；框架自身的 `PageQuery` 实现不报 | 官方分页 + 项目规范 |

### 2.3 事务与实体

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-TX-001` | Service 的 public/protected 方法体包含至少两次写调用（`insert/updateById/deleteById/saveBatch/...`，或 `baseMapper.insert/update/delete` 等）且类/方法无 `@Transactional`/`@DSTransactional` | 定位到方法行；加 `@Transactional(rollbackFor = Exception.class)` 或 `@DSTransactional`；private 方法不报（可能被外层事务覆盖） | 官方事务 + 项目规范 |
| `BE-TX-002` | `@Transactional` 未声明 `rollbackFor`/`rollbackForClassName`，且不是 `readOnly = true` | 定位到注解行；补 `rollbackFor = Exception.class`；只读事务可写 `readOnly = true` | 官方仓库规则 + 项目规范 |
| `BE-TX-003` | `@Transactional`/`@DSTransactional` 标在 `private`、`static` 或 `final` 方法上 | 定位到注解行；改为 public 实例方法（代理才生效） | 通用 Spring 规范 |
| `BE-ENTITY-001` | `@TableName` 实体既没有 `@TableId`、也没有 `id` 字段，且带审计字段或继承 `BaseEntity`/`TenantEntity` | 定位到类行；补 `@TableId` 或 `id` 主键；纯关系表/无审计字段实体不报 | 官方实体规则 + 误报控制 |

### 2.4 SQL 位置与参数化（Java 侧）

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-SQL-001` | Java 中出现 `JdbcTemplate`/`SqlSession`；MyBatis `@Select/@Update/@Insert/@Delete` 等注解 SQL；或 Java 字符串中出现 `select ... from`、`insert into`、`update ... set`、`delete from ... where`、`truncate table`、`create/alter/drop table` | 定位到 import/字段/注解/字符串行；把 SQL 移入 Mapper XML 并使用 `#{}` 参数 | **项目硬约束**（严于官方 6.X 允许复杂 SQL 保留注解 SQL 的说明） |
| `BE-SQL-002` | MyBatis-Plus Wrapper 链上使用字符串字面量调用 `.last(...)`、`.inSql(...)`、`.notInSql(...)`、`.having(...)`、`.setSql(...)`，或 `.apply(...)`/`.exists(...)`/`.notExists(...)` 且字符串含 SQL 特征 | 定位到调用行；把 SQL 片段移入 Mapper XML，用 `#{}` 绑定参数；`Files.exists(path)`、`fn.apply("x")` 等非 SQL 调用不报 | **项目硬约束** + 通用 SQL 注入防护 |

### 2.5 Mapper XML

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `SQL-XML-001` | Mapper XML 中出现 `${...}`，且不是 MyBatis-Plus 安全片段 `ew.customSqlSegment`/`ew.sqlSegment`/`ew.getCustomSqlSegment`/`ew.sqlSelect`/`ew.sqlSet` | 定位到行；改用 `#{}` 绑定参数；动态表名/列名必须做服务端白名单校验，不能直接拼用户输入 | 通用 SQL 注入防护 + 项目硬约束 |
| `SQL-XML-002` | Mapper XML 中出现 `select *` 或 `select t.*`（`count(*)` 不报） | 定位到行；显式列出所需列，减少 IO 并避免表结构变更影响 | 通用性能规范 |
| `SQL-XML-003` | `<update>`/`<delete>` 语句没有 `WHERE` 关键字或 `<where>` 子标签（`statementType="CALLABLE"` 或 `call ...` 存储过程调用不报） | 定位到语句行；补 WHERE 条件，禁止全表更新/删除 | 通用数据安全规范 |
| `SQL-XML-004` | Mapper XML 根元素不是 `<mapper>`、缺少 `namespace`、namespace 未匹配到 Java 接口，或匹配到的不是 interface | 定位到根元素行；填写对应 Mapper 接口全限定名；只扫资源目录（无 Java）时跳过 | 官方 Mapper 约定 |

### 2.6 数据库 DDL（MySQL，新设计）

> `--db-mode new` 对所有 MySQL `CREATE TABLE` 生效；`auto` 遇历史 `ALTER TABLE` 会推断 `db_mode=legacy`，但仍检查 `script/sql/update/mysql/` 增量目录内的新建表，避免历史脚本掩盖新增违规。显式 `--db-mode legacy` 跳过表结构设计规则，仍查迁移安全。非 MySQL 方言文件跳过并在 `rules_skipped["DB-DIALECT"]` 说明。

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `DB-DDL-001` | 新建表没有 `PRIMARY KEY`（列级或表级） | 定位到建表行；补主键，推荐 `bigint` 雪花主键 | 官方数据库设计 + 项目规范 |
| `DB-DDL-002` | 新建表缺少 `create_dept`、`create_by`、`create_time`、`update_by`、`update_time` | 定位到建表行；按 `BaseEntity` 约定补审计字段；纯关系表可排除或走 legacy | 官方数据库设计 |
| `DB-DDL-003` | 新建表缺少表级 `COMMENT` | 定位到建表行；补表用途注释 | 项目规范（常见 MySQL 约定） |
| `DB-DDL-004` | 新建表存在列缺少 `COMMENT` | 定位到建表行；为缺失列补注释（消息列出列名） | 项目规范（常见 MySQL 约定） |
| `DB-DDL-005` | 金额/费用类列（`*_amount`、`*_price`、`*_fee`、`*_balance`、`*_cost`、`*_salary`、`*_refund`、`*_pay`、`*_payment`、`*_discount`、`*_commission`、`*_deposit` 等）使用 `float`/`double`，或 `decimal`/`numeric` 的 scale < 2 | 定位到列行；改为 `decimal(p,2)` 及以上；`payment_type`、`refund_num` 等非金额列不报 | 通用精度规范 + 项目规范 |
| `DB-DDL-006` | 新建表列类型为 `timestamp` | 定位到列行；改用 `datetime`（避免时区转换与 2038 上限），时区在连接/应用层统一 | 项目规范（MySQL 方言） |
| `DB-DDL-007` | 新建表显式指定非 `utf8mb4` 字符集或非 `InnoDB` 引擎 | 定位到建表行；改为 `utf8mb4` + `InnoDB`；未显式指定时不报 | 项目规范（MySQL 方言） |
| `DB-DDL-008` | 单列主键类型为 `int`/`mediumint`/`smallint`/`tinyint` | 定位到主键列行；改为 `bigint`；`varchar` 业务主键与复合主键不报 | 官方雪花 ID + 项目规范 |
| `DB-DDL-009` | 存在 `del_flag` 列但无默认值，或默认值不是 `0`/`'0'`/`b'0'` | 定位到列行；设置 `default '0'` | 官方数据库设计 |
| `DB-DDL-010` | `CREATE TABLE ... AS SELECT` / `CREATE TABLE ... SELECT` | 定位到建表行；显式定义主键、字段、注释与索引；`CREATE TABLE ... LIKE` 不报 | 通用数据库设计 |
| `DB-DDL-011` | 启用 `--require-tenant` 时，新建表缺少 `tenant_id` | 定位到建表行；补 `tenant_id` 或关闭该选项 | 项目可选约束 |
| `DB-DDL-012` | 主键/索引/唯一键/外键引用了表中不存在的列 | 定位到约束行；修正列名或补列；函数索引表达式不报 | 通用结构完整性 |
| `DB-DDL-013` | 新建表存在重复列名（大小写不敏感） | 定位到建表行；删除重复列 | 通用结构完整性 |

### 2.7 迁移与兼容（MySQL）

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `DB-MIG-001` | `ALTER TABLE ... ADD [COLUMN] ... NOT NULL` 没有 `DEFAULT`（且不是 `AUTO_INCREMENT`） | 定位到 action 行；先加可空列并回填，再改 NOT NULL，或提供 DEFAULT | 通用迁移安全 |
| `DB-MIG-002` | `TRUNCATE TABLE`；无 `WHERE` 的 `DELETE FROM`；无 `WHERE` 的 `UPDATE` | 定位到语句行；改为带 WHERE 的分批清理/更新，并保留审计与回滚方案 | 通用数据安全 |
| `DB-MIG-003` | `DROP TABLE`/`DROP DATABASE`/`DROP SCHEMA`；`ALTER TABLE ... DROP COLUMN`（`DROP INDEX/KEY/PRIMARY KEY/FOREIGN KEY/CONSTRAINT/PARTITION/CHECK` 不报） | 定位到语句/action 行；确认归档、兼容窗口与回滚方案；历史初始化脚本可用 `--exclude` 排除 | 通用迁移安全 |
| `DB-SQL-001` | `CREATE TABLE` 语句括号不配对，无法静态解析 | 定位到语句行；先修正 SQL 语法 | 解析保护 |

### 2.8 人工/实测项（不伪装成静态覆盖）

| ID | 人工/实测项 |
| --- | --- |
| `MANUAL-01` | Controller/Service 业务边界、跨 Service 事务、消息/缓存一致性、幂等与重试语义 |
| `MANUAL-02` | 权限码与菜单/前端按钮一致性、数据权限（`@DataPermission`）覆盖、读接口鉴权 |
| `MANUAL-03` | SQL 索引命中、`EXPLAIN`、慢查询、N+1、深分页、`LIKE` 前导模糊、函数/JSON 条件导致索引失效 |
| `MANUAL-04` | 数据库时区（连接 `serverTimezone`/应用时区）、排序规则、历史表兼容、迁移回滚与数据归档 |
| `MANUAL-05` | 性能基准、并发、容量、回归阈值按独立性能测试规范实测；本模块不做压测 |

## 3. 依据与性质区分

### 3.1 官方 RuoYi-Vue-Plus 文档/仓库

- 官方文档入口：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/home>（文档源码：<https://github.com/dromara/plus-doc>）
- 数据库表设计：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/database>
  - 必备审计字段 `create_dept`/`create_by`/`create_time`/`update_by`/`update_time`；可选 `tenant_id`/`del_flag`（建议默认 `0`）/`version`；纯关系表/中间表可按需裁剪。
- MP/MPJ 封装：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/mybatis_plus>
  - Mapper 继承 `BaseMapperPlus<Entity, Vo>`；`PageQuery`/`PageResult`；复杂 SQL 可保留 XML 或注解 SQL。
  - **注意**：官方 6.X 文档明确“复杂 SQL、数据库特有语法、批量更新语句仍可保留 XML 或注解 SQL”。本模块的 `BE-SQL-001`/`BE-SQL-002`（SQL 只写 Mapper XML、禁止 Java 内联 SQL/Wrapper 片段）是**项目硬约束**，不是官方通用硬规定。
- 参数校验：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/param_check>
  - `@Validated`、`AddGroup`/`EditGroup`/`QueryGroup`、`@NotBlank`/`@Size` 等。
- 权限控制：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/permissions_control>
  - `@SaCheckPermission` 可标在方法/类；权限标识 `module:business:action`；前端 `v-hasPermi` 只控制显隐，真正安全控制以后端为准。
- 分页：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/page>
  - `PageQuery`、`TableDataInfo.build`；自定义 SQL 分页对象作为 Mapper 方法第一个参数。
- 事务：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/explain/transaction>
  - 多数据源使用 `@DSTransactional`；异常触发全局回滚。
- 多表查询：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/explain/about_join>
  - 建议单表优先，多表 Join 注意性能与结果集膨胀。
- 主键：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/explain/key>
  - 默认雪花 ID；`Long` 前端精度由序列化处理。
- 官方 6.X 仓库后端规则（公开）：
  - <https://github.com/dromara/RuoYi-Vue-Plus/blob/6.X/.claude/agents/backend-crud.md>
  - <https://github.com/dromara/RuoYi-Vue-Plus/blob/6.X/.claude/agents/backend-engineering.md>
  - 涵盖 entity `@TableName`/`@TableId`、Mapper `BaseMapperPlus`、BO/VO `@AutoMapper`、Controller `R`/`TableDataInfo`、`@SaCheckPermission`/`@Log`/`@RepeatSubmit`、权限标识格式等。

### 3.2 项目规范/实际样例（非上游通用硬规定）

以下规则来自实际 RuoYi-Vue-Plus 风格项目的普遍写法与常见 MySQL 工程约定，**不是**官方文档逐条硬规定：

- 表/列必须有 `COMMENT`（`DB-DDL-003`/`DB-DDL-004`）；
- 金额列使用 `decimal(p,2)` 及以上、禁止 `float`/`double`（`DB-DDL-005`）；
- 时间列使用 `datetime` 而非 `timestamp`（`DB-DDL-006`，MySQL 方言）；
- 显式 `utf8mb4` + `InnoDB`（`DB-DDL-007`，MySQL 方言）；
- 主键 `bigint`（`DB-DDL-008`，与雪花 ID 配套）；
- `SELECT *` 禁止（`SQL-XML-002`）、`PageHelper.startPage` 禁止（`BE-PAGE-001`）、`@Transactional` 显式 `rollbackFor`（`BE-TX-002`）；
- 迁移中禁止无条件 `TRUNCATE`/`DELETE`/`UPDATE` 与直接 `DROP`（`DB-MIG-002`/`DB-MIG-003`）。

### 3.3 性能规范

- 静态可判：`SELECT *`、`${}` 拼接、Java 内联 SQL/Wrapper 片段、`PageHelper` 线程上下文分页；
- 需实测/人工：索引命中与 `EXPLAIN`、慢查询、N+1、深分页、`LIKE '%x%'`、函数/JSON 条件、连接池与批量写入、缓存一致性；
- 性能测试规范（基准、并发、容量、回归阈值、压测环境与数据隔离）由独立性能测试规范负责，本模块不执行压测。
- 后端接口性能硬门 API-3S 由 `profiles/api_latency/` 负责（适用性能方案优先、3s 兜底、逐接口人类授权、逐接口中文报告）；选择 `backend` 且正式验收（`require_acceptance=true` 或 `--require-acceptance`）时必须同时选择并通过 `api_latency` 与 `delivery`，静态检查不能替代接口验收。

## 4. 误报控制与反例

实现中已处理以下常见反例（`test_check.py` 有对应断言）：

- Java 注释、字符串、文本块不会触发注解/关键字规则；XML 注释中的 `${...}`/`select *` 不触发；SQL 注释与字符串中的 `DROP`/`TRUNCATE`/分号不触发。
- `${ew.customSqlSegment}`、`${ew.sqlSegment}`、`${ew.getCustomSqlSegment}`、`${ew.sqlSelect}`、`${ew.sqlSet}` 允许；其他 `${...}` 报。
- `select count(*)` 不报 `SQL-XML-002`；`select *`/`select t.*` 报。
- `<update statementType="CALLABLE">call ...</update>` 不报 `SQL-XML-003`；`<where>` 子标签或 `WHERE` 文本均视为有 WHERE。
- OkHttp 等非 MyBatis 的 `@Delete(value="/dossier", ...)` 不报 `BE-SQL-001`；只有 MyBatis 注解 SQL 或 SQL 字符串才报。
- `Files.exists(path)`、`fn.apply("x")` 不报 `BE-SQL-002`；只有 Wrapper 上的字符串 SQL 片段才报。
- `@Transactional(readOnly = true)` 不要求 `rollbackFor`；`@DSTransactional` 不要求 `rollbackFor`；private 方法不报 `BE-TX-001`。
- `@SaIgnore` 或类级 `@SaCheckPermission` 视为已鉴权；权限码允许驼峰业务段（如 `main:exhibitionActivityInfo:list`），只拒绝非三段格式。
- `POST /list`、`POST /export` 等读语义方法名不要求 `@Validated`/BO 约束（仍要求鉴权）。
- 返回 `String`（如欢迎页）、`MallResult`/`*Result`/`*Response` 等自定义统一响应不报 `BE-RESP-001`；裸 `List`/`Map`/实体报。
- 实体有 `id` 字段（MP 默认主键约定）或纯关系表（无审计字段、无 `id`）不报 `BE-ENTITY-001`。
- 框架自身 `PageQuery` 内部使用 `PageHelper.startPage` 不报 `BE-PAGE-001`。
- 非 MySQL 方言 SQL 文件跳过 DDL 规则并在 `rules_skipped["DB-DIALECT"]` 说明；`SELECT ... FROM DUAL` 不会被误判为 Oracle。
- `legacy` 模式跳过 `DB-DDL-*` 设计规则，不要求修改历史表；`--db-mode new` 可单独检查新迁移/新表。
- `--exclude` 可排除历史脚本/生成目录；`src/test`、`target`、`build`、`node_modules`、`.git` 等默认跳过；符号链接不跟随。

## 5. 限制与不适用条件

1. **只做静态检查**：不启动 Spring 应用、不连接数据库、不执行 SQL、不运行压测；不能证明运行时行为、事务实际回滚、索引实际命中或性能达标。
2. **Java 解析是轻量词法/结构解析**，不是完整编译器；覆盖常见 Spring/MyBatis-Plus/RuoYi 写法（注解、泛型、多行签名、Lombok、record 等）。遇到无法配对的语法会以退出码 2 报错，不会静默跳过。
3. **DDL 规则仅针对 MySQL 方言**；Oracle/PostgreSQL/SQL Server 文件会跳过 DDL 规则（`db_dialect` 为 `other`/`mixed`，`rules_skipped` 有说明）。非 MySQL 项目请使用对应方言工具或人工评审。
4. **legacy 模式**只跳过历史表结构设计规则，仍检查迁移安全规则（`DB-MIG-*`）；历史初始化脚本中的 `DROP TABLE` 可能产生大量提示，可用 `--exclude` 排除历史目录。遗留库中新建的表请用 `--db-mode new` 或把新迁移放到单独目录扫描。
5. **`DB-DDL-002` 审计字段**按官方文档要求；纯关系表/中间表官方允许裁剪，可用 `--exclude` 或 `legacy` 模式处理。`DB-DDL-003/004` 注释要求是项目规范，不是官方硬规定。
6. **`BE-AUTH-001` 只检查写接口**；读接口鉴权、数据权限、自定义鉴权框架（非 Sa-Token）不在静态规则内，见 `MANUAL-02`。公开接口请显式标注 `@SaIgnore`，或排除对应包。
7. **`BE-TX-001` 是启发式**：统计 public/protected 方法体内的写调用次数；跨 Service 调用、消息/缓存一致性、编程式事务需人工确认。
8. **`BE-SQL-002` 只识别字符串字面量**；通过 Helper 方法生成 SQL 片段（如 `DataBaseHelper.findInSet(...)`）不会被该规则捕获，需人工评审。
9. **`SQL-XML-004`** 需要扫描根内同时包含 Java 接口与 Mapper XML；只扫资源目录时跳过 namespace 校验。
10. **不读取敏感配置**：只读取 `.java`、Mapper `.xml`、`.sql`，以及根目录 `pom.xml`/`build.gradle` 的依赖提示；不读取 `application.yml`/`.env`/凭据文件，不输出源码片段或绝对路径。
11. **不替代人工签认**：`pass` 只表示本模块覆盖的静态规则未发现违规，不代表业务正确、性能达标或可合并。

## 6. 测试与示例

```bash
cd profiles/backend
python -m unittest -v
python check.py --root ./examples/minimal --json
python check.py --root ./examples/violating --json
```

`test_check.py` 使用临时目录与原创合成夹具，不依赖本机项目、数据库或第三方包；覆盖合规通过、各类违规、注释/字符串反例、legacy/new 模式、非 MySQL 方言、`--exclude`、符号链接跳过、不执行被扫文件、输出脱敏、退出码与 JSON 契约。
