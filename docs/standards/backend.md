# Java 后端代码规范 · RuoYi-TDesign

**工作根 `ruoyi-tdesign/`。** 本文面向新业务实现和代码审查，约束 `ruoyi-modules/` 等业务模块；[本地原包](../../scaffold/README.md) 根 `pom.xml` 为 `org.dromara:ruoyi-tdesign`，`revision=1.4.1`，Java 17、Spring Boot 3.5.10、MyBatis 3.5.19、MyBatis-Plus 3.5.16、Sa-Token 1.44.0、MapStruct Plus 1.5.0。参考 [RuoYi-Vue-Plus](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home) 的分层、多租户、BO/VO 与权限思想，**不把上游 5.X/6.X 当成本包版本**，也不照搬上游允许注解 SQL/Wrapper 的宽松写法。

## 0. 约束来源、优先级与兼容边界

| 层级 | 内容 | 本项目的处理 |
| --- | --- | --- |
| 用户硬约束 | 严格 MVC 单向分层；**所有应用 SQL 只在 Mapper XML**（含简单 CRUD、动态条件、统计、批量）；新业务表统一八字段（含 `del_flag`） | 最高优先级；不因脚手架现状、上游文档或存量代码降为可选 |
| 仓库/项目规范 | 本文件、[数据库规范](database.md)、[PC 规范](pc.md)、[小程序规范](miniapp.md)、[backend profile](../../profiles/backend/README.md) | 与用户要求冲突时以用户要求为准；新业务必须执行 |
| 本地包事实 | 目录、依赖版本、`SysNotice` 示例、`ruoyi-common` 基础能力、`script/sql` 与 Mapper XML 位置 | 决定路径、命令、响应/分页/权限写法；**不把原包里的违规写法当模板** |
| 通用工程建议 | Spring/MyBatis/OWASP 等公开资料中的参数化、事务代理、校验、日志脱敏、分层与测试实践 | 只吸收与正确性/安全/可维护性相关的部分；格式细节服从本地 ESLint/Prettier/项目约定 |

**新旧区别处理：**

- 新模块、新接口、新表、被本次需求修改到的代码路径，执行本规范全部硬约束。
- 原包已有但不在本次范围的代码（例如 `SysNoticeServiceImpl` 继承 `ServiceImpl` 并调用 `save/updateById/deleteById/deleteByIds/selectVoById`，`SysNoticeMapper extends BaseMapperPlus`，`sys_notice` 表没有 `del_flag`、`tenant_id` 可为空/带默认值）只作为事实记录，**不复制到新代码**，也不因它们存在而豁免新代码。存量整改另行评估，不能把“历史遗留”写成新代码的例外。
- 纯关系表、非租户全局表、非 MySQL 方言、历史表迁移等例外必须在技术方案中说明范围与理由，并经人工确认；静态门禁可用显式参数/模式处理，但不得默认放开。
- 不修改第三方原包、不改无关存量表/脚本，不把本次规范扩成业务项目重构。

## 1. 严格 MVC 分层与单向调用

```mermaid
flowchart LR
  C["Controller<br/>参数绑定/鉴权/响应"] --> SI["Service 接口<br/>ISysNoticeService"]
  SI --> SIMP["ServiceImpl<br/>业务规则/事务/转换"]
  SIMP --> MI["Mapper 接口<br/>显式方法声明"]
  MI --> XML["Mapper XML<br/>所有应用 SQL"]
  SIMP -. 读写 .-> DOM["Entity / Query / BO / VO"]
  C -. 只接收/返回 .-> DOM
```

**单向调用：Controller → Service 接口 → ServiceImpl → Mapper 接口 → Mapper XML。** 不允许反向依赖、跨层调用或绕过接口。

