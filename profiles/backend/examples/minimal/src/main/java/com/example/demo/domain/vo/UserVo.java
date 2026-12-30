package com.example.demo.domain.vo;

import lombok.Data;

import java.util.Date;

@Data
public class UserVo {
    private Long id;
    private String userName;
    private Integer status;
    private Date createTime;
}
