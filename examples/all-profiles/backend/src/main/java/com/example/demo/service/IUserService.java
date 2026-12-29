package com.example.demo.service;

import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserVo;

public interface IUserService {
    TableDataInfo<UserVo> queryPageList(UserBo bo);
    void insertUser(UserBo bo);
    void updateUser(UserBo bo);
    void deleteUser(Long id);
    void saveTwo(UserBo bo);
}
