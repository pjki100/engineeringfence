# 后端 MVC / MyBatis-Plus / Mapper XML / 数据库设计硬门禁（profile=backend）

默认根为 `ruoyi-tdesign/`，按 [Java 规范](../../docs/standards/backend.md) 与 [数据库规范](../../docs/standards/database.md) 开发。原包版本以根 POM 为准，下方上游资料不决定版本。`script/sql/{mysql,postgres,oracle}/` 及 `script/sql/update/` 下相同方言目录优先按路径区分，其他 SQL 按内容判断；MySQL `sysdate()` 不等于 Oracle `SYSDATE`。含历史 `ALTER TABLE` 的全仓还要对新建表脚本单独运行 `--db-mode new`。

本目录是一个**离线、只读、仅依赖 Python 3.10+ 标准库**的静态门禁模块，面向 Spring Boot + MyBatis / MyBatis-Plus 风格的后端工程（尤其参考 RuoYi-Vue-Plus 的 MVC 分层、BO/VO、统一响应、Sa-Token、分页与数据库约定）。它只检查**机器可判的高置信事实**，不启动应用、不连接数据库、不执行 SQL、不做压测。**单表 CRUD、条件查询、分页、批量、逻辑删除使用脚手架 MyBatis-Plus 封装（`BaseMapperPlus`、`IService`/`ServiceImpl`、`Wrapper`、`PageQuery`）是合规且推荐的；复杂/自定义 SQL 与所有手写 SQL 放 Mapper XML。**

- `check.py`：门禁 CLI，`profile="backend"`。
- `test_check.py`：自包含正/反例与误报控制测试（`python -m unittest -v`，当前 62 个用例）。
- `examples/minimal/`：可直接复跑的合规最小样例（exit 0，`checked=10`；含 `BaseMapperPlus`/`ServiceImpl`/`LambdaQueryWrapper`/`PageQuery` 与自定义 XML 统计/恢复）。
- `examples/violating/`：可直接复跑的违规对照样例（exit 1，覆盖 28 条规则）。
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
| `--db-mode auto\|new\|legacy` | 数据库检查模式，默认 `auto`：`new` 检查所有 MySQL `CREATE TABLE`；`auto` 若检测到 MySQL `ALTER TABLE` 则推断为 `legacy`，但仍检查 `script/sql/update/mysql/` 增量新表；显式 `legacy` 跳过表结构设计规则，仍检查迁移安全规则 |
| `--require-tenant` | 兼容旧参数：新建业务表要求 `tenant_id`（**默认已启用**，无需再传） |
| `--allow-non-tenant` | 显式允许非租户全局表不含 `tenant_id`（例外需人工确认；默认不允许）；与 `--require-tenant` 同时使用报参数错误（exit 2） |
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
- **用户硬约束**：本项目最高优先级要求（严格 MVC、单表操作使用脚手架 MyBatis-Plus 封装、复杂/自定义与手写 SQL 放 Mapper XML、新业务表八字段含 `del_flag`），可能严于上游通用规则；
- **项目规范**：从实际项目样例与常见 MySQL 工程约定提炼，不是上游通用硬规定；
- **通用性能/安全**：常见工程规范，需结合实测。

