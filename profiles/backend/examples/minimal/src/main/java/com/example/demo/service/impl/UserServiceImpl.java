package com.example.demo.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.example.demo.domain.User;
import com.example.demo.domain.bo.UserBo;
import com.example.demo.domain.vo.UserStatVo;
import com.example.demo.domain.vo.UserVo;
import com.example.demo.mapper.UserMapper;
import com.example.demo.service.IUserService;
import org.dromara.common.core.exception.ServiceException;
import org.dromara.common.core.utils.MapstructUtils;
import org.dromara.common.core.utils.StringUtils;
import org.dromara.common.mybatis.core.page.PageQuery;
import org.dromara.common.mybatis.core.page.TableDataInfo;
import org.dromara.common.satoken.utils.LoginHelper;
import org.dromara.common.tenant.helper.TenantHelper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
public class UserServiceImpl extends ServiceImpl<UserMapper, User> implements IUserService {

    @Override
    public TableDataInfo<UserVo> queryPageList(UserBo bo, PageQuery pageQuery) {
        LambdaQueryWrapper<User> wrapper = buildQueryWrapper(bo);
        Page<UserVo> page = baseMapper.selectVoPage(pageQuery.build(), wrapper);
        return TableDataInfo.build(page);
    }

    @Override
    public List<UserVo> queryList(UserBo bo) {
        return baseMapper.selectVoList(buildQueryWrapper(bo));
    }

    @Override
    public UserVo queryById(Long id) {
        UserVo vo = baseMapper.selectVoById(id);
        if (vo == null) {
            throw new ServiceException("用户不存在或无权访问");
        }
        return vo;
    }

    @Override
    public void insertUser(UserBo bo) {
        User entity = MapstructUtils.convert(bo, User.class);
        entity.setTenantId(TenantHelper.getTenantId());
        boolean saved = save(entity);
        if (!saved) {
            throw new ServiceException("新增用户失败");
        }
        bo.setId(entity.getId());
    }

    @Override
    public void updateUser(UserBo bo) {
        User entity = MapstructUtils.convert(bo, User.class);
        entity.setTenantId(TenantHelper.getTenantId());
        boolean updated = updateById(entity);
        if (!updated) {
            throw new ServiceException("用户不存在、已删除或无权修改");
        }
    }

    @Override
    public void deleteUser(Long id) {
        boolean removed = removeById(id);
        if (!removed) {
            throw new ServiceException("用户不存在、已删除或无权删除");
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void deleteUsers(List<Long> ids) {
        if (ids == null || ids.isEmpty()) {
            throw new ServiceException("删除用户ID不能为空");
        }
        boolean removed = removeByIds(ids);
        if (!removed) {
            throw new ServiceException("批量删除失败或记录已删除");
        }
    }

    @Override
    public void restoreUser(Long id) {
        int rows = baseMapper.restoreById(id, TenantHelper.getTenantId(), LoginHelper.getUserId());
        if (rows != 1) {
            throw new ServiceException("用户不存在、未删除或无权恢复");
        }
    }

    @Override
    public List<UserStatVo> queryUserStat() {
        return baseMapper.selectUserStat(TenantHelper.getTenantId());
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void saveTwo(UserBo bo) {
        User entity = MapstructUtils.convert(bo, User.class);
        entity.setTenantId(TenantHelper.getTenantId());
        save(entity);
        updateById(entity);
    }

    private LambdaQueryWrapper<User> buildQueryWrapper(UserBo bo) {
        LambdaQueryWrapper<User> wrapper = Wrappers.lambdaQuery();
        wrapper.eq(StringUtils.isNotBlank(bo.getUserName()), User::getUserName, bo.getUserName());
        wrapper.eq(bo.getStatus() != null, User::getStatus, bo.getStatus());
        wrapper.orderByDesc(User::getCreateTime);
        return wrapper;
    }
}
