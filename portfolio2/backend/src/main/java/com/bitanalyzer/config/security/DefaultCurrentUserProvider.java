package com.bitanalyzer.config.security;


import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

/**
 * 지금 쓰는 CurrentUserProvider 구현
 *
 * - 기본: 설정값 agent.default-user-id (고객이 한 명이라 고정값)
 * - 예외: 내부 토큰이 맞는 요청(FastAPI 에이전트의 도구 호출)만 X-User-Id 헤더를 인정
 * 규칙은 RequestUserResolver에 있다.
 *
 * 지금 통계 API는 고객이 한 명이라 user_id로 데이터를 거르지 않는다.
 * 고객이 늘면 통계 쿼리에 currentUserId()를 조건으로 넣어야 한다. (README "확장 시 고려 사항")
 */
@Component
public class DefaultCurrentUserProvider implements CurrentUserProvider {

    private final String defaultUserId;
    private final String internalToken;

    public DefaultCurrentUserProvider(@Value("${agent.default-user-id:owner}") String defaultUserId,
                                      @Value("${agent.internal-token:}") String internalToken) {
        this.defaultUserId = defaultUserId;
        this.internalToken = internalToken;
    }

    @Override
    public String currentUserId() {
        if (!(RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attrs)) {
            return defaultUserId;   // HTTP 요청 밖(시작할 때 동기화 등)
        }
        HttpServletRequest request = attrs.getRequest();
        return RequestUserResolver.resolve(internalToken,
                request.getHeader(RequestUserResolver.TOKEN_HEADER),
                request.getHeader(RequestUserResolver.USER_HEADER),
                defaultUserId);
    }
}
