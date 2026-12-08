package com.example.demo;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class HelloController {

    @Value("${APP_VERSION:dev}")
    private String version;

    @GetMapping("/")
    public String hello() {
        return "Hello from demo-app! version=" + version;
    }
}
