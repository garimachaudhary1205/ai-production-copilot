package com.poocho.copilot.controller;

import com.poocho.copilot.dto.LoginRequest;
import com.poocho.copilot.dto.LoginResponse;
import com.poocho.copilot.security.JwtService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * In-memory authentication for the demo. Plain-compare credentials, then issues
 * a signed JWT with subject=username and a role claim ("ROLE_*").
 */
@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private record User(String password, String role) {
    }

    private static final Map<String, User> USERS = Map.of(
            "engineer", new User("engineer", "ROLE_ENGINEER"),
            "admin", new User("admin", "ROLE_ADMIN"),
            "viewer", new User("viewer", "ROLE_VIEWER"));

    private final JwtService jwtService;

    public AuthController(JwtService jwtService) {
        this.jwtService = jwtService;
    }

    @PostMapping("/login")
    public ResponseEntity<?> login(@RequestBody LoginRequest request) {
        if (request == null || request.username() == null || request.password() == null) {
            return ResponseEntity.status(400).body(Map.of("error", "username and password required"));
        }

        User user = USERS.get(request.username());
        if (user == null || !user.password().equals(request.password())) {
            return ResponseEntity.status(401).body(Map.of("error", "Invalid credentials"));
        }

        String token = jwtService.generateToken(request.username(), user.role());
        return ResponseEntity.ok(new LoginResponse(token, user.role()));
    }
}
