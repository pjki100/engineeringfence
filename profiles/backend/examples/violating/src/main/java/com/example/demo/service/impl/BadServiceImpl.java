package com.example.demo.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.example.demo.domain.User;
import com.example.demo.mapper.UserMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class BadServiceImpl extends ServiceImpl<UserMapper, User> {

    @Transactional(rollbackFor = Exception.class)
    public void saveUser(User user) {
        save(user);
    }

    public void badWrapper() {
        new LambdaQueryWrapper<User>().last("limit 1");
        new LambdaQueryWrapper<User>().inSql("id", "select id from t");
    }

    public void badUnconditionalWrite() {
        baseMapper.delete(null);
        baseMapper.delete(new LambdaQueryWrapper<>());
        baseMapper.update(new User(), new LambdaQueryWrapper<>());
        lambdaUpdate().set(User::getStatus, 0).update();
    }
}
