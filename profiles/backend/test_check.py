#!/usr/bin/env python3
"""Self-contained positive/negative tests for check.py (stdlib only)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check.py"


def run_gate(root: Path, *args: str):
    proc = subprocess.run(
        [sys.executable, str(CHECK), "--root", str(root), "--json", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:  # pragma: no cover
        raise AssertionError(
            f"stdout is not a JSON object: {proc.stdout!r}; stderr={proc.stderr!r}"
        ) from exc
    return proc.returncode, data, proc.stderr


def rule_ids(data: dict) -> set[str]:
    return {f["rule"] for f in data.get("findings", [])}


def finding_lines(data: dict, rule: str) -> list[int]:
    return [f["line"] for f in data.get("findings", []) if f["rule"] == rule]


OK_FILES = {
    "pom.xml": """\
        <project>
          <dependencies>
            <dependency><artifactId>mybatis-plus-boot-starter</artifactId></dependency>
            <dependency><artifactId>sa-token-spring-boot3-starter</artifactId></dependency>
          </dependencies>
        </project>
        """,
    "src/main/java/com/example/demo/controller/UserController.java": """\
        package com.example.demo.controller;

        import cn.dev33.satoken.annotation.SaCheckPermission;
        import com.example.demo.domain.bo.UserBo;
        import com.example.demo.domain.vo.UserStatVo;
        import com.example.demo.domain.vo.UserVo;
        import com.example.demo.service.IUserService;
        import org.dromara.common.core.domain.R;
        import org.dromara.common.mybatis.core.page.PageQuery;
        import org.dromara.common.mybatis.core.page.TableDataInfo;
        import org.springframework.validation.annotation.Validated;
        import org.springframework.web.bind.annotation.DeleteMapping;
        import org.springframework.web.bind.annotation.GetMapping;
        import org.springframework.web.bind.annotation.PathVariable;
        import org.springframework.web.bind.annotation.PostMapping;
        import org.springframework.web.bind.annotation.PutMapping;
        import org.springframework.web.bind.annotation.RequestBody;
        import org.springframework.web.bind.annotation.RequestMapping;
        import org.springframework.web.bind.annotation.RestController;

        import java.util.List;

        @Validated
        @RestController
        @RequestMapping("/system/user")
        public class UserController {

            private final IUserService userService;

            public UserController(IUserService userService) {
                this.userService = userService;
            }

            @SaCheckPermission("system:user:list")
            @GetMapping("/list")
            public TableDataInfo<UserVo> list(UserBo bo, PageQuery pageQuery) {
                return userService.queryPageList(bo, pageQuery);
            }

            @SaCheckPermission("system:user:query")
            @GetMapping("/{id}")
            public R<UserVo> getInfo(@PathVariable Long id) {
                return R.ok(userService.queryById(id));
            }

            @SaCheckPermission("system:user:add")
            @PostMapping
            public R<Void> add(@Validated @RequestBody UserBo bo) {
                userService.insertUser(bo);
                return R.ok();
            }

            @SaCheckPermission("system:user:edit")
            @PutMapping
            public R<Void> edit(@Validated @RequestBody UserBo bo) {
                userService.updateUser(bo);
                return R.ok();
            }

            @SaCheckPermission("system:user:remove")
            @DeleteMapping("/{id}")
            public R<Void> remove(@PathVariable Long id) {
                userService.deleteUser(id);
                return R.ok();
            }

            @SaCheckPermission("system:user:edit")
            @PostMapping("/restore/{id}")
            public R<Void> restore(@PathVariable Long id) {
                userService.restoreUser(id);
                return R.ok();
            }

            @SaCheckPermission("system:user:list")
            @GetMapping("/stat")
            public R<List<UserStatVo>> stat() {
                return R.ok(userService.queryUserStat());
            }
        }
        """,
    "src/main/java/com/example/demo/service/IUserService.java": """\
        package com.example.demo.service;

        import com.baomidou.mybatisplus.extension.service.IService;
        import com.example.demo.domain.User;
        import com.example.demo.domain.bo.UserBo;
        import com.example.demo.domain.vo.UserStatVo;
        import com.example.demo.domain.vo.UserVo;
        import org.dromara.common.mybatis.core.page.PageQuery;
        import org.dromara.common.mybatis.core.page.TableDataInfo;

        import java.util.List;

        public interface IUserService extends IService<User> {
            TableDataInfo<UserVo> queryPageList(UserBo bo, PageQuery pageQuery);

            List<UserVo> queryList(UserBo bo);

            UserVo queryById(Long id);

            void insertUser(UserBo bo);

            void updateUser(UserBo bo);

            void deleteUser(Long id);

            void deleteUsers(List<Long> ids);

            void restoreUser(Long id);

            List<UserStatVo> queryUserStat();

            void saveTwo(UserBo bo);
        }
        """,
    "src/main/java/com/example/demo/service/impl/UserServiceImpl.java": """\
        package com.example.demo.service.impl;

        import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
        import com.baomidou.mybatisplus.core.toolkit.Wrappers;
        import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
        import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
        import com.example.demo.domain.User;
        import com.example.demo.domain.bo.UserBo;
        import com.example.demo.domain.vo.UserStatVo;
        import com.example.demo.domain.vo.UserVo;
        import com.example.demo.mapper.UserMapper;
        import com.example.demo.service.IUserService;
        import org.dromara.common.core.exception.ServiceException;
        import org.dromara.common.core.utils.MapstructUtils;
        import org.dromara.common.core.utils.StringUtils;
        import org.dromara.common.mybatis.core.page.PageQuery;
        import org.dromara.common.mybatis.core.page.TableDataInfo;
        import org.dromara.common.satoken.utils.LoginHelper;
