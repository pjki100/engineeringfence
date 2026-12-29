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