### 2.1 后端分层与 MVC

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-LAYER-001` | Controller 直接 import/字段/方法参数/返回值依赖 `*Mapper` | 定位到 import 或字段行；改为通过 Service 接口访问数据层 | 用户硬约束 + 官方分层 |
| `BE-LAYER-002` | Controller 方法体出现 `JdbcTemplate`、`SqlSession`、`QueryWrapper`、`LambdaQueryWrapper`、`QueryBuilder`、`Wrappers` 等数据访问类型 | 定位到首次出现行；把查询/更新逻辑下沉到 Service/Mapper（Wrapper 在 ServiceImpl 或 Mapper 默认方法中使用，Controller 不直接拼条件） | 用户硬约束 + 官方分层 |
| `BE-LAYER-003` | Service 依赖 Controller（import 或字段/参数/返回值） | 定位到依赖行；保持 Controller → Service 接口 → ServiceImpl → Mapper → XML 单向依赖 | 官方分层 |
| `BE-LAYER-004` | Mapper 接口依赖 Service/Controller | 定位到依赖行；Mapper 只声明数据访问方法 | 官方分层 |
| `BE-LAYER-005` | `@TableName` 实体依赖 Web/Servlet/Service/Mapper | 定位到 import 或字段行；实体只表达表结构 | 官方分层 + 项目硬约束 |
| `BE-LAYER-006` | Controller 入参或返回值（含泛型参数）直接使用 `@TableName` 实体类 | 定位到方法行；改用 BO/DTO 接参、VO 返回 | 官方 BO/VO 分离 |
| `BE-LAYER-007` | Controller 类或方法声明 `@Transactional`/`@DSTransactional` | 定位到注解行；事务放到 Service 层 | 官方分层 |
| `BE-LAYER-008` | Controller 依赖 Service 实现类（import `*.service.impl.*`、字段/参数/返回值含 `*ServiceImpl`） | 定位到依赖行；改为注入 Service 接口（Controller → Service 接口 → ServiceImpl） | 用户硬约束 + 严格 MVC |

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
| `BE-TX-001` | Service 的 public/protected 方法体包含至少两次写调用（`insert/updateById/deleteById/save/saveBatch/insertBatch/insertUser/updateUser/...`，含 `baseMapper` 调用与 `ServiceImpl` 内无接收者的 `save/updateById/remove...`）且类/方法无 `@Transactional`/`@DSTransactional` | 定位到方法行；加 `@Transactional(rollbackFor = Exception.class)` 或 `@DSTransactional`；private 方法不报（可能被外层事务覆盖） | 官方事务 + 项目规范 |
| `BE-TX-002` | `@Transactional` 未声明 `rollbackFor`/`rollbackForClassName`，且不是 `readOnly = true` | 定位到注解行；补 `rollbackFor = Exception.class`；只读事务可写 `readOnly = true` | 官方仓库规则 + 项目规范 |
| `BE-TX-003` | `@Transactional`/`@DSTransactional` 标在 `private`、`static` 或 `final` 方法上 | 定位到注解行；改为 public 实例方法（代理才生效） | 通用 Spring 规范 |
| `BE-ENTITY-001` | `@TableName` 实体既没有 `@TableId`、也没有 `id` 字段，且带审计字段或继承 `BaseEntity`/`TenantEntity` | 定位到类行；补 `@TableId` 或 `id` 主键；纯关系表/无审计字段实体不报 | 官方实体规则 + 误报控制 |

### 2.4 SQL 边界与参数化（Java 侧）

**单表 CRUD、条件查询、分页、批量、逻辑删除直接使用脚手架 MyBatis-Plus 封装（`BaseMapperPlus`、`IService`/`ServiceImpl`、`LambdaQueryWrapper`/`Wrappers`、`PageQuery`）是合规且推荐的；复杂关联、复杂统计、特殊 SQL、自定义批量、逻辑恢复等自定义/手写 SQL 放 Mapper XML。** 禁止的是：注解 SQL/Provider、Java 字符串 SQL、原始 JDBC/SqlSession、Wrapper 原始 SQL 片段、无条件的 Wrapper 更新/删除，以及绕过 Mapper/Service 的第三方数据访问。

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `BE-SQL-001` | Java 中出现 `JdbcTemplate`/`SqlSession` 且实际调用查询/执行方法或出现 SQL 字符串（纯配置类、仅取 DataSource/元数据的基础设施不报）；MyBatis `@Select/@Update/@Insert/@Delete` 等注解 SQL 或 `@SelectProvider/@UpdateProvider/@InsertProvider/@DeleteProvider` 等 Provider；或 Java 字符串中出现 SQL（`select ... from`、`insert into`、`update ... set`、`delete from`、`replace into`、`truncate table`、`create/alter/drop table`、临时表等） | 定位到 import/字段/注解/字符串行；手写 SQL 移入 Mapper XML 并使用 `#{}` 参数；单表操作改用 `BaseMapperPlus`/`IService`/Wrapper；`@Configuration` 且无 SQL 调用的 JDBC 配置不报 | **用户硬约束** + 通用 SQL 注入防护 |
| `BE-SQL-002` | 在 MyBatis-Plus Wrapper 中拼原始 SQL 片段：`.last(...)`、`.having(...)`、`.setSql(...)`、`.inSql(column, sql)`/`.notInSql(column, sql)` 传字符串 SQL，或 `.apply(...)`/`.exists(sql)`/`.notExists(sql)` 的字符串参数含 SQL 片段（`=`、`select`、`where`、`and/or`、函数等）；普通 `.eq()/.like()/.in()/.between()/.orderBy...`、`.exists()` 无参布尔查询、`Wrappers.lambdaQuery()` 安全 | 定位到调用行；改用参数化 Wrapper 方法；复杂/自定义 SQL 移入 Mapper XML 并用 `#{}`；`Files.exists(path)`、`fn.apply("x")` 等非 Wrapper 调用不报 | **用户硬约束** + 通用 SQL 注入防护 |
| `BE-SQL-003` | 无条件 Wrapper/内置更新或删除：`delete/remove/update` 传入 `null` 或空 Wrapper（`new LambdaQueryWrapper<>()`、`new LambdaUpdateWrapper<>()`、`Wrappers.emptyWrapper()` 等），或 `lambdaUpdate()/lambdaQuery()` 链未加条件就 `.update()/.remove()/.delete()` | 定位到调用行；补业务键/租户/前置状态条件，或改用 Mapper XML 显式 WHERE；`map.remove(null)` 等非 MP 集合操作不报；`BaseMapperPlus` 批量方法、`save/updateById/removeById/removeByIds/deleteById/deleteByIds` 等带主键操作允许 | **用户硬约束** + 数据安全（防全表误删/误改） |

