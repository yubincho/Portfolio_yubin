package com.bitanalyzer.service;


import com.bitanalyzer.config.analysis.AnalysisClient;
import com.bitanalyzer.config.security.CurrentUserProvider;
import com.bitanalyzer.dto.AgentDto;
import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * 매매 일지 Q&A 에이전트
 *
 * - user_id는 화면이 보내지 않는다. CurrentUserProvider가 정해서 analysis-service에 넘긴다.
 *   (LLM도 user_id를 볼 수 없고, 도구를 부를 때 Python 코드가 넣는다)
 * - 리뷰 API와 같은 방식으로, 실패해도 에러 화면 대신 status=UNAVAILABLE + 안내 문구를 돌려준다.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AgentService {

    static final String MSG_LLM_BUSY = "지금은 답을 만들 수 없어요. 잠시 후 다시 시도해 주세요.";
    static final String MSG_SERVICE_DOWN = "분석 서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.";
    static final String MSG_UNKNOWN_ERROR = "답을 만드는 중 문제가 생겼어요.";
    static final String MSG_CIRCUIT_OPEN = "분석 서버가 잠시 쉬는 중이에요. 잠시 후 다시 시도해 주세요.";

    private final AnalysisClient analysisClient;
    private final CurrentUserProvider currentUserProvider;

    /** 질문 하나. 성공·실패 모두 걸린 시간(elapsedMs)을 넣어서 돌려준다 */
    public AgentDto.Result ask(String question) {
        long startedAt = System.nanoTime();
        Answer answer = answer(question);
        return answer.toResult(elapsedMillis(startedAt));
    }

    private Answer answer(String question) {
        String userId = currentUserProvider.currentUserId();
        try {
            AgentDto.AnalysisAskResponse r = analysisClient.ask(question.strip(), userId);
            return new Answer(AgentDto.Status.OK, r.answer(), toUsedTools(r.usedTools()),
                    r.verified(), r.refused(), r.refuseReason(), r.answerSource(), r.model(), nullToEmpty(r.verifyProblems()), null);
        } catch (CallNotPermittedException e) {
            // 서킷 OPEN: 최근 실패가 많아서 FastAPI를 부르지 않았다 (기다리지 않고 바로 대체 응답)
            log.warn("서킷 OPEN → analysis-service 호출 생략 (에이전트)");
            return unavailable(MSG_CIRCUIT_OPEN);
        } catch (RestClientResponseException e) {
            // 503은 Python이 "LLM을 지금 못 쓴다"고 알려준 정상적인 실패. 그 밖의 응답 코드는 연동 버그 가능성이 커서 error로 남긴다.
            if (e.getStatusCode().value() == HttpStatus.SERVICE_UNAVAILABLE.value()) {
                log.warn("에이전트 답 생성 불가 | 응답={}", e.getResponseBodyAsString());
                return unavailable(MSG_LLM_BUSY);
            }
            log.error("analysis-service 에이전트 오류 | 상태코드={} | 응답={}", e.getStatusCode(), e.getResponseBodyAsString());
            return unavailable(MSG_UNKNOWN_ERROR);
        } catch (ResourceAccessException e) {
            log.warn("analysis-service 연결 실패: {}", e.getMessage());
            return unavailable(MSG_SERVICE_DOWN);
        } catch (RestClientException e) {
            log.error("analysis-service 에이전트 응답 처리 실패", e);
            return unavailable(MSG_UNKNOWN_ERROR);
        }
    }

    private Answer unavailable(String message) {
        return new Answer(AgentDto.Status.UNAVAILABLE, null, List.of(), false, false, null, null, null, List.of(), message);
    }

    private static long elapsedMillis(long startedAtNanos) {
        return TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedAtNanos);
    }

    /** 걸린 시간을 재기 전의 답 (시간은 마지막에 한 번만 붙인다) */
    private record Answer(AgentDto.Status status, String answer, List<AgentDto.UsedTool> usedTools,
                          boolean verified, boolean refused, AgentDto.RefuseReason refuseReason,
                          AgentDto.AnswerSource answerSource, String model,
                          List<String> verifyProblems, String message) {
        AgentDto.Result toResult(long elapsedMs) {
            return new AgentDto.Result(status, answer, usedTools, verified, refused, refuseReason, answerSource, model,
                    verifyProblems, message, elapsedMs);
        }
    }

    private static List<AgentDto.UsedTool> toUsedTools(List<AgentDto.AnalysisUsedTool> tools) {
        return tools == null ? List.of() : tools.stream().map(AgentDto.AnalysisUsedTool::toUsedTool).toList();
    }

    private static List<String> nullToEmpty(List<String> list) {
        return list == null ? List.of() : list;
    }
}
