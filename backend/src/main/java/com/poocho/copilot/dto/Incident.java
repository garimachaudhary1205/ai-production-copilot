package com.poocho.copilot.dto;

public record Incident(
        String id,
        String title,
        String severity,
        String service,
        String status) {
}