### 2.5 Mapper XML

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `SQL-XML-001` | Mapper XML 中出现 `${...}`，且不是 MyBatis-Plus 安全片段 `ew.customSqlSegment`/`ew.sqlSegment`/`ew.getCustomSqlSegment`/`ew.sqlSelect`/`ew.sqlSet` | 定位到行；改用 `#{}` 绑定参数；动态表名/列名/排序必须做服务端白名单映射，不能直接拼用户输入；`${ew.customSqlSegment}` 只允许来自代码构造的参数化 Wrapper | 通用 SQL 注入防护 + 项目硬约束 |
| `SQL-XML-002` | Mapper XML 中出现 `select *` 或 `select t.*`（`count(*)` 不报） | 定位到行；显式列出所需列，减少 IO 并避免表结构变更影响；原包 `TestDemoMapper.xml` 的 `SELECT *` 不作为新代码模板 | 通用性能规范 |
| `SQL-XML-003` | `<update>`/`<delete>` 语句没有 `WHERE` 关键字或 `<where>` 子标签（`statementType="CALLABLE"` 或 `call ...` 存储过程调用不报） | 定位到语句行；补 WHERE 条件（含业务键/租户/前置状态），禁止全表更新/删除 | 通用数据安全规范 |
| `SQL-XML-004` | Mapper XML 根元素不是 `<mapper>`、缺少 `namespace`、namespace 未匹配到 Java 接口，或匹配到的不是 interface | 定位到根元素行；填写对应 Mapper 接口全限定名；只扫资源目录（无 Java）时跳过 | 官方 Mapper 约定 |
| `SQL-XML-005` | Mapper XML 中出现 DDL（`CREATE/ALTER/DROP/TRUNCATE` 表、库、索引、视图、存储过程、函数、触发器、事件等） | 定位到 DDL 行；Mapper XML 只允许应用 DML，DDL 放 `script/sql` 并按数据库规范评审 | **用户硬约束** + 迁移安全 |
| `SQL-XML-006` | Mapper 接口声明的**手写/自定义**抽象方法在 XML 中没有对应语句 id（XML 未扫描到、XML 解析失败或方法未实现）；继承自 `BaseMapper`/`BaseMapperPlus` 的内置方法、`IService` 内置方法、以及 Mapper 中为 `@DataPermission` 覆盖的同名内置方法（如 `selectByIds`、`updateById`、`selectVoPage`）不要求 XML | 定位到 Mapper 接口方法行；在对应 namespace 的 XML 中补 `<select>/<insert>/<update>/<delete>`，或删除多余方法；只使用内置方法的 Mapper 可以没有 XML | **用户硬约束**（手写 SQL 在 XML，方法/语句一致；不强迫单表内置操作写 XML） |

