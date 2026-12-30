package com.example.demo.mapper;

import com.example.demo.domain.User;
import com.example.demo.domain.vo.UserStatVo;
import com.example.demo.domain.vo.UserVo;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.dromara.common.mybatis.core.mapper.BaseMapperPlus;

import java.util.List;

/**
 * 单表 CRUD/分页/条件查询/逻辑删除使用 BaseMapperPlus 内置方法；
 * 自定义统计与逻辑恢复等手写 SQL 在 UserMapper.xml 中声明并实现。
 */
@Mapper
public interface UserMapper extends BaseMapperPlus<User, UserVo> {

    List<UserStatVo> selectUserStat(@Param("tenantId") String tenantId);

    int restoreById(@Param("id") Long id, @Param("tenantId") String tenantId,
                    @Param("updateBy") Long updateBy);
}
