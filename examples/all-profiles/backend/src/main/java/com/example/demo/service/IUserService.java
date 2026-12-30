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
