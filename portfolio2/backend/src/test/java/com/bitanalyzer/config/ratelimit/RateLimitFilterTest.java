package com.bitanalyzer.config.ratelimit;

import com.bitanalyzer.config.ratelimit.RequestRateLimiterTest.MutableClock;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockFilterChain;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 사용량 제한 필터: AI 주소만 세고, 넘으면 429 + ErrorResponse 모양으로 답하는지 확인한다.
 */
class RateLimitFilterTest {

    private final ObjectMapper objectMapper = new ObjectMapper();
    private RateLimitFilter filter;

    @BeforeEach
    void setUp() {
        RequestRateLimiter limiter = new RequestRateLimiter(
                new RequestRateLimiter.Limits(3, 20, 200), new MutableClock(Instant.parse("2026-12-06T03:00:00Z")));
        filter = new RateLimitFilter(limiter, objectMapper, "X-Forwarded-For");
    }

    private MockHttpServletResponse send(String method, String uri, String forwardedFor) throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest(method, uri);
        request.setRemoteAddr("10.0.0.1");   // Render 프록시 IP 흉내
        if (forwardedFor != null) {
            request.addHeader("X-Forwarded-For", forwardedFor);
        }
        MockHttpServletResponse response = new MockHttpServletResponse();
        filter.doFilter(request, response, new MockFilterChain());
        return response;
    }

    @Test
    void 에이전트_질문은_네번째에_429와_안내_문구() throws Exception {
        for (int i = 0; i < 3; i++) {
            assertThat(send("POST", "/api/agent/ask", "1.1.1.1").getStatus()).isEqualTo(200);
        }
        MockHttpServletResponse fourth = send("POST", "/api/agent/ask", "1.1.1.1");

        assertThat(fourth.getStatus()).isEqualTo(429);
        assertThat(fourth.getHeader("Retry-After")).isNotBlank();
        assertThat(fourth.getContentType()).startsWith("application/json");
        JsonNode body = objectMapper.readTree(fourth.getContentAsString(java.nio.charset.StandardCharsets.UTF_8));
        assertThat(body.get("status").asInt()).isEqualTo(429);
        assertThat(body.get("code").asText()).isEqualTo("TOO_MANY_REQUESTS");
        assertThat(body.get("message").asText()).isNotBlank();
        assertThat(body.get("detail").asText()).isEqualTo("1분에 3번까지 물어볼 수 있어요.");
    }

    @Test
    void 리뷰도_같이_센다() throws Exception {
        send("GET", "/api/review", "1.1.1.1");
        send("GET", "/api/review", "1.1.1.1");
        send("POST", "/api/agent/ask", "1.1.1.1");

        assertThat(send("GET", "/api/review", "1.1.1.1").getStatus()).isEqualTo(429);
    }

    @Test
    void 통계_API와_OPTIONS는_세지_않는다() throws Exception {
        for (int i = 0; i < 10; i++) {
            assertThat(send("GET", "/api/stats/summary", "1.1.1.1").getStatus()).isEqualTo(200);
            assertThat(send("OPTIONS", "/api/agent/ask", "1.1.1.1").getStatus()).isEqualTo(200);
        }
        assertThat(send("POST", "/api/agent/ask", "1.1.1.1").getStatus()).isEqualTo(200);
    }

    @Test
    void IP는_X_Forwarded_For의_첫_번째_값() throws Exception {
        for (int i = 0; i < 3; i++) {
            send("POST", "/api/agent/ask", "1.1.1.1, 10.0.0.1");
        }
        // 같은 프록시를 거친 다른 사람은 막히지 않아요
        assertThat(send("POST", "/api/agent/ask", "2.2.2.2, 10.0.0.1").getStatus()).isEqualTo(200);
        assertThat(send("POST", "/api/agent/ask", "1.1.1.1").getStatus()).isEqualTo(429);
    }

    @Test
    void 헤더가_없으면_접속_주소를_쓴다() {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/api/agent/ask");
        request.setRemoteAddr("3.3.3.3");

        assertThat(filter.clientIp(request)).isEqualTo("3.3.3.3");
    }
}
