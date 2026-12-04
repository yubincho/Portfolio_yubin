package com.bitanalyzer.service.review;


import com.bitanalyzer.config.analysis.AnalysisClient;
import com.bitanalyzer.dto.ReviewDto;
import com.bitanalyzer.service.ReviewService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import org.springframework.web.client.RestClient;
import com.bitanalyzer.exception.BitAnalyzerException;
import com.bitanalyzer.exception.enums.ErrorCode;

import java.io.IOException;
import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withException;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

/**
 * analysis-service 응답을 가짜 서버(MockRestServiceServer)로 흉내 내서
 * 성공, 매도 없음, 실패(503, 500, 연결 실패) 때 화면에 줄 응답을 확인한다.
 */
class ReviewServiceTest {

    private static final String BASE_URL = "http://analysis.test";
    private static final LocalDate FROM = LocalDate.of(2026, 1, 1);
    private static final LocalDate TO = LocalDate.of(2026, 6, 30);

    private MockRestServiceServer server;
    private ReviewService reviewService;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl(BASE_URL);
        server = MockRestServiceServer.bindTo(builder).build();
        reviewService = new ReviewService(new AnalysisClient(builder.build(), CircuitBreaker.ofDefaults("test")));
    }

    @Test
    void 리뷰_성공이면_OK와_리뷰_내용을_돌려준다() {
        server.expect(requestTo(BASE_URL + "/review"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"from_date\":\"2026-01-01\",\"to_date\":\"2026-06-30\"}"))
                .andRespond(withSuccess("""
                        {
                          "from_date": "2026-01-01",
                          "to_date": "2026-06-30",
                          "sell_count": 12,
                          "review": {
                            "headline": "테스트 헤드라인",
                            "strengths": ["강점 1"],
                            "weaknesses": ["약점 1", "약점 2"],
                            "suggestions": ["제안 1"]
                          },
                          "message": null,
                          "model": "test-model",
                          "prompt_version": "review_v1",
                          "generated_at": "2026-07-01T10:00:00+09:00"
                        }
                        """, MediaType.APPLICATION_JSON));

        ReviewDto.Result result = reviewService.review(FROM, TO);

        server.verify();
        assertThat(result.status()).isEqualTo(ReviewDto.Status.OK);
        assertThat(result.sellCount()).isEqualTo(12);
        assertThat(result.review().headline()).isEqualTo("테스트 헤드라인");
        assertThat(result.review().weaknesses()).hasSize(2);
        assertThat(result.model()).isEqualTo("test-model");
        assertThat(result.promptVersion()).isEqualTo("review_v1");
    }

    @Test
    void 매도가_없으면_NO_TRADES와_Python_문구를_돌려준다() {
        server.expect(requestTo(BASE_URL + "/review"))
                .andRespond(withSuccess("""
                        {
                          "from_date": "2026-01-01",
                          "to_date": "2026-06-30",
                          "sell_count": 0,
                          "review": null,
                          "message": "이 기간에는 매도 기록이 없어요.",
                          "generated_at": "2026-07-01T10:00:00+09:00"
                        }
                        """, MediaType.APPLICATION_JSON));

        ReviewDto.Result result = reviewService.review(FROM, TO);

        assertThat(result.status()).isEqualTo(ReviewDto.Status.NO_TRADES);
        assertThat(result.review()).isNull();
        assertThat(result.message()).isEqualTo("이 기간에는 매도 기록이 없어요.");
    }

    @Test
    void LLM을_못_쓰는_503이면_UNAVAILABLE을_돌려준다() {
        server.expect(requestTo(BASE_URL + "/review"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\":\"AI 리뷰를 만들 수 없어요: 시간 초과\"}"));

        ReviewDto.Result result = reviewService.review(FROM, TO);

        assertThat(result.status()).isEqualTo(ReviewDto.Status.UNAVAILABLE);
        assertThat(result.message()).contains("잠시 후 다시 시도");
        assertThat(result.from()).isEqualTo(FROM);
        assertThat(result.to()).isEqualTo(TO);
    }

    @Test
    void 그_밖의_서버_오류도_UNAVAILABLE로_돌려준다() {
        server.expect(requestTo(BASE_URL + "/review"))
                .andRespond(withStatus(HttpStatus.INTERNAL_SERVER_ERROR));

        ReviewDto.Result result = reviewService.review(FROM, TO);

        assertThat(result.status()).isEqualTo(ReviewDto.Status.UNAVAILABLE);
        assertThat(result.review()).isNull();
    }

    @Test
    void 분석_서버에_연결할_수_없으면_UNAVAILABLE을_돌려준다() {
        server.expect(requestTo(BASE_URL + "/review"))
                .andRespond(withException(new IOException("Connection refused")));

        ReviewDto.Result result = reviewService.review(FROM, TO);

        assertThat(result.status()).isEqualTo(ReviewDto.Status.UNAVAILABLE);
        assertThat(result.message()).contains("분석 서버");
    }

    @Test
    void from이_to보다_늦으면_400이고_분석_서버를_부르지_않는다() {
        assertThatThrownBy(() -> reviewService.review(TO, FROM))
                .isInstanceOf(BitAnalyzerException.class)
                .extracting(e -> ((BitAnalyzerException) e).getErrorCode())
                .isEqualTo(ErrorCode.INVALID_INPUT_VALUE);

        server.verify();   // 요청이 하나도 없어야 통과
    }
}
