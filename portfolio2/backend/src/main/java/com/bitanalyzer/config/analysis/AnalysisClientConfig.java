package com.bitanalyzer.config.analysis;


import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import java.time.Duration;

/**
 * analysis-service(Python) 호출용 RestClient
 *
 * 읽기 대기 시간이 긴 이유:
 *   Python은 Gemini 모델 하나당 최대 30초를 기다리고, 실패하면 다음 모델로 넘어간다.
 *   기본 모델이 3개라 최악이면 90초 넘게 걸릴 수 있어서, 그보다 조금 길게 기다린다.
 */
@Configuration
public class AnalysisClientConfig {

    @Bean
    public RestClient analysisRestClient(
            RestClient.Builder builder,   // Spring Boot가 만든 빌더: Boot의 ObjectMapper 설정이 적용됨
            @Value("${analysis.base-url:http://localhost:8000}") String baseUrl,
            @Value("${analysis.connect-timeout:3s}") Duration connectTimeout,
            @Value("${analysis.read-timeout:100s}") Duration readTimeout) {

        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(connectTimeout);
        requestFactory.setReadTimeout(readTimeout);

        return builder
                .baseUrl(baseUrl)
                .requestFactory(requestFactory)
                .build();
    }
}