### 2.6 数据库 DDL（MySQL，新业务表）

> `--db-mode new` 对所有 MySQL `CREATE TABLE` 生效；`auto` 若检测到 MySQL `ALTER TABLE` 会推断 `db_mode=legacy`，但仍检查 `script/sql/update/mysql/` 增量目录内的新建表；显式 `--db-mode legacy` 跳过表结构设计规则，仍查迁移安全。非 MySQL 方言文件跳过并在 `rules_skipped["DB-DIALECT"]` 说明。**新业务表统一八字段**：`id bigint NOT NULL` 主键、`tenant_id varchar(20) NOT NULL`、`create_dept/create_by/create_time/update_by/update_time`、`del_flag char(1) NOT NULL DEFAULT '0'`；`tenant_id` 默认强制，仅 `--allow-non-tenant` 可显式例外（需人工确认）。

| ID | 触发场景 | 失败定位与修复 | 性质 |
| --- | --- | --- | --- |
| `DB-DDL-001` | 新建表没有 `PRIMARY KEY`（列级或表级） | 定位到建表行；补主键，必须为 `id bigint NOT NULL` | 用户硬约束 + 官方数据库设计 |
| `DB-DDL-002` | 新建业务表缺少审计字段 `create_dept`、`create_by`、`create_time`、`update_by`、`update_time` | 定位到建表行；按八字段约定补全审计字段；`legacy` 模式/排除历史表可跳过 | 用户硬约束 + 官方数据库设计 |
| `DB-DDL-003` | 新建表缺少表级 `COMMENT` | 定位到建表行；补表用途注释 | 项目规范（常见 MySQL 约定） |
| `DB-DDL-004` | 新建表存在列缺少 `COMMENT` | 定位到建表行；为缺失列补注释（消息列出列名） | 项目规范（常见 MySQL 约定） |
| `DB-DDL-005` | 金额/费用类列（`*_amount`、`*_price`、`*_fee`、`*_balance`、`*_cost`、`*_salary`、`*_refund`、`*_pay`、`*_payment`、`*_discount`、`*_commission`、`*_deposit` 等）使用 `float`/`double`，或 `decimal`/`numeric` 的 scale < 2 | 定位到列行；改为 `decimal(p,2)` 及以上；`payment_type`、`refund_num` 等非金额列不报 | 通用精度规范 + 项目规范 |
| `DB-DDL-006` | 新建表列类型为 `timestamp` | 定位到列行；改用 `datetime`（避免时区转换与 2038 上限），时区在连接/应用层统一 | 项目规范（MySQL 方言） |
| `DB-DDL-007` | 新建表显式指定非 `utf8mb4` 字符集或非 `InnoDB` 引擎 | 定位到建表行；改为 `utf8mb4` + `InnoDB`；未显式指定时不报 | 项目规范（MySQL 方言） |
| `DB-DDL-008` | 单列主键类型为 `int`/`mediumint`/`smallint`/`tinyint` | 定位到主键列行；改为 `bigint`；`varchar` 业务主键与复合主键不报 | 用户硬约束 + 官方雪花 ID |
| `DB-DDL-009` | 新建业务表缺少 `del_flag`；或 `del_flag` 不是 `char(1)`、无默认值/默认值不是 `'0'`（允许 `0`/`'0'`/`b'0'`）、不是 `NOT NULL` | 定位到建表/列行；改为 `del_flag char(1) NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）'` | **用户硬约束** |
| `DB-DDL-010` | `CREATE TABLE ... AS SELECT` / `CREATE TABLE ... SELECT` | 定位到建表行；显式定义主键、字段、注释与索引；`CREATE TABLE ... LIKE` 不报 | 通用数据库设计 |
| `DB-DDL-011` | 默认（要求租户）：新建业务表缺少 `tenant_id`，或类型不是 `varchar(20)`、不是 `NOT NULL`；`--allow-non-tenant` 时跳过本规则并需人工确认 | 定位到建表/列行；补 `tenant_id varchar(20) NOT NULL COMMENT '租户编号'`；非租户全局表才用 `--allow-non-tenant` | **用户硬约束**（默认强制；显式例外） |
| `DB-DDL-012` | 主键/索引/唯一键/外键引用了表中不存在的列 | 定位到约束行；修正列名或补列；函数索引表达式不报 | 通用结构完整性 |
| `DB-DDL-013` | 新建表存在重复列名（大小写不敏感） | 定位到建表行；删除重复列 | 通用结构完整性 |
| `DB-DDL-014` | 新建业务表缺少通用字段 `id`；或 `id` 不是 `bigint`、不是 `NOT NULL`、带 `AUTO_INCREMENT`、主键不是 `id`（如主键用 `notice_id/read_id`） | 定位到建表/列行；改为 `id bigint NOT NULL COMMENT '...'` + `PRIMARY KEY (id)`，使用雪花 `ASSIGN_ID`，禁止自增 | **用户硬约束** |
| `DB-DDL-015` | 新建业务表审计字段类型不符：`create_dept/create_by/update_by` 应为 `bigint`；`create_time/update_time` 应为 `datetime`（允许 `timestamp` 解析兼容，但 `DB-DDL-006` 会单独禁止 `timestamp` 列） | 定位到列行；按八字段统一类型修正 | **用户硬约束** |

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
| `MANUAL-01` | Controller/Service 业务边界、跨 Service 事务、自调用失效、幂等/重试语义 |
| `MANUAL-02` | 权限码与菜单/前端按钮一致性、数据权限（`@DataPermission`）与租户拦截器实际 SQL |
| `MANUAL-03` | SQL 索引命中、`EXPLAIN`、慢查询、N+1、深分页、`LIKE` 前导模糊与排序白名单 |
| `MANUAL-04` | 数据库时区/排序规则、历史表兼容、逻辑删除/恢复与唯一键冲突、物理删除白名单、迁移回滚与数据归档方案 |
| `MANUAL-05` | 性能基准/并发/容量/回归阈值按独立性能测试规范实测，不在本静态门禁内 |
| `MANUAL-06` | 非 MySQL 方言（Oracle/PostgreSQL 等）DDL、类型与迁移等价性需对应方言人工评审与隔离库演练 |

