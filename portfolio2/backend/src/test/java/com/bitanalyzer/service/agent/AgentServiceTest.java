package com.bitanalyzer.service.agent;


import com.bitanalyzer.config.analysis.AnalysisClient;
import com.bitanalyzer.dto.AgentDto;
import com.bitanalyzer.service.AgentService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import org.springframework.web.client.RestClient;

import java.io.IOException;
import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withException;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

/**
 * analysis-service 응답을 가짜 서버로 흉내 내서 성공, 503, 연결 실패 때 화면에 줄 응답을 확인한다.
 * 숫자는 모두 가짜 데이터다.
 */
class AgentServiceTest {

    private static final String BASE_URL = "http://analysis.test";
    private static final long SLOW_RESPONSE_MS = 50;

    private MockRestServiceServer server;
    private AgentService agentService;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl(BASE_URL);
        server = MockRestServiceServer.bindTo(builder).build();
        // user_id는 CurrentUserProvider가 정한다 (테스트에서는 고정값)
        agentService = new AgentService(new AnalysisClient(builder.build(), CircuitBreaker.ofDefaults("test")), () -> "owner");
    }

    @Test
    void 성공하면_OK와_답을_돌려주고_user_id는_서버가_넣는다() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"question\":\"최근 3개월 손익은?\",\"user_id\":\"owner\"}"))
                .andRespond(withSuccess("""
                        {"answer": "실현 손익은 -123,456원 (손실)이에요.",
                         "used_tools": [{"tool": "get_summary", "from_date": "2026-09-05", "to_date": "2026-12-05"},
                                        {"tool": "get_positions", "from_date": null, "to_date": null}],
                         "verified": true, "refused": false,
                         "model": "test-model", "verify_problems": [], "answer_source": "LLM"}
                        """, MediaType.APPLICATION_JSON));

        AgentDto.Result result = agentService.ask("  최근 3개월 손익은?  ");

        server.verify();
        assertThat(result.status()).isEqualTo(AgentDto.Status.OK);
        assertThat(result.answer()).contains("-123,456원");
        assertThat(result.usedTools()).containsExactly(
                new AgentDto.UsedTool("get_summary", LocalDate.of(2026, 9, 5), LocalDate.of(2026, 12, 5)),
                new AgentDto.UsedTool("get_positions", null, null));
        assertThat(result.verified()).isTrue();
        assertThat(result.refused()).isFalse();
        assertThat(result.refuseReason()).isNull();
        assertThat(result.answerSource()).isEqualTo(AgentDto.AnswerSource.LLM);
        assertThat(result.elapsedMs()).isGreaterThanOrEqualTo(0);
    }

    @Test
    void 거절_답도_OK로_돌려주고_refused로_구분한다() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withSuccess("""
                        {"answer": "투자 판단은 도와드릴 수 없어요.", "used_tools": [],
                         "verified": true, "refused": true, "refuse_reason": "INVESTMENT_ADVICE",
                         "model": null, "verify_problems": [], "answer_source": "RULE"}
                        """, MediaType.APPLICATION_JSON));

        AgentDto.Result result = agentService.ask("지금 팔까?");

        assertThat(result.status()).isEqualTo(AgentDto.Status.OK);
        assertThat(result.refused()).isTrue();
        assertThat(result.refuseReason()).isEqualTo(AgentDto.RefuseReason.INVESTMENT_ADVICE);
        assertThat(result.answerSource()).isEqualTo(AgentDto.AnswerSource.RULE);   // 코드가 만든 정해진 답
        assertThat(result.usedTools()).isEmpty();
    }

    @Test
    void 범위_밖_질문_거절은_이유가_OUT_OF_SCOPE() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withSuccess("""
                        {"answer": "매매 기록에 대한 질문만 답할 수 있어요.", "used_tools": [],
                         "verified": true, "refused": true, "refuse_reason": "OUT_OF_SCOPE",
                         "model": "test-model", "verify_problems": [], "answer_source": "RULE"}
                        """, MediaType.APPLICATION_JSON));

        AgentDto.Result result = agentService.ask("오늘 서울 날씨 어때?");

        assertThat(result.refused()).isTrue();
        assertThat(result.refuseReason()).isEqualTo(AgentDto.RefuseReason.OUT_OF_SCOPE);
        assertThat(result.answerSource()).isEqualTo(AgentDto.AnswerSource.RULE);
    }

    @Test
    void 걸린_시간은_분석_서버를_기다린_시간을_포함한다() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(request -> {
                    sleepQuietly(SLOW_RESPONSE_MS);
                    return withSuccess("""
                            {"answer": "답", "used_tools": [], "verified": true, "refused": false,
                             "model": "test-model", "verify_problems": [], "answer_source": "LLM"}
                            """, MediaType.APPLICATION_JSON).createResponse(request);
                });

        assertThat(agentService.ask("최근 3개월 손익은?").elapsedMs()).isGreaterThanOrEqualTo(SLOW_RESPONSE_MS);
    }

    private static void sleepQuietly(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    @Test
    void LLM을_못_쓰는_503이면_UNAVAILABLE() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\":\"시간 부족\"}"));

        AgentDto.Result result = agentService.ask("최근 3개월 손익은?");

        assertThat(result.status()).isEqualTo(AgentDto.Status.UNAVAILABLE);
        assertThat(result.answerSource()).isNull();   // 답이 없으니 누가 만들었는지도 없음
        assertThat(result.message()).contains("잠시 후 다시 시도");
        assertThat(result.answer()).isNull();
    }

    @Test
    void 분석_서버에_연결할_수_없으면_UNAVAILABLE() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withException(new IOException("Connection refused")));

        AgentDto.Result result = agentService.ask("최근 3개월 손익은?");

        assertThat(result.status()).isEqualTo(AgentDto.Status.UNAVAILABLE);
        assertThat(result.message()).contains("분석 서버");
        assertThat(result.elapsedMs()).isGreaterThanOrEqualTo(0);   // 실패해도 걸린 시간은 넣는다
    }

    @Test
    void 그_밖의_서버_오류도_UNAVAILABLE() {
        server.expect(requestTo(BASE_URL + "/agent/ask"))
                .andRespond(withStatus(HttpStatus.INTERNAL_SERVER_ERROR));

        assertThat(agentService.ask("최근 3개월 손익은?").status()).isEqualTo(AgentDto.Status.UNAVAILABLE);
    }
}