import org.dromara.common.tenant.helper.TenantHelper;
        import org.springframework.stereotype.Service;
        import org.springframework.transaction.annotation.Transactional;

        import java.util.List;

        @Service
        public class UserServiceImpl extends ServiceImpl<UserMapper, User> implements IUserService {

            @Override
            public TableDataInfo<UserVo> queryPageList(UserBo bo, PageQuery pageQuery) {
                LambdaQueryWrapper<User> wrapper = buildQueryWrapper(bo);
                Page<UserVo> page = baseMapper.selectVoPage(pageQuery.build(), wrapper);
                return TableDataInfo.build(page);
            }

            @Override
            public List<UserVo> queryList(UserBo bo) {
                return baseMapper.selectVoList(buildQueryWrapper(bo));
            }

            @Override
            public UserVo queryById(Long id) {
                UserVo vo = baseMapper.selectVoById(id);
                if (vo == null) {
                    throw new ServiceException("用户不存在或无权访问");
                }
                return vo;
            }

            @Override
            public void insertUser(UserBo bo) {
                User entity = MapstructUtils.convert(bo, User.class);
                entity.setTenantId(TenantHelper.getTenantId());
                boolean saved = save(entity);
                if (!saved) {
                    throw new ServiceException("新增用户失败");
                }
                bo.setId(entity.getId());
            }

            @Override
            public void updateUser(UserBo bo) {
                User entity = MapstructUtils.convert(bo, User.class);
                entity.setTenantId(TenantHelper.getTenantId());
                boolean updated = updateById(entity);
                if (!updated) {
                    throw new ServiceException("用户不存在、已删除或无权修改");
                }
            }

            @Override
            public void deleteUser(Long id) {
                boolean removed = removeById(id);
                if (!removed) {
                    throw new ServiceException("用户不存在、已删除或无权删除");
                }
            }

            @Override
            @Transactional(rollbackFor = Exception.class)
            public void deleteUsers(List<Long> ids) {
                if (ids == null || ids.isEmpty()) {
                    throw new ServiceException("删除用户ID不能为空");
                }
                boolean removed = removeByIds(ids);
                if (!removed) {
                    throw new ServiceException("批量删除失败或记录已删除");
                }
            }

            @Override
            public void restoreUser(Long id) {
                int rows = baseMapper.restoreById(id, TenantHelper.getTenantId(), LoginHelper.getUserId());
                if (rows != 1) {
                    throw new ServiceException("用户不存在、未删除或无权恢复");
                }
            }

            @Override
            public List<UserStatVo> queryUserStat() {
                return baseMapper.selectUserStat(TenantHelper.getTenantId());
            }

            @Override
            @Transactional(rollbackFor = Exception.class)
            public void saveTwo(UserBo bo) {
                User entity = MapstructUtils.convert(bo, User.class);
                entity.setTenantId(TenantHelper.getTenantId());
                save(entity);
                updateById(entity);
            }

            private LambdaQueryWrapper<User> buildQueryWrapper(UserBo bo) {
                LambdaQueryWrapper<User> wrapper = Wrappers.lambdaQuery();
                wrapper.eq(StringUtils.isNotBlank(bo.getUserName()), User::getUserName, bo.getUserName());
                wrapper.eq(bo.getStatus() != null, User::getStatus, bo.getStatus());
                wrapper.orderByDesc(User::getCreateTime);
                return wrapper;
            }
        }
        """,
    "src/main/java/com/example/demo/mapper/UserMapper.java": """\
        package com.example.demo.mapper;

        import com.example.demo.domain.User;
        import com.example.demo.domain.vo.UserStatVo;
        import com.example.demo.domain.vo.UserVo;
        import org.apache.ibatis.annotations.Mapper;
        import org.apache.ibatis.annotations.Param;
        import org.dromara.common.mybatis.core.mapper.BaseMapperPlus;

        import java.util.List;

        /**
         * 单表 CRUD/分页/条件查询/逻辑删除使用 BaseMapperPlus 内置方法；
         * 自定义统计与逻辑恢复等手写 SQL 在 UserMapper.xml 中声明并实现。
         */
        @Mapper
        public interface UserMapper extends BaseMapperPlus<User, UserVo> {

            List<UserStatVo> selectUserStat(@Param("tenantId") String tenantId);

            int restoreById(@Param("id") Long id, @Param("tenantId") String tenantId,
                    @Param("updateBy") Long updateBy);
        }
        """,
    "src/main/java/com/example/demo/domain/User.java": """\
        package com.example.demo.domain;

        import com.baomidou.mybatisplus.annotation.FieldFill;
        import com.baomidou.mybatisplus.annotation.IdType;
        import com.baomidou.mybatisplus.annotation.TableField;
        import com.baomidou.mybatisplus.annotation.TableId;
        import com.baomidou.mybatisplus.annotation.TableLogic;
        import com.baomidou.mybatisplus.annotation.TableName;
        import lombok.Data;

        import java.util.Date;

        /**
         * 用户实体（对应新业务表八字段；示例同时展示 MyBatis-Plus 实体映射惯用法）。
         */
        @Data
        @TableName("sys_user")
        public class User {

            @TableId(value = "id", type = IdType.ASSIGN_ID)
            private Long id;

            private String tenantId;

            private String userName;

            private Integer status;

            @TableLogic
            private String delFlag;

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
        }
        """,
    "src/main/java/com/example/demo/domain/bo/UserBo.java": """\
        package com.example.demo.domain.bo;

        import jakarta.validation.constraints.NotBlank;
        import jakarta.validation.constraints.NotNull;
        import jakarta.validation.constraints.Size;
        import lombok.Data;

        @Data
        public class UserBo {

            @NotNull(message = "用户ID不能为空")
            private Long id;

            @NotBlank(message = "用户名不能为空")
            @Size(max = 100, message = "用户名长度不能超过100")
            private String userName;

            @NotNull(message = "状态不能为空")
            private Integer status;
        }
        """,
    "src/main/java/com/example/demo/domain/vo/UserVo.java": """\
        package com.example.demo.domain.vo;

        import lombok.Data;

        import java.util.Date;

        @Data
        public class UserVo {
            private Long id;
            private String userName;
            private Integer status;
            private Date createTime;
        }
        """,
    "src/main/java/com/example/demo/domain/vo/UserStatVo.java": """\
        package com.example.demo.domain.vo;

        import lombok.Data;

        @Data
        public class UserStatVo {
            private Integer status;
            private Long total;
        }
        """,
    "src/main/resources/mapper/UserMapper.xml": """\
        <?xml version="1.0" encoding="UTF-8" ?>
        <!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN" "http://mybatis.org/dtd/mybatis-3-mapper.dtd">
        <mapper namespace="com.example.demo.mapper.UserMapper">

            <!-- 自定义统计属于复杂/自定义 SQL，放 Mapper XML；单表 CRUD 由 BaseMapperPlus 提供 -->
            <select id="selectUserStat" resultType="com.example.demo.domain.vo.UserStatVo">
                select status, count(*) as total
                from sys_user
                where tenant_id = #{tenantId}
                  and del_flag = '0'
                group by status
                order by status
            </select>

            <!-- 逻辑恢复使用显式 XML（MyBatis-Plus 内置查询/更新默认带 del_flag='0' 条件，无法匹配已删除行） -->
            <update id="restoreById">
                update sys_user
                set del_flag = '0', update_by = #{updateBy}, update_time = now()
                where id = #{id}
                  and tenant_id = #{tenantId}
                  and del_flag = '1'
            </update>
        </mapper>
        """,
    "sql/schema.sql": """\
        CREATE TABLE sys_user (
            id          bigint       NOT NULL COMMENT '用户标识',
            tenant_id   varchar(20)  NOT NULL COMMENT '租户编号',
            create_dept bigint                COMMENT '创建部门',
            create_by   bigint                COMMENT '创建者',
            create_time datetime              COMMENT '创建时间',
            update_by   bigint                COMMENT '更新者',
            update_time datetime              COMMENT '更新时间',
            del_flag    char(1)      NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）',
            user_name   varchar(100) NOT NULL COMMENT '用户名',
            status      int          NOT NULL DEFAULT 1 COMMENT '状态',
            amount      decimal(24,2) NOT NULL DEFAULT 0.00 COMMENT '金额',
            primary key (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';
        """,
}


class BackendGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, rel: str, content: str) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
        return p

    def make_ok(self) -> None:
        for rel, content in OK_FILES.items():
            self.write(rel, content)

    def assert_rule(self, data: dict, rule: str, path: str | None = None) -> None:
        matches = [f for f in data["findings"] if f["rule"] == rule]
        self.assertTrue(matches, f"expected {rule}, got {sorted(rule_ids(data))}")
        if path is not None:
            self.assertTrue(any(f["path"] == path for f in matches), f"{rule} not in {path}")

    # ------------------------------------------------------------------
    # Contract / exit codes / applicability
    # ------------------------------------------------------------------

    def test_compliant_project_passes(self) -> None:
        self.make_ok()
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0)
        self.assertEqual(data["profile"], "backend")
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["findings"], [])
        self.assertGreaterEqual(data["checked"], 9)
        self.assertEqual(data["db_mode"], "new")
        self.assertIn("BE-LAYER-001", data["rules_evaluated"])
        self.assertIn("SQL-XML-001", data["rules_evaluated"])
        self.assertIn("DB-DDL-001", data["rules_evaluated"])

    def test_empty_root_not_applicable(self) -> None:
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 3)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["checked"], 0)
        self.assertEqual(data["findings"], [])

    def test_plain_pojo_not_applicable(self) -> None:
        self.write("src/main/java/com/example/Foo.java", """\
            package com.example;
            public class Foo { private String name; }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 3)
        self.assertEqual(data["status"], "not_applicable")

    def test_ruoyi_sql_trees_and_mysql_sysdate(self) -> None:
        self.write("script/sql/mysql/init.sql", "UPDATE test SET modified=sysdate();")
        self.write("script/sql/update/mysql/v1.sql", "DELETE FROM test;")
        self.write("script/sql/postgres/init.sql", "DELETE FROM test;")
        self.write("script/sql/update/oracle/v1.sql", "DELETE FROM test;")
        self.write("migration.sql", "UPDATE test SET modified=SYSDATE();")
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertIn("DB-DIALECT", data["rules_skipped"])
        self.assertEqual({f["path"] for f in data["findings"] if f["rule"] == "DB-MIG-002"},
                         {"script/sql/mysql/init.sql", "script/sql/update/mysql/v1.sql", "migration.sql"})

    def test_ruoyi_incremental_create_is_not_hidden_by_legacy_alter(self) -> None:
        self.write("script/sql/mysql/init.sql", "CREATE TABLE original (id int);")
        self.write("script/sql/update/mysql/old.sql", "ALTER TABLE original ADD COLUMN info varchar(10);")
        self.write("script/sql/update/mysql/new.sql", "CREATE TABLE added (id int);")
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertEqual([f["path"] for f in data["findings"] if f["rule"] == "DB-DDL-001"],
                         ["script/sql/update/mysql/new.sql"])
        _, legacy, _ = run_gate(self.root, "--db-mode", "legacy")
        self.assertIn("DB-DDL-001", legacy["rules_skipped"])

    def test_plain_utility_with_inline_sql_is_not_hidden(self) -> None:
        self.write("src/main/java/com/example/Util.java", """\
            package com.example;
            import org.springframework.jdbc.core.JdbcTemplate;
            public class Util {
                private JdbcTemplate jdbcTemplate;
                public void run() {
                    jdbcTemplate.queryForObject("select id from sys_user where id = ?", Long.class, 1L);
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(data["status"], "fail")
        self.assert_rule(data, "BE-SQL-001")

    def test_missing_root_error(self) -> None:
        code, data, _ = run_gate(self.root / "nope")
        self.assertEqual(code, 2)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["checked"], 0)
        self.assertEqual(data["findings"], [])

    def test_invalid_option_error(self) -> None:
        self.make_ok()
        code, data, _ = run_gate(self.root, "--db-mode", "nope")
        self.assertEqual(code, 2)
        self.assertEqual(data["status"], "error")

    def test_malformed_xml_error(self) -> None:
        self.write("src/main/resources/mapper/BadMapper.xml",
                   '<mapper namespace="x"><select id="a">select 1</select>\n')
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 2)
        self.assertEqual(data["status"], "error")
        self.assertIn("BadMapper.xml", data.get("message", ""))

    def test_json_contract_and_no_absolute_path(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import com.example.demo.mapper.UserMapper;
            @RestController
            public class BadController {
                private UserMapper userMapper;
                @SaCheckPermission("system:bad:add")
                @PostMapping("/bad")
                public R<Void> add(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(data["status"], "fail")
        self.assertIsInstance(data["checked"], int)
        self.assertGreater(data["checked"], 0)
        self.assertIsInstance(data["findings"], list)
        for f in data["findings"]:
            self.assertEqual(set(f.keys()), {"rule", "path", "line", "message"})
            self.assertIsInstance(f["line"], int)
            self.assertGreaterEqual(f["line"], 1)
            self.assertFalse(os.path.isabs(f["path"]))
            self.assertNotIn(str(self.root), json.dumps(data, ensure_ascii=False))

    # ------------------------------------------------------------------
    # Java layering / MVC
    # ------------------------------------------------------------------

    def test_controller_depends_on_mapper(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import com.example.demo.mapper.UserMapper;
            @RestController
            public class BadController {
                private UserMapper userMapper;
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-001")

    def test_controller_data_access_logic(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
            @RestController
            public class BadController {
                public void list() {
                    LambdaQueryWrapper<Object> qw = new LambdaQueryWrapper<>();
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-002")

    def test_service_depends_on_controller(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/BadServiceImpl.java", """\
            package com.example.demo.service.impl;
            import com.example.demo.controller.UserController;
            @Service
            public class BadServiceImpl {
                private UserController controller;
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-003")

    def test_mapper_depends_on_service(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/mapper/BadMapper.java", """\
            package com.example.demo.mapper;
            import com.example.demo.service.IUserService;
            public interface BadMapper {
                IUserService service();
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-004")

    def test_entity_depends_on_web(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/domain/BadEntity.java", """\
            package com.example.demo.domain;
            import org.springframework.web.bind.annotation.RestController;
            import com.baomidou.mybatisplus.annotation.TableName;
            @TableName("bad")
            public class BadEntity {
                private Long id;
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-005")

    def test_controller_exposes_entity(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.User;
            @RestController
            public class BadController {
                @SaCheckPermission("system:user:query")
                @GetMapping("/one")
                public R<User> one() { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-006")

    def test_controller_transaction(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import org.springframework.transaction.annotation.Transactional;
            @RestController
            public class BadController {
                @SaCheckPermission("system:user:add")
                @Transactional(rollbackFor = Exception.class)
                @PostMapping("/add")
                public R<Void> add(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-007")

    # ------------------------------------------------------------------
    # Validation / auth / response
    # ------------------------------------------------------------------

    def test_controller_depends_on_service_impl(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/ImplController.java", """\
            package com.example.demo.controller;
            import com.example.demo.service.impl.UserServiceImpl;
            @RestController
            @RequestMapping("/system/impl")
            public class ImplController {
                private final UserServiceImpl userService;
                public ImplController(UserServiceImpl userService) { this.userService = userService; }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-LAYER-008")

    def test_write_endpoint_missing_auth_and_commented_auth(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import com.example.demo.domain.bo.UserBo;
            @RestController
            public class BadController {
                // @SaCheckPermission("system:user:add")
                @PostMapping("/add")
                public R<Void> add(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-AUTH-001")

    def test_sa_ignore_and_class_auth_pass(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/OpenController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaIgnore;
            import com.example.demo.domain.bo.UserBo;
            @RestController
            public class OpenController {
                @SaIgnore
                @PostMapping("/login")
                public R<Void> login(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        self.write("src/main/java/com/example/demo/controller/ClassAuthController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.UserBo;
            @SaCheckPermission("system:user:add")
            @RestController
            public class ClassAuthController {
                @PostMapping("/add")
                public R<Void> add(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_permission_code_format(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/PermController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.UserBo;
            @RestController
            public class PermController {
                @SaCheckPermission("bad")
                @PostMapping("/a")
                public R<Void> a(@Validated @RequestBody UserBo bo) { return R.ok(); }

                @SaCheckPermission("main:exhibitionActivityInfo:list")
                @PostMapping("/b")
                public R<Void> b(@Validated @RequestBody UserBo bo) { return R.ok(); }

                @SaCheckPermission(value = {"system:user:add", "system:user:edit"}, mode = SaMode.OR)
                @PostMapping("/c")
                public R<Void> c(@Validated @RequestBody UserBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-AUTH-002")
        self.assertEqual(len(finding_lines(data, "BE-AUTH-002")), 1)

    def test_request_body_validation_and_untyped_body(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.UserBo;
            import java.util.Map;
            @RestController
            public class BadController {
                @SaCheckPermission("system:user:add")
                @PostMapping("/add")
                public R<Void> add(@RequestBody UserBo bo) { return R.ok(); }

                @SaCheckPermission("system:user:add")
                @PostMapping("/map")
                public R<Void> map(@Validated @RequestBody Map<String, Object> body) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-VAL-001")
        self.assert_rule(data, "BE-VAL-003")

    def test_bo_without_constraints(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/domain/bo/EmptyBo.java", """\
            package com.example.demo.domain.bo;
            public class EmptyBo { private String name; }
            """)
        self.write("src/main/java/com/example/demo/controller/BadController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.EmptyBo;
            @RestController
            public class BadController {
                @SaCheckPermission("system:user:add")
                @PostMapping("/add")
                public R<Void> add(@Validated @RequestBody EmptyBo bo) { return R.ok(); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-VAL-002")

    def test_read_like_post_list_not_validation_false_positive(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/QueryController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.UserBo;
            @RestController
            public class QueryController {
                @SaCheckPermission("system:user:list")
                @PostMapping("/list")
                public TableDataInfo<UserVo> list(@RequestBody UserBo query) { return null; }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_response_unified(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/RespController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.vo.UserVo;
            import java.util.List;
            @RestController
            public class RespController {
                @SaCheckPermission("system:user:list")
                @GetMapping("/raw")
                public List<UserVo> raw() { return List.of(); }

                @SaCheckPermission("system:user:list")
                @GetMapping("/wrapped")
                public R<List<UserVo>> wrapped() { return R.ok(List.of()); }

                @SaCheckPermission("system:user:list")
                @GetMapping("/text")
                public String text() { return "ok"; }

                @SaCheckPermission("system:user:list")
                @GetMapping("/custom")
                public MallResult<?> custom() { return null; }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-RESP-001")
        self.assertEqual(len(finding_lines(data, "BE-RESP-001")), 1)

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------

    def test_transaction_rules(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/TxServiceImpl.java", """\
            package com.example.demo.service.impl;
            import com.example.demo.domain.User;
            import com.example.demo.mapper.UserMapper;
            import org.springframework.stereotype.Service;
            import org.springframework.transaction.annotation.Transactional;

            @Service
            public class TxServiceImpl {
                private final UserMapper baseMapper;
                public TxServiceImpl(UserMapper baseMapper) { this.baseMapper = baseMapper; }

                public void twoWrites() {
                    baseMapper.insertUser(new User());
                    baseMapper.updateUser(new User());
                }

                @Transactional
                public void noRollback() {
                    baseMapper.insertUser(new User());
                }

                @Transactional(readOnly = true)
                public void readOnly() {
                    baseMapper.selectUserList(1L);
                }

                @Transactional(rollbackFor = Exception.class)
                private void privateTx() {
                    baseMapper.insertUser(new User());
                }

                private void privateTwoWrites() {
                    baseMapper.insertUser(new User());
                    baseMapper.updateUser(new User());
                }

                @Transactional(rollbackFor = Exception.class)
                public void okTwoWrites() {
                    baseMapper.insertUser(new User());
                    baseMapper.updateUser(new User());
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-TX-001")
        self.assert_rule(data, "BE-TX-002")
        self.assert_rule(data, "BE-TX-003")
        self.assertEqual(len(finding_lines(data, "BE-TX-001")), 1)
        self.assertEqual(len(finding_lines(data, "BE-TX-002")), 1)
        self.assertEqual(len(finding_lines(data, "BE-TX-003")), 1)

    def test_dst_transactional_passes(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/DsServiceImpl.java", """\
            package com.example.demo.service.impl;
            import com.baomidou.dynamic.datasource.annotation.DSTransactional;
            import com.example.demo.domain.User;
            import com.example.demo.mapper.UserMapper;
            import org.springframework.stereotype.Service;
            @Service
            public class DsServiceImpl {
                private final UserMapper baseMapper;
                public DsServiceImpl(UserMapper baseMapper) { this.baseMapper = baseMapper; }
                @DSTransactional
                public void twoWrites() {
                    baseMapper.insertUser(new User());
                    baseMapper.updateUser(new User());
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    # ------------------------------------------------------------------
    # Entity / SQL in Java / pagination
    # ------------------------------------------------------------------

    def test_entity_primary_key(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/domain/BadEntity.java", """\
            package com.example.demo.domain;
            import com.baomidou.mybatisplus.annotation.TableName;
            @TableName("bad_entity")
            public class BadEntity {
                private Long createBy;
                private String name;
            }
            """)
        self.write("src/main/java/com/example/demo/domain/IdOnlyEntity.java", """\
            package com.example.demo.domain;
            import com.baomidou.mybatisplus.annotation.TableName;
            @TableName("id_only")
            public class IdOnlyEntity {
                private Long id;
                private String name;
            }
            """)
        self.write("src/main/java/com/example/demo/domain/RelationEntity.java", """\
            package com.example.demo.domain;
            import com.baomidou.mybatisplus.annotation.TableName;
            @TableName("relation")
            public class RelationEntity {
                private Long aId;
                private Long bId;
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-ENTITY-001")
        self.assertEqual(len(finding_lines(data, "BE-ENTITY-001")), 1)

    def test_sql_in_java(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/BadSqlServiceImpl.java", """\
            package com.example.demo.service.impl;
            import org.springframework.jdbc.core.JdbcTemplate;
            import org.springframework.stereotype.Service;
            @Service
            public class BadSqlServiceImpl {
                private JdbcTemplate jdbcTemplate;
                public void run() {
                    jdbcTemplate.queryForObject("select id from sys_user where id = ?", Long.class, 1L);
                }
            }
            """)
        self.write("src/main/java/com/example/demo/mapper/BadMapper.java", """\
            package com.example.demo.mapper;
            import org.apache.ibatis.annotations.Select;
            public interface BadMapper {
                @Select("select id from sys_user where id = #{id}")
                Long find(Long id);
            }
            """)
        self.write("src/main/java/com/example/demo/client/HttpClient.java", """\
            package com.example.demo.client;
            import okhttp3.Request;
            public interface HttpClient {
                @Delete(value = "/dossier", connectTimeout = 5000)
                void delete();
            }
            """)
        self.write("src/main/java/com/example/demo/service/impl/LogServiceImpl.java", """\
            package com.example.demo.service.impl;
            public class LogServiceImpl {
                public String msg() { return "delete from cache"; }
                // select * from sys_user
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-SQL-001")
        paths = {f["path"] for f in data["findings"] if f["rule"] == "BE-SQL-001"}
        self.assertIn("src/main/java/com/example/demo/service/impl/BadSqlServiceImpl.java", paths)
        self.assertIn("src/main/java/com/example/demo/mapper/BadMapper.java", paths)
        self.assertNotIn("src/main/java/com/example/demo/client/HttpClient.java", paths)
        self.assertNotIn("src/main/java/com/example/demo/service/impl/LogServiceImpl.java", paths)

    def test_jdbc_config_bean_not_flagged(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/config/JdbcConfig.java", """\
            package com.example.demo.config;
            import org.springframework.context.annotation.Bean;
            import org.springframework.context.annotation.Configuration;
            import org.springframework.jdbc.core.JdbcTemplate;
            import javax.sql.DataSource;
            @Configuration
            public class JdbcConfig {
                @Bean
                public JdbcTemplate jdbcTemplate(DataSource dataSource) {
                    return new JdbcTemplate(dataSource);
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_wrapper_usage_and_false_positive_controls(self) -> None:
        self.make_ok()
        source = """\
            package com.example.demo.service.impl;
            import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
            import com.baomidou.mybatisplus.core.toolkit.Wrappers;
            import java.nio.file.Files;
            import java.nio.file.Path;
            import java.util.function.Function;
            import org.springframework.stereotype.Service;
            @Service
            public class WrapperServiceImpl {
                public void bad() {
                    new LambdaQueryWrapper<Object>().last("limit 1");
                    new LambdaQueryWrapper<Object>().inSql("id", "select id from t");
                    new LambdaQueryWrapper<Object>().apply("CAST(x AS UNSIGNED) = 1");
                    Wrappers.lambdaQuery(Object.class).eq("id", 1L);
                }
                public boolean ok(Path p, Function<String, String> fn) {
                    boolean exists = Files.exists(p);
                    String s = fn.apply("x");
                    return exists && s != null;
                }
            }
            """
        self.write("src/main/java/com/example/demo/service/impl/WrapperServiceImpl.java", source)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-SQL-002")
        findings = [f for f in data["findings"] if f["rule"] == "BE-SQL-002"]
        self.assertEqual(len(findings), 3)
        fp_lines = {
            i for i, line in enumerate(textwrap.dedent(source).splitlines(), 1)
            if "Files.exists" in line or "fn.apply" in line
        }
        self.assertTrue(fp_lines)
        self.assertFalse(fp_lines & {f["line"] for f in findings})
        self.assertFalse(any(f["rule"] == "BE-SQL-003" for f in data["findings"]))

    def test_scaffold_mybatis_plus_usage_passes(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/ScaffoldServiceImpl.java", """\
            package com.example.demo.service.impl;
            import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
            import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
            import com.baomidou.mybatisplus.core.toolkit.Wrappers;
            import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
            import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
            import com.example.demo.domain.User;
            import com.example.demo.domain.vo.UserVo;
            import com.example.demo.mapper.UserMapper;
            import com.example.demo.service.IUserService;
            import java.util.List;
            import org.dromara.common.mybatis.core.page.PageQuery;
            import org.springframework.stereotype.Service;
            import org.springframework.transaction.annotation.Transactional;
            @Service
            public class ScaffoldServiceImpl extends ServiceImpl<UserMapper, User> implements IUserService {
                private final UserMapper userMapper;
                public ScaffoldServiceImpl(UserMapper userMapper) { this.userMapper = userMapper; }
                public UserVo one(Long id) { return userMapper.selectVoById(id); }
                public List<UserVo> byIds(List<Long> ids) { return userMapper.selectVoByIds(ids); }
                public List<User> listAll() { return userMapper.selectList(null); }
                public List<UserVo> voList(User query) { return userMapper.selectVoList(Wrappers.lambdaQuery(query)); }
                public Page<UserVo> page(PageQuery pageQuery, User query) {
                    return userMapper.selectVoPage(pageQuery.build(), Wrappers.lambdaQuery(query));
                }
                public List<UserVo> customList(User query) {
                    LambdaQueryWrapper<User> wrapper = Wrappers.lambdaQuery();
                    wrapper.eq(query.getStatus() != null, User::getStatus, query.getStatus());
                    wrapper.orderByDesc(User::getCreateTime);
                    return userMapper.selectVoList(wrapper);
                }
                public int insertOne(User user) { return userMapper.insert(user); }
                public int updateOne(User user) { return userMapper.updateById(user); }
                public int deleteOne(Long id) { return userMapper.deleteById(id); }
                public int deleteMany(List<Long> ids) { return userMapper.deleteByIds(ids); }
                public boolean batchInsert(List<User> users) { return userMapper.insertBatch(users); }
                public boolean batchUpdate(List<User> users) { return userMapper.updateBatchById(users); }
                public boolean batchUpsert(List<User> users) { return userMapper.insertOrUpdateBatch(users); }
                public boolean saveOne(User user) { return save(user); }
                public boolean saveMany(List<User> users) { return saveBatch(users); }
                public boolean removeOne(Long id) { return removeById(id); }
                public boolean removeMany(List<Long> ids) { return removeByIds(ids); }
                public User byId(Long id) { return getById(id); }
                public boolean updateChain(Long id) {
                    return lambdaUpdate().set(User::getStatus, 1).eq(User::getId, id).update();
                }
                public boolean updateWrapper(User user, Long id) {
                    LambdaUpdateWrapper<User> wrapper = Wrappers.lambdaUpdate();
                    wrapper.eq(User::getId, id);
                    return update(user, wrapper);
                }
                @Transactional(rollbackFor = Exception.class)
                public void txSaveAndUpdate(User user) {
                    save(user);
                    updateById(user);
                }
                public boolean existsQuery(Long id) {
                    return lambdaQuery().eq(User::getId, id).exists();
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])
        self.assertFalse(any(f["rule"] in ("BE-SQL-002", "BE-SQL-003") for f in data["findings"]))

    def test_wrapper_raw_fragments_and_unconditional_writes(self) -> None:
        self.make_ok()
        source = """\
            package com.example.demo.service.impl;
            import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
            import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
            import com.baomidou.mybatisplus.core.toolkit.Wrappers;
            import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
            import com.example.demo.domain.User;
            import com.example.demo.mapper.UserMapper;
            import java.util.HashMap;
            import java.util.Map;
            import org.springframework.stereotype.Service;
            @Service
            public class BadWriteServiceImpl extends ServiceImpl<UserMapper, User> {
                private final UserMapper userMapper;
                public BadWriteServiceImpl(UserMapper userMapper) { this.userMapper = userMapper; }
                public void bad(User user, Map<String, Object> map) {
                    userMapper.delete(null);
                    userMapper.delete(new LambdaQueryWrapper<User>());
                    userMapper.update(user, null);
                    userMapper.update(user, new LambdaUpdateWrapper<User>());
                    remove(new LambdaQueryWrapper<User>());
                    lambdaUpdate().set(User::getStatus, 0).update();
                    new LambdaQueryWrapper<User>().last("limit 1");
                    new LambdaQueryWrapper<User>().inSql("id", "select id from t");
                    map.remove(null);
                }
                public void safe(User user, Map<String, Object> map) {
                    userMapper.delete(new LambdaQueryWrapper<User>().eq(User::getStatus, 1));
                    userMapper.update(user, new LambdaUpdateWrapper<User>().eq(User::getId, user.getId()));
                    remove(Wrappers.lambdaQuery(User.class).eq(User::getId, 1L));
                    lambdaUpdate().set(User::getStatus, 0).eq(User::getId, 1L).update();
                    Wrappers.lambdaQuery(User.class).eq(User::getId, 1L);
                    Wrappers.lambdaQuery(User.class).exists();
                    map.remove(null);
                }
            }
            """
        self.write("src/main/java/com/example/demo/service/impl/BadWriteServiceImpl.java", source)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-SQL-002")
        self.assert_rule(data, "BE-SQL-003")
        sql3 = [f for f in data["findings"] if f["rule"] == "BE-SQL-003"]
        lines = textwrap.dedent(source).splitlines()
        expected = {
            i for i, line in enumerate(lines, 1)
            if any(k in line for k in (
                "userMapper.delete(null)",
                "delete(new LambdaQueryWrapper<User>())",
                "userMapper.update(user, null)",
                "update(user, new LambdaUpdateWrapper<User>())",
                "remove(new LambdaQueryWrapper<User>())",
                "lambdaUpdate().set(User::getStatus, 0).update()",
            ))
        }
        self.assertEqual({f["line"] for f in sql3}, expected)
        sql2 = [f for f in data["findings"] if f["rule"] == "BE-SQL-002"]
        self.assertEqual(len(sql2), 2)
        self.assertFalse(any("map.remove(null)" in lines[f["line"] - 1] for f in sql3))

    def test_provider_and_missing_xml(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/mapper/ProviderMapper.java", """\
            package com.example.demo.mapper;
            import org.apache.ibatis.annotations.SelectProvider;
            public interface ProviderMapper {
                @SelectProvider(type = ProviderSql.class, method = "find")
                Long find(Long id);
            }
            """)
        self.write("src/main/java/com/example/demo/mapper/CustomMapper.java", """\
            package com.example.demo.mapper;
            import com.example.demo.domain.User;
            import org.dromara.common.mybatis.core.mapper.BaseMapperPlus;
            public interface CustomMapper extends BaseMapperPlus<User, Object> {
                Long missingInXml(Long id);
            }
            """)
        self.write("src/main/java/com/example/demo/mapper/OverrideMapper.java", """\
            package com.example.demo.mapper;
            import com.baomidou.mybatisplus.core.toolkit.Constants;
            import com.example.demo.domain.User;
            import org.apache.ibatis.annotations.Param;
            import org.dromara.common.mybatis.core.mapper.BaseMapperPlus;
            import java.io.Serializable;
            import java.util.Collection;
            import java.util.List;
            public interface OverrideMapper extends BaseMapperPlus<User, Object> {
                @Override
                List<User> selectByIds(@Param(Constants.COLL) Collection<? extends Serializable> idList);
                @Override
                int updateById(@Param(Constants.ENTITY) User entity);
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-SQL-001")
        self.assert_rule(data, "SQL-XML-006")
        sql6 = [f for f in data["findings"] if f["rule"] == "SQL-XML-006"]
        self.assertTrue(any(f["path"].endswith("CustomMapper.java") and f["line"] > 1 for f in sql6))
        self.assertFalse(any(f["path"].endswith("ProviderMapper.java") and f["rule"] == "BE-SQL-003" for f in data["findings"]))
        self.assertFalse(any(f["path"].endswith("OverrideMapper.java") for f in sql6))

    def test_base_mapper_plus_without_custom_methods_needs_no_xml(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/mapper/PureMapper.java", """\
            package com.example.demo.mapper;
            import com.example.demo.domain.User;
            import com.example.demo.domain.vo.UserVo;
            import org.dromara.common.mybatis.core.mapper.BaseMapperPlus;
            public interface PureMapper extends BaseMapperPlus<User, UserVo> {
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])
        self.assertFalse(any(f["rule"] == "SQL-XML-006" for f in data["findings"]))

    def test_service_impl_unqualified_builtin_writes_need_transaction(self) -> None:
        self.make_ok()
        source = """\
            package com.example.demo.service.impl;
            import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
            import com.example.demo.domain.User;
            import com.example.demo.mapper.UserMapper;
            import org.springframework.stereotype.Service;
            import org.springframework.transaction.annotation.Transactional;
            @Service
            public class UnqualifiedTxServiceImpl extends ServiceImpl<UserMapper, User> {
                public void twoWrites(User user) {
                    save(user);
                    updateById(user);
                }
                @Transactional(rollbackFor = Exception.class)
                public void okTwoWrites(User user) {
                    save(user);
                    updateById(user);
                }
            }
            """
        self.write("src/main/java/com/example/demo/service/impl/UnqualifiedTxServiceImpl.java", source)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-TX-001")
        tx_lines = finding_lines(data, "BE-TX-001")
        self.assertEqual(len(tx_lines), 1)
        lines = textwrap.dedent(source).splitlines()
        self.assertIn("twoWrites", lines[tx_lines[0] - 1])

    def test_pagehelper_and_framework_pagequery(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/PageController.java", """\
            package com.example.demo.controller;
            import com.github.pagehelper.PageHelper;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            @RestController
            public class PageController {
                @SaCheckPermission("system:user:list")
                @GetMapping("/list")
                public R<Void> list() {
                    PageHelper.startPage(1, 10);
                    return R.ok();
                }
            }
            """)
        self.write("src/main/java/com/example/demo/common/PageQuery.java", """\
            package com.example.demo.common;
            import com.github.pagehelper.PageHelper;
            public class PageQuery {
                public void build() { PageHelper.startPage(1, 10); }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "BE-PAGE-001")
        self.assertEqual(len(finding_lines(data, "BE-PAGE-001")), 1)

    # ------------------------------------------------------------------
    # Mapper XML
    # ------------------------------------------------------------------

    def test_xml_interpolation_and_allowlist(self) -> None:
        self.make_ok()
        self.write("src/main/resources/mapper/UserMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.UserMapper">
                <!-- ${commentedOut} -->
                <select id="a" resultType="com.example.demo.domain.vo.UserVo">
                    select id from ${table} where del_flag = '0'
                </select>
                <select id="b" resultType="com.example.demo.domain.vo.UserVo">
                    select id from sys_user ${ew.customSqlSegment}
                </select>
                <select id="c" resultType="com.example.demo.domain.vo.UserVo">
                    select id from sys_user ${ew.sqlSegment}
                </select>
                <select id="d" resultType="com.example.demo.domain.vo.UserVo">
                    select id from sys_user ${ew.getCustomSqlSegment}
                </select>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "SQL-XML-001")
        self.assertEqual(len(finding_lines(data, "SQL-XML-001")), 1)

    def test_xml_select_star(self) -> None:
        self.make_ok()
        self.write("src/main/resources/mapper/UserMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.UserMapper">
                <select id="a" resultType="com.example.demo.domain.vo.UserVo">
                    select * from sys_user where del_flag = '0'
                </select>
                <select id="b" resultType="com.example.demo.domain.vo.UserVo">
                    select u.* from sys_user u where u.del_flag = '0'
                </select>
                <select id="c" resultType="long">
                    select count(*) from sys_user where del_flag = '0'
                </select>
                <select id="d" resultType="com.example.demo.domain.vo.UserVo">
                    select id, user_name from sys_user where del_flag = '0'
                </select>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "SQL-XML-002")
        self.assertEqual(len(finding_lines(data, "SQL-XML-002")), 2)

    def test_xml_update_delete_where(self) -> None:
        self.make_ok()
        self.write("src/main/resources/mapper/UserMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.UserMapper">
                <update id="a">update sys_user set status = 0</update>
                <update id="b">update sys_user <set>status = 0</set> <where>id = #{id}</where></update>
                <delete id="c">delete from sys_user</delete>
                <delete id="d">delete from sys_user where id = #{id}</delete>
                <update id="e">
                    update sys_user set status = 0
                    <!-- where id = 1 -->
                </update>
                <update id="f" statementType="CALLABLE">
                    call refresh_user_report(#{id})
                </update>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "SQL-XML-003")
        self.assertEqual(len(finding_lines(data, "SQL-XML-003")), 3)

    def test_xml_namespace(self) -> None:
        self.make_ok()
        self.write("src/main/resources/mapper/UserMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.WrongMapper">
                <select id="a" resultType="long">select count(*) from sys_user</select>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "SQL-XML-004")

    def test_xml_ddl_forbidden_and_method_coverage(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/mapper/NewMapper.java", """\
            package com.example.demo.mapper;
            public interface NewMapper {
                Long findAll(Long id);
                Long missingInXml(Long id);
            }
            """)
        self.write("src/main/resources/mapper/NewMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.NewMapper">
                <select id="findAll" resultType="long">
                    select count(*) from sys_user where drop_flag = 0 and note != 'create table x'
                </select>
                <update id="createBad">create table bad_x (id bigint)</update>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "SQL-XML-005")
        self.assert_rule(data, "SQL-XML-006")
        self.assertEqual(len(finding_lines(data, "SQL-XML-006")), 1)
        self.assertFalse(any(f["rule"] == "SQL-XML-005" and f["line"] == 4 for f in data["findings"]))

    def test_xml_only_resources_skips_namespace_check(self) -> None:
        self.write("src/main/resources/mapper/UserMapper.xml", """\
            <?xml version="1.0" encoding="UTF-8" ?>
            <mapper namespace="com.example.demo.mapper.UserMapper">
                <select id="a" resultType="long">select count(*) from sys_user where del_flag = '0'</select>
            </mapper>
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])
        self.assertIn("SQL-XML-004", data["rules_skipped"])

    # ------------------------------------------------------------------
    # DDL / migration
    # ------------------------------------------------------------------

    def test_ddl_new_table_rules(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE bad_table (
                id int not null comment '主键',
                create_by bigint not null comment '创建人',
                create_time timestamp not null comment '创建时间',
                del_flag varchar(2) not null comment '删除标识',
                user_name varchar(100) not null,
                amount float null comment '金额',
                price decimal(10,0) null comment '价格',
                payment_type varchar(20) null comment '支付类型',
                refund_num int null comment '退款次数',
                primary key (id)
            ) ENGINE=MyISAM DEFAULT CHARSET=utf8 COMMENT='用户表';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        for rule in ("DB-DDL-002", "DB-DDL-004", "DB-DDL-005", "DB-DDL-006",
                     "DB-DDL-007", "DB-DDL-008", "DB-DDL-009"):
            self.assert_rule(data, rule)
        self.assertEqual(len(finding_lines(data, "DB-DDL-005")), 2)
        self.assertNotIn("DB-DDL-001", rule_ids(data))
        self.assertNotIn("DB-DDL-003", rule_ids(data))

    def test_ddl_missing_pk_and_comments(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE no_pk (
                create_dept bigint null comment '创建部门',
                create_by bigint not null comment '创建人',
                create_time datetime not null comment '创建时间',
                update_by bigint null comment '更新人',
                update_time datetime null comment '更新时间',
                name varchar(50) not null comment 'primary key default 0 not null',
                extra varchar(20) null
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-001")
        self.assert_rule(data, "DB-DDL-003")
        self.assert_rule(data, "DB-DDL-004")

    def test_ddl_ctas_and_like(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE copy_table AS SELECT id, name FROM sys_user;
            CREATE TABLE like_table LIKE sys_user;
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-010")
        self.assertEqual(len(finding_lines(data, "DB-DDL-010")), 1)

    def test_ddl_backticks_if_not_exists_and_constraint_pk(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE IF NOT EXISTS `ok_table` (
                `id` bigint NOT NULL COMMENT '主键',
                `tenant_id` varchar(20) NOT NULL COMMENT '租户编号',
                `create_dept` bigint NULL COMMENT '创建部门',
                `create_by` bigint NULL COMMENT '创建者',
                `create_time` datetime NULL COMMENT '创建时间',
                `update_by` bigint NULL COMMENT '更新者',
                `update_time` datetime NULL COMMENT '更新时间',
                `del_flag` char(1) NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）',
                `name` varchar(50) NOT NULL COMMENT '名称',
                CONSTRAINT pk_ok PRIMARY KEY (`id`),
                KEY `idx_name` (`name`(10))
            ) ENGINE InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='ok charset=latin1 engine=MyISAM';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_ddl_index_and_duplicate_columns(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE bad_index (
                id bigint not null comment '主键',
                tenant_id varchar(20) not null comment '租户编号',
                create_dept bigint null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time datetime null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                del_flag char(1) default '0' not null comment '删除标识（0存在 1删除）',
                name varchar(50) not null comment '名称',
                name varchar(50) null comment '重复名称',
                primary key (id),
                key idx_missing (missing_col),
                key idx_name (name(10)),
                unique key uk_name (name),
                constraint fk_x foreign key (name) references other(name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='索引测试表';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-012")
        self.assert_rule(data, "DB-DDL-013")
        self.assertEqual(len(finding_lines(data, "DB-DDL-012")), 1)

    def test_non_mysql_dialect_skipped(self) -> None:
        self.write("sql/postgres.sql", """\
            CREATE TABLE pg_table (
                id BIGSERIAL PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL,
                payload JSONB
            );
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 3)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["db_dialect"], "other")
        self.assertIn("DB-DIALECT", data["rules_skipped"])
        self.assertEqual(data["findings"], [])

    def test_mysql_from_dual_not_misdetected_as_oracle(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE ok_dual (
                id bigint not null comment '主键',
                tenant_id varchar(20) not null comment '租户编号',
                create_dept bigint null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time datetime null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                del_flag char(1) default '0' not null comment '删除标识（0存在 1删除）',
                amount numeric(24,2) default 0.00 not null comment '金额',
                primary key (id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MySQL 表';
            SELECT 1 FROM DUAL;
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])
        self.assertEqual(data["db_dialect"], "mysql")

    def test_ddl_require_tenant(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE no_tenant (
                id bigint not null comment '主键',
                create_dept bigint null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time datetime null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                del_flag char(1) default '0' not null comment '删除标识（0存在 1删除）',
                primary key (id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='无租户表';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-011")
        code, data, _ = run_gate(self.root, "--allow-non-tenant")
        self.assertEqual(code, 0, data["findings"])
        self.assertIn("DB-DDL-011", data["rules_skipped"])
        code, data, _ = run_gate(self.root, "--require-tenant")
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-011")
        code, data, _ = run_gate(self.root, "--require-tenant", "--allow-non-tenant")
        self.assertEqual(code, 2)

    def test_ddl_tenant_and_common_field_types(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE bad_common (
                id int null comment '阅读记录标识',
                tenant_id varchar(32) null comment '租户编号',
                create_dept int null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time date null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                del_flag varchar(2) default '1' comment '删除标识',
                primary key (id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='通用字段违规表';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        for rule in ("DB-DDL-009", "DB-DDL-011", "DB-DDL-014", "DB-DDL-015"):
            self.assert_rule(data, rule)
        self.assertGreaterEqual(len(finding_lines(data, "DB-DDL-009")), 3)
        self.assertGreaterEqual(len(finding_lines(data, "DB-DDL-011")), 2)
        self.assertGreaterEqual(len(finding_lines(data, "DB-DDL-014")), 2)
        self.assertGreaterEqual(len(finding_lines(data, "DB-DDL-015")), 2)

    def test_ddl_missing_del_flag_and_auto_increment(self) -> None:
        self.write("sql/schema.sql", """\
            CREATE TABLE missing_common (
                id bigint not null auto_increment comment '主键',
                tenant_id varchar(20) not null comment '租户编号',
                create_dept bigint null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time datetime null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                primary key (id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='缺删除标识';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-DDL-009")
        self.assert_rule(data, "DB-DDL-014")

    def test_legacy_mode_skips_design_rules_but_checks_migrations(self) -> None:
        self.write("sql/20240101_legacy.sql", """\
            CREATE TABLE old_table (
                id int not null,
                name varchar(50)
            ) ENGINE=MyISAM DEFAULT CHARSET=utf8;
            ALTER TABLE old_table ADD COLUMN mobile varchar(20) NOT NULL;
            ALTER TABLE old_table ADD COLUMN email varchar(100) NOT NULL DEFAULT '';
            ALTER TABLE old_table DROP COLUMN name;
            ALTER TABLE old_table DROP INDEX idx_name;
            ALTER TABLE old_table ADD INDEX idx_mobile (mobile);
            DROP TABLE IF EXISTS old_tmp;
            TRUNCATE TABLE old_table;
            DELETE FROM old_table;
            DELETE FROM old_table WHERE id = 1;
            UPDATE old_table SET mobile = '1';
            UPDATE old_table SET mobile = '2' WHERE id = 1;
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(data["db_mode"], "legacy")
        for rule in ("DB-DDL-001", "DB-DDL-002", "DB-DDL-003", "DB-DDL-004",
                     "DB-DDL-005", "DB-DDL-006", "DB-DDL-007", "DB-DDL-008",
                     "DB-DDL-009", "DB-DDL-010"):
            self.assertNotIn(rule, rule_ids(data))
        self.assert_rule(data, "DB-MIG-001")
        self.assert_rule(data, "DB-MIG-002")
        self.assert_rule(data, "DB-MIG-003")
        self.assertEqual(len(finding_lines(data, "DB-MIG-001")), 1)
        self.assertEqual(len(finding_lines(data, "DB-MIG-002")), 3)
        self.assertEqual(len(finding_lines(data, "DB-MIG-003")), 2)
        # explicit new mode checks the historical table too
        code, data, _ = run_gate(self.root, "--db-mode", "new")
        self.assertEqual(code, 1)
        self.assertEqual(data["db_mode"], "new")
        self.assert_rule(data, "DB-DDL-001")
        self.assert_rule(data, "DB-DDL-002")

    def test_migration_comment_and_string_false_positive_controls(self) -> None:
        self.write("sql/migration.sql", """\
            ALTER TABLE t ADD COLUMN c varchar(10) NULL COMMENT 'not null';
            UPDATE t SET a = 'where';
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assertNotIn("DB-MIG-001", rule_ids(data))
        self.assert_rule(data, "DB-MIG-002")

    def test_sql_comments_strings_and_delimiter(self) -> None:
        self.write("sql/schema.sql", """\
            -- DROP TABLE commented_out;
            /* TRUNCATE TABLE also_commented; */
            INSERT INTO sys_user (id, name) VALUES (1, 'a;b');
            CREATE TABLE ok_table (
                id bigint not null comment '主键; 含分号',
                tenant_id varchar(20) not null comment '租户编号',
                create_dept bigint null comment '创建部门',
                create_by bigint null comment '创建者',
                create_time datetime null comment '创建时间',
                update_by bigint null comment '更新者',
                update_time datetime null comment '更新时间',
                del_flag char(1) default '0' not null comment '删除标识（0存在 1删除）',
                primary key (id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='表; 含分号';
            DELIMITER $$
            CREATE PROCEDURE p()
            BEGIN
                TRUNCATE TABLE sys_user;
                DELETE FROM sys_user;
            END$$
            DELIMITER ;
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_exclude_option(self) -> None:
        self.make_ok()
        self.write("sql/bad.sql", "DROP TABLE sys_user;\n")
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        self.assert_rule(data, "DB-MIG-003")
        code, data, _ = run_gate(self.root, "--exclude", "sql/**")
        self.assertEqual(code, 0, data["findings"])

    # ------------------------------------------------------------------
    # Safety / comments / no execution
    # ------------------------------------------------------------------

    def test_comments_do_not_trigger_java_rules(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/CommentServiceImpl.java", """\
            package com.example.demo.service.impl;
            import org.springframework.stereotype.Service;
            @Service
            public class CommentServiceImpl {
                // @Select("select * from sys_user")
                // JdbcTemplate jdbcTemplate;
                // @Transactional
                // PageHelper.startPage(1, 10);
                /* @SaCheckPermission("bad") */
                public void ok() {}
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])

    def test_no_execution_of_scanned_files(self) -> None:
        marker = self.root / "marker.txt"
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/EvilController.java", f"""\
            package com.example.demo.controller;
            import java.nio.file.Files;
            import java.nio.file.Path;
            @RestController
            public class EvilController {{
                static {{
                    try {{ Files.writeString(Path.of("{marker.as_posix()}"), "executed"); }} catch (Exception e) {{}}
                }}
                @SaCheckPermission("system:evil:add")
                @PostMapping("/evil")
                public R<Void> evil(@Validated @RequestBody UserBo bo) {{ return R.ok(); }}
            }}
            """)
        code, data, _ = run_gate(self.root)
        self.assertFalse(marker.exists(), "scanned file must not be executed")

    def test_sanitization_no_source_or_secret_in_output(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/service/impl/SecretServiceImpl.java", """\
            package com.example.demo.service.impl;
            import org.springframework.jdbc.core.JdbcTemplate;
            import org.springframework.stereotype.Service;
            @Service
            public class SecretServiceImpl {
                private JdbcTemplate jdbcTemplate;
                private String password = "super-secret-value";
                public void run() {
                    jdbcTemplate.queryForObject("select password from sys_user where id = ?", String.class, 1L);
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 1)
        text = json.dumps(data, ensure_ascii=False)
        self.assertNotIn("super-secret-value", text)
        self.assertNotIn("select password from sys_user", text)
        self.assertNotIn(str(self.root), text)

    def test_symlink_outside_root_is_skipped(self) -> None:
        self.make_ok()
        outside = Path(self.tmp.name).parent / "outside_secret.sql"
        try:
            outside.write_text("DROP TABLE outside;\n", encoding="utf-8")
            link = self.root / "sql" / "link.sql"
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported on this platform")
        try:
            code, data, _ = run_gate(self.root)
            self.assertEqual(code, 0, data["findings"])
        finally:
            try:
                outside.unlink()
            except OSError:
                pass

    def test_multiline_annotations_and_methods(self) -> None:
        self.make_ok()
        self.write("src/main/java/com/example/demo/controller/MultiController.java", """\
            package com.example.demo.controller;
            import cn.dev33.satoken.annotation.SaCheckPermission;
            import com.example.demo.domain.bo.UserBo;
            @RestController
            public class MultiController {
                @SaCheckPermission(
                    value = {"system:user:add", "system:user:edit"},
                    mode = SaMode.OR
                )
                @PostMapping(
                    value = "/multi"
                )
                public R<Void> multi(
                    @Validated(AddGroup.class)
                    @RequestBody
                    UserBo bo
                ) {
                    return R.ok();
                }
            }
            """)
        code, data, _ = run_gate(self.root)
        self.assertEqual(code, 0, data["findings"])


if __name__ == "__main__":
    unittest.main()