## 3. 依据与性质区分

### 3.1 官方 RuoYi-Vue-Plus 文档/仓库（参考，不覆盖用户硬约束）

- 官方文档入口：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/home>（文档源码：<https://github.com/dromara/plus-doc>）
- 数据库表设计：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/database>
  - 上游将 `create_dept`/`create_by`/`create_time`/`update_by`/`update_time` 列为审计字段，`tenant_id`/`del_flag` 列为可选/建议；**本项目按用户硬约束把新业务表八字段全部列为必填，`tenant_id varchar(20) NOT NULL`、`del_flag char(1) NOT NULL DEFAULT '0'`，不沿用上游“可选”口径**。
- MP/MPJ 封装：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/mybatis_plus>
  - 本包真实封装为 `BaseMapperPlus<T, V>`（继承 `BaseMapper<T>`，提供 `selectVoById/selectVoList/selectVoPage` 与 `insertBatch/updateBatchById/insertOrUpdateBatch` 等）、`IService`/`ServiceImpl`、`LambdaQueryWrapper`/`Wrappers`、`PageQuery`/`TableDataInfo`、`@TableLogic`、`TenantEntity`/租户拦截器与 `InjectionMetaObjectHandler`。**新业务单表 CRUD、条件查询、分页、批量、逻辑删除直接使用这些封装；复杂/自定义 SQL 与所有手写 SQL 放 Mapper XML**；仍禁止注解/Provider SQL、Java 字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段与无条件更新/删除（`BE-SQL-001/002/003`、`SQL-XML-005/006`）。
- 参数校验：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/param_check>（`@Validated`、`AddGroup`/`EditGroup`/`QueryGroup`、`@NotBlank`/`@Size` 等）。
- 权限控制：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/permissions_control>（`@SaCheckPermission`、`module:business:action`；前端 `v-hasPermi` 只控制显隐，安全以后端为准）。
- 分页：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/basic/page>（`PageQuery`、`TableDataInfo.build`；自定义 SQL 分页对象作为 Mapper 方法第一个参数）。
- 事务：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/explain/transaction>（多数据源 `@DSTransactional`、异常触发全局回滚）。
- 主键：<https://plus-doc.dromara.org/#/ruoyi-vue-plus/framework/explain/key>（默认雪花 ID、`Long` 前端精度由序列化处理）。
- 官方 6.X 仓库后端规则（公开）：<https://github.com/dromara/RuoYi-Vue-Plus/blob/6.X/.claude/agents/backend-crud.md>、<https://github.com/dromara/RuoYi-Vue-Plus/blob/6.X/.claude/agents/backend-engineering.md>。

