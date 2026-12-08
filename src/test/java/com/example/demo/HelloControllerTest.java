package com.example.demo;

import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class HelloControllerTest {

    @Test
    void helloReturnsGreeting() {
        HelloController controller = new HelloController();
        assertTrue(controller.hello().startsWith("Hello from demo-app!"));
    }
}
