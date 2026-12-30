package com.example.demo.service.impl;

import com.example.demo.domain.User;
import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserVo;
import com.example.demo.mapper.UserMapper;
import com.example.demo.service.IUserService;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class UserServiceImpl implements IUserService {

    private final UserMapper baseMapper;

    public UserServiceImpl(UserMapper baseMapper) {
        this.baseMapper = baseMapper;
    }

    public TableDataInfo<UserVo> queryPageList(UserBo bo) {
        return baseMapper.selectPageList(bo);
    }

    public void insertUser(UserBo bo) {
        User user = new User();
        baseMapper.insertUser(user);
    }

    public void updateUser(UserBo bo) {
        User user = new User();
        baseMapper.updateUser(user);
    }

    public void deleteUser(Long id) {
        baseMapper.deleteUserById(id);
    }

    @Transactional(rollbackFor = Exception.class)
    public void saveTwo(UserBo bo) {
        User user = new User();
        baseMapper.insertUser(user);
        baseMapper.updateUser(user);
    }
}
