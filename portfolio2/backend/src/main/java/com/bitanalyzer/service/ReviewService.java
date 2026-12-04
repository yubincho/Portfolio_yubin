package com.bitanalyzer.service;


import com.bitanalyzer.exception.BitAnalyzerException;
import com.bitanalyzer.exception.enums.ErrorCode;
import com.bitanalyzer.config.analysis.AnalysisClient;
import com.bitanalyzer.dto.ReviewDto;
import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;

/**
 * AI 매매 리뷰
 *
 * 리뷰는 "있으면 좋은" 기능이라, analysis-service나 LLM이 실패해도 에러 화면 대신
 * status=UNAVAILABLE과 안내 문구를 돌려준다. (대시보드 나머지는 그대로 쓸 수 있게)
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ReviewService {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");
    private static final LocalDate EARLIEST = LocalDate.of(2000, 1, 1);

    static final String MSG_LLM_BUSY = "AI 리뷰를 지금 만들 수 없어요. 잠시 후 다시 시도해 주세요.";
    static final String MSG_SERVICE_DOWN = "분석 서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.";
    static final String MSG_UNKNOWN_ERROR = "AI 리뷰를 만드는 중 문제가 생겼어요.";
    static final String MSG_CIRCUIT_OPEN = "분석 서버가 잠시 쉬는 중이에요. 잠시 후 다시 시도해 주세요.";

    private final AnalysisClient analysisClient;

    /** 기간 리뷰. from/to를 비우면 통계 API와 같이 전체 기간 */
    public ReviewDto.Result review(LocalDate from, LocalDate to) {
        LocalDate f = (from != null) ? from : EARLIEST;
        LocalDate t = (to != null) ? to : LocalDate.now(KST);
        if (f.isAfter(t)) {
            throw new BitAnalyzerException(ErrorCode.INVALID_INPUT_VALUE, "from은 to보다 늦을 수 없어요");
        }

        try {
            return toResult(analysisClient.review(f, t));
        } catch (CallNotPermittedException e) {
            // 서킷 OPEN: 최근 실패가 많아서 FastAPI를 부르지 않았다 (기다리지 않고 바로 대체 응답)
            log.warn("서킷 OPEN → analysis-service 호출 생략 (리뷰)");
            return unavailable(f, t, MSG_CIRCUIT_OPEN);
        } catch (RestClientResponseException e) {
            // 503은 Python이 "LLM을 지금 못 쓴다"고 알려준 정상적인 실패. 그 밖의 응답 코드는 연동 버그 가능성이 커서 error로 남긴다.
            if (e.getStatusCode().value() == HttpStatus.SERVICE_UNAVAILABLE.value()) {
                log.warn("AI 리뷰 생성 불가 | 응답={}", e.getResponseBodyAsString());
                return unavailable(f, t, MSG_LLM_BUSY);
            }
            log.error("analysis-service 오류 | 상태코드={} | 응답={}", e.getStatusCode(), e.getResponseBodyAsString());
            return unavailable(f, t, MSG_UNKNOWN_ERROR);
        } catch (ResourceAccessException e) {
            // 연결 거부, 시간 초과 등 네트워크 문제
            log.warn("analysis-service 연결 실패: {}", e.getMessage());
            return unavailable(f, t, MSG_SERVICE_DOWN);
        } catch (RestClientException e) {
            log.error("analysis-service 응답 처리 실패", e);
            return unavailable(f, t, MSG_UNKNOWN_ERROR);
        }
    }

    private ReviewDto.Result toResult(ReviewDto.AnalysisResponse r) {
        ReviewDto.Status status = (r.review() != null) ? ReviewDto.Status.OK : ReviewDto.Status.NO_TRADES;
        return new ReviewDto.Result(r.fromDate(), r.toDate(), status, r.sellCount(), r.review(),
                r.message(), r.model(), r.promptVersion(), r.generatedAt());
    }

    private ReviewDto.Result unavailable(LocalDate from, LocalDate to, String message) {
        return new ReviewDto.Result(from, to, ReviewDto.Status.UNAVAILABLE, 0, null,
                message, null, null, OffsetDateTime.now(KST));
    }
}