| 层 | 真实路径示例（系统公告） | 只负责 | 禁止 |
| --- | --- | --- | --- |
| Controller | `ruoyi-modules/ruoyi-system/src/main/java/org/dromara/system/controller/system/SysNoticeController.java` | `@Validated`、`@RestController`、路由、`@SaCheckPermission`、`@Log`/`@RepeatSubmit`、调用 Service 接口、统一响应包装 | 写业务规则、直接调 Mapper、注入 `*ServiceImpl`、声明事务、拼 SQL/Wrapper、把 Entity 当入参/返回值、吞异常/伪造成功 |
| Service 接口 | `.../service/ISysNoticeService.java` | 暴露业务用例契约（Query/BO 入参，VO/结果返回） | 继承 `IService` 通用 CRUD 暴露内置方法；依赖 Controller/Mapper 实现 |
| ServiceImpl | `.../service/impl/SysNoticeServiceImpl.java` | 业务校验、权限/租户/数据范围、BO/Entity/VO 转换、事务边界、幂等与并发、写后回读、审计日志、外部事件提交后处理 | 继承 `ServiceImpl` 并调用 `save/updateById/removeById/getById/list/page/count` 等内置 CRUD；拼 SQL/Wrapper；返回裸 Entity 给前端；空 catch/静默降级；自调用事务 |
| Mapper 接口 | `.../mapper/SysNoticeMapper.java` | 只声明数据访问方法（对应 XML 语句 id） | 继承 `BaseMapper/BaseMapperPlus/MPJBaseMapper` 后调用内置 CRUD；写业务逻辑；依赖 Service/Controller；使用 `@Select/@Update/@Insert/@Delete/@*Provider` |
| Mapper XML | `ruoyi-modules/ruoyi-system/src/main/resources/mapper/system/SysNoticeMapper.xml` | **所有应用 SQL 的唯一位置**：查询、插入、更新、逻辑删除、恢复、统计、批量、动态条件 | 字符串拼接、`${}`（除既有受控白名单片段）、`SELECT *`、无 WHERE 更新/删除、DDL、在 Java 中写 SQL |
| 模型 | `domain/SysNotice.java`、`domain/query/*Query.java`、`domain/bo/*Bo.java`、`domain/vo/*Vo.java` | Entity 表达表结构；Query 只承载查询条件；BO 限制写字段并带分组校验；VO 只暴露展示字段 | 用 Entity 直接当 Controller 入参/出参；Query/BO/VO 大而全复用；泄露敏感列 |

**对象与边界规则：**

1. Controller 只接收 Query/BO（或路径/查询参数）并返回 `R<T>`、`TableDataInfo<T>`、`PageResult<T>` 或流式响应；列表返回顶层 `rows/total/code/msg`，详情/写操作返回 `R<T>`，不要二次套壳。
2. 实体只表达表结构，不依赖 Web/Service/Mapper；租户、审计字段、逻辑删除字段由服务端补齐，**不信任客户端传入的 `tenantId/createBy/updateBy/delFlag/id`**。
3. 参数校验在 Controller 入口用 `@Validated` 开启，写接口的 `@RequestBody` BO 用 `@Validated(AddGroup.class/EditGroup.class)` 分组；字段约束写在 BO（`@NotBlank/@NotNull/@Size/@Pattern` 等），业务规则校验在 Service 入口；不要用 `Map/Object/String/JsonNode` 接收结构化写请求。
4. 事务只放在 ServiceImpl 的 public 实例方法；Controller 不声明 `@Transactional/@DSTransactional`；`private/static/final` 方法上的事务不生效；同类自调用不会经过代理（Spring 官方明确说明），需要事务的调用拆到另一个 bean 或由外层入口统一事务。
5. 权限在 Controller 端点校验（`@SaCheckPermission("module:business:action")` 三段式，读/详情/导出也要校验；公开接口显式 `@SaIgnore`），业务数据范围在 Service 复核；前端按钮权限只控制显隐，不替代后端鉴权。
6. 响应与异常走统一处理，错误码/提示可解释；禁止把堆栈、连接串、SQL、令牌、个人敏感信息返回前端或写入日志。

**正例（系统公告 + 公告阅读记录风格；所有 SQL 都在 XML）：**

```java
@Validated
@RestController
@RequestMapping("/system/notice")
public class SysNoticeController extends BaseController {

    private final ISysNoticeService noticeService;

    public SysNoticeController(ISysNoticeService noticeService) {
        this.noticeService = noticeService;
    }

    @SaCheckPermission("system:notice:list")
    @GetMapping("/list")
    public TableDataInfo<SysNoticeVo> list(SysNoticeQuery query) {
        return noticeService.queryPageList(query);
    }

    @SaCheckPermission("system:notice:query")
    @GetMapping("/{noticeId}")
    public R<SysNoticeVo> getInfo(@NotNull @PathVariable Long noticeId) {
        return R.ok(noticeService.selectNoticeById(noticeId));
    }

    @SaCheckPermission("system:notice:add")
    @Log(title = "通知公告", businessType = BusinessType.INSERT)
    @RepeatSubmit()
    @PostMapping
    public R<Void> add(@Validated(AddGroup.class) @RequestBody SysNoticeBo bo) {
        noticeService.insertNotice(bo);
        return R.ok();
    }

    @SaCheckPermission("system:notice:edit")
    @Log(title = "通知公告", businessType = BusinessType.UPDATE)
    @RepeatSubmit()
    @PutMapping
    public R<Void> edit(@Validated(EditGroup.class) @RequestBody SysNoticeBo bo) {
        return toAjax(noticeService.updateNotice(bo));
    }
}
```

