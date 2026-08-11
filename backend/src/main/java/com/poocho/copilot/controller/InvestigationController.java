package com.poocho.copilot.controller;

import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

/**
 * Proxies investigation + patch-lifecycle requests to the downstream Python AI
 * service and returns its JSON response body verbatim. ENGINEER or ADMIN only.
 *
 * The request body is forwarded as the raw JSON string received from the client
 * (a true pass-through proxy) rather than being deserialized into a DTO and
 * re-serialized, which avoids any binding/serialization mismatch with the
 * downstream schema.
 */
@RestController
@RequestMapping("/api")
@PreAuthorize("hasAnyRole('ENGINEER', 'ADMIN')")
public class InvestigationController {

    private final RestClient aiServiceRestClient;

    public InvestigationController(RestClient aiServiceRestClient) {
        this.aiServiceRestClient = aiServiceRestClient;
    }

    @PostMapping("/investigate")
    public ResponseEntity<String> investigate(@RequestBody String body) {
        return proxyPost("/investigate", body);
    }

    @PostMapping("/patches/{id}/run-tests")
    public ResponseEntity<String> runTests(@PathVariable String id) {
        return proxyPost("/patches/" + id + "/run-tests", null);
    }

    @PostMapping("/patches/{id}/approve")
    public ResponseEntity<String> approve(@PathVariable String id,
                                          @RequestBody(required = false) String body) {
        return proxyPost("/patches/" + id + "/approve", body);
    }

    @PostMapping("/patches/{id}/create-pr")
    public ResponseEntity<String> createPr(@PathVariable String id) {
        return proxyPost("/patches/" + id + "/create-pr", null);
    }

    /**
     * Forwards a POST to the AI service. Returns the downstream status + body
     * verbatim. On connectivity failure returns 502.
     */
    private ResponseEntity<String> proxyPost(String path, String body) {
        String payload = (body != null && !body.isBlank()) ? body : "{}";
        try {
            ResponseEntity<String> response = aiServiceRestClient.post()
                    .uri(path)
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(payload)
                    .retrieve()
                    .toEntity(String.class);
            return ResponseEntity.status(response.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(response.getBody());
        } catch (RestClientResponseException ex) {
            // Downstream returned a non-2xx: relay its status + body verbatim.
            return ResponseEntity.status(ex.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(ex.getResponseBodyAsString());
        } catch (Exception ex) {
            return ResponseEntity.status(502)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body("{\"error\":\"AI service unavailable\",\"detail\":\""
                            + ex.getMessage() + "\"}");
        }
    }
}
