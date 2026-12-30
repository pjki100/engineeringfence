CREATE TABLE sys_user (
    id          bigint       NOT NULL COMMENT '用户标识',
    tenant_id   varchar(20)  NOT NULL COMMENT '租户编号',
    create_dept bigint                COMMENT '创建部门',
    create_by   bigint                COMMENT '创建者',
    create_time datetime              COMMENT '创建时间',
    update_by   bigint                COMMENT '更新者',
    update_time datetime              COMMENT '更新时间',
    del_flag    char(1)      NOT NULL DEFAULT '0' COMMENT '删除标识（0存在 1删除）',
    user_name   varchar(100) NOT NULL COMMENT '用户名',
    status      int          NOT NULL DEFAULT 1 COMMENT '状态',
    amount      decimal(24,2) NOT NULL DEFAULT 0.00 COMMENT '金额',
    primary key (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';