```java
@Service
public class SysNoticeServiceImpl implements ISysNoticeService {

    private final SysNoticeMapper noticeMapper;

    public SysNoticeServiceImpl(SysNoticeMapper noticeMapper) {
        this.noticeMapper = noticeMapper;
    }

    @Override
    public TableDataInfo<SysNoticeVo> queryPageList(SysNoticeQuery query) {
        return PageQuery.of(() -> noticeMapper.queryList(query));
    }

    @Override
    public SysNoticeVo selectNoticeById(Long noticeId) {
        SysNoticeVo vo = noticeMapper.selectNoticeVoById(noticeId);
        if (vo == null) {
            throw new ServiceException("公告不存在或无权访问");
        }
        return vo;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void insertNotice(SysNoticeBo bo) {
        SysNotice entity = MapstructUtils.convert(bo, SysNotice.class);
        entity.setId(IdUtil.getSnowflakeNextId());
        // 租户/审计/删除标识由服务端补齐；不得从 BO 取值
        int rows = noticeMapper.insertNotice(entity);
        if (rows != 1) {
            throw new ServiceException("新增公告失败");
        }
    }
}
```

> 上面 `selectNoticeVoById/insertNotice/queryList` 必须是 Mapper 接口中**显式声明**、且在 Mapper XML 中有对应 `<select>/<insert>` 的方法；不要用 `BaseMapperPlus.selectVoById`、`ServiceImpl.save` 等内置方法替代（自定义方法名也应避开 `BaseMapper/IService` 内置方法名）。若沿用原包 `SysNoticeServiceImpl` 的内置 CRUD 写法，视为不符合本规范，不能照抄。

**反例（评审直接打回）：**

```java
// 反例 1：Controller 跨过 Service 直接调 Mapper、用 Map 接参、声明事务
@RestController
public class BadController {
    private final SysNoticeMapper mapper;
    @Transactional
    @PostMapping("/bad")
    public Map<String, Object> add(@RequestBody Map<String, Object> body) {
        return Map.of("rows", mapper.insert(new SysNotice()));
    }
}

// 反例 2：ServiceImpl 用内置 CRUD 绕开 XML，空 catch 伪造成功
public boolean update(SysNoticeBo bo) {
    try {
        return updateById(MapstructUtils.convert(bo, SysNotice.class)); // 禁止：内置 CRUD
    } catch (Exception e) {
        return true; // 禁止：吞异常/失败返回成功
    }
}

// 反例 3：同类自调用导致 @Transactional 不生效
public void outer() { this.inner(); }
@Transactional(rollbackFor = Exception.class)
public void inner() { /* 多次写操作 */ }
```

## 2. 所有应用 SQL 只在 Mapper XML

**硬规则：所有应用执行的 SQL 都必须在 Mapper XML 中显式定义，包括简单单表 CRUD、详情、分页、动态条件、统计、批量插入/更新、逻辑删除、恢复、导出查询。** 这不是“手写复杂 SQL 才放 XML”，也没有“继承的通用 CRUD 另算”的豁免。

