# 数据库设计规范 · MySQL 为主、兼容 RuoYi-TDesign

**作用范围：** 新建业务表、修改既有表结构的迁移脚本、建表/初始化脚本、数据字典、索引与数据安全评审。**工作根 `ruoyi-tdesign/`**，初始化脚本在 `script/sql/<方言>/`，版本迁移在 `script/sql/update/<方言>/`（当前含 `mysql/`、`oracle/`、`postgres/`，MySQL 迁移如 `update_1.4.0-1.4.1.sql`、`update_1.4.1-1.5.0.sql`）。

**与后端规范的分工：** [Java 后端规范](backend.md) 管应用代码：单表增删改查、条件查询、分页、批量、逻辑删除直接使用脚手架封装的 MyBatis-Plus（`BaseMapperPlus`、`IService`/`ServiceImpl`、Wrapper、`PageQuery`），复杂/自定义 SQL 与所有手写 SQL 放 Mapper XML。本文管**表结构、迁移 DDL、索引、约束与数据生命周期**；二者不能互相替代。表结构必须支撑应用层的租户隔离、逻辑删除、审计字段和查询路径，而不是让应用绕过约束。

## 0. 约束来源、优先级与兼容边界

| 层级 | 内容 | 本项目的处理 |
| --- | --- | --- |
| 用户硬约束 | 新业务表统一八字段：`id bigint NOT NULL`、`tenant_id varchar(20) NOT NULL`、`create_dept/create_by/create_time/update_by/update_time`、`del_flag char(1) NOT NULL DEFAULT '0'` | 最高优先级；八字段全部进入建表范例、实体映射、查询/写入门禁和正反例，不降为可选 |
| 仓库/项目规范 | 本文与 [Java 后端规范](backend.md)、`profiles/backend/check.py` 的 `DB-*` 规则 | 新表默认按 `--require-tenant` 检查；非租户全局表只能显式例外并人工确认 |
| 本地脚手架事实 | `ruoyi-tdesign` 1.4.1 使用 MyBatis-Plus 3.5.16、`IdType.ASSIGN_ID` 雪花 ID；`script/sql` 多方言脚本；`InjectionMetaObjectHandler` 填充审计字段与逻辑未删除值；`TenantLineInnerInterceptor` 租户拦截器；`SysNotice` 表主键是 `notice_id`，没有 `del_flag`，`tenant_id varchar(20)` 可空且带 `default '000000'`；脚手架多数表有 `del_flag char(1) default '0'`（部分 `NULL DEFAULT '0'`），`tenant_id varchar(20)` 常见 `default '000000'` | 决定方言、目录、雪花 ID、框架填充与拦截器边界；**原包旧表不符合新业务八字段的，只作存量事实，不照抄为新表模板** |
| 通用工程建议 | RuoYi-Vue-Plus 数据库设计、MyBatis-Plus 逻辑删除、在线迁移 expand/backfill/contract、OWASP 数据安全实践 | 吸收与正确性/安全/性能/可维护性相关部分；不改变用户给定字段定义，也不把上游宽松写法当作豁免 |

**新旧区别：**

- **新业务表**：必须同时具备八个通用字段，按本文第 1 节定义；`del_flag` 参与查询过滤、逻辑删除/恢复和唯一性设计。
- **存量表**：原包已有表（如 `sys_notice`、`sys_user` 等）不因本规范自动改造；新功能若依赖旧表，不能把旧表缺失 `del_flag`/`tenant_id` 可空当成新表标准，也不能在应用里靠物理删除绕过。需要给旧表补字段时走版本迁移并兼容历史数据。
- **既有数据脚本**：`script/sql/mysql/ry_vue_1.X.sql` 等初始化脚本包含历史表定义；默认静态检查不会把初始化脚本中的每个 `CREATE TABLE` 都当成新业务表（`auto` 模式主要检查 `update/mysql/` 迁移），但新增业务表应放到版本迁移中，或用 `--db-mode new` 全量核对。不得为了让门禁通过而把新表塞进历史初始化脚本逃避检查。

## 1. 新业务表统一八字段（强制）

用户给定字段定义如下；表用途不同时，`id` 的 COMMENT 按实体语义填写（例如“阅读记录标识”），其余字段名、类型、可空性、注释语义不得改写：

| 字段 | 类型与约束 | 注释（COMMENT） | 说明 |
| --- | --- | --- | --- |
| `id` | `bigint NOT NULL`，`PRIMARY KEY (id)` | 实体主键标识，如 `'阅读记录标识'` | 主键名必须是 `id`；使用雪花 ID（MyBatis-Plus `ASSIGN_ID`），**不得**加 `AUTO_INCREMENT`；Java 用 `Long` |
| `tenant_id` | `varchar(20) NOT NULL` | `'租户编号'` | 必须非空；按用户定义不依赖默认值。存量表的 `DEFAULT '000000'` 只是兼容事实，新代码必须显式赋值 |
| `create_dept` | `bigint` | `'创建部门'` | 创建部门 ID，服务端写入；可空表示系统/无部门场景 |
| `create_by` | `bigint` | `'创建者'` | 创建人 ID，服务端写入，不信任客户端 |
| `create_time` | `datetime` | `'创建时间'` | 项目统一 `datetime`，不用 `timestamp`（避免时区隐式转换与 2038 上限）；服务端写入 |
| `update_by` | `bigint` | `'更新者'` | 最近更新人 ID，服务端写入 |
| `update_time` | `datetime` | `'更新时间'` | 最近更新时间，服务端写入 |
| `del_flag` | `char(1) NOT NULL DEFAULT '0'` | `'删除标识（0存在 1删除）'` | 逻辑删除标识；默认 `'0'`，值域 `'0'` 存在 / `'1'` 已删除；不能可空 |

