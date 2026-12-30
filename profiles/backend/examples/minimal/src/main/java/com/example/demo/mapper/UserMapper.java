package com.example.demo.mapper;

import com.example.demo.domain.User;
import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserVo;
import org.apache.ibatis.annotations.Mapper;

import java.util.List;

@Mapper
public interface UserMapper {
    TableDataInfo<UserVo> selectPageList(UserBo bo);
    List<UserVo> selectUserList(Long id);
    int insertUser(User user);
    int updateUser(User user);
    int updateStatus(Long id, Integer status);
    int deleteUserById(Long id);
}