| 禁止项 | 具体表现（均属违规） | 正确做法 |
| --- | --- | --- |
| Java 注解 SQL | `@Select/@Update/@Insert/@Delete`，以及 `@SelectProvider/@UpdateProvider/@InsertProvider/@DeleteProvider` | Mapper 接口只声明方法；SQL 写 XML |
| Java 字符串 SQL | Service/Controller/工具类中拼接 `"select ..."`、`"update ... set"`、`"delete from sys_user"` 等 | 移入 XML，用 `#{}` 绑定 |
| JDBC/SqlSession | `JdbcTemplate`、`NamedParameterJdbcTemplate`、`SqlSession` 执行查询/更新；健康检查等既有基础设施不得新增业务 SQL | 业务数据访问全部走 Mapper XML |
| Wrapper / QueryBuilder | `QueryWrapper`、`LambdaQueryWrapper`、`UpdateWrapper`、`LambdaUpdateWrapper`、`Wrappers`、`QueryBuilder`、`LambdaQueryChainWrapper`、`MPJLambdaWrapper/MPJQueryWrapper` 等，即使只是 `.eq()` 或 `.last()` | 条件写进 XML `<where>/<if>/<choose>/<foreach>` |
| 框架内置 CRUD | `BaseMapper/BaseMapperPlus` 的 `selectById/selectByIds/selectList/selectOne/selectCount/selectPage/selectVoById/selectVoList/selectVoPage/insert/updateById/deleteById/deleteByIds/deleteBatchIds/...`；`IService/ServiceImpl` 的 `save/saveBatch/updateById/removeById/getById/list/page/count/...`；`Db.*`；Service 类内无接收者的 `save(...)/updateById(...)` | 在 Mapper 接口声明业务语义方法（如 `selectNoticePage`、`insertNotice`、`updateNoticeStatus`、`logicalDeleteNoticeById`、`restoreNoticeById`），XML 实现 |
| XML 绕过参数化 | `${...}` 拼接用户输入/表名/列名/排序字段；把 `${}` 当动态列工具 | 只用 `#{}`；排序列/表名必须服务端白名单映射，不允许透传 |
| XML 危险语句 | `SELECT *`/`t.*`；`<update>/<delete>` 无 `WHERE`；XML 中出现 DDL（`CREATE/ALTER/DROP/TRUNCATE`） | 显式列名；写操作必须带业务键/租户/前置状态 WHERE；DDL 放 `script/sql` 迁移文件 |
| 方法/XML 不一致 | Mapper 接口声明了方法但 XML 没有对应语句 id；XML namespace 不匹配接口；XML 语句 id 与签名错位 | `namespace` = Mapper 接口全限定名；每个声明的抽象方法在 XML 有唯一语句 id；改方法同步改 XML |

**区分两类 SQL 文件：**

- **应用执行的 SQL**：只允许在 `ruoyi-modules/**/src/main/resources/mapper/**/*Mapper.xml` 等 Mapper XML 中；应用运行时不得执行 DDL，也不得依赖框架自动建表/初始化脚本。
- **建表/迁移 DDL**：只放在 `ruoyi-tdesign/script/sql/`（初始化、方言目录、`update/<方言>/` 版本迁移），按 [数据库规范](database.md) 评审与执行；它们不是应用 SQL，不能复制到 Mapper XML 或 Java 中执行。

**正例：Mapper 接口 + XML（查询、分页、插入、更新、逻辑删除、恢复、批量、统计都在 XML）：**

```java
@Mapper
public interface NoticeReadMapper {

    List<NoticeReadVo> selectPageList(NoticeReadQuery query);

    NoticeReadVo selectDetailById(@Param("id") Long id, @Param("tenantId") String tenantId);

    int insertNoticeRead(NoticeRead entity);

    int updateReadTime(NoticeRead entity);

    int logicalDeleteById(@Param("id") Long id, @Param("tenantId") String tenantId,
                          @Param("updateBy") Long updateBy, @Param("updateTime") Date updateTime);

    int restoreById(@Param("id") Long id, @Param("tenantId") String tenantId,
                    @Param("updateBy") Long updateBy, @Param("updateTime") Date updateTime);

    int insertNoticeReadBatch(@Param("list") List<NoticeRead> list);

    long countUnread(@Param("tenantId") String tenantId, @Param("noticeId") Long noticeId);
}
```

