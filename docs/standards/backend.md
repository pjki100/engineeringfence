# Java 后端代码规范 · RuoYi-TDesign

**工作根 `ruoyi-tdesign/`。** [原包](../../scaffold/README.md) 根 `pom.xml` 是 `org.dromara:ruoyi-tdesign`，`revision=1.4.1`，Java 17、Spring Boot 3.5.10、MyBatis 3.5.19、MyBatis-Plus 3.5.16、Sa-Token 1.44.0、MapStruct Plus 1.5.0。参考 [RuoYi-Vue-Plus](https://plus-doc.dromara.org/#/ruoyi-vue-plus/home) 的分层和多租户思想，**不把上游 5.X/6.X 当成本包版本**，不要照搬其他分支的启动类、分页接口或 UI。

## 模块与命名

- `ruoyi-admin/src/main/java/org/dromara/DromaraApplication.java` 是启动入口；`ruoyi-admin` 负责启动、装配和认证等入口，`ruoyi-common` 放可复用基础能力，`ruoyi-extend` 放扩展服务。领域功能在 `ruoyi-modules/`，优先扩展现有模块；新模块需在聚合 POM 注册、由启动模块显式依赖，避免反向依赖。
- 系统公告示例根为 `ruoyi-modules/ruoyi-system/src/main/`，以下 Java 路径相对 `java/org/dromara/system/`，Mapper XML 相对 `resources/`。一个用例走一条权限、事务和数据访问链，不从 Controller 跨过 Service 查库。

| 层 | 文件 | 责任 |
| --- | --- | --- |
| Web | `controller/system/SysNoticeController.java` | `@Validated`、`@RestController`、`@RequestMapping("/system/notice")`，继承 `BaseController`；权限、输入、响应和审计。 |
| 请求 | `domain/query/SysNoticeQuery.java`、`domain/bo/SysNoticeBo.java` | Query 只承载查询条件；Bo 限制写字段，`@Validated(AddGroup.class/EditGroup.class)` 分组校验。 |
| 业务 | `service/ISysNoticeService.java`、`service/impl/SysNoticeServiceImpl.java` | 业务约束、租户/数据范围、转换、事务与幂等；实现继承 `ServiceImpl<SysNoticeMapper, SysNotice>`。 |
| 持久化 | `domain/SysNotice.java`、`mapper/SysNoticeMapper.java`、`mapper/system/SysNoticeMapper.xml` | `@TableName("sys_notice")`、`@TableId("notice_id")`、`TenantEntity`；Mapper 扩展 `BaseMapperPlus<SysNotice, SysNoticeVo>`。 |
| 响应 | `domain/vo/SysNoticeVo.java` | 返回展示字段，不泄露实体或敏感列；`createByName` 等派生字段由映射明确提供。 |

## 按契约编写接口

```java
@SaCheckPermission("system:notice:list")
@GetMapping("/list")
public TableDataInfo<SysNoticeVo> list(SysNoticeQuery query) {
    return noticeService.queryPageList(query);
}
```

1. 列表入口 `GET /system/notice/list` → `queryPageList` → `PageQuery.of(() -> baseMapper.queryList(query))` → XML `queryList`，返回顶层 `rows/total/code/msg`，不再套 `R`。非分页排序用 `SortQuery.of`，导出 `POST /export` 另验权限、数据范围、上限与脱敏。对排序字段作白名单映射。
2. `GET /{noticeId}` 验证 `@NotNull @PathVariable Long` 与 `system:notice:query`，`selectVoById` 后返回 `R<SysNoticeVo>`。GET 不写业务数据。对不存在、无权、跨租户的资源分别测试且避免泄露其他租户信息。
3. `POST` 新增、`PUT` 编辑，权限分别为 `system:notice:add/edit`（两个独立权限码）；`@Log` 对应操作，`@RepeatSubmit` 防重复提交，`@RequestBody` 配合校验组。编辑 ID 必填，标题 `@NotBlank`、长度 1–50。`MapstructUtils.convert(bo, SysNotice.class)` 后仍要控制可写字段，租户、审计字段不信任客户端。变更失败不能返回成功；按约定 `R<Void>`/`toAjax`。涉及多次写入的方法用 `@Transactional(rollbackFor = Exception.class)`，异常传播触发回滚，外部通知在提交后处理。
4. 删除不提供通用表名/条件接口，受删除白名单、`system:notice:remove` 和审计限制；逐 ID 核对权限，拒绝空列表、越权和整表操作。先明确物理/逻辑删除语义。`@SaIgnore`、绕过租户、外部回调等须独立审查，不因样例存在而豁免。
5. 手写业务 SQL 只在 Mapper XML，`namespace` 为 Mapper 全限定名，`id` 与签名对应，值用 `#{}`；禁止字符串拼接、任意 `${}`、Java 注解 SQL 和 Mapper DDL。继承的通用 CRUD 与手写 SQL 分开审查。索引、租户字段与迁移见 [数据库规范](database.md)。

## 验收

从工具仓跑 `python profiles/backend/check.py --root ../my-app/ruoyi-tdesign --json`，覆盖多模块及 SQL。审计依赖、配置与测试环境获准后，在 Maven 根跑 `mvn -Pdev -pl ruoyi-admin -am -DskipTests=false verify`；根 POM 默认 `skipTests=true`，必须核对 Surefire 报告测试数、执行模块和跳过项，不能以构建成功替代接口测试。

按接口保留成功、校验失败、越权、跨租户、重复写、事务回滚和分页边界证据。对接 [PC](pc.md) 核对两类响应，对接 [小程序](miniapp.md) 核对登录、数据解包与错误码，不能假定认证端点一致。`api_latency` 逐接口取证：适用生效方案优先，其次逐接口人类授权，否则单次端到端 ≤3000ms，保留原始失败。正式验收还需 `delivery` 与真实质量门材料。
