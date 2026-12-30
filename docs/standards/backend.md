# Java 后端开发规范 · RuoYi-TDesign

**工作根 `ruoyi-tdesign/`。** 本文约束 `ruoyi-modules/` 等业务模块的新代码与代码审查，基于本地原包真实依赖与源码：[本地原包](../../scaffold/README.md) 根 `pom.xml` 为 `org.dromara:ruoyi-tdesign`，`revision=1.4.1`，Java 17、Spring Boot 3.5.10、MyBatis 3.5.19、MyBatis-Plus 3.5.16、PageHelper 2.1.0、Sa-Token 1.44.0、MapStruct Plus 1.5.0。参考 [RuoYi-Vue-Plus](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home) 的分层、多租户、BO/VO 与权限思想，**不把上游 5.X/6.X 当成本包版本，也不照搬上游或原包中的缺陷写法**。

**核心口径（已按用户纠正更新）：** 严格 MVC 单向分层不变；**单表增删改查、条件查询、分页、批量、逻辑删除直接使用脚手架封装的 MyBatis-Plus（`BaseMapperPlus`、`IService`/`ServiceImpl`、`LambdaQueryWrapper`/`Wrappers`、`PageQuery` 等）**；**复杂关联、复杂统计、特殊 SQL、自定义批量、逻辑恢复等自定义/手写 SQL 放 Mapper XML**。手写 SQL 只写 XML；禁止注解 SQL/Provider、Java 字符串 SQL、原始 JDBC/SqlSession、Wrapper 原始 SQL 片段、无条件的 Wrapper 更新/删除。新业务表八字段（含 `del_flag`）与逻辑删除规则不降级。

## 0. 约束来源、优先级与兼容边界

| 层级 | 内容 | 本项目的处理 |
| --- | --- | --- |
| 用户硬约束 | 严格 MVC 单向分层；单表操作使用脚手架 MyBatis-Plus 封装；复杂/自定义与所有手写 SQL 在 Mapper XML；新业务表统一八字段（`id/tenant_id/create_dept/create_by/create_time/update_by/update_time/del_flag`） | 最高优先级；不因脚手架存量、上游文档或“以前都手写 XML”降级或反转 |
| 仓库/项目规范 | 本文件、[数据库规范](database.md)、[PC 规范](pc.md)、[小程序规范](miniapp.md)、[backend profile](../../profiles/backend/README.md) | 新业务必须执行；与用户要求冲突时以用户要求为准 |
| 本地脚手架事实 | 版本、目录、`BaseMapperPlus`/`ServiceImpl`/`PageQuery`/`TableDataInfo`/`TenantEntity`/`InjectionMetaObjectHandler`/租户与数据权限插件、`script/sql` 与 Mapper XML 位置 | 决定路径、依赖、框架惯用法和兼容边界；**原包缺陷只作存量事实，不复制到新代码** |
| 通用工程建议 | MyBatis/MyBatis-Plus/Spring 官方文档、OWASP、Alibaba P3C 等公开资料 | 吸收正确性、安全、性能、可维护性与测试实践；格式与细节服从本包配置 |

**关于“所有 SQL 都放在 XML”与本轮纠正的协调：**

- 上一版把“手写 SQL 入 XML”误解成“连 MyBatis-Plus 封装的单表 CRUD/分页/条件查询/批量/逻辑删除也必须手写 XML”，导致禁用 `BaseMapperPlus`、`IService`/`ServiceImpl`、`LambdaQueryWrapper`、`PageQuery` 等脚手架能力，规范与脚手架脱节。本轮纠正为：**手写 SQL 只在 Mapper XML；框架封装生成/管理的单表 SQL 按其约定使用；复杂与自定义 SQL 仍放 Mapper XML。**
- 这并没有放宽安全边界：注解 SQL/Provider、Java 字符串 SQL、JdbcTemplate/SqlSession、Wrapper 中拼原始 SQL 片段、无条件 Wrapper 更新/删除、`${}` 注入、无 WHERE 的 XML 写语句仍被禁止或拦截。
- 旧版 `02-代码规范.md` 的 SQL-01..06、TX-01..05、TEST-01..06、NO-01..08 中“参数化、禁止 DDL、DELETE 白名单、写后回读、事务边界、行为测试、脱敏、单一真相源”等实质继续保留；只纠正其中被错误扩大化的“禁止框架封装”解释。

**新旧区别处理：**

- **新模块、新接口、新表、本次需求修改到的代码路径**：执行本规范全部约束。
- **原包已有但不在本次范围的代码**：作为框架惯用法与兼容事实参考，例如 `SysNoticeServiceImpl extends ServiceImpl`、`ISysNoticeService extends IService`、`SysNoticeMapper extends BaseMapperPlus`、`TestDemoServiceImpl` 注入 `TestDemoMapper` 并使用 `Wrappers.lambdaQuery()/selectVoPage/TableDataInfo.build`、`TestDemoMapper.customPageList` 用 `Page` + `Wrapper` 配合 XML `${ew.customSqlSegment}`。原包同时存在不能照抄的缺陷（见第 11 节），不能把“原包也这样”当新代码豁免。
- **例外**：纯关系表、非租户全局表、非 MySQL 方言、历史表迁移等必须在技术方案中说明范围与理由，并经人工确认；静态门禁可用显式参数/模式处理，但不得默认放开。

## 1. 架构与职责边界（严格 MVC）

```mermaid
flowchart LR
  C["Controller<br/>参数绑定/校验/鉴权/统一响应"] --> SI["Service 接口<br/>业务用例契约"]
  SI --> SIMP["ServiceImpl<br/>业务规则/事务/转换/幂等"]
  SIMP --> MI["Mapper 接口<br/>BaseMapperPlus + 手写方法"]
  MI --> MP["MyBatis-Plus<br/>单表 CRUD/条件/分页/批量/逻辑删除"]
  MI --> XML["Mapper XML<br/>关联/统计/特殊 SQL/恢复等手写 SQL"]
  SIMP -. 读写 .-> DOM["Entity / Query / BO / VO"]
  C -. 只接收/返回 .-> DOM
```

**单向调用：Controller → Service 接口 → ServiceImpl → Mapper 接口 →（MyBatis-Plus 内置单表 SQL / Mapper XML）。** 不允许反向依赖、跨层调用或绕过 Service 接口直接访问数据层。

| 层 | 真实路径示例（系统公告/测试单表） | 只负责 | 禁止 |
| --- | --- | --- | --- |
| Controller | `ruoyi-modules/ruoyi-system/src/main/java/org/dromara/system/controller/system/SysNoticeController.java`、`ruoyi-modules/ruoyi-demo/.../controller/TestDemoController.java` | `@Validated`、`@RestController`、路由、`@SaCheckPermission`、`@Log`/`@RepeatSubmit`、调用 Service 接口、统一响应包装 | 写业务规则、直接调 Mapper、注入 `*ServiceImpl`、声明事务、拼 Wrapper/SQL、把 Entity 当入参/返回值、吞异常/伪造成功 |
| Service 接口 | `.../service/ISysNoticeService.java`、`.../service/ITestDemoService.java` | 暴露业务用例契约（Query/BO 入参，VO/结果返回）；可按脚手架风格继承 `IService<Entity>`（如 `ISysNoticeService extends IService<SysNotice>`），也可不继承（如 `ITestDemoService`） | 依赖 Controller/Mapper 实现；在接口中写数据访问逻辑 |
| ServiceImpl | `.../service/impl/SysNoticeServiceImpl.java`、`TestDemoServiceImpl.java` | 业务校验、权限/租户/数据范围、BO/Entity/VO 转换、事务边界、幂等与并发、写后回读、审计日志、提交后事件；可继承 `ServiceImpl<Mapper, Entity>`（`SysNoticeServiceImpl`），也可直接注入 Mapper（`TestDemoServiceImpl`） | 在 Controller 层编排业务；返回裸 Entity 给前端；空 catch/静默降级；自调用事务；在 Wrapper 中拼原始 SQL |
| Mapper 接口 | `.../mapper/SysNoticeMapper.java`、`TestDemoMapper.java` | 继承 `BaseMapperPlus<Entity, VO>` 获得单表 CRUD/VO 转换/批量能力；声明手写/自定义数据访问方法（对应 XML 语句 id）；可用 `@DataPermission` 标注数据权限 | 写业务逻辑；依赖 Service/Controller；使用 `@Select/@Update/@Insert/@Delete` 或 `@*Provider` 注解 SQL；在接口 default 方法中写原始 SQL 字符串 |
| Mapper XML | `ruoyi-modules/ruoyi-system/src/main/resources/mapper/system/SysNoticeMapper.xml`、`ruoyi-demo/.../mapper/TestDemoMapper.xml` | **手写/自定义 SQL 的唯一位置**：多表关联、复杂统计/聚合、特殊 SQL（upsert/CTE/窗口函数/数据库函数）、精确列/别名控制、自定义批量、逻辑恢复、物理删除白名单等 | 字符串拼接、非白名单 `${}`、`SELECT *`、无 WHERE 更新/删除、DDL、在 Java 中写 SQL |
| 模型 | `domain/SysNotice.java`、`domain/query/*Query.java`、`domain/bo/*Bo.java`、`domain/vo/*Vo.java` | Entity 表达表结构（`@TableName/@TableId/@TableLogic/@TableField(fill=...)`、可继承 `TenantEntity`）；Query 只承载查询条件；BO 限制写字段并带分组校验；VO 只暴露展示字段 | 用 Entity 直接当 Controller 入参/出参；Query/BO/VO 大而全复用；泄露敏感列；把客户端传入的 `tenantId/createBy/updateBy/delFlag/id` 当可信值 |

