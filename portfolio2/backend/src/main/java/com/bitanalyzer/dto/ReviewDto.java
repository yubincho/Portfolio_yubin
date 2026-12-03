package com.bitanalyzer.dto;


import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

/**
 * AI 매매 리뷰 관련 모양 모음
 *
 * - AnalysisRequest / AnalysisResponse: analysis-service(Python)와 주고받는 모양.
 *   Python은 snake_case를 쓰기 때문에 @JsonProperty로 이름을 맞춘다.
 * - Result: 화면(프론트)에 돌려주는 모양. status를 보고 화면을 그리면 된다.
 */
public class ReviewDto {

    private ReviewDto() {}

    /** 리뷰 결과 상태 */
    public enum Status {
        OK,             // 리뷰 생성 성공
        NO_TRADES,      // 기간 안에 매도가 없어서 리뷰 없음
        UNAVAILABLE     // analysis-service나 LLM 문제로 지금은 리뷰를 만들 수 없음
    }

    /** 화면에 돌려주는 응답 */
    public record Result(
            LocalDate from,
            LocalDate to,
            Status status,
            long sellCount,              // 기간 안 매도 횟수 (UNAVAILABLE이면 0)
            TradeReview review,          // OK일 때만 있음
            String message,              // OK가 아닐 때 화면에 보여줄 문구
            String model,                // 리뷰를 만든 LLM
            String promptVersion,        // 리뷰를 만든 프롬프트 버전
            OffsetDateTime generatedAt
    ) {}

    /** LLM이 채운 리뷰 내용 */
    public record TradeReview(
            String headline,
            List<String> strengths,
            List<String> weaknesses,
            List<String> suggestions
    ) {}

    /**
     * analysis-service POST /review 요청
     * 날짜는 Python이 "2026-01-01" 문자열만 받기 때문에, ObjectMapper 설정과 상관없이 문자열로 고정한다.
     * (설정에 따라 [2026,1,1] 배열로 나가면 422 오류가 난다)
     */
    public record AnalysisRequest(
            @JsonProperty("from_date") @JsonFormat(shape = JsonFormat.Shape.STRING) LocalDate fromDate,
            @JsonProperty("to_date") @JsonFormat(shape = JsonFormat.Shape.STRING) LocalDate toDate
    ) {}

    /** analysis-service POST /review 응답 */
    public record AnalysisResponse(
            @JsonProperty("from_date") LocalDate fromDate,
            @JsonProperty("to_date") LocalDate toDate,
            @JsonProperty("sell_count") long sellCount,
            TradeReview review,
            String message,
            String model,
            @JsonProperty("prompt_version") String promptVersion,
            @JsonProperty("generated_at") OffsetDateTime generatedAt
    ) {}
}
