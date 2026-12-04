package com.bitanalyzer.config.security;


import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/**
 * 요청 헤더로 user_id를 정하는 규칙 (Spring 없이 테스트할 수 있는 순수 클래스)
 *
 * 원칙: 클라이언트가 보낸 X-User-Id 헤더는 믿지 않는다.
 *   - 내부 비밀 토큰(X-Internal-Token)이 설정값과 정확히 같을 때만 X-User-Id를 인정한다.
 *     (FastAPI 에이전트가 도구를 부를 때 붙여 보내는 토큰)
 *   - 토큰이 없거나, 틀리거나, 서버에 토큰이 설정되지 않았으면 헤더를 무시하고 기본 사용자를 쓴다.
 * 그래서 브라우저에서 X-User-Id: someone-else 를 붙여 보내도 다른 사람으로 바뀌지 않는다.
 */
public final class RequestUserResolver {

    public static final String USER_HEADER = "X-User-Id";
    public static final String TOKEN_HEADER = "X-Internal-Token";

    private RequestUserResolver() {}

    /**
     * @param expectedToken  서버 설정의 내부 토큰 (비어 있으면 헤더를 절대 믿지 않음)
     * @param givenToken     요청의 X-Internal-Token
     * @param headerUserId   요청의 X-User-Id
     * @param defaultUserId  CurrentUserProvider의 기본 사용자
     */
    public static String resolve(String expectedToken, String givenToken, String headerUserId, String defaultUserId) {
        if (isBlank(expectedToken) || isBlank(givenToken) || isBlank(headerUserId)) {
            return defaultUserId;
        }
        return tokenMatches(expectedToken, givenToken) ? headerUserId.trim() : defaultUserId;
    }

    /** 글자를 하나씩 비교하는 데 걸리는 시간 차이로 토큰을 추측하지 못하게, 항상 같은 시간이 걸리는 비교를 쓴다 */
    private static boolean tokenMatches(String expected, String given) {
        return MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), given.getBytes(StandardCharsets.UTF_8));
    }

    private static boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}
