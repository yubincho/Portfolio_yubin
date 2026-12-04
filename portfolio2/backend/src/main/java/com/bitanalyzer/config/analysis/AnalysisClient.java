package com.bitanalyzer.config.analysis;


import com.bitanalyzer.dto.AgentDto;
import com.bitanalyzer.dto.ReviewDto;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.time.LocalDate;

/**
 * analysis-service(Python) API 호출 담당 (리뷰, 에이전트)
 *
 * 실패(연결 안 됨, 시간 초과, 4xx/5xx)는 여기서 잡지 않고 그대로 던진다.
 * 실패했을 때 무엇을 보여줄지는 ReviewService, AgentService가 정한다.
 */
@Component
public class AnalysisClient {

    private final RestClient restClient;

    public AnalysisClient(@Qualifier("analysisRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    /** POST /review: 기간(한국 시간, 양 끝 포함) 매매 리뷰 */
    public ReviewDto.AnalysisResponse review(LocalDate from, LocalDate to) {
        return restClient.post()
                .uri("/review")
                .contentType(MediaType.APPLICATION_JSON)
                .body(new ReviewDto.AnalysisRequest(from, to))
                .retrieve()
                .body(ReviewDto.AnalysisResponse.class);
    }

    /** POST /agent/ask: 매매 일지 Q&A 에이전트. user_id는 Spring이 정해서 넣는다 */
    public AgentDto.AnalysisAskResponse ask(String question, String userId) {
        return restClient.post()
                .uri("/agent/ask")
                .contentType(MediaType.APPLICATION_JSON)
                .body(new AgentDto.AnalysisAskRequest(question, userId))
                .retrieve()
                .body(AgentDto.AnalysisAskResponse.class);
    }
}