```xml
<mapper namespace="org.dromara.system.mapper.NoticeReadMapper">

    <sql id="readColumns">
        nr.id, nr.tenant_id, nr.notice_id, nr.user_id, nr.read_time,
        nr.create_dept, nr.create_by, nr.create_time, nr.update_by, nr.update_time
    </sql>

    <select id="selectPageList" resultType="org.dromara.system.domain.vo.NoticeReadVo">
        select <include refid="readColumns"/>
        from biz_notice_read nr
        <where>
            nr.tenant_id = #{tenantId}
            and nr.del_flag = '0'
            <if test="noticeId != null">and nr.notice_id = #{noticeId}</if>
            <if test="userId != null">and nr.user_id = #{userId}</if>
            <if test="beginTime != null">and nr.read_time &gt;= #{beginTime}</if>
            <if test="endTime != null">and nr.read_time &lt;= #{endTime}</if>
        </where>
        order by nr.read_time desc, nr.id desc
    </select>

    <select id="selectDetailById" resultType="org.dromara.system.domain.vo.NoticeReadVo">
        select <include refid="readColumns"/>
        from biz_notice_read nr
        where nr.id = #{id} and nr.tenant_id = #{tenantId} and nr.del_flag = '0'
    </select>

    <insert id="insertNoticeRead" parameterType="org.dromara.system.domain.NoticeRead">
        insert into biz_notice_read
            (id, tenant_id, notice_id, user_id, read_time, del_flag,
             create_dept, create_by, create_time, update_by, update_time)
        values
            (#{id}, #{tenantId}, #{noticeId}, #{userId}, #{readTime}, '0',
             #{createDept}, #{createBy}, #{createTime}, #{updateBy}, #{updateTime})
    </insert>

    <update id="updateReadTime" parameterType="org.dromara.system.domain.NoticeRead">
        update biz_notice_read
        set read_time = #{readTime}, update_by = #{updateBy}, update_time = #{updateTime}
        where id = #{id} and tenant_id = #{tenantId} and del_flag = '0'
    </update>

    <update id="logicalDeleteById">
        update biz_notice_read
        set del_flag = '1', update_by = #{updateBy}, update_time = #{updateTime}
        where id = #{id} and tenant_id = #{tenantId} and del_flag = '0'
    </update>

    <update id="restoreById">
        update biz_notice_read
        set del_flag = '0', update_by = #{updateBy}, update_time = #{updateTime}
        where id = #{id} and tenant_id = #{tenantId} and del_flag = '1'
    </update>

    <insert id="insertNoticeReadBatch">
        insert into biz_notice_read
            (id, tenant_id, notice_id, user_id, read_time, del_flag,
             create_dept, create_by, create_time)
        values
        <foreach collection="list" item="item" separator=",">
            (#{item.id}, #{item.tenantId}, #{item.noticeId}, #{item.userId}, #{item.readTime}, '0',
             #{item.createDept}, #{item.createBy}, #{item.createTime})
        </foreach>
    </insert>

    <select id="countUnread" resultType="long">
        select count(*)
        from biz_notice_read
        where tenant_id = #{tenantId} and notice_id = #{noticeId} and del_flag = '0'
    </select>
</mapper>
```

**排序/动态条件规则：**

