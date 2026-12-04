package com.bitanalyzer.config.security;


import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.time.Duration;
import java.util.List;

/**
 * CORS: 브라우저에서 다른 주소의 화면(대시보드)이 이 API를 부를 수 있게 허용하는 목록
 *
 * - 허용: 로컬 개발(http://localhost:아무 포트)과 GitHub Pages 대시보드
 * - 대상: /api/** 와 /actuator/health(서버 연결 확인용, GET만)
 * - "*"(모두 허용)는 쓰지 않는다. 목록에 들어 있으면 서버가 켜지지 않게 막는다.
 * - 쿠키·로그인 정보는 보내지 않는다(allowCredentials=false). 지금 API는 로그인이 없다.
 *
 * 주소를 바꾸려면 application.yml의 app.cors.allowed-origins (쉼표로 구분)
 */
@Configuration
public class CorsConfig {

    static final String DEFAULT_ORIGINS = "http://localhost:[*],https://yubincho.github.io";
    private static final Duration PREFLIGHT_CACHE = Duration.ofHours(1);

    @Bean
    public CorsConfigurationSource corsConfigurationSource(
            @Value("${app.cors.allowed-origins:" + DEFAULT_ORIGINS + "}") List<String> allowedOrigins) {
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/**", corsConfiguration(allowedOrigins));
        // 대시보드가 처음 열릴 때 서버가 켜져 있는지 확인하는 주소 (GET만)
        CorsConfiguration health = corsConfiguration(allowedOrigins);
        health.setAllowedMethods(List.of("GET"));
        source.registerCorsConfiguration("/actuator/health", health);
        return source;
    }

    /** 테스트에서도 같은 설정을 쓰려고 분리 */
    static CorsConfiguration corsConfiguration(List<String> allowedOrigins) {
        List<String> origins = allowedOrigins.stream().map(String::strip).filter(o -> !o.isEmpty()).toList();
        if (origins.stream().anyMatch(o -> o.equals("*") || o.equals("http://*") || o.equals("https://*"))) {
            throw new IllegalStateException("CORS에 '*'(모두 허용)는 쓰지 않아요. 허용할 주소를 정확히 적어 주세요.");
        }
        CorsConfiguration config = new CorsConfiguration();
        config.setAllowedOriginPatterns(origins);              // "http://localhost:[*]"처럼 포트만 열어 둘 수 있음
        config.setAllowedMethods(List.of("GET", "POST", "OPTIONS"));
        config.setAllowedHeaders(List.of("Content-Type"));    // user_id 같은 헤더는 화면에서 받지 않는다
        config.setAllowCredentials(false);
        config.setMaxAge(PREFLIGHT_CACHE);
        return config;
    }
}
