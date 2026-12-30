CREATE TABLE bad_table (
    id int not null comment '主键',
    create_by bigint not null comment '创建人',
    create_time timestamp not null comment '创建时间',
    del_flag varchar(2) not null comment '删除标识',
    user_name varchar(100) not null,
    amount float null comment '金额',
    primary key (id)
) ENGINE=MyISAM DEFAULT CHARSET=utf8 COMMENT='用户表';

DROP TABLE IF EXISTS old_table;
DELETE FROM bad_table;


CREATE TABLE bad_table2 (
    id bigint NOT NULL AUTO_INCREMENT COMMENT '主键',
    tenant_id varchar(20) DEFAULT NULL COMMENT '租户编号',
    del_flag char(1) DEFAULT NULL COMMENT '删除标识',
    create_dept varchar(20) COMMENT '创建部门',
    create_by bigint COMMENT '创建者',
    create_time timestamp NULL COMMENT '创建时间',
    update_by bigint COMMENT '更新者',
    update_time timestamp NULL COMMENT '更新时间',
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='错误示例表2';
