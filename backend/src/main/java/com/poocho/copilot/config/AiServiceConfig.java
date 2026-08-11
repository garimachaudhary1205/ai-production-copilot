package com.poocho.copilot.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

/**
 * Builds the RestClient used to proxy investigation / patch requests
 * to the downstream Python AI service. Base URL comes from AI_SERVICE_URL.
 *
 * A SimpleClientHttpRequestFactory (HttpURLConnection) is used explicitly: the
 * default JDK HttpClient-backed factory can drop the request body for buffered
 * String payloads, which caused the downstream to receive an empty body.
 */
@Configuration
public class AiServiceConfig {

    @Bean
    public RestClient aiServiceRestClient(
            @Value("${ai.service.url:http://localhost:8000}") String aiServiceUrl) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(60000);
        return RestClient.builder()
                .baseUrl(aiServiceUrl)
                .requestFactory(factory)
                .build();
    }
}