**对象与边界规则：**

1. Controller 只接收 Query/BO（或路径/查询参数）并返回 `R<T>`、`TableDataInfo<T>`、`PageResult<T>` 或流式响应；列表返回顶层 `rows/total/code/msg`，详情/写操作返回 `R<T>`，不要二次套壳。
2. 实体只表达表结构，不依赖 Web/Service/Mapper；租户、审计、逻辑删除字段由服务端补齐，**不信任客户端传入的 `tenantId/createBy/updateBy/delFlag/id`**。
3. 参数校验在 Controller 入口用 `@Validated` 开启，写接口的 `@RequestBody` BO 用 `@Validated(AddGroup.class/EditGroup.class)` 分组；字段约束写在 BO（`@NotBlank/@NotNull/@Size/@Pattern` 等），业务规则校验在 Service 入口；不要用 `Map/Object/String/JsonNode` 接收结构化写请求。
4. 事务只放在 ServiceImpl 的 public 实例方法；Controller 不声明 `@Transactional/@DSTransactional`；`private/static/final` 方法上的事务不生效；同类自调用不会经过代理（Spring 官方明确说明），需要事务的调用拆到另一个 bean 或由外层入口统一事务。
5. 权限在 Controller 端点校验（`@SaCheckPermission("module:business:action")` 三段式，读/详情/导出也要校验；公开接口显式 `@SaIgnore`），业务数据范围在 Service 复核；前端按钮权限只控制显隐，不替代后端鉴权。
6. 响应与异常走统一处理，错误码/提示可解释；禁止把堆栈、连接串、SQL、令牌、个人敏感信息返回前端或写入日志。

