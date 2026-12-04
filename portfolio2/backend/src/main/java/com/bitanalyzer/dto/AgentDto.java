package com.bitanalyzer.dto;


import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * 매매 일지 Q&A 에이전트 관련 모양 모음
 *
 * - AskRequest: 화면(채팅창)이 보내는 질문. user_id 칸은 없다 (서버가 CurrentUserProvider로 정함)
 * - AnalysisAskRequest / AnalysisAskResponse: analysis-service(Python)와 주고받는 모양 (snake_case)
 * - Result: 화면에 돌려주는 모양
 */
public class AgentDto {

    private AgentDto() {}

    public static final int MAX_QUESTION_LENGTH = 500;

    public enum Status {
        OK,             // 답 생성 (거절 답 포함, refused로 구분)
        UNAVAILABLE     // analysis-service나 LLM 문제로 지금은 답을 만들 수 없음
    }

    /** 채팅창 → Spring */
    public record AskRequest(
            @NotBlank(message = "질문을 입력해 주세요")
            @Size(max = MAX_QUESTION_LENGTH, message = "질문은 500자 이내로 입력해 주세요")
            String question
    ) {}

    /** Spring → 화면 */
    public record Result(
            Status status,
            String answer,
            List<String> usedTools,
            boolean verified,            // 숫자 검증 통과 여부
            boolean refused,             // 투자 권유·예측 질문이라 거절했는지
            String model,
            List<String> verifyProblems, // 검증에서 찾은 문제 (화면에서 "숫자 확인 필요" 안내용)
            String message               // UNAVAILABLE일 때 안내 문구
    ) {}

    /** Spring → analysis-service POST /agent/ask */
    public record AnalysisAskRequest(
            String question,
            @JsonProperty("user_id") String userId
    ) {}

    /** analysis-service → Spring */
    public record AnalysisAskResponse(
            String answer,
            @JsonProperty("used_tools") List<String> usedTools,
            boolean verified,
            boolean refused,
            String model,
            @JsonProperty("verify_problems") List<String> verifyProblems
    ) {}
}