### 3.2 项目规范/实际样例（含用户硬约束）

- **严格 MVC**：Controller → Service 接口 → ServiceImpl → Mapper 接口 → Mapper XML/MyBatis-Plus 内置单表 SQL；`BE-LAYER-008` 禁止 Controller 依赖 `*ServiceImpl`，`BE-LAYER-002` 禁止 Controller 直接使用 Wrapper/JdbcTemplate。
- **单表操作使用脚手架 MyBatis-Plus 封装**：`BaseMapperPlus`（`selectVoById/selectVoList/selectVoPage/insertBatch/updateBatchById/insertOrUpdateBatch`）、`IService`/`ServiceImpl`（`save/saveBatch/updateById/removeById/removeByIds/getById/lambdaQuery/lambdaUpdate`）、`LambdaQueryWrapper`/`Wrappers`、`PageQuery.build()`/`TableDataInfo.build`、`@TableLogic`；不要强迫单表也手写 XML，也不要禁止框架封装。
- **手写/自定义 SQL 在 Mapper XML**：多表关联、复杂统计/聚合、特殊 SQL（upsert/CTE/窗口函数/数据库函数）、精确列/别名控制、自定义批量、逻辑恢复（显式 `del_flag='0'`）等；禁止注解/Provider SQL、Java 字符串 SQL、JDBC/SqlSession、Wrapper 原始 SQL 片段、无条件的 Wrapper 更新/删除；`SQL-XML-006` 只要求手写 Mapper 方法有 XML，继承的 `BaseMapperPlus`/`IService` 内置方法不要求 XML。
- **新业务表八字段**：`id bigint NOT NULL` 主键（雪花 `ASSIGN_ID`、禁自增）、`tenant_id varchar(20) NOT NULL`、`create_dept/create_by/create_time/update_by/update_time`、`del_flag char(1) NOT NULL DEFAULT '0'`；表/列必须有 COMMENT，金额 `decimal(p,2)+`、时间 `datetime`、`utf8mb4`+`InnoDB`。
- 逻辑删除默认 `del_flag='0'/'1'`（MyBatis-Plus 全局配置 `logicDeleteValue=1`/`logicNotDeleteValue=0`，实体 `@TableLogic`）；MP 内置 `delete/remove` 自动逻辑删除、内置查询自动过滤 `del_flag='0'`；恢复、物理删除与自定义 SQL 的过滤/前置状态显式处理；查询/写操作带 `tenant_id` 与前置状态；物理删除白名单与审计人工复核（`MANUAL-04`）。
- 表/列注释、金额精度、时间类型、字符集/引擎、`SELECT *` 禁止、`PageHelper.startPage` 禁止、`@Transactional` 显式 `rollbackFor`、迁移安全等为项目规范/通用工程约定。

### 3.3 性能规范

- 静态可判：`SELECT *`、`${}` 拼接、Java 内联 SQL/Wrapper 原始 SQL 片段、无条件更新/删除、`PageHelper` 线程上下文分页、`SQL-XML` 方法覆盖；
- 需实测/人工：索引命中与 `EXPLAIN`、慢查询、N+1、深分页、`LIKE '%x%'`、函数/JSON 条件、连接池与批量写入、缓存一致性；
- 性能测试规范（基准、并发、容量、回归阈值、压测环境与数据隔离）由独立性能测试规范负责，本模块不执行压测。
- 后端接口性能硬门 API-3S 由 `profiles/api_latency/` 负责；选择 `backend` 且正式验收时必须同时选择并通过 `api_latency` 与 `delivery`，静态检查不能替代接口验收。

## 4. 误报控制与反例

实现中已处理以下常见反例（`test_check.py` 有对应断言）：

