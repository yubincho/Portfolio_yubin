package com.bitanalyzer.config.analysis;


import com.bitanalyzer.dto.AgentDto;
import com.bitanalyzer.dto.ReviewDto;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.time.LocalDate;

/**
 * analysis-service(Python) API 호출 담당 (리뷰, 에이전트)
 *
 * 모든 호출은 서킷 브레이커(두꺼비집)를 거친다.
 *   - CLOSED: 평소. 그대로 부른다.
 *   - OPEN: 최근 실패가 많음. 부르지 않고 바로 CallNotPermittedException을 던진다.
 *           (FastAPI가 죽었는데 요청마다 3초~100초씩 기다리며 Spring 스레드를 잡지 않으려고)
 *   - HALF_OPEN: 잠시 뒤 몇 번만 시험 삼아 불러 보고, 성공하면 CLOSED로 돌아간다.
 * 기준(실패율, 대기 시간 등)은 application.yml의 resilience4j.circuitbreaker.instances.analysisService에서 바꾼다.
 *
 * 실패(연결 안 됨, 시간 초과, 4xx/5xx, 서킷 OPEN)는 여기서 잡지 않고 그대로 던진다.
 * 실패했을 때 무엇을 보여줄지는 ReviewService, AgentService가 정한다.
 */
@Component
public class AnalysisClient {

    private final RestClient restClient;
    private final CircuitBreaker circuitBreaker;

    public AnalysisClient(@Qualifier("analysisRestClient") RestClient restClient,
                          @Qualifier("analysisCircuitBreaker") CircuitBreaker circuitBreaker) {
        this.restClient = restClient;
        this.circuitBreaker = circuitBreaker;
    }

    /** POST /review: 기간(한국 시간, 양 끝 포함) 매매 리뷰 */
    public ReviewDto.AnalysisResponse review(LocalDate from, LocalDate to) {
        return circuitBreaker.executeSupplier(() -> restClient.post()
                .uri("/review")
                .contentType(MediaType.APPLICATION_JSON)
                .body(new ReviewDto.AnalysisRequest(from, to))
                .retrieve()
                .body(ReviewDto.AnalysisResponse.class));
    }

    /** POST /agent/ask: 매매 일지 Q&A 에이전트. user_id는 Spring이 정해서 넣는다 */
    public AgentDto.AnalysisAskResponse ask(String question, String userId) {
        return circuitBreaker.executeSupplier(() -> restClient.post()
                .uri("/agent/ask")
                .contentType(MediaType.APPLICATION_JSON)
                .body(new AgentDto.AnalysisAskRequest(question, userId))
                .retrieve()
                .body(AgentDto.AnalysisAskResponse.class));
    }
}
