package com.example.demo.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Select;

public interface UserMapper extends BaseMapper<Object> {
    @Select("select * from sys_user where id = #{id}")
    Object findById(Long id);
}
