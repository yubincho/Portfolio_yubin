package com.bitanalyzer.config.security;

import com.bitanalyzer.config.ratelimit.RateLimitFilter;
import com.bitanalyzer.config.ratelimit.RequestRateLimiter;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.filter.CorsFilter;

import java.time.Clock;


@Configuration
@EnableWebSecurity
public class SecurityConfig {

    /**
     * 사용량 제한은 app.rate-limit.enabled=true일 때만 (배포 prod 프로필에서 켜요).
     * 로컬에서는 평가·예시 내보내기 스크립트가 질문을 여러 번 보내서 꺼 둬요.
     */
    @Bean
    public SecurityFilterChain filterChain(
            HttpSecurity http,
            ObjectMapper objectMapper,
            @Value("${app.rate-limit.enabled:false}") boolean rateLimitEnabled,
            @Value("${app.rate-limit.per-ip-per-minute:3}") int perIpPerMinute,
            @Value("${app.rate-limit.per-ip-per-day:20}") int perIpPerDay,
            @Value("${app.rate-limit.global-per-day:200}") int globalPerDay,
            @Value("${app.rate-limit.client-ip-header:}") String clientIpHeader) throws Exception {
        http
                .authorizeHttpRequests(auth -> auth
                        .anyRequest().permitAll()        // 모든 요청 허용
                )
                .cors(Customizer.withDefaults())     // CorsConfig의 허용 목록 사용 (localhost, GitHub Pages)
                .csrf(csrf -> csrf.disable())        // CSRF 비활성화
                .formLogin(form -> form.disable())   // 로그인 폼 비활성화
                .httpBasic(basic -> basic.disable()); // Basic Auth 비활성화

        if (rateLimitEnabled) {
            RequestRateLimiter limiter = new RequestRateLimiter(
                    new RequestRateLimiter.Limits(perIpPerMinute, perIpPerDay, globalPerDay), Clock.systemUTC());
            // CORS 필터 뒤: 429 응답에도 CORS 헤더가 붙어서 대시보드가 안내 문구를 읽을 수 있어요
            http.addFilterAfter(new RateLimitFilter(limiter, objectMapper, clientIpHeader), CorsFilter.class);
        }
        return http.build();
    }
}
