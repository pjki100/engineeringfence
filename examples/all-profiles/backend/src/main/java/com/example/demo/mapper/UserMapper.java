package com.example.demo.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.example.demo.domain.User;
import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserVo;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface UserMapper extends BaseMapper<User> {
    TableDataInfo<UserVo> selectPageList(UserBo bo);
    int updateStatus(Long id, Integer status);
    int deleteUserById(Long id);
}
