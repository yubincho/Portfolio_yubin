package com.bitanalyzer.dto;


import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;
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

    /** 거절 이유 */
    public enum RefuseReason {
        INVESTMENT_ADVICE,   // 투자 권유·가격 예측 질문 (규칙으로 거름)
        OUT_OF_SCOPE         // 매매 기록과 관계없는 질문 (날씨, 주식, 일반 상식 등. LLM이 판단)
    }

    /** 답을 누가 만들었나 (화면에서 "정해진 답 (AI 미사용)" 표시용) */
    public enum AnswerSource {
        LLM,    // Gemini가 쓴 답 (숫자 검증 대상)
        RULE    // 코드가 정해진 문구로 만든 답: 투자 권유·범위 밖 거절, 기간 매도 0건, 권유 표현을 걸러 낸 안전 문구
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
            List<UsedTool> usedTools,    // 부른 도구와 조회 기간 ("어느 기간 숫자인지" 화면에 보여주기용)
            boolean verified,            // 숫자 검증 통과 여부
            boolean refused,             // 거절했는지
            RefuseReason refuseReason,   // 거절 이유 (거절이 아니면 null)
            AnswerSource answerSource,   // 답을 누가 만들었나 (UNAVAILABLE이면 null)
            String model,
            List<String> verifyProblems, // 검증에서 찾은 문제 (화면에서 "숫자 확인 필요" 안내용)
            String message,              // UNAVAILABLE일 때 안내 문구
            long elapsedMs               // Spring이 요청을 받은 순간부터 응답할 때까지 걸린 시간
    ) {}

    /**
     * 부른 도구와 조회 기간 (Spring → 화면)
     * fromDate가 null이면 처음 거래부터. 보유 현황처럼 기간이 없는 도구는 둘 다 null.
     */
    public record UsedTool(String tool, LocalDate fromDate, LocalDate toDate) {}

    /** analysis-service가 주는 도구 정보 (snake_case) */
    public record AnalysisUsedTool(
            String tool,
            @JsonProperty("from_date") LocalDate fromDate,
            @JsonProperty("to_date") LocalDate toDate
    ) {
        public UsedTool toUsedTool() {
            return new UsedTool(tool, fromDate, toDate);
        }
    }

    /** Spring → analysis-service POST /agent/ask */
    public record AnalysisAskRequest(
            String question,
            @JsonProperty("user_id") String userId
    ) {}

    /** analysis-service → Spring */
    public record AnalysisAskResponse(
            String answer,
            @JsonProperty("used_tools") List<AnalysisUsedTool> usedTools,
            boolean verified,
            boolean refused,
            @JsonProperty("refuse_reason") RefuseReason refuseReason,
            @JsonProperty("answer_source") AnswerSource answerSource,
            String model,
            @JsonProperty("verify_problems") List<String> verifyProblems
    ) {}
}
