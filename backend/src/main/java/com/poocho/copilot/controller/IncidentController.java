package com.poocho.copilot.controller;

import com.poocho.copilot.dto.Incident;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * Static incident feed. Any authenticated role may read it (enforced by the
 * SecurityFilterChain "anyRequest().authenticated()" rule).
 */
@RestController
@RequestMapping("/api/incidents")
public class IncidentController {

    private static final List<Incident> INCIDENTS = List.of(
            new Incident("INC-1001", "Payment API — 500 Errors", "HIGH", "payment-service", "investigating"),
            new Incident("INC-1002", "Currency Validation Regression", "HIGH", "payment-service", "investigating"),
            new Incident("INC-1003", "Checkout Latency Spike", "MEDIUM", "checkout-service", "monitoring"));

    @GetMapping
    public List<Incident> listIncidents() {
        return INCIDENTS;
    }
}
