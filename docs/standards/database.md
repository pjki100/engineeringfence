# 数据库代码规范 · RuoYi-TDesign

**范围：`ruoyi-tdesign/script/sql/` 与业务 Mapper XML。** [本地原包](../../scaffold/README.md) 的 Maven 版本为 1.4.1。下文以 MySQL 为默认示例，不假定目标库版本、字符序、已迁移版本或写入权限。[RuoYi-Vue-Plus](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home) 只提供上游设计参考。EFE 检查 SQL 文本，不连接或操作数据库。

## 先判定脚本用途

| 相对 `script/sql/` 的路径 | 用途与边界 |
| --- | --- |
| `mysql/ry_vue_1.X.sql` | 主初始化脚本，含历史 DDL、种子数据与破坏性语句。不可对已有库重复执行，不能作为增量迁移。 |
| `mysql/ry_job.sql`、`mysql/ry_workflow.sql`、`mysql/test.sql` | 任务、工作流、示例数据；按模块与隔离环境选择，不默认导入测试数据。 |
| `update/mysql/` | 版本迁移，如 `update_1.3.1-1.4.0.sql`。包内已有 `update_1.4.1-1.5.0.sql`，不表示运行版本是 1.5.0。历史分隔符和版本段并不统一，禁止按文件名全量串跑。 |
| `oracle/`、`postgres/`、`update/oracle/`、`update/postgres/` | 方言独立。EFE 不把这些脚本当 MySQL 校验，跳过不是已验证。支持多库的功能须交各方言等价脚本、数据类型与执行计划证据。 |

新迁移在相应 `update/<方言>/` 下使用 `update_<起始版本>-<目标版本>.sql`，版本由集成人协调，已有发布脚本不可覆盖。标清前置版本、表与索引现状、影响范围、预计锁时、幂等/重入条件、验证 SQL、回滚步骤和备份恢复点。**编写迁移不等于获准执行 DDL**；执行、删除与生产写入均另行审批。

## 从表到 Java、PC 的契约

以 `mysql/ry_vue_1.X.sql` 的 `sys_notice` 为准：`notice_id bigint` 对应 `SysNotice.noticeId: Long`、`@TableId` 和页面 `row-key="noticeId"`；`tenant_id varchar(20)` 对应 `TenantEntity`；`notice_title varchar(50)` 对应 Bo 的长度限制；`notice_content` 存量为 `longblob`，内容转换和编码须有往返测试，不能按普通短文本处理。`status` 的 `1/0` 表示正常/关闭，不要套其他表的状态或擅自增加 `del_flag` 条件。

- 表与列小写下划线、业务前缀明确；Java/TS 驼峰。业务表默认 `InnoDB`、`utf8mb4`，主键 `bigint` 使用项目 ID 策略，不叠加自增；跨端大整数明确字符串传输策略。时间用 `datetime`，明确连接和应用时区；金额用 `decimal(p,s)` 且 `s≥2`，Java 用 `BigDecimal`，不使用浮点数。
- 多租户业务表显式 `tenant_id`，唯一性一般在租户内生效。核实租户插件实际覆盖查询、关联、写入和批处理；不得由请求体决定租户。审计列保留 `create_dept/create_by/create_time/update_by/update_time` 并与实体填充策略一致。若启用逻辑删除，明确 `del_flag` 默认 `'0'`、唯一键复用及恢复策略。
- 表列均写注释，约定空值、状态枚举、长度及默认值。索引按真实谓词与排序设计，先等值、再范围/排序，检查左前缀与重复索引。不要为了通过静态检查添加无业务含义的默认值。

**新表设计示例**（评审用，不是原包已有表或执行指令）：

```sql
CREATE TABLE biz_notice_read (
  read_id     bigint      NOT NULL COMMENT '阅读记录标识',
  tenant_id   varchar(20) NOT NULL COMMENT '租户编号',
  notice_id   bigint      NOT NULL COMMENT '公告标识',
  user_id     bigint      NOT NULL COMMENT '阅读用户',
  read_time   datetime    NOT NULL COMMENT '首次阅读时间',
  create_dept bigint               COMMENT '创建部门',
  create_by   bigint               COMMENT '创建者',
  create_time datetime             COMMENT '创建时间',
  update_by   bigint               COMMENT '更新者',
  update_time datetime             COMMENT '更新时间',
  PRIMARY KEY (read_id),
  UNIQUE KEY uk_read_once (tenant_id, notice_id, user_id),
  KEY idx_user_time (tenant_id, user_id, read_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='公告首次阅读记录';
```

上例在同租户同一用户首次阅读时只允许一条，重复提交按业务幂等处理；跨租户不合并。授权测试时核对并发插入冲突、越权查询、时间排序分页与 `EXPLAIN`。

## 查询、变更与验收

1. 业务 SQL 对照 `ruoyi-modules/ruoyi-system/src/main/resources/mapper/system/SysNoticeMapper.xml`：`queryList` 显式列出字段，`sys_notice sn` 左联 `sys_user su`，`su.user_name AS create_by_name` 对应 Vo。筛选值使用 `#{noticeType}` 等参数；排序列白名单，不透传 `${}`，不写 `SELECT *`、拼接条件或在 Java、Mapper 中放 DDL。
2. 变更分步兼容：先扩列/索引，再小批回填、双版本验证、切读，确认后再另行评审收缩。记录变更前后行数、重复值、空值、回填断点与影响行数。拒绝无条件 UPDATE/DELETE、TRUNCATE、直接 DROP 和不可恢复变更；`WHERE 1=1` 不算限定范围。DELETE 要有白名单和审计。回滚优先回切应用与读路径，不假定 DDL 可随事务回滚。
3. 工具仓执行 `python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --json`。全仓有历史 ALTER 时 `auto` 可能判 `legacy`，但仍检查 `script/sql/update/mysql/` 内的新建表。**新表必须另检**：把本次新建表脚本单独放入仓外审查目录，运行 `python profiles/backend/check.py --root ../review-new-tables --db-mode new --require-tenant --json`。这不取代全仓迁移检查，非租户表需先确认适用范围。
4. 保留静态发现、按方言的隔离库演练、升级/重入/回退、数据一致性与性能证据。未获授权不得实际执行；缺演练、缺回滚或缺审批均标未完成，不能称可上线。详见 [backend profile](../../profiles/backend/README.md)。
