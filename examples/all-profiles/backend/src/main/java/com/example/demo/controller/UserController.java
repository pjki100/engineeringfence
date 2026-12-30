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
