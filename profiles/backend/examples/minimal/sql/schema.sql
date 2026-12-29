CREATE TABLE sys_user (
    id          bigint       not null comment '主键',
    tenant_id   varchar(32)  not null comment '租户编号',
    create_dept bigint       null comment '创建部门',
    create_by   bigint       not null comment '创建人',
    create_time datetime     not null comment '创建时间',
    update_by   bigint       null comment '更新人',
    update_time datetime     null comment '更新时间',
    del_flag    varchar(2)   default '0' not null comment '删除标识',
    user_name   varchar(100) not null comment '用户名',
    status      int          not null default 1 comment '状态',
    amount      decimal(24,2) default 0.00 not null comment '金额',
    primary key (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';
