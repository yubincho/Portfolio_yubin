package com.bitanalyzer.config.analysis;


import com.bitanalyzer.config.security.RequestUserResolver;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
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
 *
 * 내부 토큰: FastAPI는 X-Internal-Token이 맞는 요청만 받아요 (/health 빼고 401).
 *   그래서 모든 호출에 agent.internal-token 값을 헤더로 붙여요. 값은 로그에 남기지 않아요.
 */
@Configuration
public class AnalysisClientConfig {

    /** application.yml의 resilience4j.circuitbreaker.instances.<이 이름> 설정을 쓴다 */
    public static final String CIRCUIT_BREAKER_NAME = "analysisService";

    /**
     * 리뷰와 에이전트가 같은 서킷 브레이커를 쓴다. 둘 다 같은 FastAPI 서버를 부르기 때문에,
     * 한쪽에서 서버가 죽은 걸 알면 다른 쪽도 기다리지 않고 바로 대체 응답을 준다.
     * 설정이 없으면 Resilience4j 기본값(최근 100번 중 50% 실패면 OPEN, 60초 뒤 HALF_OPEN)을 쓴다.
     */
    @Bean
    public CircuitBreaker analysisCircuitBreaker(CircuitBreakerRegistry registry) {
        return registry.circuitBreaker(CIRCUIT_BREAKER_NAME);
    }

    @Bean
    public RestClient analysisRestClient(
            RestClient.Builder builder,   // Spring Boot가 만든 빌더: Boot의 ObjectMapper 설정이 적용됨
            @Value("${analysis.base-url:http://localhost:8000}") String baseUrl,
            @Value("${analysis.connect-timeout:3s}") Duration connectTimeout,
            @Value("${analysis.read-timeout:100s}") Duration readTimeout,
            @Value("${agent.internal-token:}") String internalToken) {

        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(connectTimeout);
        requestFactory.setReadTimeout(readTimeout);

        RestClient.Builder configured = builder
                .baseUrl(baseUrl)
                .requestFactory(requestFactory);
        if (!internalToken.isBlank()) {
            configured.defaultHeader(RequestUserResolver.TOKEN_HEADER, internalToken.strip());
        }
        return configured.build();
    }
}