**补充约束：**

- 表必须有 `COMMENT`（表用途），**所有列必须有 `COMMENT`**；主键/索引/外键引用的列必须存在，不能重复列名。
- 新建表存储引擎 `InnoDB`，字符集 `utf8mb4`（排序规则随库统一）；禁止 `CREATE TABLE ... AS SELECT`（CTAS）绕过字段/注释/主键设计。
- 金额/费用类字段使用 `decimal(p,2)` 及以上精度，禁止 `float/double`；时间字段使用 `datetime`（不是 `timestamp`）。
- 主键必须为 `bigint`（避免 `int` 溢出）；不得使用 `AUTO_INCREMENT`；不得把业务编号/租户字段当主键。
- `tenant_id` 按用户给定类型固定为 `varchar(20) NOT NULL`；若为兼容历史数据需要数据库 `DEFAULT`，必须仍为 `NOT NULL` 且应用显式写入，不能依赖默认值完成租户隔离。
- 索引建议以 `(tenant_id, del_flag, ...)` 开头或至少让租户/删除过滤条件可命中；唯一索引必须考虑逻辑删除后的重复记录问题（见第 4 节）。
- 需要排序/检索的业务字段（如 `notice_id`、`user_id`、`read_time`）按真实查询建组合索引，不堆无依据索引。

### 1.1 建表正例（MySQL 版本迁移）

文件：`ruoyi-tdesign/script/sql/update/mysql/update_1.5.0-1.6.0.sql`（示例名按实际版本号调整）

```sql
-- 公告阅读记录（示例）
CREATE TABLE IF NOT EXISTS `biz_notice_read` (
    `id` bigint NOT NULL COMMENT '阅读记录标识',
    `tenant_id` varchar(20) NOT NULL COMMENT '租户编号',
    `notice_id` bigint NOT NULL COMMENT '公告ID',
    `user_id` bigint NOT NULL COMMENT '阅读用户ID',
    `read_time` datetime NOT NULL COMMENT '阅读时间',
    `create_dept` bigint DEFAULT NULL COMMENT '创建部门',
    `create_by` bigint DEFAULT NULL COMMENT '创建者',
    `create_time` datetime DEFAULT NULL COMMENT '创建时间',
    `update_by` bigint DEFAULT NULL COMMENT '更新者',
    `update_time` datetime DEFAULT NULL COMMENT '更新时间',
    `del_flag` char(1) NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）',
    PRIMARY KEY (`id`),
    KEY `idx_notice_read_tenant_user_time` (`tenant_id`, `del_flag`, `user_id`, `read_time`),
    KEY `idx_notice_read_tenant_notice` (`tenant_id`, `del_flag`, `notice_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='公告阅读记录表';
```

对应实体映射（字段名与表列一一对应；`tenantId` 由 `TenantEntity` 继承；审计字段加填充注解；`delFlag` 加 `@TableLogic`）：

```java
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("biz_notice_read")
public class NoticeRead extends TenantEntity {

    @TableId(value = "id", type = IdType.ASSIGN_ID)
    private Long id;

    private Long noticeId;

    private Long userId;

    private Date readTime;

    @TableField(fill = FieldFill.INSERT)
    private Long createDept;

    @TableField(fill = FieldFill.INSERT)
    private Long createBy;

    @TableField(fill = FieldFill.INSERT)
    private Date createTime;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private Long updateBy;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private Date updateTime;

