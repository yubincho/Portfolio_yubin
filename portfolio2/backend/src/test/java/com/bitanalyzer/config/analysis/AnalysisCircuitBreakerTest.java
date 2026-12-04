package com.bitanalyzer.config.analysis;


import com.bitanalyzer.dto.AgentDto;
import com.bitanalyzer.dto.ReviewDto;
import com.bitanalyzer.service.AgentService;
import com.bitanalyzer.service.ReviewService;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

import java.io.IOException;
import java.time.Duration;
import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.client.ExpectedCount.times;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withException;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

/**
 * 서킷 브레이커: CLOSED → (실패 많음) OPEN → (기다림) HALF_OPEN → (시험 성공) CLOSED
 *
 * 설정은 application.yml과 같은 뜻으로 작게 만든다. (최근 4번 중 50% 실패면 OPEN, HALF_OPEN에서 2번 시험)
 * 가짜 서버(MockRestServiceServer)는 정해 둔 횟수보다 더 불리면 실패하므로,
 * "OPEN일 때는 FastAPI를 부르지 않는다"를 그대로 확인할 수 있다.
 */
class AnalysisCircuitBreakerTest {

    private static final String BASE_URL = "http://analysis.test";
    private static final int WINDOW = 4;
    private static final int HALF_OPEN_CALLS = 2;
    private static final String OK_ANSWER = """
            {"answer": "실현 손익은 -123,456원 (손실)이에요.", "used_tools": [],
             "verified": true, "refused": false, "model": "test-model", "verify_problems": []}
            """;

    private MockRestServiceServer server;
    private CircuitBreaker circuitBreaker;
    private AgentService agentService;
    private ReviewService reviewService;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl(BASE_URL);
        server = MockRestServiceServer.bindTo(builder).build();
        circuitBreaker = CircuitBreaker.of("test", CircuitBreakerConfig.custom()
                .slidingWindowType(CircuitBreakerConfig.SlidingWindowType.COUNT_BASED)
                .slidingWindowSize(WINDOW)
                .minimumNumberOfCalls(WINDOW)
                .failureRateThreshold(50)
                .waitDurationInOpenState(Duration.ofMinutes(1))   // 테스트에서는 직접 HALF_OPEN으로 넘긴다
                .permittedNumberOfCallsInHalfOpenState(HALF_OPEN_CALLS)
                .ignoreExceptions(HttpClientErrorException.class)
                .build());
        AnalysisClient client = new AnalysisClient(builder.build(), circuitBreaker);
        agentService = new AgentService(client, () -> "owner");
        reviewService = new ReviewService(client);
    }

    @Test
    void 연결_실패가_쌓이면_OPEN이_되고_그다음엔_FastAPI를_부르지_않는다() {
        server.expect(times(WINDOW), requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withException(new IOException("Connection refused")));

        for (int i = 0; i < WINDOW; i++) {
            agentService.ask("최근 3개월 손익은?");
        }
        assertThat(circuitBreaker.getState()).isEqualTo(CircuitBreaker.State.OPEN);

        // OPEN: 가짜 서버에 남은 응답이 없는데도 에러 없이 바로 대체 응답이 온다 (= 부르지 않았다)
        AgentDto.Result result = agentService.ask("최근 3개월 손익은?");
        server.verify();
        assertThat(result.status()).isEqualTo(AgentDto.Status.UNAVAILABLE);
        assertThat(result.message()).contains("잠시 쉬는 중");
    }

    @Test
    void 리뷰와_에이전트는_같은_서킷을_쓴다() {
        server.expect(times(WINDOW), requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE));

        for (int i = 0; i < WINDOW; i++) {
            agentService.ask("최근 3개월 손익은?");
        }

        ReviewDto.Result review = reviewService.review(LocalDate.of(2026, 1, 1), LocalDate.of(2026, 6, 30));
        server.verify();
        assertThat(review.status()).isEqualTo(ReviewDto.Status.UNAVAILABLE);
        assertThat(review.message()).contains("잠시 쉬는 중");
    }

    @Test
    void HALF_OPEN에서_시험_호출이_성공하면_CLOSED로_돌아온다() {
        circuitBreaker.transitionToOpenState();
        circuitBreaker.transitionToHalfOpenState();   // 실제로는 wait-duration-in-open-state가 지나면 자동으로
        server.expect(times(HALF_OPEN_CALLS), requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withSuccess(OK_ANSWER, MediaType.APPLICATION_JSON));

        for (int i = 0; i < HALF_OPEN_CALLS; i++) {
            assertThat(agentService.ask("최근 3개월 손익은?").status()).isEqualTo(AgentDto.Status.OK);
        }

        server.verify();
        assertThat(circuitBreaker.getState()).isEqualTo(CircuitBreaker.State.CLOSED);
    }

    @Test
    void HALF_OPEN에서_시험_호출이_실패하면_다시_OPEN() {
        circuitBreaker.transitionToOpenState();
        circuitBreaker.transitionToHalfOpenState();
        server.expect(times(HALF_OPEN_CALLS), requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withException(new IOException("Connection refused")));

        for (int i = 0; i < HALF_OPEN_CALLS; i++) {
            agentService.ask("최근 3개월 손익은?");
        }

        assertThat(circuitBreaker.getState()).isEqualTo(CircuitBreaker.State.OPEN);
    }

    @Test
    void 요청이_잘못된_4xx는_서버_고장이_아니라서_실패로_세지_않는다() {
        server.expect(times(WINDOW), requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY));

        for (int i = 0; i < WINDOW; i++) {
            agentService.ask("최근 3개월 손익은?");
        }

        assertThat(circuitBreaker.getState()).isEqualTo(CircuitBreaker.State.CLOSED);
    }
}
