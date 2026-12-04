package com.bitanalyzer.config.security;


import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * "클라이언트가 보낸 X-User-Id는 믿지 않는다. 내부 토큰이 맞을 때만 인정한다" 규칙 테스트.
 * 토큰 값은 테스트용 가짜 값이다.
 */
class RequestUserResolverTest {

    private static final String SERVER_TOKEN = "test-internal-token";
    private static final String DEFAULT_USER = "owner";

    @Test
    void 토큰이_맞으면_헤더의_user_id를_인정한다() {
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, SERVER_TOKEN, "user-42", DEFAULT_USER))
                .isEqualTo("user-42");
    }

    @Test
    void 토큰이_틀리면_헤더를_무시하고_기본_사용자() {
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, "wrong-token", "user-42", DEFAULT_USER))
                .isEqualTo(DEFAULT_USER);
    }

    @Test
    void 토큰이_없으면_헤더를_무시하고_기본_사용자() {
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, null, "user-42", DEFAULT_USER))
                .isEqualTo(DEFAULT_USER);
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, "  ", "user-42", DEFAULT_USER))
                .isEqualTo(DEFAULT_USER);
    }

    @Test
    void 서버에_토큰이_설정되지_않았으면_어떤_헤더도_믿지_않는다() {
        // 빈 토큰끼리 "같다"고 판단해서 통과되는 실수를 막는다
        assertThat(RequestUserResolver.resolve("", "", "user-42", DEFAULT_USER)).isEqualTo(DEFAULT_USER);
        assertThat(RequestUserResolver.resolve(null, null, "user-42", DEFAULT_USER)).isEqualTo(DEFAULT_USER);
    }

    @Test
    void 토큰이_맞아도_user_id_헤더가_없으면_기본_사용자() {
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, SERVER_TOKEN, null, DEFAULT_USER))
                .isEqualTo(DEFAULT_USER);
    }

    @Test
    void 토큰_앞부분만_같아도_인정하지_않는다() {
        assertThat(RequestUserResolver.resolve(SERVER_TOKEN, "test-internal", "user-42", DEFAULT_USER))
                .isEqualTo(DEFAULT_USER);
    }
}
