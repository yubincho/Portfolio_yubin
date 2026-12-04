package com.bitanalyzer.config.security;


import org.junit.jupiter.api.Test;
import org.springframework.web.cors.CorsConfiguration;

import java.util.Arrays;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * CORS 허용 목록: localhost(아무 포트)와 GitHub Pages만, "*"는 금지
 * checkOrigin은 허용이면 그 주소를, 거절이면 null을 돌려준다.
 */
class CorsConfigTest {

    private final CorsConfiguration config =
            CorsConfig.corsConfiguration(Arrays.asList(CorsConfig.DEFAULT_ORIGINS.split(",")));

    @Test
    void 로컬_아무_포트와_GitHub_Pages는_허용() {
        assertThat(config.checkOrigin("http://localhost:5500")).isNotNull();
        assertThat(config.checkOrigin("http://localhost:8000")).isNotNull();
        assertThat(config.checkOrigin("https://yubincho.github.io")).isNotNull();
    }

    @Test
    void 다른_주소는_거절() {
        assertThat(config.checkOrigin("https://evil.example")).isNull();
        assertThat(config.checkOrigin("http://localhost.evil.example")).isNull();   // localhost로 시작만 하는 주소
        assertThat(config.checkOrigin("https://other.github.io")).isNull();
        assertThat(config.checkOrigin("http://yubincho.github.io")).isNull();         // https만
        assertThat(config.checkOrigin("null")).isNull();                               // 파일로 직접 연 페이지
    }

    @Test
    void 화면은_Content_Type_헤더만_보낼_수_있고_user_id_헤더는_안_된다() {
        assertThat(config.checkHeaders(List.of("Content-Type"))).isNotNull();
        assertThat(config.checkHeaders(List.of("X-User-Id"))).isNull();
        assertThat(config.checkHeaders(List.of("X-Internal-Token"))).isNull();
    }

    @Test
    void 별표_모두_허용은_서버가_켜지지_않게_막는다() {
        assertThatThrownBy(() -> CorsConfig.corsConfiguration(List.of("http://localhost:[*]", "*")))
                .isInstanceOf(IllegalStateException.class);
    }
}
