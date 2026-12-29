package com.example.demo.controller;

import com.example.demo.mapper.UserMapper;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import java.util.Map;

@RestController
@RequestMapping("/system/bad")
public class BadController {
    private final UserMapper userMapper;
    private final JdbcTemplate jdbcTemplate;

    public BadController(UserMapper userMapper, JdbcTemplate jdbcTemplate) {
        this.userMapper = userMapper;
        this.jdbcTemplate = jdbcTemplate;
    }

    @PostMapping("/add")
    public Map<String, Object> add(@RequestBody Map<String, Object> body) {
        jdbcTemplate.queryForObject("select id from sys_user where id = ?", Long.class, 1L);
        return Map.of();
    }
}