- 动态排序不要写 `ORDER BY ${orderByColumn}`；在 Service 做字段白名单映射（如 `createTime -> nr.create_time`、`readTime -> nr.read_time`），只允许 `ASC/DESC` 枚举，或写成 `<choose>` 固定分支；MyBatis 官方明确 `${}` 是字符串替换、存在 SQL 注入风险，OWASP 也要求动态标识符使用应用固定白名单。真实案例可参考 [CVE-2025-9412](https://www.cve.org/CVERecord?id=CVE-2025-9412)（`orderByColumn/isAsc` 参数导致 SQL 注入）与 [CVE-2026-38812](https://github.com/advisories/GHSA-x5vx-6h7v-vj45)（动态建表接口 SQL 注入）。
- 所有值参数使用 `#{}`；`LIKE` 用 `concat('%', #{keyword}, '%')` 或服务端拼接通配符，不把用户输入拼进 SQL 文本。
- 批量用 `<foreach>` + `#{}`；大列表分批提交；不要用 `${}` 展开。
- 所有业务表查询显式过滤 `tenant_id`（或经实测的租户拦截器统一注入且只生效一次）与 `del_flag = '0'`；写操作带 `tenant_id` 和前置状态，返回受影响行数并在 Service 回读/判断。
- 禁止在 XML 中放 `CREATE/ALTER/DROP/TRUNCATE`；`SQL-XML-005` 会静态拦截。迁移 DDL 见 [数据库规范](database.md)。

**反例：**

```java
// 反例 1：Wrapper 拼条件（即使很简单也禁止）
List<SysNotice> list = baseMapper.selectList(
    new LambdaQueryWrapper<SysNotice>().eq(SysNotice::getStatus, "1"));

// 反例 2：注解 SQL / Provider
@Select("select id, notice_title from sys_notice where del_flag = '0'")
List<SysNoticeVo> listAll();
@SelectProvider(type = NoticeSqlProvider.class, method = "list")
List<SysNoticeVo> listByProvider(NoticeQuery query);

// 反例 3：Java 字符串 SQL
jdbcTemplate.query("select id from sys_notice where notice_title = ?", ...);

// 反例 4：排序字段直接透传
<select id="list">select id from sys_notice order by ${orderByColumn} ${isAsc}</select>
```

## 3. 事务、校验、权限与审计

| 主题 | 新业务硬规则 | 正例/反例要点 |
| --- | --- | --- |
| 事务边界 | 写用例在 ServiceImpl 的 public 方法标注 `@Transactional(rollbackFor = Exception.class)`；只读事务可 `@Transactional(readOnly = true)`；多数据源按框架约定用 `@DSTransactional`；任一环节异常整体回滚 | 正例：Service 入口开启事务，内部所有 Mapper 写调用参与同一事务。反例：Controller 上 `@Transactional`；private/static/final 方法；同类自调用；`@Transactional` 未声明 `rollbackFor` 且非只读（Spring 默认只对 `RuntimeException/Error` 回滚，受检异常默认不回滚，官方文档明确说明）。 |
| 写后回读/幂等 | 写操作返回受影响行数，检查 `rows == 1` 或按业务处理 0；关键写后回读；失败返回明确错误，不伪造成功；重复提交用业务键/唯一约束/幂等控制，不靠前端防重；结果未知返回明确状态，不自动重试 | 正例：逻辑删除 `rows==0` 时区分“已删除/无权/不存在”，记审计。反例：吞异常返回 `true`；写后不检查行数；失败返回空成功。 |
| 审计日志 | 关键写操作（新增/修改/删除/恢复/导出/授权等）记录动作码、操作者、时间、脱敏业务键、受影响行数；禁止记录口令、令牌、连接串、个人敏感信息 | 正例：`AUDIT notice-read delete id=... rows=1 operator=...`；反例：日志打印完整请求体/令牌/SQL 参数明文。 |
| 参数校验 | Controller 类 `@Validated`；写接口 `@Validated(AddGroup.class/EditGroup.class)`；BO 字段有实际约束；`@PathVariable/@RequestParam` 加 `@NotNull/@NotBlank/@Size`；Service 做业务前置状态校验 | 正例：标题 `@NotBlank @Size(max=50)`；编辑 ID `@NotNull(groups=EditGroup.class)`。反例：`@RequestBody Map`；只在前端校验；把租户/审计字段放进 BO 并信任客户端。 |
| 权限与数据范围 | 每个端点（含列表/详情/导出）加 `@SaCheckPermission`（`module:business:action` 三段式）；公开接口显式 `@SaIgnore`；导出/删除/批量操作单独权限；Service 复核数据归属/租户/数据权限；`@DataPermission` 覆盖需验证 | 正例：权限码与 PC `v-hasPermi`、菜单配置逐字一致。反例：只靠按钮隐藏；只校验登录不校验权限；跨租户读取不返回“无权”而泄露存在性。 |
| 外部事件/通知 | 事务提交后再发送消息/事件；不要在 Controller 里做业务编排；失败补偿/重试有记录 | 正例：Service 内用事务事件/`TransactionSynchronization` 提交后处理。反例：Controller 调完 Service 后直接发 MQ，事务回滚造成脏消息。 |

**校验分组示例：**

```java
@Data
public class NoticeReadBo {
    @NotNull(message = "阅读记录ID不能为空", groups = EditGroup.class)
    private Long id;

    @NotNull(message = "公告ID不能为空", groups = {AddGroup.class, EditGroup.class})
    private Long noticeId;

    @NotNull(message = "阅读用户不能为空", groups = AddGroup.class)
    private Long userId;

    @NotNull(message = "阅读时间不能为空", groups = {AddGroup.class, EditGroup.class})
    private Date readTime;
}
```

**权限码与响应示例：**

```java
@SaCheckPermission("system:noticeRead:list")
@GetMapping("/list")
public TableDataInfo<NoticeReadVo> list(NoticeReadQuery query) {
    return noticeReadService.queryPageList(query);
}
```

- 响应统一 `R<T>`（`code/msg/data`）或 `TableDataInfo<T>`（`code/msg/rows/total`）；列表接口不要返回 `R<TableDataInfo<T>>` 二次包装。
- 原包 Jackson 配置 `BigNumberSerializer` 会把超出 JS 安全整数范围的 `Long` 序列化为字符串（阈值 `±9007199254740991`，与 [MDN `Number.MAX_SAFE_INTEGER`](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Number/MAX_SAFE_INTEGER) 一致）；前端新接口的 ID 类型必须按实际序列化契约声明，禁止静默 `Number(id)` 截断。
- 全局异常处理输出可解释错误码/消息；不返回堆栈、SQL、连接串、令牌。

## 4. 命名、日志、配置与安全

- **路径与包名**：业务模块放 `ruoyi-modules/ruoyi-<module>/src/main/java/org/dromara/<module>/`；Controller 在 `controller/<domain>/`，Service 接口在 `service/`、实现在 `service/impl/`，Mapper 接口在 `mapper/`，XML 在 `src/main/resources/mapper/<module>/`；实体在 `domain/`，Query/BO/VO 在 `domain/query|bo|vo/`。启动入口 `ruoyi-admin/src/main/java/org/dromara/DromaraApplication.java`；公共能力放 `ruoyi-common`，扩展放 `ruoyi-extend`，新模块在聚合 POM 注册并由启动模块显式依赖，避免反向依赖。
- **方法命名**：查询 `selectXxx/queryXxx/listXxx/countXxx`，写入 `insertXxx/updateXxx/deleteXxx/restoreXxx`（业务语义化，避免与 `BaseMapper/IService` 内置方法同名）；布尔 `isXxx/hasXxx`；Mapper XML statement id 与 Mapper 方法同名。
- **配置与密钥**：不得在源码、配置默认值、日志、测试 fixture、提交信息中写入口令、令牌、连接串、私钥、真实账号、内网地址；配置走外部注入/环境变量，敏感值脱敏；日志不得打印完整请求体/响应体/凭据；参考 OWASP [Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) 与 [Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)。
- **代码卫生**：禁止死代码、注释掉的旧逻辑、隐藏调试入口、未使用接口/路由/组件；禁止复制多份状态映射/字段清单/常量（单一真相源）；不引入未批准依赖；不硬编码环境/账号/路径/模拟结果；模拟数据/开关必须显式标记，默认模拟且 UI/API/报告可识别；不复制旧系统缺陷。
- **最小改动与所有权**：一个提交只做一件事；公共文件（根 POM/模块 POM、锁文件、路由、全局样式、公共异常、数据源/租户配置）按 `ownership.tsv` 单写端或串行协调，不擅自修改。
- **依赖注入**：通用建议优先构造器注入（Spring 官方说明其便于不可变对象与必需依赖非空）；原包已有字段注入的存量代码不强制批量改，但新代码优先构造器注入，且不引入循环依赖。

## 5. 测试与验收

**测试规则（吸收上一版代码规范的测试硬约束）：**

1. **行为测试而非实现测试**：断言输入 → 输出/状态/写集/错误码/权限结果，不依赖私有方法或内部实现细节。
2. **必测场景**：成功；参数校验失败（空参/非法值/长度/分组）；未登录 401/无权限 403；跨租户/数据范围；重复提交/并发（受影响行数合计 1 或明确冲突）；事务回滚（失败不留部分写入）；逻辑删除/恢复/唯一键冲突；批量与分页边界；统一错误响应。
3. **隔离**：单元测试不连真实数据库（mock Mapper/纯函数/内存替身）；集成测试不得连接生产库；需要实连的验证走受控环境与证据流程，不写入默认 `mvn test`。
4. **不弱化测试**：不得删除/弱化/跳过既有测试来让结果通过；不得用 `@Disabled` 掩盖失败；新增测试在干净环境可重复通过（无随机/时间依赖）。
5. **数据脱敏**：测试数据/凭据不写入源码或 fixture；使用合成/占位数据；测试输出脱敏；不执行未知脚本。

**命令与证据：**

```bash
# 工具仓执行静态门禁（只读离线，不启动应用/不连库/不执行 SQL）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --json

# 新业务表单独检查（默认已要求 tenant_id；非租户全局表例外才用 --allow-non-tenant）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --db-mode new --require-tenant --json

# 获准并审计依赖/测试环境后，在 Maven 根执行
mvn -Pdev -pl ruoyi-admin -am -DskipTests=false verify
```

- 根 POM 默认 `skipTests=true`；必须显式 `-DskipTests=false`，核对 Surefire 报告中的测试数、执行模块、跳过项；原包已有 `ruoyi-admin/src/test` 示例测试，不能以构建成功替代接口/行为测试。
- 正式接口验收还需按 EFE 流程保留成功/校验失败/越权/跨租户/重复写/回滚/分页边界证据；对接 PC/小程序核对响应形状；`api_latency` 逐接口取证（适用生效方案优先，其次逐接口人类授权，否则单次端到端 ≤3000ms），正式验收同时需要 `delivery`。

**自动检查与人工复核边界：**

| 可自动检查（`profiles/backend/check.py`） | 需人工/实测复核 |
| --- | --- |
| `BE-LAYER-001..008`：Controller→Mapper/ServiceImpl、Controller 数据访问/事务、Service→Controller、Mapper→Service、Entity→Web、Controller 暴露 Entity、事务在 Controller | 分层职责是否真正合理、业务逻辑是否错误放在 Controller/Entity、跨模块边界、循环依赖 |
| `BE-SQL-001..003`：Java 注解/Provider SQL、SQL 字符串、JdbcTemplate/SqlSession、Wrapper/QueryBuilder、BaseMapper/IService/Db 内置 CRUD | 业务语义正确性、动态条件/排序白名单是否完整、是否存在绕过门禁的反射/第三方数据访问、批量/统计结果正确性 |
| `SQL-XML-001..006`：`${}`、`SELECT *`、无 WHERE 更新/删除、namespace、XML 内 DDL、Mapper 方法在 XML 的覆盖 | SQL 索引命中/EXPLAIN/慢查询/N+1/深分页、逻辑删除过滤与恢复语义、租户拦截器实际 SQL、物理删除白名单、事务实际回滚、并发/幂等、数据一致性 |
| `BE-VAL-001..003`、`BE-AUTH-001/002`、`BE-RESP-001`、`BE-PAGE-001`、`BE-TX-001..003`、`BE-ENTITY-001` | 权限码与菜单/PC 按钮一致性、数据权限 `@DataPermission` 覆盖、读接口鉴权、分组校验业务完整性、自调用/跨 Service 事务传播、异常映射、外部事件提交后处理 |
| `DB-DDL-001..015`、`DB-MIG-001..003`、`DB-SQL-001`（仅 MySQL 新表/迁移） | 非 MySQL 方言等价性、数据库时区/排序规则、历史表兼容、迁移回滚/备份/锁时/数据回填校验、生产执行审批、逻辑删除与唯一索引长期策略 |

## 6. 来源与取舍说明

- **本地包事实（已只读核对 `ruoyi-tdesign-main.zip`）**：模块/目录/版本、`SysNotice` 控制器/服务/Mapper/XML、`BaseMapperPlus` 内置方法、`PageQuery` 内部使用 PageHelper、`BigNumberSerializer`、`InjectionMetaObjectHandler`、租户拦截器与 `application.yml` 排除表、`script/sql` 多方言与迁移目录、`sys_notice` 无 `del_flag` 且 `tenant_id` 可空/带默认值。原包代码不作为新业务合规模板。
- **官方/成熟资料（已查证内容）**：[RuoYi-Vue-Plus 数据库设计](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/database.md)（审计字段、`del_flag` 建议默认 0）、[MP 封装](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/mybatis_plus.md)（官方允许注解/XML，本项目按用户硬约束收紧为仅 XML）、[参数校验](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/param_check.md)、[权限控制](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/permissions_control.md)、[分页](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/page.md)、[事务](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/explain/transaction.md)、[主键](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/explain/key.md)；[MyBatis FAQ](https://github.com/mybatis/mybatis-3/wiki/FAQ)（`${}` 注入风险）、[MyBatis 动态 SQL](https://mybatis.org/mybatis-3/dynamic-sql.html)；[Spring `@Transactional`](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/annotations.html)（代理与自调用、可见性）、[回滚规则](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/rolling-back.html)、[Bean Validation](https://docs.spring.io/spring-framework/reference/core/validation/beanvalidation.html)、[依赖注入](https://docs.spring.io/spring-framework/reference/core/beans/dependencies/factory-collaborators.html)；[OWASP SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)、[Query Parameterization](https://cheatsheetseries.owasp.org/cheatsheets/Query_Parameterization_Cheat_Sheet.html)、[Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)、[Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)；[Gitee RuoYi-TDesign](https://gitee.com/yixiacoco/ruoyi-tdesign)。
- **上一版代码规范吸收**：原链接工作区 v1.0.2 `02-代码规范.md` 的 SQL-01..06（SQL 只在 mapper XML、参数化、禁止 DDL、DELETE 白名单、写语句返回行数与 WHERE 条件）、TX-01..05（Service 事务、写后回读、并发/幂等、审计日志）、TEST-01..06（行为测试、必测项、隔离、不弱化测试、脱敏）、NO-01..08（无死代码、不吞异常、单一真相源、不泄露敏感信息）、可重跑检查与硬约束清单；本项目把其中“SQL 只在 mapper XML”从“手写 SQL”收紧为**所有应用 SQL**，并把旧规范中依赖具体旧技术栈/客户项目的字段、路径、方言与流程替换为当前 RuoYi-TDesign + 用户八字段/严格 MVC 规则。
- **待项目确认**：具体模块包名与业务命名、是否保留 `ServiceImpl` 继承（新代码建议不继承）、租户拦截器是否与显式 `tenant_id` 条件重复、审计字段由 XML 显式赋值还是依赖 MetaObjectHandler、逻辑删除唯一键策略、事务事件实现方式、性能/索引方案。未确认前按本规范保守实现并留测试/说明。

对照 [数据库规范](database.md)、[PC 规范](pc.md)、[小程序规范](miniapp.md) 与 [backend profile](../../profiles/backend/README.md)。