**正例（系统公告风格：Controller → Service 接口 → ServiceImpl → BaseMapperPlus/Wrapper/PageQuery + 自定义 XML）：**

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
    public TableDataInfo<SysNoticeVo> list(SysNoticeQuery query, PageQuery pageQuery) {
        return noticeService.queryPageList(query, pageQuery);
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
public class SysNoticeServiceImpl extends ServiceImpl<SysNoticeMapper, SysNotice>
        implements ISysNoticeService {

    @Override
    public TableDataInfo<SysNoticeVo> queryPageList(SysNoticeQuery query, PageQuery pageQuery) {
        LambdaQueryWrapper<SysNotice> wrapper = Wrappers.lambdaQuery();
        wrapper.like(StringUtils.isNotBlank(query.getNoticeTitle()), SysNotice::getNoticeTitle, query.getNoticeTitle());
        wrapper.eq(StringUtils.isNotBlank(query.getNoticeType()), SysNotice::getNoticeType, query.getNoticeType());
        wrapper.eq(StringUtils.isNotBlank(query.getStatus()), SysNotice::getStatus, query.getStatus());
        wrapper.orderByDesc(SysNotice::getCreateTime);
        Page<SysNoticeVo> page = baseMapper.selectVoPage(pageQuery.build(), wrapper);
        return TableDataInfo.build(page);
    }

    @Override
    public SysNoticeVo selectNoticeById(Long noticeId) {
        SysNoticeVo vo = baseMapper.selectVoById(noticeId);
        if (vo == null) {
            throw new ServiceException("公告不存在或无权访问");
        }
        return vo;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void insertNotice(SysNoticeBo bo) {
        SysNotice entity = MapstructUtils.convert(bo, SysNotice.class);
        entity.setTenantId(TenantHelper.getTenantId());
        boolean saved = save(entity);
        if (!saved) {
            throw new ServiceException("新增公告失败");
        }
        bo.setNoticeId(entity.getNoticeId());
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public boolean updateNotice(SysNoticeBo bo) {
        SysNotice entity = MapstructUtils.convert(bo, SysNotice.class);
        entity.setTenantId(TenantHelper.getTenantId());
        boolean updated = updateById(entity);
        if (!updated) {
            throw new ServiceException("公告不存在、已删除或无权修改");
        }
        return true;
    }
}
```

> 上例的单表分页/详情/新增/修改由 `BaseMapperPlus`、`IService`/`ServiceImpl`、`LambdaQueryWrapper`、`PageQuery` 完成，不需要手写 XML；若公告列表需要“公告 + 创建人姓名 + 部门”的关联查询或阅读统计，则在 `SysNoticeMapper` 声明 `queryList(SysNoticeQuery query)`/`countReadStat(...)` 等方法并在 `SysNoticeMapper.xml` 实现（原包 `SysNoticeMapper.xml` 的 `queryList` 即此模式）。`SysNotice` 是新表时必须按八字段建模（原包 `sys_notice` 缺 `del_flag`、`tenant_id` 可空是存量事实，不照抄）。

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

// 反例 2：吞异常/失败返回成功（框架封装不是问题，错误处理才是）
public boolean update(SysNoticeBo bo) {
    try {
        return updateById(MapstructUtils.convert(bo, SysNotice.class));
    } catch (Exception e) {
        return true;
    }
}

// 反例 3：同类自调用导致 @Transactional 不生效
public void outer() { this.inner(); }
@Transactional(rollbackFor = Exception.class)
public void inner() { /* 多次写操作 */ }
```

## 2. 框架惯用法：脚手架封装的 MyBatis-Plus

### 2.1 本包真实能力地图

| 能力 | 本包真实类/配置 | 使用要点 |
| --- | --- | --- |
| Mapper 基类 | `org.dromara.common.mybatis.core.mapper.BaseMapperPlus<T, V> extends BaseMapper<T>` | 单表 CRUD、VO 转换、分页、批量、计数；`selectVoById/selectVoByIds/selectVoByMap/selectVoOne/selectVoList/selectVoPage/selectObjs`；`insertBatch/updateBatchById/insertOrUpdateBatch`（可传 `batchSize`）；`selectList()` 默认查询 |
| Service 基类 | `com.baomidou.mybatisplus.extension.service.IService<T>` / `ServiceImpl<M, T>` | `save/saveBatch/saveOrUpdate/updateById/updateBatchById/remove/removeById/removeByIds/getById/list/page/count/lambdaQuery/lambdaUpdate` 等；`ServiceImpl` 内置 `baseMapper` 字段；可按脚手架风格继承，也可直接注入 Mapper（`TestDemoServiceImpl`） |
| Wrapper | `LambdaQueryWrapper`/`LambdaUpdateWrapper`/`Wrappers`（MyBatis-Plus 3.5.16） | 单表条件、排序、更新、删除、存在性判断；优先 Lambda 方法引用（`SysNotice::getStatus`）；条件参数用布尔重载；不拼原始 SQL 片段 |
| 分页/排序 | `org.dromara.common.mybatis.core.page.PageQuery`、`SortQuery`、`TableDataInfo` | 两条路径：① `PageQuery.build()` → `Page<T>` + `selectVoPage`/自定义 `Page` 方法 → `TableDataInfo.build(page)`（MyBatis-Plus 分页插件）；② `PageQuery.of(() -> mapper.queryList(query))` / `PageQuery.of(pageNum,pageSize).execute(...)`（内部 PageHelper）返回 `TableDataInfo`；排序可 `SortQuery.of(...)` 或 Wrapper `orderBy`，动态排序字段必须白名单 |
| 逻辑删除 | `@TableLogic` + `application.yml`/`common-mybatis.yml`：`enableLogicDelete: true`、`logicDeleteValue: 1`、`logicNotDeleteValue: 0`；实体 `delFlag` | 内置 `deleteById/deleteByIds/removeById/removeByIds` 自动逻辑删除；内置查询自动加 `del_flag = 0`；恢复需显式 XML（内置更新/查询默认带 `del_flag='0'` 条件，匹配不到已删除行）；自定义 XML 需显式过滤/写入 |
| 主键 | `IdType.ASSIGN_ID` 全局雪花 ID；`MybatisPlusConfig.idGenerator()` 使用 `DefaultIdentifierGenerator(NetUtil.getLocalhost())` | MP 内置 `insert/save/insertBatch` 自动生成雪花 ID；自定义 XML `insert` 必须显式设置 `id`（可注入 `IdentifierGenerator` 调 `nextId(entity)`，或与项目一致的雪花生成器），不得使用 `AUTO_INCREMENT` |
| 审计填充 | `InjectionMetaObjectHandler`：插入填 `createTime/updateTime/createBy/updateBy/createDept/version` 与逻辑未删除值；更新填 `updateTime/updateBy` | 实体字段加 `@TableField(fill = FieldFill.INSERT)` / `INSERT_UPDATE`；MP 内置 `save/updateById` 自动触发；自定义 XML 需显式写入审计字段，或经真实项目测试确认 MetaObjectHandler 对实体参数生效后再依赖（不猜测） |
| 租户 | `TenantEntity`（`tenantId`）、`TenantLineInnerInterceptor`（`tenant.enable: true`，排除表见 `application.yml`）、`TenantHelper`/`@IgnoreTenant` | 新业务表 `tenant_id varchar(20) NOT NULL`，实体继承 `TenantEntity` 或声明 `tenantId`；Service 不信任客户端 `tenantId`，从 `TenantHelper.getTenantId()`/登录上下文取值；内置 SQL 由租户拦截器注入条件；自定义 XML 显式带 `tenant_id` 并用真实 SQL 日志核对是否与拦截器重复/遗漏 |
| 数据权限 | `@DataPermission` + `PlusDataPermissionInterceptor`；`@DataColumn(key=..., value=...)` | 需要按部门/用户数据范围过滤的 Mapper 方法（含覆盖的 `selectByIds/updateById/selectVoPage/selectVoList`）按原包 `TestDemoMapper`/`SysDeptMapper` 模式标注，并用真实 SQL/越权用例验证 |
| 对象转换 | `MapstructUtils.convert(bo, Entity.class)` / `convert(list, Vo.class)` | BO→Entity、Entity→VO 显式转换；不要用 Entity 直接接参/返回；MapStruct Plus 映射字段变化时检查编译生成与测试 |
| 响应 | `R<T>`（`code/msg/data`）、`TableDataInfo<T>`（`total/rows/code/msg/pageNum/pageSize`）、`BigNumberSerializer` | 列表直接返回 `TableDataInfo`，详情/写返回 `R`；Long 超出 JS 安全整数范围时序列化为字符串（阈值 `±9007199254740991`），前端按真实契约处理 |

### 2.2 单表操作正例

```java
// Mapper：只继承 BaseMapperPlus 即可获得单表能力；自定义 SQL 才声明方法并在 XML 实现
@Mapper
public interface NoticeReadMapper extends BaseMapperPlus<NoticeRead, NoticeReadVo> {
    List<NoticeReadStatVo> selectReadStat(@Param("tenantId") String tenantId);
    int restoreById(@Param("id") Long id, @Param("tenantId") String tenantId);
}
```

```java
@Service
public class NoticeReadServiceImpl extends ServiceImpl<NoticeReadMapper, NoticeRead>
        implements INoticeReadService {

    @Override
    public TableDataInfo<NoticeReadVo> queryPageList(NoticeReadQuery query, PageQuery pageQuery) {
        LambdaQueryWrapper<NoticeRead> wrapper = Wrappers.lambdaQuery();
        wrapper.eq(query.getNoticeId() != null, NoticeRead::getNoticeId, query.getNoticeId());
        wrapper.eq(query.getUserId() != null, NoticeRead::getUserId, query.getUserId());
        wrapper.between(query.getBeginTime() != null && query.getEndTime() != null,
                NoticeRead::getReadTime, query.getBeginTime(), query.getEndTime());
        wrapper.orderByDesc(NoticeRead::getReadTime);
        Page<NoticeReadVo> page = baseMapper.selectVoPage(pageQuery.build(), wrapper);
        return TableDataInfo.build(page);
    }

    @Override
    public NoticeReadVo queryById(Long id) {
        NoticeReadVo vo = baseMapper.selectVoById(id);
        if (vo == null) {
            throw new ServiceException("阅读记录不存在或无权访问");
        }
        return vo;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void insert(NoticeReadBo bo) {
        NoticeRead entity = MapstructUtils.convert(bo, NoticeRead.class);
        entity.setTenantId(TenantHelper.getTenantId());
        if (!save(entity)) {
            throw new ServiceException("新增阅读记录失败");
        }
        bo.setId(entity.getId());
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void saveBatchRead(List<NoticeReadBo> list) {
        List<NoticeRead> entities = MapstructUtils.convert(list, NoticeRead.class);
        for (NoticeRead entity : entities) {
            entity.setTenantId(TenantHelper.getTenantId());
        }
        if (!baseMapper.insertBatch(entities, 500)) {
            throw new ServiceException("批量新增阅读记录失败");
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void deleteByIds(List<Long> ids) {
        if (ids == null || ids.isEmpty()) {
            throw new ServiceException("删除ID不能为空");
        }
        if (!removeByIds(ids)) {
            throw new ServiceException("删除失败或记录已删除");
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void restore(Long id) {
        int rows = baseMapper.restoreById(id, TenantHelper.getTenantId());
        if (rows != 1) {
            throw new ServiceException("记录不存在、未删除或无权恢复");
        }
    }

    @Override
    public List<NoticeReadStatVo> stat() {
        return baseMapper.selectReadStat(TenantHelper.getTenantId());
    }
}
```

> 说明：`insertBatch(entities, 500)` 来自 `BaseMapperPlus`（内部委托 `Db.saveBatch`），批量大小按数据库与事务大小调整；`restoreById` 与 `selectReadStat` 是手写/自定义 SQL，在 `NoticeReadMapper.xml` 实现。逻辑删除后普通 `selectVoById/selectVoList/selectVoPage` 不会返回已删除行（`@TableLogic` 自动加条件），恢复必须走显式 XML。

### 2.3 什么时候用 MyBatis-Plus，什么时候写 Mapper XML

| 场景 | 首选 | 说明 |
| --- | --- | --- |
| 按主键/主键集合查、增、改、逻辑删；单表简单条件、分页、计数、存在性判断 | `BaseMapperPlus`/`IService`/`ServiceImpl` + Wrapper + `PageQuery` | 脚手架惯用法；不要求写 XML；不要用 `JdbcTemplate`/注解 SQL 绕开 |
| 按实体集合批量插入/更新/插入或更新 | `BaseMapperPlus.insertBatch/updateBatchById/insertOrUpdateBatch` 或 `IService.saveBatch/updateBatchById` | 简单批量优先封装；超大列表分批并核对事务/性能 |
| 多表 JOIN、关联展示字段（如创建人姓名/部门名）、子查询、UNION、复杂统计/聚合/分组、窗口函数、CTE、数据库特有函数/upsert、精确列/别名/索引优化 | Mapper XML 手写 SQL | 在 Mapper 接口声明方法并在 XML 实现；`SQL-XML-006` 要求手写方法有对应语句 |
| 自定义批量 SQL（按特定列插入/冲突更新/批量回填/批量状态变更） | Mapper XML `<foreach>`/`<choose>` + `#{}` | 不用 `${}` 展开；核对批量大小、事务与数据库方言 |
| 逻辑删除/恢复、物理删除白名单、需要显式前置状态/审计字段的更新 | 删除可用内置 `removeById/removeByIds/deleteById/deleteByIds`；恢复/物理删除/特殊状态更新用 Mapper XML | 内置逻辑删除自动写 `del_flag=1`；恢复需显式 `where del_flag='1'`；物理删除必须白名单+审批+审计 |
| 需要按部门/用户数据范围、租户特殊忽略/动态租户、复杂权限 SQL | Wrapper + `@DataPermission`/`TenantHelper`，或 Mapper XML | 用真实 SQL 日志/越权用例验证；不重复也不遗漏租户条件 |
| 需要强类型 VO 映射、MapStruct 转换 | `selectVo*`/`MapstructUtils.convert` | 避免 Entity 直接暴露；复杂联表结果用 VO + XML `resultType/resultMap` |

### 2.4 Wrapper 规则

- **允许且推荐**：`Wrappers.lambdaQuery()`/`new LambdaQueryWrapper<>()` 的方法引用条件（`eq/ne/gt/ge/lt/le/like/between/in/isNull/orderByAsc/orderByDesc` 等）；条件参数用布尔重载（`wrapper.eq(cond, Entity::getField, value)`），避免手工 `if` 拼链导致空条件误写。
- **禁止原始 SQL 片段**：`.last(...)`、`.inSql(column, sql)`/`.notInSql(column, sql)` 字符串 SQL、`.having(...)`、`.setSql(...)`、`.apply("...")`/`.exists("...")`/`.notExists("...")` 中的 SQL 片段。复杂条件/子查询写 Mapper XML；普通 `.exists()` 无参布尔查询是允许的（脚手架 `SysConfigServiceImpl`/`SysMessageConfigServiceImpl` 等使用）。
- **禁止拼接用户输入到列名/排序/表名**：Wrapper 的字符串列名只用于代码内固定常量；动态排序列必须服务端白名单映射；不要把请求参数 `orderByColumn/isAsc` 直接传给 `.orderBy...`、`.last` 或 XML `${}`。
- **禁止无条件更新/删除**：`delete/remove/update` 必须带业务键/租户/前置状态条件；禁止 `baseMapper.delete(null)`、`delete(new LambdaQueryWrapper<>())`、`update(entity, null)`、`update(entity, new LambdaUpdateWrapper<>())`、`lambdaUpdate().set(...).update()` 这类空条件写操作（`BE-SQL-003`）。清理/清空类接口必须显式白名单、权限与人工评审。
- **租户与逻辑删除**：内置查询/删除已由 `TenantLineInnerInterceptor` 和 `@TableLogic` 注入租户/删除条件；不要在 Wrapper 中无验证地重复加 `tenant_id`/`del_flag`（可能重复但通常等价；是否重复/遗漏以真实 SQL 日志核对）。自定义 XML 则需要显式处理，见第 3 节。
- **字符串列名安全**：`eq("status", value)` 中的 `"status"` 是静态字符串，不是注入；但仍优先方法引用，避免重构后列名错误。值参数一律通过 Wrapper 参数绑定，不拼字符串。

### 2.5 分页、排序、批量与逻辑删除细节

- **分页响应**：列表返回 `TableDataInfo<T>`（顶层 `rows/total/code/msg`），不要返回 `R<TableDataInfo<T>>` 二次包装。使用 `PageQuery` 绑定请求参数（默认 `pageNum=1/pageSize=10`），对 `pageSize` 设上限（如按项目约定/配置），防止超大分页拖垮数据库。
- **两种分页路径**：
  1. MyBatis-Plus 分页插件：`PageQuery.build()` 生成 `Page<T>`，传给 `BaseMapperPlus.selectVoPage(page, wrapper)` 或自定义 Mapper 方法 `Page<Vo> selectXxxPage(@Param("page") Page<?> page, @Param("ew") Wrapper<?> wrapper)`（XML 可用 `${ew.customSqlSegment}`，但 Wrapper 必须由代码构造参数化条件，不能来自用户 SQL 字符串），再 `TableDataInfo.build(page)`。
  2. PageHelper 路径：`PageQuery.of(() -> mapper.queryList(query))` 或 `PageQuery.of(pageNum, pageSize).execute(...)` 返回 `TableDataInfo`（原包 `SysNoticeServiceImpl.queryPageList` 模式）。业务代码不要直接调用 `PageHelper.startPage`（`BE-PAGE-001` 会拦截，框架 `PageQuery` 实现除外）。
- **排序**：优先在 Service 内固定 `orderByDesc(Entity::getCreateTime)` 等安全排序；若前端可传排序，必须使用服务端白名单/`SortQuery` 的安全校验（原包 `SortQuery` 对 `orderByColumn/isAsc` 做正则/转义校验，仍建议业务白名单），禁止把原始请求值拼进 XML `${}` 或 `.last`。
- **批量**：小批量直接 `saveBatch`/`insertBatch`；大批量分批提交（如 500/1000 一批）并核对事务边界与数据库参数上限；批量失败要整体回滚或按业务返回失败项，不能部分成功仍报整体成功；`BaseMapperPlus` 批量方法内部走 `Db`，业务代码优先用这些封装而不是到处直接 `Db.*`。
- **逻辑删除与恢复**：
  - 新表统一 `del_flag char(1) NOT NULL DEFAULT '0'`，实体 `@TableLogic private String delFlag;`（原包 `TestDemo` 用 `Long` 是存量差异，新代码按 `char(1)` 用 `String`）。
  - 内置 `deleteById/deleteByIds/removeById/removeByIds` 生成逻辑删除；内置查询自动加 `del_flag='0'`；插入时 `InjectionMetaObjectHandler` 补逻辑未删除值（前提是实体字段有 `@TableLogic`/填充配置，需测试确认）。
  - 恢复不能依赖普通 `updateById`/Wrapper 更新（默认带 `del_flag='0'` 条件，匹配不到已删除行）；用 Mapper XML `restoreById` 显式 `set del_flag='0' ... where id=#{id} and tenant_id=#{tenantId} and del_flag='1'`，并校验影响行数。
  - 物理删除只允许归档/清理/合规白名单场景，走专用 XML/脚本并带 WHERE、审批、备份与审计；业务删除接口默认逻辑删除。
  - 唯一索引与逻辑删除的冲突（删除后重建）按 [数据库规范](database.md) 评估归档表/恢复前校验/删除序列等方案，不擅自改 `del_flag` 类型。

### 2.6 反例

```java
// 反例 1：Wrapper 拼原始 SQL 片段（注入风险/绕过 XML 规范）
new LambdaQueryWrapper<SysNotice>().last("limit 1");
new LambdaQueryWrapper<SysNotice>().inSql("id", "select id from sys_notice where status = " + status);
new LambdaQueryWrapper<SysNotice>().apply("date_format(create_time,'%Y-%m-%d') = '" + day + "'");

// 反例 2：无条件更新/删除（全表误改/误删）
baseMapper.delete(null);
baseMapper.delete(new LambdaQueryWrapper<>());
baseMapper.update(entity, null);
baseMapper.update(entity, new LambdaUpdateWrapper<>());
lambdaUpdate().set(SysNotice::getStatus, "0").update();

// 反例 3：注解 SQL / Provider / Java 字符串 SQL / JDBC
@Select("select id, notice_title from sys_notice where del_flag = '0'")
List<SysNoticeVo> listAll();
@SelectProvider(type = NoticeSqlProvider.class, method = "list")
List<SysNoticeVo> listByProvider(NoticeQuery query);
jdbcTemplate.query("select id from sys_notice where notice_title = ?", ...);

// 反例 4：动态排序字段直接透传
wrapper.orderByAsc(query.getOrderByColumn()); // 未白名单校验
// 或 XML: order by ${orderByColumn} ${isAsc}
```

## 3. 手写 SQL 与 Mapper XML

**硬规则：手写/自定义 SQL 只写在 Mapper XML（`ruoyi-modules/**/src/main/resources/mapper/**/*Mapper.xml`），不要在 Java 中写 SQL 文本。** 单表内置操作由 MyBatis-Plus 生成，不需要也不应该为过测而手写 XML；复杂/自定义 SQL 必须显式声明在 Mapper 接口并在 XML 实现。

| 禁止项 | 具体表现 | 正确做法 |
| --- | --- | --- |
| Java 注解 SQL/Provider | `@Select/@Update/@Insert/@Delete`、`@SelectProvider/@UpdateProvider/@InsertProvider/@DeleteProvider` | Mapper 接口只声明方法；SQL 写 XML |
| Java 字符串 SQL | Service/Controller/工具类/Mapper default 方法中拼接 `"select ..."`、`"update ... set"`、`"delete from ..."` 等；`String.format`/`+` 拼 SQL | 手写 SQL 移入 XML，用 `#{}` 绑定；单表改用 Wrapper/BaseMapperPlus |
| 原始 JDBC/SqlSession | `JdbcTemplate`/`NamedParameterJdbcTemplate`/`SqlSession` 执行业务查询/更新（健康检查/数据源元数据等基础设施不得新增业务 SQL） | 业务数据访问走 Mapper/Service；配置类仅装配数据源/JdbcTemplate 不报 |
| 直接 `Db.*` 绕过封装 | 在业务代码中大量直接 `Db.saveBatch/updateById/getById` 替代注入的 Mapper/IService | 优先 `BaseMapperPlus`/`IService`/`ServiceImpl`；批量用其封装方法；框架内部 `BaseMapperPlus` 使用 `Db` 不属业务绕过 |
| Wrapper 原始 SQL 片段 | `.last/.inSql/.notInSql/.having/.setSql` 字符串 SQL、`.apply/.exists/.notExists` 含 SQL 片段 | 参数化 Wrapper 方法；复杂 SQL 写 XML |
| 无条件 Wrapper 写操作 | `delete/remove/update` 传 `null`/空 Wrapper、lambda 链无条件 `.update()/.remove()` | 补业务键/租户/前置状态条件或 XML 显式 WHERE |
| XML 绕过参数化 | `${...}` 拼接用户输入/表名/列名/排序；把 `${}` 当动态列工具 | 只用 `#{}`；排序列/表名服务端白名单映射；`${ew.customSqlSegment}` 仅限代码构造的参数化 Wrapper |
| XML 危险语句 | `SELECT *`/`t.*`；`<update>/<delete>` 无 `WHERE`；XML 中出现 DDL（`CREATE/ALTER/DROP/TRUNCATE`） | 显式列名；写操作带业务键/租户/前置状态 WHERE；DDL 放 `script/sql` 迁移 |
| 方法/XML 不一致 | Mapper 手写方法无 XML 语句 id；namespace 不匹配；XML 语句 id 与签名错位 | `namespace` = Mapper 接口全限定名；每个手写抽象方法在 XML 有唯一语句 id；继承/覆盖的 `BaseMapperPlus`/`IService` 内置方法由框架注入，不要求 XML |

**XML 编写规则：**

- 值参数全部 `#{}`；`LIKE` 用 `concat('%', #{keyword}, '%')` 或服务端拼接通配符；动态条件用 `<where>/<if>/<choose>/<foreach>`；批量用 `<foreach>` + `#{}`，大列表分批。
- 业务表查询显式过滤 `tenant_id` 与 `del_flag = '0'`（或经实测确认租户拦截器只注入一次；不能两处都漏）；写操作带 `tenant_id` 和前置状态，返回受影响行数并在 Service 回读/判断。
- 动态排序禁止 `ORDER BY ${orderByColumn}`；在 Service 做字段白名单映射或 `<choose>` 固定分支。真实风险可参考 [CVE-2025-9412](https://www.cve.org/CVERecord?id=CVE-2025-9412)（`orderByColumn/isAsc` 注入）与 [CVE-2026-38812](https://github.com/advisories/GHSA-x5vx-6h7v-vj45)（动态建表注入）；MyBatis 官方 [FAQ](https://github.com/mybatis/mybatis-3/wiki/FAQ) 明确 `${}` 是字符串替换。
- 需要 MyBatis-Plus 分页 + 自定义 SQL 时，Mapper 方法首参用 `Page`，条件 Wrapper 用 `@Param("ew")`，XML 中用 `${ew.customSqlSegment}`（允许白名单）或显式 `<if>`；前者必须确保 Wrapper 在 Service 代码中构造，不能接受前端传入 SQL 片段。原包 `TestDemoMapper.xml` 的 `SELECT *` 属于存量写法，新代码显式列名。
- 自定义 XML `insert` 必须显式设置 `id`、`tenant_id`、`del_flag`、审计字段（或验证 MetaObjectHandler 对实体参数生效）；`update` 必须带 `WHERE` 且不得顺手改 `del_flag`（删除/恢复独立语句）；`delete` 仅白名单物理删除。
- Mapper XML 只允许应用 DML；DDL/迁移放 `ruoyi-tdesign/script/sql/` 并按 [数据库规范](database.md) 评审。

**正例：Mapper 接口 + XML（关联/统计/恢复/批量手写 SQL）：**

```java
@Mapper
public interface NoticeReadMapper extends BaseMapperPlus<NoticeRead, NoticeReadVo> {

    List<NoticeReadVo> selectPageList(@Param("query") NoticeReadQuery query,
                                      @Param("tenantId") String tenantId);

    NoticeReadStatVo selectStat(@Param("tenantId") String tenantId, @Param("noticeId") Long noticeId);

    int restoreById(@Param("id") Long id, @Param("tenantId") String tenantId,
                    @Param("updateBy") Long updateBy, @Param("updateTime") Date updateTime);

    int insertNoticeReadBatch(@Param("list") List<NoticeRead> list);
}
```

```xml
<mapper namespace="org.dromara.system.mapper.NoticeReadMapper">

    <sql id="readColumns">
        nr.id, nr.tenant_id, nr.notice_id, nr.user_id, nr.read_time,
        nr.create_dept, nr.create_by, nr.create_time, nr.update_by, nr.update_time
    </sql>

    <select id="selectPageList" resultType="org.dromara.system.domain.vo.NoticeReadVo">
        select <include refid="readColumns"/>, n.notice_title, u.user_name as user_name
        from biz_notice_read nr
        left join sys_notice n on n.notice_id = nr.notice_id and n.tenant_id = nr.tenant_id
        left join sys_user u on u.user_id = nr.user_id
        <where>
            nr.tenant_id = #{tenantId}
            and nr.del_flag = '0'
            <if test="query.noticeId != null">and nr.notice_id = #{query.noticeId}</if>
            <if test="query.userId != null">and nr.user_id = #{query.userId}</if>
            <if test="query.beginTime != null">and nr.read_time &gt;= #{query.beginTime}</if>
            <if test="query.endTime != null">and nr.read_time &lt;= #{query.endTime}</if>
        </where>
        order by nr.read_time desc, nr.id desc
    </select>

    <select id="selectStat" resultType="org.dromara.system.domain.vo.NoticeReadStatVo">
        select count(*) as read_count, count(distinct nr.user_id) as user_count
        from biz_notice_read nr
        where nr.tenant_id = #{tenantId}
          and nr.del_flag = '0'
          <if test="noticeId != null">and nr.notice_id = #{noticeId}</if>
    </select>

    <update id="restoreById">
        update biz_notice_read
        set del_flag = '0', update_by = #{updateBy}, update_time = #{updateTime}
        where id = #{id}
          and tenant_id = #{tenantId}
          and del_flag = '1'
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
</mapper>
```

**反例：**

```java
// 反例 1：注解 SQL / Provider
@Select("select * from sys_notice where del_flag = '0'")
List<SysNoticeVo> listAll();
@SelectProvider(type = NoticeSqlProvider.class, method = "list")
List<SysNoticeVo> listByProvider(NoticeQuery query);

// 反例 2：Java 字符串 SQL / JDBC
String sql = "select id from sys_notice where notice_title = '" + title + "'";
jdbcTemplate.query(sql, ...);

// 反例 3：XML 注入/全表更新
// <select id="list">select id from sys_notice order by ${orderByColumn} ${isAsc}</select>
// <update id="updateAll">update sys_notice set status = 0</update>
```

## 4. 正确性：事务、校验、幂等/并发、异常与响应

### 4.1 事务与写操作

- 写用例在 ServiceImpl 的 public 实例方法标注 `@Transactional(rollbackFor = Exception.class)`；只读事务可 `@Transactional(readOnly = true)`；多数据源按框架约定用 `@DSTransactional`；任一环节异常整体回滚。
- 事务边界放在 Service 入口，不要放在 Controller；`private/static/final` 方法上的事务不生效；同类自调用不经过代理；长事务里不要做远程调用、文件 IO、消息发送等不可控操作。
- **写后回读/行数检查**：`save/updateById/removeById/removeByIds/insertBatch` 返回布尔，`baseMapper.insert/updateById/deleteById/deleteByIds`/自定义 XML 返回影响行数；`false`/`0` 必须区分“不存在/已删除/无权/状态已变化”，不得当成功返回。关键写后回读状态/审计字段；结果未知返回明确状态，不自动重试。
- **幂等/并发**：重复提交用 `@RepeatSubmit` + 业务唯一约束/前置状态/乐观锁（`@Version` + `OptimisticLockerInnerInterceptor`）；更新条件带前置状态，保证并发只有一个请求生效；不要只靠前端防重。`@RepeatSubmit` 是辅助，不替代数据库约束/条件更新。
- **外部事件/通知**：事务提交后再发送消息/事件（事务事件/`TransactionSynchronization`），失败补偿/重试有记录；不要在 Controller 里编排业务，也不要在事务回滚前发脏消息。

```java
@Service
public class NoticeReadServiceImpl extends ServiceImpl<NoticeReadMapper, NoticeRead>
        implements INoticeReadService {

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void markRead(NoticeReadBo bo) {
        NoticeRead entity = MapstructUtils.convert(bo, NoticeRead.class);
        entity.setTenantId(TenantHelper.getTenantId());
        boolean saved = save(entity);
        if (!saved) {
            throw new ServiceException("记录阅读失败");
        }
        // 写后回读：确认记录存在且可读；若需发事件，用提交后回调
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void updateReadTime(Long id, Date readTime) {
        boolean updated = lambdaUpdate()
                .set(NoticeRead::getReadTime, readTime)
                .eq(NoticeRead::getId, id)
                .eq(NoticeRead::getTenantId, TenantHelper.getTenantId())
                .update();
        if (!updated) {
            throw new ServiceException("阅读记录不存在、已删除或无权修改");
        }
    }
}
```

> 注意：上面 `lambdaUpdate().set(...).eq(...).update()` 有条件，安全；`updateById(entity)` 走 MyBatis-Plus 自动填充 `update_by/update_time`；若使用自定义 XML 更新，XML 必须显式写审计字段并在 Service 校验行数。

### 4.2 校验与对象边界

- Controller 类 `@Validated`；写接口 `@Validated(AddGroup.class/EditGroup.class)`；`@PathVariable/@RequestParam` 加 `@NotNull/@NotBlank/@Size`；BO 字段约束真实生效（不要只写注解不分组或空对象）；业务前置状态/唯一性/归属校验在 Service 入口。
- BO 只包含可写字段，不包含 `tenantId/createBy/updateBy/createTime/delFlag` 等服务端字段；Query 只包含查询条件；VO 只包含展示字段；不要用 Entity 接参/返回。
- 校验失败返回统一错误响应，不吞异常、不伪造成功；异常消息可解释但不泄露 SQL/堆栈/敏感信息。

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

### 4.3 响应、分页与 Long ID 契约

- 统一响应：`R<T>`（`code/msg/data`）或 `TableDataInfo<T>`（`code/msg/rows/total`）；列表接口不要返回 `R<TableDataInfo<T>>` 二次包装；导出/文件流按项目约定。
- 分页：请求 `pageNum/pageSize`，响应 `rows/total`；`PageQuery.build()`/`PageQuery.of` 与 `TableDataInfo.build` 保持框架契约；分页参数与排序字段做边界校验/白名单。
- Long ID：原包 Jackson 配置 `BigNumberSerializer` 将超出 JS 安全整数范围（`±9007199254740991`，与 [MDN `Number.MAX_SAFE_INTEGER`](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Number/MAX_SAFE_INTEGER) 一致）的 `Long` 序列化为字符串；前端新接口 ID 类型必须按实际序列化契约声明，禁止静默 `Number(id)` 截断。
- 全局异常处理输出可解释错误码/消息；不返回堆栈、SQL、连接串、令牌；业务异常使用统一 `ServiceException`/错误码，避免把数据库异常直接透传前端。

## 5. 安全：鉴权、数据权限、租户、SQL 注入与敏感信息

| 主题 | 硬规则 | 正例/反例要点 |
| --- | --- | --- |
| 端点鉴权 | 每个端点（含列表/详情/导出）加 `@SaCheckPermission`（`module:business:action` 三段式）；公开接口显式 `@SaIgnore`；导出/删除/批量操作单独权限 | 正例：权限码与 PC `v-hasPermi`、菜单配置逐字一致。反例：只靠按钮隐藏；只校验登录不校验权限；读接口不鉴权。 |
| 数据权限 | 需要按部门/用户范围过滤的查询使用 `@DataPermission` 或显式租户/数据范围条件，并用越权/跨租户用例验证；Service 复核数据归属 | 反例：只靠前端传 `deptId`；`@DataPermission` 覆盖了内置方法却漏了自定义 XML 方法；跨租户读取不返回“无权”而泄露存在性。 |
| 租户隔离 | 新表 `tenant_id varchar(20) NOT NULL`；实体 `TenantEntity`/`tenantId`；Service 从 `TenantHelper.getTenantId()`/登录上下文取租户；不信任客户端 `tenantId`；`@IgnoreTenant`/`TenantHelper.ignore` 必须显式评审并测试 | 正例：内置查询由租户拦截器过滤 + 自定义 XML 显式 `tenant_id`（用真实 SQL 日志确认不重复/不遗漏）。反例：BO 暴露 `tenantId` 且直接写入；忽略租户查询无权限控制。 |
| SQL 注入 | 手写 SQL 只用 `#{}`；Wrapper 不拼原始 SQL 片段；`${}` 仅允许受控白名单（`ew.customSqlSegment` 等，来自代码构造的参数化 Wrapper）；动态表名/列名/排序服务端白名单；禁止 Java 字符串 SQL | 正例：`wrapper.eq(cond, Entity::getStatus, status)`；XML `<if test="keyword != null">and title like concat('%', #{keyword}, '%')</if>`。反例：`.last("limit 1")`、`inSql` 拼接、`order by ${orderByColumn}`、`"select ... '" + input + "'"`。 |
| 敏感信息与日志 | 不在源码/配置默认值/日志/测试 fixture/提交信息中写口令、令牌、连接串、私钥、真实账号、内网地址、个人敏感信息；日志脱敏；错误响应不泄露内部细节 | 参考 OWASP [Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) 与 [Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)；反例：打印完整请求体/token/SQL 参数明文。 |
| 越权/IDOR | 按 ID 查询/修改/删除必须同时校验租户/数据权限/归属；不暴露自增枚举或可遍历资源；批量操作逐项校验或事务内校验 | 反例：`getById(id)` 直接返回跨租户记录；删除只按 id 不按租户/状态；批量接口部分越权仍整体成功。 |
| 输入与输出安全 | 结构化入参用 BO + Bean Validation；禁止 `Map/Object/String` 接结构化写请求；富文本/HTML 输出按前端安全策略净化；文件上传校验类型/大小/存储路径 | 反例：直接拼接用户输入到 SQL/URL/HTML；上传不校验类型/大小；反序列化不可信对象。 |
| 依赖与配置 | 不引入未批准依赖；敏感配置走外部注入/环境变量；不修改公共安全配置（认证、租户、数据源、全局异常）而不经协调 | 反例：硬编码密钥/地址；关闭租户/权限校验；修改公共依赖版本未评审。 |

## 6. 性能：查询、索引、分页、批量与接口延迟

- **查询与索引**：按真实查询路径建索引（`tenant_id`/`del_flag`/业务键/时间范围）；避免 `SELECT *`、前导 `%` 模糊、对索引列做函数/隐式类型转换；复杂统计/关联用 Mapper XML 精确列与 JOIN，避免 N+1（批量用 `selectVoByIds`/Map 批量查，或 XML JOIN/子查询）。
- **分页**：限制 `pageSize` 上限；深分页评估键集分页/延迟关联；`PageQuery.build()` 分页插件与自定义 `Page` 方法二选一，不重复分页；分页 count 查询在复杂 SQL 下评估性能。
- **批量与事务**：批量插入/更新分批（如 500/1000）并控制事务大小；避免在循环内单条写/单条查；大事务拆小并评估锁等待；`rewriteBatchedStatements` 等连接参数按数据库/驱动验证，不凭猜测。
- **缓存与一致性**：缓存读写明确失效策略/租户隔离（脚手架有 Redis/租户缓存管理）；不缓存敏感明文；缓存失败/穿透/雪崩按项目方案处理；写后更新/失效缓存并测试。
- **接口性能**：接口端到端硬门 API-3S（适用性能方案优先、其次逐接口人类授权、否则单次端到端 ≤3000ms）由 `api_latency` 证据验收；`performance` 预算/结果另验；静态门禁不评估索引命中/慢查询/压测，需 `EXPLAIN`、慢查询日志、压测与真实环境验证。
- **避免过早优化**：先用真实数据/EXPLAIN/压测定位，再选择索引、批量、缓存或 SQL 重写；不要为“看起来快”引入复杂 SQL/缓存一致性风险。

## 7. 可维护性与可测试性

- **路径与包名**：业务模块放 `ruoyi-modules/ruoyi-<module>/src/main/java/org/dromara/<module>/`；Controller 在 `controller/<domain>/`，Service 接口在 `service/`、实现在 `service/impl/`，Mapper 接口在 `mapper/`，XML 在 `src/main/resources/mapper/<module>/`；实体在 `domain/`，Query/BO/VO 在 `domain/query|bo|vo/`。启动入口 `ruoyi-admin/src/main/java/org/dromara/DromaraApplication.java`；公共能力放 `ruoyi-common`，扩展放 `ruoyi-extend`；新模块在聚合 POM 注册并由启动模块显式依赖，避免反向依赖。
- **命名**：查询 `selectXxx/queryXxx/listXxx/countXxx`，写入 `insertXxx/updateXxx/deleteXxx/restoreXxx`；Mapper XML statement id 与手写 Mapper 方法同名；自定义手写方法不要与 `BaseMapper/IService` 内置方法同名造成歧义（有意覆盖内置方法加 `@DataPermission` 时保持签名一致并验证）。
- **单一真相源**：状态/类型编码在数据库 COMMENT、Java 枚举/常量、前端字典保持一致；不要复制多份字段清单/状态映射；公共逻辑抽到 `ruoyi-common` 或模块内公共组件，避免重复造轮子。
- **代码卫生**：禁止死代码、注释掉的旧逻辑、隐藏调试入口、未使用接口/路由/组件；不复制旧系统/原包缺陷；最小改动，一个提交只做一件事；不引入未批准依赖；不硬编码环境/账号/路径/模拟结果；模拟数据/开关必须显式标记，默认模拟且 UI/API/报告可识别。
- **依赖注入与配置**：新代码优先构造器注入（Spring 官方说明其便于不可变对象与必需依赖非空）；原包字段注入存量不强制批量改，但新代码不引入循环依赖；配置走外部注入/环境变量，敏感值脱敏；公共文件（根/模块 POM、全局异常、租户/数据源/安全配置）按所有权单写端或串行协调。
- **测试分层与可测试性**：
  1. **行为测试而非实现测试**：断言输入 → 输出/状态/写集/错误码/权限结果，不依赖私有方法或内部实现细节；业务规则/纯函数/校验逻辑抽成可独立测试的方法。
  2. **必测场景**：成功；参数校验失败（空参/非法值/长度/分组）；未登录 401/无权限 403；跨租户/数据范围；重复提交/并发（受影响行数合计 1 或明确冲突）；事务回滚（失败不留部分写入）；逻辑删除/恢复/唯一键冲突；批量与分页边界；统一错误响应；自定义 XML 的手写方法覆盖与参数绑定。
  3. **隔离与数据**：单元测试不连真实数据库（mock Mapper/纯函数/内存替身）；集成测试不得连接生产库；需要实连的验证走受控环境与证据流程，不写入默认 `mvn test`；测试数据/凭据使用合成/占位数据，不写入源码/fixture，测试输出脱敏。
  4. **不弱化测试**：不得删除/弱化/跳过既有测试来让结果通过；不得用 `@Disabled` 掩盖失败；新增测试在干净环境可重复通过（无随机/时间依赖）；根 POM 默认 `skipTests=true`，执行时必须显式 `-DskipTests=false` 并核对 Surefire 报告。

## 8. 日志、异常与可观测性

- **日志**：使用结构化/带动作码的日志，关键写操作记录动作码、操作者、时间、脱敏业务键、受影响行数（如 `AUDIT notice-read delete id=... rows=1 operator=...`）；使用 `@Log(title=..., businessType=...)` 记录操作日志；日志级别合理（错误/警告/信息/调试），生产不打印完整请求体/响应体/SQL 参数/凭据/个人敏感信息。
- **异常**：业务异常用统一 `ServiceException`/错误码，全局异常处理器转换为可解释响应；不要空 catch、吞异常、失败返回成功；外部调用超时/失败有明确错误与重试/补偿策略，记录必要上下文（脱敏）。
- **可观测性**：关键接口/任务暴露耗时、成功率、错误码等指标（按项目现有监控/日志体系，不擅自引入未批准组件）；慢查询/异常日志可追踪到接口与业务键；健康检查不新增业务 SQL；告警与值班按项目约定。
- **审计**：关键写操作（新增/修改/删除/恢复/导出/授权/批量）记录审计日志；敏感操作与物理删除需人工审批/白名单；审计日志不可被普通业务请求篡改/删除（按项目存储方案）。

## 9. 自动检查与人工评审/实测边界

**可自动检查（`profiles/backend/check.py`）：**

| 规则 | 覆盖内容 |
| --- | --- |
| `BE-LAYER-001..008` | Controller→Mapper/ServiceImpl、Controller 数据访问/事务、Service→Controller、Mapper→Service、Entity→Web、Controller 暴露 Entity、事务在 Controller |
| `BE-SQL-001` | Java 注解 SQL/Provider、Java 字符串 SQL、JdbcTemplate/SqlSession 执行 SQL（纯配置/仅元数据基础设施不报） |
| `BE-SQL-002` | Wrapper 原始 SQL 片段（`last/apply/inSql/notInSql/exists/having/setSql`；`.inSql` 检查第二参；普通 `.eq/.like/.in/between/.orderBy`、`.exists()` 无参不报） |
| `BE-SQL-003` | 无条件 Wrapper/内置更新/删除（`delete/remove/update` 传 `null`/空 Wrapper、lambda 链无条件 `.update()/.remove()`） |
| `BE-PAGE-001` | 业务代码直接调用 `PageHelper.startPage`（框架 `PageQuery` 内部除外） |
| `BE-VAL-001..003`、`BE-AUTH-001/002`、`BE-RESP-001`、`BE-TX-001..003`、`BE-ENTITY-001` | 校验、鉴权、响应、事务、实体主键 |
| `SQL-XML-001..006` | XML `${}`（白名单 `ew.*`）、`SELECT *`、无 WHERE 更新/删除、namespace、XML 内 DDL、手写 Mapper 方法 XML 覆盖（内置/覆盖的 BaseMapperPlus/IService 方法除外） |
| `DB-DDL-001..015`、`DB-MIG-001..003`、`DB-SQL-001` | MySQL 新表八字段/类型/注释/索引/迁移安全（详见 [数据库规范](database.md)） |

**需人工评审/实测：**

- 架构职责是否真正合理、业务逻辑是否错误放在 Controller/Entity、跨模块边界、循环依赖；
- 业务语义正确性、动态条件/排序白名单完整性、是否存在绕过静态识别的反射/第三方数据访问/变量 Wrapper 原始 SQL；
- SQL 索引命中/`EXPLAIN`/慢查询/N+1/深分页、逻辑删除过滤与恢复语义、租户拦截器实际 SQL 是否重复/遗漏、物理删除白名单、事务实际回滚、并发/幂等、数据一致性；
- 权限码与菜单/PC 按钮一致性、`@DataPermission` 覆盖、读接口鉴权、分组校验业务完整性、自调用/跨 Service 事务传播、异常映射、外部事件提交后处理；
- 非 MySQL 方言等价性、数据库时区/排序规则、历史表兼容、迁移回滚/备份/锁时/数据回填校验、生产执行审批、逻辑删除与唯一索引长期策略；
- 性能/并发/容量/接口 3s 证据、前端联调与真机/浏览器验收。

**命令：**

```bash
# 工具仓静态门禁（只读离线，不启动应用/不连库/不执行 SQL）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --json

# 新业务表单独检查（默认要求 tenant_id；非租户全局表例外才用 --allow-non-tenant）
python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --db-mode new --require-tenant --json

# 合规/违规样例回归（工具仓根）
python profiles/backend/check.py --root profiles/backend/examples/minimal --json
python profiles/backend/check.py --root profiles/backend/examples/violating --json
python -m unittest profiles.backend.test_check -q

# 获准并审计依赖/测试环境后，在 Maven 根执行（根 POM 默认 skipTests=true）
mvn -Pdev -pl ruoyi-admin -am -DskipTests=false verify
```

- 原包已有 `ruoyi-admin/src/test` 示例测试，不能以构建成功替代接口/行为测试；静态 `pass` 只表示静态规则未发现违规，不代表业务/接口/真机/性能验收。
- 正式接口验收按 EFE 流程保留成功/校验失败/越权/跨租户/重复写/回滚/分页边界证据；对接 PC/小程序核对响应形状；`api_latency` 逐接口取证（方案优先 > 逐接口人类授权 > 单次 ≤3000ms），正式验收同时需要 `delivery`。

## 10. 验收清单（提交前逐项核对）

- [ ] 分层：Controller 只调用 Service 接口，不直接调 Mapper/ServiceImpl，不声明事务、不拼 Wrapper/SQL；Service 不反向依赖 Controller；Mapper 不依赖 Service/Controller；Entity 不依赖 Web/Service/Mapper。
- [ ] 单表操作：使用 `BaseMapperPlus`/`IService`/`ServiceImpl`/Wrapper/`PageQuery`，不强迫写 XML；复杂/自定义 SQL 在 Mapper XML，手写 Mapper 方法有 XML 语句；无注解/Provider/Java 字符串 SQL/JDBC/原始 SQL 片段/无条件更新删除。
- [ ] 数据模型：新表八字段齐全（`id bigint NOT NULL` 主键禁自增、`tenant_id varchar(20) NOT NULL`、审计五字段、`del_flag char(1) NOT NULL DEFAULT '0'`）；Entity `@TableName/@TableId/@TableLogic/@TableField(fill)`；BO/VO/Query 分离，Controller 不暴露 Entity，不信任客户端租户/审计/删除字段。
- [ ] 正确性：写用例事务边界正确（`@Transactional(rollbackFor = Exception.class)`/`@DSTransactional`），无自调用/private 事务；写后检查行数/回读；幂等/并发有约束；逻辑删除/恢复/物理删除符合规则。
- [ ] 安全：端点 `@SaCheckPermission`（含读/导出）、公开接口 `@SaIgnore`；租户/数据权限用真实 SQL/越权用例验证；SQL 参数化、排序白名单；无敏感信息泄露/硬编码凭据。
- [ ] 性能：无 `SELECT *`/明显 N+1/无界分页/循环单条写；批量分批；关键查询有索引/EXPLAIN 证据；接口 3s 证据按 `api_latency` 提供。
- [ ] 可维护性与测试：命名/路径/单一真相源/无死代码；行为测试覆盖成功/校验/权限/跨租户/重复写/回滚/分页边界/逻辑删除恢复；不弱化测试；测试数据脱敏；日志/异常/审计可追踪。
- [ ] 静态与实测：`profiles/backend/check.py`、`mvn -DskipTests=false verify`、前端/真机联调与验收证据齐全；未把静态 `pass` 当业务验收。

## 11. 来源、脚手架事实与待项目确认

- **本地包事实（只读核对 `ruoyi-tdesign-main.zip`）**：`BaseMapperPlus` 方法集（`selectVoById/selectVoList/selectVoPage/insertBatch/updateBatchById/insertOrUpdateBatch` 等）；`IService`/`ServiceImpl` 与 `SysNoticeServiceImpl`、`TestDemoServiceImpl` 两种 ServiceImpl 风格；`PageQuery` 内部使用 PageHelper 且 `PageQuery.build()` 配合 MyBatis-Plus 分页插件；`TableDataInfo`/`SortQuery`；`@TableLogic` 与 `common-mybatis.yml` 的 0/1 逻辑删除配置；`InjectionMetaObjectHandler` 审计填充；`TenantEntity`/租户拦截器与 `application.yml` 排除表；`@DataPermission`；`MapstructUtils`；`BigNumberSerializer`；`script/sql` 多方言与迁移目录；原包 `SysNotice` 缺 `del_flag`、`tenant_id` 可空/带默认值；原包 `TestDemo` 的 `delFlag` 为 `Long`（新表按 `char(1)` 用 `String`）。
- **原包缺陷（只作存量事实，不复制）**：`TestBatchController` 在 Controller 直接注入 Mapper；`TestDemoMapper.xml` 使用 `SELECT *`；`SysDeptMapper/SysMenuMapper/SysRoleMapper/SysPostMapper` 在 Java 字符串/`.inSql` 中拼 SQL；`SysMessageLogServiceImpl.clear`/`SysLogininforServiceImpl.cleanLogininfor`/`SysOperLogServiceImpl.cleanOperLog` 使用无条件 Wrapper 删除；`SysOssConfigServiceImpl.updateOssConfigStatus` 使用无 WHERE 的 `LambdaUpdateWrapper` 更新（疑似缺陷，需项目复核）；原包 `ruoyi-admin/src/test` 只有少量示例且根 POM 默认跳过测试。上述会被静态门禁报出或需人工复核，不能作为新代码模板或豁免。
- **官方/成熟资料（已查证要点）**：[RuoYi-Vue-Plus 数据库设计](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/database.md)（审计字段、`del_flag` 默认 0 建议）；[MP 封装](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/mybatis_plus.md)、[参数校验](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/param_check.md)、[权限控制](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/permissions_control.md)、[分页](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/basic/page.md)、[事务](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/explain/transaction.md)、[主键](https://plus-doc.dromara.org/6.X/ruoyi-vue-plus/framework/explain/key.md)；[MyBatis FAQ](https://github.com/mybatis/mybatis-3/wiki/FAQ)（`${}` 注入风险）、[MyBatis 动态 SQL](https://mybatis.org/mybatis-3/dynamic-sql.html)；[MyBatis-Plus 逻辑删除](https://baomidou.com/guides/logic-delete/)（逻辑删除配置/唯一索引冲突提示）、[MyBatis-Plus 注解](https://baomidou.com/reference/annotation/)（`@TableId`/`IdType.ASSIGN_ID`）；[Spring `@Transactional`](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/annotations.html)（代理与自调用、可见性）、[回滚规则](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/rolling-back.html)、[Bean Validation](https://docs.spring.io/spring-framework/reference/core/validation/beanvalidation.html)、[依赖注入](https://docs.spring.io/spring-framework/reference/core/beans/dependencies/factory-collaborators.html)；[OWASP SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)、[Query Parameterization](https://cheatsheetseries.owasp.org/cheatsheets/Query_Parameterization_Cheat_Sheet.html)、[Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)、[Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)；[CVE-2025-9412](https://www.cve.org/CVERecord?id=CVE-2025-9412)、[GHSA-x5vx-6h7v-vj45](https://github.com/advisories/GHSA-x5vx-6h7v-vj45)；[Gitee RuoYi-TDesign](https://gitee.com/yixiacoco/ruoyi-tdesign)。
- **上一版规范吸收**：原链接工作区 v1.0.2 `02-代码规范.md` 的 SQL-01..06（手写 SQL 在 mapper XML、参数化、禁 DDL、DELETE 白名单、写语句行数与 WHERE）、TX-01..05（Service 事务、写后回读、并发/幂等、审计日志）、TEST-01..06（行为测试、必测项、隔离、不弱化、脱敏）、NO-01..08（无死代码、不吞异常、单一真相源、敏感信息、最小改动）、HC 清单；`01-全局约束与通用约束.md` 的写集/回读/不伪造成功/模拟标识/证据分层/最小改动/脱敏；`03-UI交互规范.md` 的 UI/证据要求由 PC/小程序规范承接。旧规范中“SQL 只在 mapper XML”按用户本次纠正解释为“手写 SQL 在 XML，单表使用脚手架 MyBatis-Plus 封装”，并保留其参数化、事务、回读、审计与测试实质。
- **待真实项目确认**：租户拦截器与自定义 XML 显式 `tenant_id` 是否重复/遗漏（真实 SQL 日志）；`InjectionMetaObjectHandler` 对自定义 XML 实体参数是否自动填充审计字段；逻辑删除/恢复与唯一索引冲突策略（归档表/恢复前检查/删除序列）；非 MySQL 方言等价性；批量大小与 `rewriteBatchedStatements` 实际性能；`@DataPermission` 与 Wrapper/自定义 XML 的覆盖；原包 `ruoyi-ui`/`unibest` 与后端响应契约联调；原包缺陷修复排期；接口 3s/性能/真机验收。

对照 [数据库规范](database.md)、[PC 规范](pc.md)、[小程序规范](miniapp.md) 与 [backend profile](../../profiles/backend/README.md)。