- Java 注释、字符串、文本块不会触发注解/关键字规则；XML 注释中的 `${...}`/`select *`/DDL 不触发；SQL 注释与字符串中的 `DROP`/`TRUNCATE`/分号不触发。
- `${ew.customSqlSegment}`、`${ew.sqlSegment}`、`${ew.getCustomSqlSegment}`、`${ew.sqlSelect}`、`${ew.sqlSet}` 允许；其他 `${...}` 报。
- `select count(*)` 不报 `SQL-XML-002`；`select *`/`select t.*` 报。
- `<update statementType="CALLABLE">call ...</update>` 不报 `SQL-XML-003`；`<where>` 子标签或 `WHERE` 文本均视为有 WHERE。
- OkHttp 等非 MyBatis 的 `@Delete(value="/dossier", ...)` 不报 `BE-SQL-001`；MyBatis 注解 SQL、Provider、SQL 字符串报；`@Configuration` 且无 SQL 调用、仅取 DataSource/元数据的基础设施 JDBC 使用不报。
- `Files.exists(path)`、`fn.apply("x")`、`"delete from cache"` 等非 SQL 字符串/非 Wrapper 调用不报 `BE-SQL-002`；普通 `.eq()/.like()/.in()/.between()/.orderBy...`、`.exists()` 无参布尔查询、`Wrappers.lambdaQuery()` 不报；Wrapper 原始 SQL 片段才报。
- `BaseMapperPlus`/`IService`/`ServiceImpl` 单表 CRUD、Wrapper 条件查询、分页、批量、逻辑删除不报 `BE-SQL-003`；只有 `delete/remove/update` 传 `null`/空 Wrapper 或 `lambdaUpdate()/lambdaQuery()` 链无条件更新/删除才报；`map.remove(null)` 等非 MP 集合操作不误报；`BaseMapperPlus` 内置方法覆盖（如 `@DataPermission` 的 `selectByIds/updateById`）不要求 XML。
- 自定义手写 Mapper 方法（`selectUserStat/restoreById/insertUser/...`）没有 XML 报 `SQL-XML-006`；只继承 `BaseMapperPlus`/`IService` 内置方法的 Mapper 可以没有 XML。
- `@Transactional(readOnly = true)` 不要求 `rollbackFor`；`@DSTransactional` 不要求 `rollbackFor`；private 方法不报 `BE-TX-001`。
- `@SaIgnore` 或类级 `@SaCheckPermission` 视为已鉴权；权限码允许驼峰业务段（如 `main:exhibitionActivityInfo:list`），只拒绝非三段格式。
- `POST /list`、`POST /export` 等读语义方法名不要求 `@Validated`/BO 约束（仍要求鉴权）。
- 返回 `String`（如欢迎页）、`MallResult`/`*Result`/`*Response` 等自定义统一响应不报 `BE-RESP-001`；裸 `List`/`Map`/实体报。
- 实体有 `id` 字段或纯关系表（无审计字段、无 `id`）不报 `BE-ENTITY-001`。
- 框架自身 `PageQuery` 内部使用 `PageHelper.startPage` 不报 `BE-PAGE-001`。
- `SQL-XML-006` 只要求 Mapper 接口的手写/自定义抽象方法有 XML 语句；继承/覆盖的 `BaseMapperPlus`/`IService` 内置方法不要求 XML；XML 语句 id 与接口方法对应；未扫描到 Java 时跳过并说明。
- 非 MySQL 方言 SQL 文件跳过 DDL 规则并在 `rules_skipped["DB-DIALECT"]` 说明；`SELECT ... FROM DUAL` 不会被误判为 Oracle。
- `legacy` 模式跳过 `DB-DDL-*` 设计规则，不要求修改历史表；`--db-mode new` 可单独检查新迁移/新表；`--allow-non-tenant` 只跳过 `DB-DDL-011` 并在结果中说明例外需人工确认。
- `--exclude` 可排除历史脚本/生成目录；`src/test`、`target`、`build`、`node_modules`、`.git` 等默认跳过；符号链接不跟随。

## 5. 限制与不适用条件