    /** 删除标识（0存在 1删除）；内置查询/删除自动处理，自定义 XML 必须显式过滤/赋值 */
    @TableLogic
    private String delFlag;
}
```

> **实体与框架边界：**
> - `@TableId(type = IdType.ASSIGN_ID)` 与脚手架 `MybatisPlusConfig` 的雪花生成器配合，`BaseMapperPlus.insert`、`IService.save` 等**内置单表插入**会自动生成 `id`；`BaseMapperPlus.insertBatch`、`IService.saveBatch` 同样走框架批量能力。只有**自定义 XML `insert`** 才需要 Service 显式设置 `id`（如注入 `IdentifierGenerator` 调用 `nextId(entity)` 或项目统一雪花生成器），不能改用 `AUTO_INCREMENT`。
> - `InjectionMetaObjectHandler` 会为带 `@TableField(fill=...)` 的字段在内置 `insert/updateById` 时填充审计字段，并在插入时补逻辑未删除值；自定义 XML 需显式写审计字段/`del_flag`，或经真实项目测试确认 MetaObjectHandler 对实体参数生效后再依赖，不猜测。
> - `@TableLogic` + `common-mybatis.yml`（`logicDeleteValue: 1`、`logicNotDeleteValue: 0`）让内置 `deleteById/deleteByIds/removeById/removeByIds` 自动逻辑删除，内置 `select*/updateById` 自动带 `del_flag='0'` 条件；**这不能替代自定义 XML 中的 `del_flag='0'` 过滤**，恢复/回收站/统计等自定义 SQL 必须显式处理删除状态。
> - 单表 CRUD、条件查询、分页、批量、逻辑删除使用脚手架 MyBatis-Plus 封装；复杂关联、复杂统计、恢复/物理删除白名单等手写 SQL 放 Mapper XML。不要把“手写 SQL 入 XML”误解为禁止框架封装的单表能力。

### 1.2 建表反例（评审/门禁直接拦截）

```sql
-- 反例 1：主键用 read_id + AUTO_INCREMENT，缺 tenant_id/del_flag/审计字段
CREATE TABLE `biz_notice_read` (
    `read_id` int NOT NULL AUTO_INCREMENT COMMENT '阅读记录标识',
    `notice_id` bigint NOT NULL COMMENT '公告ID',
    PRIMARY KEY (`read_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='公告阅读记录表';

-- 反例 2：tenant_id 可空/带默认值但允许 NULL，del_flag 可空或无默认值
`tenant_id` varchar(20) DEFAULT '000000' COMMENT '租户编号',
`del_flag` char(1) DEFAULT NULL COMMENT '删除标识',

-- 反例 3：时间用 timestamp、金额用 double、缺列注释
`create_time` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
`amount` double DEFAULT NULL,
`remark` varchar(200),

-- 反例 4：CTAS 绕过设计
CREATE TABLE `biz_notice_read_copy` AS SELECT * FROM `biz_notice_read`;
```

对应门禁规则：缺主键 → `DB-DDL-001`；缺审计字段 → `DB-DDL-002`；审计字段类型不符 → `DB-DDL-015`；缺 `del_flag`/类型非 `char(1)`/无默认 `'0'`/可空 → `DB-DDL-009`；缺 `tenant_id` 或类型非 `varchar(20) NOT NULL` → `DB-DDL-011`；缺表/列注释 → `DB-DDL-003/004`；`timestamp` → `DB-DDL-006`；金额浮点/精度不足 → `DB-DDL-005`；非 utf8mb4/InnoDB → `DB-DDL-007`；int 主键 → `DB-DDL-008`；重复列 → `DB-DDL-013`；CTAS → `DB-DDL-010`；索引引用不存在列 → `DB-DDL-012`；缺 `id`/主键不是 `id`/`id` 非 `bigint NOT NULL`/`AUTO_INCREMENT` → `DB-DDL-014`。

## 2. 数据建模、命名、索引与字段设计

- **建模先于建表**：先明确实体/关系、唯一性、状态机、生命周期（创建/更新/删除/恢复/归档）和查询路径，再落表；能由数据库约束保证的唯一性/非空/默认值不留给应用“自觉”。适度反范式（冗余展示字段）必须有同步/校验策略，不能产生双写不一致。
- **表名**：业务表使用小写下划线、模块前缀清晰（如 `biz_`/模块名），避免无意义前缀；表名与 COMMENT 表达业务含义。存量 `sys_*` 表保持原名，不因规范重命名。
- **列名**：小写下划线；布尔/状态用明确后缀（`status`、`type`、`flag`）；通用字段固定八字段名；业务外键用 `<实体>_id`；不要用 MySQL 保留字/拼音缩写/无注释列。
- **主键**：`id bigint NOT NULL`，雪花 ID；禁止 `AUTO_INCREMENT`、联合主键、用业务键作主键；业务唯一性用唯一索引/业务校验表达。
- **外键与关联**：脚手架存量表普遍不建物理外键，以逻辑外键 + 应用/迁移校验维护引用完整性；不因逻辑删除自动物理删除子表，不建 `ON DELETE CASCADE` 物理级联。若项目确需物理外键，必须在技术方案中说明锁/迁移/删除顺序影响并人工确认。
- **状态/枚举**：状态/类型用短 `char`/`varchar`/`tinyint` 并在 COMMENT 写明值域（如 `'0存在 1删除'`）；编码在数据库 COMMENT、Java 常量/枚举、前端字典保持同一真相源，禁止在应用里散落魔法值。
- **金额/数量/时间**：金额 `decimal(p,2)+`；时间 `datetime`（连接/应用统一时区）；数量按业务上限选 `int/bigint/decimal`；布尔语义用清晰字段名与注释，不用含糊缩写。
- **大字段/敏感字段**：长文本用 `text`/`varchar` 按真实上限选择；敏感数据（证件、联系方式、财务、健康等个人敏感信息）不新增明文列；确需存储按项目脱敏/加密/权限/保留期方案评审，不在示例、注释、迁移脚本或日志写真实数据。
- **索引设计（查询驱动）**：
  - 按真实 `WHERE/ORDER BY/JOIN` 路径设计组合索引：等值过滤列（`tenant_id`、`del_flag`、业务键）在前，范围/排序列在后；避免在低选择性列（如单独 `del_flag`）建索引。
  - 考虑覆盖索引减少回表、前缀索引控制长字符串索引长度、避免重复/冗余索引（如已有 `(tenant_id, notice_id)` 通常不需要单独的 `(tenant_id)`）；每个索引都有写入放大与存储成本。
  - 唯一索引考虑租户与逻辑删除：`uk_(tenant_id, business_key)` 与“删除后重建”冲突时，必须明确业务策略（见第 4 节），不能盲目把 `del_flag` 加进唯一索引导致二次删除冲突。
  - 用 `EXPLAIN`/慢查询/真实数据量验证索引命中，不凭“字段多就加索引”；大表变更索引需评估锁表时间与在线变更方案。

**反例：** `KEY idx_del_flag (del_flag)` 低选择性索引；`KEY idx_time (create_time)` 却查询总带 `tenant_id`；对 `varchar(255)` 全列建索引不评估长度；页面可传任意排序列导致索引失效/注入风险（排序白名单在应用层实现，见 [后端规范](backend.md)）。

## 3. 迁移脚本与 DDL 生命周期

1. **所有结构变更必须有版本迁移**：放在 `script/sql/update/<方言>/`，文件名体现版本区间（如 `update_1.5.0-1.6.0.sql`），不要只改历史初始化脚本或直接手工改生产库；MySQL 迁移是门禁默认检查对象，Oracle/PostgreSQL 需提供等价脚本并人工评审。
2. **迁移必须可评审、可回滚**：说明变更目的、影响表/数据量、锁表风险、备份/回滚脚本或回滚步骤、数据回填校验 SQL；生产执行需审批与备份，禁止未授权脚本/工具自动执行。
3. **新增列兼容历史数据**：`ALTER TABLE ... ADD COLUMN ... NOT NULL` 必须带 `DEFAULT`，或按 expand → backfill → contract 分步：先加可空列 → 分批回填并校验 → 再改 `NOT NULL`（`DB-MIG-001` 会拦截“新增 NOT NULL 且无 DEFAULT/AUTO_INCREMENT”的写法）。回填脚本必须可重入/分批，带 WHERE 与进度校验。
4. **禁止直接破坏性变更**：迁移中禁止直接 `DROP COLUMN`（`DB-MIG-003`，需先确认数据归档、兼容窗口与回滚方案并走例外评审）、禁止直接 `DROP TABLE/DATABASE/SCHEMA`、禁止无条件 `TRUNCATE`、禁止无 `WHERE` 的 `UPDATE/DELETE`（`DB-MIG-002`）。旧列下线按 expand/contract 先停用读写、保留兼容窗口，再在后续版本移除。
5. **迁移中的 DML**：批量修正/回填必须带 `WHERE`、可分批、可回滚/可重跑；不得在迁移脚本里写业务应用 SQL，更不得在 Mapper XML 里写 DDL。
6. **多方言兼容**：MySQL 使用 `bigint`/`varchar(20)`/`datetime`/`char(1)`；Oracle/PostgreSQL 需映射等价类型与约束（如 `number(19)`/`timestamptz` 或项目约定类型、`char(1)` 约束、默认值/非空约束、注释语法），并验证租户/逻辑删除查询与唯一索引行为一致；非 MySQL 方言的等价性目前不在静态门禁自动覆盖范围，需人工评审与隔离库演练。
7. **存量表补八字段的兼容顺序**：先评估已有数据量与租户分布 → 新增列按可空/默认值策略扩展 → 回填 `tenant_id`、`del_flag`、审计字段 → 校验无空值/非法值 → 收紧 `NOT NULL`/默认值 → 再切换应用查询过滤与逻辑删除；旧代码在兼容窗口内仍需可运行。禁止直接 `ALTER` 成 `NOT NULL` 导致存量数据/在线变更失败。

**正例：expand → backfill → contract（存量表补 `tenant_id`/`del_flag`）**

```sql
-- 1) expand：先加可空列，不阻塞存量写入
ALTER TABLE `biz_notice_read`
    ADD COLUMN `tenant_id` varchar(20) NULL COMMENT '租户编号',
    ADD COLUMN `del_flag` char(1) NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）';

-- 2) backfill：分批回填并校验（示例按主键分批，脚本可重入）
UPDATE `biz_notice_read`
SET `tenant_id` = '000000'
WHERE `tenant_id` IS NULL AND `id` BETWEEN 1 AND 100000;

-- 校验：必须为 0 行后才进入 contract
SELECT COUNT(*) AS missing_tenant FROM `biz_notice_read` WHERE `tenant_id` IS NULL;

-- 3) contract：确认无空值后再收紧非空（需评估锁表/在线 DDL）
ALTER TABLE `biz_notice_read` MODIFY COLUMN `tenant_id` varchar(20) NOT NULL COMMENT '租户编号';
```

> 迁移脚本中的真实租户值/分批范围必须按项目数据确定，不能照抄示例；每步执行后记录校验 SQL 结果与影响行数，回滚脚本/备份先于生产执行准备。

## 4. 逻辑删除、恢复与删除规则

**默认逻辑删除，不物理删除业务数据。** 单表删除直接用脚手架 MyBatis-Plus 封装（`removeById/removeByIds`、`deleteById/deleteByIds`），复杂/恢复/物理删除白名单用 Mapper XML 显式 SQL。

**内置逻辑删除（单表，推荐）：**

```java
// ServiceImpl<NoticeReadMapper, NoticeRead>
@Transactional(rollbackFor = Exception.class)
public void deleteByIds(List<Long> ids) {
    if (ids == null || ids.isEmpty()) {
        throw new ServiceException("删除ID不能为空");
    }
    if (!removeByIds(ids)) {
        throw new ServiceException("删除失败或记录已删除");
    }
}
```

> `@TableLogic` 使 `removeByIds` 生成逻辑删除并自动带租户/删除状态条件；内置查询 `selectVoPage/selectVoById/selectVoList` 自动过滤 `del_flag='0'`。但**恢复、回收站、统计、自定义关联查询**等手写 SQL 不会自动按业务语义处理，必须显式写 `del_flag` 与 `tenant_id`。

**恢复/回收站等手写 SQL（Mapper XML）：**

```xml
<!-- 恢复：只恢复已删除记录，更新审计字段，返回受影响行数 -->
<update id="restoreById">
    update biz_notice_read
    set del_flag = '0', update_by = #{updateBy}, update_time = #{updateTime}
    where id = #{id}
      and tenant_id = #{tenantId}
      and del_flag = '1'
</update>

<!-- 回收站查询：显式独立方法/接口，单独授权，不污染默认列表 -->
<select id="selectDeletedPage" resultType="org.dromara.system.domain.vo.NoticeReadVo">
    select id, tenant_id, notice_id, user_id, read_time,
           create_dept, create_by, create_time, update_by, update_time, del_flag
    from biz_notice_read
    where tenant_id = #{tenantId}
      and del_flag = '1'
    order by update_time desc
</select>
```

**强制规则：**

- **查询过滤**：所有业务查询（列表、详情、分页、统计、导出、关联子查询）默认过滤 `del_flag = '0'` 与租户范围。使用内置 MyBatis-Plus 查询/删除时由 `@TableLogic`/租户拦截器自动处理；使用自定义 XML 时必须显式处理，或经真实 SQL 日志验证拦截器只注入一次、不重复不遗漏。管理端回收站/审计查询读取已删除数据必须是显式独立方法/接口并单独授权，默认接口不得返回已删除记录。
- **写操作前置状态**：内置 `updateById` 默认带 `del_flag='0'`（匹配不到已删除行）；自定义 XML 更新/删除/恢复必须在 `WHERE` 中带业务主键、`tenant_id` 和前置 `del_flag` 状态；`false`/`rows == 0` 时 Service 区分“不存在/无权/状态已变化”，不得当成功返回。
- **更新不改变删除状态**：普通更新（内置 `updateById`/Wrapper 或自定义 XML）不得顺手改 `del_flag`；删除走内置逻辑删除，恢复走独立 XML 语句；`SET` 不得包含 `del_flag` 通用字段。
- **审计字段**：删除/恢复必须更新 `update_by`、`update_time`；创建时补齐 `create_dept/create_by/create_time`，更新时补齐 `update_by/update_time`。内置 `save/updateById` 由 `InjectionMetaObjectHandler` 填充；自定义 XML 显式写入或经测试确认 MetaObjectHandler 生效，不依赖猜测。
- **无条件写操作禁止**：`delete(null)`、空 Wrapper 删除/更新、无 WHERE 的 XML 更新/删除一律禁止（`BE-SQL-003`、`SQL-XML-003`）；清理/清空接口必须有权限、白名单、备份与审计。
- **物理删除例外**：仅允许归档/清理/合规任务在明确保留期、审批、备份、可审计的前提下执行，使用带 `WHERE` 的专用 SQL/脚本，记录删除范围与数量；业务删除接口、级联删除、`DELETE FROM` 无 WHERE 一律禁止；`SQL-XML-003` 会拦截无 WHERE 的删除/更新，但“是否应物理删除”仍需人工评审。
- **唯一索引与逻辑删除**：若业务唯一键（如 `(tenant_id, notice_id, user_id)`）需要支持“删除后可重新创建”，不能只把 `del_flag` 放进唯一索引——`del_flag='1'` 的重复删除/多次创建会冲突。可选方案：先恢复/物理归档后重建；使用独立归档表；或按 MyBatis-Plus 官方建议评估用时间戳/删除序列等更细粒度删除标记（若采用须变更 `del_flag` 约定并评审，不得擅自改字段类型）。新表默认 `char(1) del_flag` 下，业务上应明确是否允许删除后重建，并在测试中覆盖。
- **级联与关联**：不因主表逻辑删除自动物理删除子表；关联查询/统计必须显式处理子表 `del_flag`；如需级联逻辑删除，在同一事务的 Service 中逐表执行内置逻辑删除或 XML 更新并校验行数/审计。
- **回收站/恢复**：恢复前校验唯一键冲突、租户归属和权限；恢复后回读状态；批量恢复/删除逐条或分批处理并记录失败项，不能部分成功仍报整体成功；并发恢复/删除用前置状态条件保证只有一个成功。

**反例：**

```xml
<!-- 反例 1：缺 tenant_id 与 del_flag 前置状态，可能跨租户/重复删除 -->
<update id="deleteById">
    update biz_notice_read set del_flag = '1' where id = #{id}
</update>

<!-- 反例 2：自定义查询不过滤已删除记录 -->
<select id="list">
    select id, notice_id from biz_notice_read where tenant_id = #{tenantId}
</select>

<!-- 反例 3：普通更新改 del_flag / 无 WHERE 物理删除 -->
<update id="update">update biz_notice_read set del_flag = #{delFlag}, notice_id = #{noticeId}</update>
<delete id="clear">delete from biz_notice_read</delete>
```

```java
// 反例 4：无条件 Wrapper 删除/更新（全表误删/误改）
baseMapper.delete(null);
lambdaUpdate().set(NoticeRead::getReadTime, new Date()).update();
```

## 5. 安全、审计与可观测性

| 主题 | 硬规则 | 验收/反例 |
| --- | --- | --- |
| 数据库账号与权限 | 应用账号按环境隔离、最小权限（仅业务库所需 DML/必要 DDL 由迁移账号执行）；禁止应用使用 root/超级权限；生产迁移使用受控账号并审批 | 检查配置/部署清单；反例：应用配置使用 root，开发库连接生产。 |
| 敏感数据 | 先分类分级再设计：个人敏感/认证凭据/财务字段不新增明文列；必要存储采用项目批准的加密/脱敏/访问控制/保留期；日志、错误响应、导出按权限脱敏 | 反例：密码/证件号/手机号明文入库或写入日志；示例/迁移脚本带真实用户数据。 |
| SQL 注入与动态标识符 | 应用层手写 SQL 在 Mapper XML，值参数一律 `#{}`；禁止把用户输入拼进表名/列名/排序/DDL；迁移/脚本由受控流程执行，不接受用户输入作为标识符 | 见 [后端规范](backend.md) 第 3、5 节；反例：`order by ${orderByColumn}`、字符串拼接 `DROP TABLE`。 |
| 审计与追溯 | 新表八字段完整，写操作记录 `create_*`/`update_*`；关键业务（删除/恢复/导出/授权/物理清理）另有操作日志/审计；迁移记录版本、执行人、时间、影响行数、校验结果 | 反例：迁移脚本无回滚/无校验；恢复不更新 `update_by/update_time`。 |
| 备份与恢复 | 迁移/物理清理前备份或确认可恢复；回滚脚本/步骤经过演练；生产禁止未授权自动执行破坏性 SQL | 反例：只写“可回滚”但没有回滚步骤/备份；直接 `DROP COLUMN` 不归档。 |
| 可观测性 | 关键表/查询有慢查询日志/监控；迁移与批量任务记录进度、失败项、耗时；应用日志不含连接串/密码/SQL 参数明文 | 反例：批量回填失败后静默继续；日志打印完整 SQL 参数含个人信息。 |
| 环境与测试数据 | 测试/演示数据合成或脱敏；不连接生产库做单测/集成测试；生产变更走审批窗口 | 反例：测试脚本连生产库；fixture 写入真实账号/手机号。 |

## 6. 性能与容量

- **查询路径与索引**：上线前用真实量级/`EXPLAIN` 验证核心查询（列表/详情/统计/回收站）命中索引；避免 `SELECT *`、前导 `%` LIKE、对索引列做函数/隐式转换；大表分页评估深分页/键集分页，`PageQuery` 分页上限与 count 成本要实测。
- **写入与批量**：批量插入/更新分批（如 500/1000）并评估事务大小/锁等待；避免循环单条写；高频更新表控制索引数量；唯一约束冲突处理有明确错误映射，不靠捕获后静默吞掉。
- **容量与生命周期**：大表/日志表/审计表评估归档/分区/冷热分离与保留期；逻辑删除数据增长与唯一索引/恢复查询性能要纳入容量评估；物理清理有白名单与限流。
- **DDL 在线影响**：大表加列/加索引/改类型评估锁表时间、在线 DDL 支持、主从延迟与回滚窗口；迁移与回填分批并在低峰执行。
- **性能验收**：提供 `EXPLAIN`、慢查询日志、批量/迁移演练或压测证据；接口端到端 3s 硬门按 `api_latency` 证据验收，数据库层不单独宣称“接口达标”。静态门禁不评估索引命中、锁等待、数据量增长与真实耗时。

## 7. 可维护性与可测试性

- **单一真相源**：字段名/类型/注释/状态值域在迁移 DDL、实体、Java 枚举/常量、前端字典保持一致；不要在不同层各写一份不一致映射。数据字典变更随迁移/代码评审同步更新。
- **迁移可重复验证**：迁移文件命名/版本顺序明确；回填脚本可重入（幂等条件/批次游标）、带校验 SQL；隔离库从初始化脚本 + 全部迁移重建成功，并执行回滚/恢复演练（或说明不可回滚步骤及补偿方案）。
- **测试分层**：DDL 静态门禁覆盖字段/类型/注释/索引引用；单元测试验证实体映射/逻辑删除/恢复/权限/校验（不连真实库）；集成测试在隔离库验证迁移、唯一键冲突、租户过滤、批量/分页/回滚与并发恢复；测试数据合成/脱敏，测试输出脱敏，不弱化/跳过测试。
- **行为测试场景**：新表迁移成功且八字段完整；插入默认 `del_flag='0'`、`tenant_id` 必填；内置逻辑删除后默认查询不可见；恢复仅对 `del_flag='1'` 且同租户生效、影响行数正确；重复恢复/并发恢复只有一个成功；唯一键冲突返回明确错误；跨租户查询/更新/删除失败；回滚后无脏数据；批量失败整体回滚或返回失败项。
- **代码卫生**：禁止死表/无依据索引/复制历史初始化脚本逃避检查/迁移中夹带无关 DDL；最小变更，一个迁移只做一件事并说明目的；不提交本地数据库文件、真实数据导出或凭据。

## 8. 自动检查与人工复核边界

**可自动检查（`profiles/backend/check.py` 的 `DB-*`/`SQL-XML-*`）：**

| 规则 | 覆盖内容 |
| --- | --- |
| `DB-DDL-001..015` | MySQL 新表：主键、审计字段、表/列注释、金额精度、`datetime`、`utf8mb4`/InnoDB、主键 `bigint`、`del_flag` 类型/默认值/NOT NULL、CTAS、`tenant_id varchar(20) NOT NULL`（默认强制，`--allow-non-tenant` 显式例外）、索引引用列、重复列、`id bigint NOT NULL` 主键且无 `AUTO_INCREMENT`、审计字段类型 |
| `DB-MIG-001..003` | 迁移中新增 `NOT NULL` 无默认值、无条件 `TRUNCATE`/无 WHERE 的 `UPDATE/DELETE`、直接 `DROP COLUMN/TABLE/DATABASE/SCHEMA` |
| `DB-SQL-001` | SQL 语句括号不配对等无法静态解析的问题 |
| `SQL-XML-001..006` | Mapper XML 中 `${}`、`SELECT *`、无 WHERE 更新/删除、namespace、XML 内 DDL、Mapper 手写方法与 XML 语句覆盖（内置/覆盖的 BaseMapperPlus/IService 方法除外） |

**必须人工/实测复核：**

- 业务语义与数据一致性：逻辑删除是否覆盖所有查询路径、回收站权限、恢复唯一键冲突、级联逻辑删除、并发/幂等、事务回滚、审计字段是否真实写入；内置 `@TableLogic`/租户拦截器在真实 SQL 中是否只注入一次、是否遗漏自定义 XML。
- 索引与性能：`EXPLAIN`、深分页、批量大小、锁等待/死锁、迁移锁表时间与回滚演练；静态门禁不评估性能。
- 非 MySQL 方言等价性、数据库排序规则/时区/字符集、历史数据回填与生产执行审批。
- 敏感字段分类、脱敏/加密、保留期与物理清理白名单；门禁不能判断字段是否敏感或物理删除是否被授权。
- 迁移脚本可读性/可回滚性/数据校验、测试数据脱敏、数据库账号最小权限。

**运行命令：**

```bash
# 新表与迁移（MySQL 默认检查 update/mysql；全量新表检查用 --db-mode new）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --db-mode new --json

# 显式非租户全局表例外（必须人工确认，不用于普通业务表）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --db-mode new --allow-non-tenant --json

# 兼容旧参数（默认已强制租户字段；与 --allow-non-tenant 同时使用会报参数错误）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --db-mode new --require-tenant --json

# 工具仓合规/违规样例回归
python profiles/backend/check.py --root profiles/backend/examples/minimal --json
python profiles/backend/check.py --root profiles/backend/examples/violating --json
python -m unittest profiles.backend.test_check -q
```

## 9. 验收清单（建表/迁移提交前）

- [ ] 新表八字段齐全：`id bigint NOT NULL` 主键禁自增、`tenant_id varchar(20) NOT NULL`、审计五字段、`del_flag char(1) NOT NULL DEFAULT '0'`；表/列 COMMENT 完整；`utf8mb4`/InnoDB。
- [ ] 实体映射与表一致：`@TableName`、`@TableId(type = IdType.ASSIGN_ID)`、`@TableLogic`、审计字段 `@TableField(fill=...)`；单表 CRUD/分页/条件/批量/逻辑删除使用脚手架 MyBatis-Plus 封装，自定义/恢复 SQL 在 Mapper XML。
- [ ] 查询默认过滤租户/删除状态；自定义 XML 显式 `tenant_id`/`del_flag`；内置删除与 XML 恢复的前置状态/行数/审计字段/并发处理正确；无无条件更新/删除。
- [ ] 索引按查询路径设计并有 `EXPLAIN`/量级评估；唯一键与逻辑删除冲突策略明确；批量/大表/DDL 锁表影响有评估。
- [ ] 迁移文件版本化、可评审/可回滚/可重入；expand/backfill/contract 顺序正确；有回填校验 SQL 与隔离库演练；无破坏性变更/无条件 DML/DDL 混入 Mapper XML。
- [ ] 安全与数据：数据库账号最小权限；敏感字段分类/脱敏/加密/保留期明确；测试/示例/日志无真实敏感数据/凭据；生产执行有审批与备份。
- [ ] 测试覆盖迁移、默认值、逻辑删除、恢复/重复恢复/并发、唯一键冲突、跨租户失败、回滚与批量失败；测试数据合成/脱敏且不弱化测试。
- [ ] 静态门禁 `profiles/backend/check.py` 与人工复核项均完成；静态 `pass` 不代表索引/锁/业务一致性验收。

## 10. 来源与待确认

- **本地包事实（已只读核对 `ruoyi-tdesign-main.zip`）**：`script/sql/{mysql,oracle,postgres}` 与 `script/sql/update/<方言>/` 版本迁移；MyBatis-Plus 3.5.16 与雪花 `ASSIGN_ID`；`SysNotice` 使用 `notice_id` 主键、无 `del_flag`、`tenant_id varchar(20)` 可空且带 `default '000000'`；脚手架多数表 `del_flag char(1) default '0'`（部分可空）、`tenant_id` 常见 `default '000000'`；`InjectionMetaObjectHandler` 填充审计字段/逻辑未删除值、`TenantLineInnerInterceptor` 与 `application.yml` 排除表；`BaseMapperPlus`/`IService`/`ServiceImpl` 单表能力。原包这些现状只用于确定兼容边界，不作为新表放宽依据。
- **原包缺陷（不复制）**：`SysNotice` 缺 `del_flag`、`tenant_id` 可空；部分表 `del_flag` 可空；`TestDemo` 的 `delFlag` 为 `Long`（新表按 `char(1)` 用 `String`）；原包存在无条件清理/更新 SQL（会被 `BE-SQL-003`/`SQL-XML-003` 报出或需人工复核）；`ruoyi-admin/src/test` 测试很少且根 POM 默认跳过测试。原包不是新表/新代码模板。
- **官方/成熟资料（已查证内容）**：[RuoYi-Vue-Plus 数据库设计](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/database.md)（通用审计字段、`del_flag` 默认 0、逻辑删除/租户字段思想）；[MyBatis-Plus 逻辑删除](https://baomidou.com/guides/logic-delete/)（逻辑删除配置、值域、唯一索引与多次逻辑删除的冲突提示）；[MyBatis-Plus 注解](https://baomidou.com/reference/annotation/)（`@TableId`、`IdType.ASSIGN_ID`）；[MyBatis FAQ](https://github.com/mybatis/mybatis-3/wiki/FAQ)（参数化）；[Fowler ParallelChange](https://martinfowler.com/bliki/ParallelChange.html)（expand/migrate/contract 迁移思路）；[OWASP SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)（参数化与标识符白名单）。
- **上一版规范吸收**：原链接工作区 v1.0.2 的 `01-全局约束与通用约束.md`（DB/TR/EV/SC：数据库约束、写集/回读、不伪造成功、证据与最小改动）与 `02-代码规范.md`（SQL-01..06 中禁止 DDL/危险 DELETE、参数化与写语句要求，TX-01..05 的写后回读/并发/审计，NO-01..08 的单一真相源/敏感信息/死代码，以及可重跑检查与硬约束清单）。本项目吸收其“写集清晰、回读验证、破坏性操作白名单、证据可复核”的实质，并把字段定义升级为用户给定的八字段（含 `del_flag`）与更严格的 `tenant_id NOT NULL`；同时按用户纠正，明确单表逻辑删除使用脚手架 MyBatis-Plus 封装、恢复/自定义 SQL 在 Mapper XML。
- **待项目确认**：`tenant_id` 是否允许兼容默认 `'000000'`（新代码仍须显式写入）、租户拦截器与显式条件去重方式、逻辑删除唯一键策略（归档表/恢复前检查/删除序列）、历史表补字段迁移窗口、非 MySQL 方言的类型映射与索引等价、物理清理保留期与审批流程、敏感字段加密/脱敏方案、生产迁移账号/在线 DDL 方案。

对照 [Java 后端规范](backend.md)、[PC 规范](pc.md)、[小程序规范](miniapp.md) 与 [backend profile](../../profiles/backend/README.md)。
