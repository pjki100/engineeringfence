package com.example.demo.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.example.demo.mapper.UserMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class BadServiceImpl extends ServiceImpl<UserMapper, Object> {

    @Transactional(rollbackFor = Exception.class)
    public void saveUser(Object user) {
        save(user);
    }

    public void updateUser(Object user) {
        updateById(user);
    }

    public Object getUser(Long id) {
        return baseMapper.selectById(id);
    }

    public void wrapper() {
        new LambdaQueryWrapper<Object>().eq("status", "0");
    }
}