1. **只做静态检查**：不启动 Spring 应用、不连接数据库、不执行 SQL、不运行压测；不能证明运行时行为、事务实际回滚、租户拦截器实际 SQL、索引实际命中或性能达标。
2. **Java 解析是轻量词法/结构解析**，不是完整编译器；覆盖常见 Spring/MyBatis-Plus/RuoYi 写法（注解、泛型、多行签名、Lombok、record 等）。遇到无法配对的语法会以退出码 2 报错，不会静默跳过。
3. **DDL 规则仅针对 MySQL 方言**；Oracle/PostgreSQL/SQL Server 文件会跳过 DDL 规则（`db_dialect` 为 `other`/`mixed`，`rules_skipped` 有说明）。非 MySQL 项目请使用对应方言工具或人工评审（`MANUAL-06`）。
4. **legacy 模式**只跳过历史表结构设计规则，仍检查迁移安全规则（`DB-MIG-*`）；历史初始化脚本中的 `DROP TABLE` 可能产生大量提示，可用 `--exclude` 排除历史目录。遗留库中新建的表请用 `--db-mode new` 或把新迁移放到 `script/sql/update/mysql/` 等增量目录扫描。
5. **`DB-DDL-002`/`DB-DDL-009`/`DB-DDL-011`/`DB-DDL-014`/`DB-DDL-015` 按用户八字段硬约束执行**；纯关系表/中间表等确实不适用八字段的，需走显式例外评审（`legacy`/`--exclude`/`--allow-non-tenant` 只处理对应范围，不能静默当通过）。
6. **`BE-AUTH-001` 只检查写接口**；读接口鉴权、数据权限、自定义鉴权框架（非 Sa-Token）不在静态规则内，见 `MANUAL-02`。公开接口请显式标注 `@SaIgnore`，或排除对应包。
7. **`BE-TX-001` 是启发式**：统计 public/protected 方法体内的写调用次数；跨 Service 调用、消息/缓存一致性、编程式事务需人工确认。
8. **`BE-SQL-002`/`BE-SQL-003` 是启发式**：`BE-SQL-002` 检查 Wrapper 链上的字符串 SQL 片段（`.inSql` 检查第二参；变量/Helper 生成的 SQL 片段需人工评审）；`BE-SQL-003` 依赖接收者类型/名称提示（`*Mapper`、`baseMapper`、`*Service`、`this/super`、无接收者 ServiceImpl 调用等）识别 `delete/remove/update` 的 `null`/空 Wrapper 与无条件 lambda 链；通过反射、Helper、第三方 DAO 或变量 Wrapper 绕过静态识别的情况需人工评审。
9. **`SQL-XML-004`/`SQL-XML-006`** 需要扫描根内同时包含 Java 接口与 Mapper XML；只扫资源目录时 namespace/方法覆盖校验跳过并说明；`SQL-XML-006` 只检查手写抽象方法，继承/覆盖的 `BaseMapperPlus`/`IService` 内置方法由框架注入 SQL，不要求 XML。
10. **不读取敏感配置**：只读取 `.java`、Mapper `.xml`、`.sql`，以及根目录 `pom.xml`/`build.gradle` 的依赖提示；不读取 `application.yml`/`.env`/凭据文件，不输出源码片段或绝对路径。
11. **不替代人工签认**：`pass` 只表示本模块覆盖的静态规则未发现违规，不代表业务正确、租户隔离生效、性能达标或可合并。

## 6. 测试与示例

```bash
cd profiles/backend
python -m unittest -v       # 62 tests OK
python check.py --root ./examples/minimal --json    # pass, checked=10
python check.py --root ./examples/violating --json  # fail, 覆盖 28 条规则
```

`test_check.py` 使用临时目录与原创合成夹具，不依赖本机项目、数据库或第三方包；覆盖合规通过（含 `BaseMapperPlus`/`IService`/`ServiceImpl`/`LambdaQueryWrapper`/`PageQuery` 单表用法与自定义 XML 统计/恢复）、各类违规、注释/字符串反例、legacy/new 模式、`--require-tenant`/`--allow-non-tenant`、非 MySQL 方言、`--exclude`、符号链接跳过、不执行被扫文件、输出脱敏、退出码与 JSON 契约。`examples/minimal` 与 `examples/all-profiles/backend` 均为严格合规样例（`BaseMapperPlus` + `ServiceImpl` + Wrapper/PageQuery 单表 CRUD/分页/逻辑删除，自定义统计与恢复在 XML；新表八字段精确类型/注释/`tenant_id varchar(20) NOT NULL`/`del_flag char(1) NOT NULL DEFAULT '0'`）。
