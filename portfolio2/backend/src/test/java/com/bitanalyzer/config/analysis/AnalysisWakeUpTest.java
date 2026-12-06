package com.bitanalyzer.config.analysis;

import com.bitanalyzer.config.ratelimit.RequestRateLimiterTest.MutableClock;
import org.junit.jupiter.api.Test;
import org.springframework.boot.actuate.health.Status;
import org.springframework.web.client.RestClient;

import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * FastAPI 미리 깨우기: 꺼져 있으면 안 부르고, 켜져 있으면 5분에 한 번만 부르는지 확인한다.
 * (실제 호출은 별도 스레드라 결과는 보지 않아요. 없는 주소여도 health는 항상 UP)
 */
class AnalysisWakeUpTest {

    private static final RestClient NOWHERE = RestClient.builder().baseUrl("http://127.0.0.1:9").build();

    @Test
    void 꺼져_있으면_부르지_않는다() {
        AnalysisWakeUp wakeUp = new AnalysisWakeUp(false, NOWHERE, new MutableClock(Instant.parse("2026-12-06T03:00:00Z")));

        assertThat(wakeUp.wakeUpIfDue()).isFalse();
        assertThat(wakeUp.health().getStatus()).isEqualTo(Status.UP);
    }

    @Test
    void 켜져_있으면_5분에_한_번만_부른다() {
        MutableClock clock = new MutableClock(Instant.parse("2026-12-06T03:00:00Z"));
        AnalysisWakeUp wakeUp = new AnalysisWakeUp(true, NOWHERE, clock);

        assertThat(wakeUp.wakeUpIfDue()).isTrue();
        clock.plus(Duration.ofMinutes(4));
        assertThat(wakeUp.wakeUpIfDue()).isFalse();
        clock.plus(Duration.ofMinutes(2));
        assertThat(wakeUp.wakeUpIfDue()).isTrue();
    }

    @Test
    void FastAPI가_꺼져_있어도_health는_UP() {
        AnalysisWakeUp wakeUp = new AnalysisWakeUp(true, NOWHERE, new MutableClock(Instant.parse("2026-12-06T03:00:00Z")));

        assertThat(wakeUp.health().getStatus()).isEqualTo(Status.UP);
    }
}
