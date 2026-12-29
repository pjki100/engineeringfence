package com.example.demo.controller;

import cn.dev33.satoken.annotation.SaCheckPermission;
import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserVo;
import com.example.demo.service.IUserService;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;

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
    public TableDataInfo<UserVo> list(UserBo bo) {
        return userService.queryPageList(bo);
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
}
