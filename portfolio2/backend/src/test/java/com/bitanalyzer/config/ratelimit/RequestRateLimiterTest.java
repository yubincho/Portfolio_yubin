package com.bitanalyzer.config.ratelimit;

import com.bitanalyzer.config.ratelimit.RequestRateLimiter.Decision;
import com.bitanalyzer.config.ratelimit.RequestRateLimiter.Limits;
import com.bitanalyzer.config.ratelimit.RequestRateLimiter.Reason;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 사용량 제한 계산기: 시계를 손으로 움직여서 1분·하루·서버 전체 한도를 확인한다.
 */
public class RequestRateLimiterTest {

    /** 한국 시간 2026-12-06 12:00 */
    private static final Instant NOON_KST = Instant.parse("2026-12-06T03:00:00Z");
    private static final String IP = "1.1.1.1";

    private MutableClock clock;
    private RequestRateLimiter limiter;

    @BeforeEach
    void setUp() {
        clock = new MutableClock(NOON_KST);
        limiter = new RequestRateLimiter(new Limits(3, 20, 200), clock);
    }

    @Test
    void 일분에_세번까지_받고_네번째는_막는다() {
        for (int i = 0; i < 3; i++) {
            assertThat(limiter.tryAcquire(IP).allowed()).isTrue();
        }
        Decision fourth = limiter.tryAcquire(IP);

        assertThat(fourth.allowed()).isFalse();
        assertThat(fourth.reason()).isEqualTo(Reason.PER_MINUTE);
        assertThat(fourth.limit()).isEqualTo(3);
        assertThat(fourth.retryAfterSeconds()).isBetween(1L, 61L);
        assertThat(fourth.reason().describe(fourth.limit())).isEqualTo("1분에 3번까지 물어볼 수 있어요.");
    }

    @Test
    void 일분이_지나면_다시_받는다() {
        for (int i = 0; i < 3; i++) {
            limiter.tryAcquire(IP);
        }
        clock.plus(Duration.ofSeconds(61));

        assertThat(limiter.tryAcquire(IP).allowed()).isTrue();
    }

    @Test
    void 다른_IP는_따로_센다() {
        for (int i = 0; i < 3; i++) {
            limiter.tryAcquire(IP);
        }
        assertThat(limiter.tryAcquire("2.2.2.2").allowed()).isTrue();
    }

    @Test
    void 막힌_요청은_세지_않는다() {
        for (int i = 0; i < 3; i++) {
            limiter.tryAcquire(IP);
        }
        for (int i = 0; i < 10; i++) {
            assertThat(limiter.tryAcquire(IP).allowed()).isFalse();
        }
        clock.plus(Duration.ofSeconds(61));

        // 막힌 10번이 세졌다면 하루 한도(20)에 가까워졌을 것. 3번 더 받아져야 한다
        for (int i = 0; i < 3; i++) {
            assertThat(limiter.tryAcquire(IP).allowed()).isTrue();
        }
    }

    @Test
    void IP_하나는_하루_20번까지() {
        for (int i = 0; i < 20; i++) {
            assertThat(limiter.tryAcquire(IP).allowed()).isTrue();
            clock.plus(Duration.ofSeconds(30));   // 1분 한도에 안 걸리게 천천히
        }
        Decision blocked = limiter.tryAcquire(IP);

        assertThat(blocked.allowed()).isFalse();
        assertThat(blocked.reason()).isEqualTo(Reason.PER_DAY);
        // 하루 한도는 한국 자정까지 기다려야 해요 (12:10쯤이라 약 11시간 50분)
        assertThat(blocked.retryAfterSeconds()).isBetween(Duration.ofHours(11).toSeconds(), Duration.ofHours(12).toSeconds());
    }

    @Test
    void 서버_전체는_IP와_상관없이_하루_200번까지() {
        for (int i = 0; i < 200; i++) {
            assertThat(limiter.tryAcquire("10.0.0." + i).allowed()).isTrue();
        }
        Decision blocked = limiter.tryAcquire("새로운.IP");

        assertThat(blocked.allowed()).isFalse();
        assertThat(blocked.reason()).isEqualTo(Reason.GLOBAL_DAY);
        assertThat(blocked.reason().describe(blocked.limit())).isEqualTo("오늘 서버 전체 사용량(200번)을 다 썼어요.");
    }

    @Test
    void 한국_자정이_지나면_하루_숫자가_0부터() {
        for (int i = 0; i < 20; i++) {
            limiter.tryAcquire(IP);
            clock.plus(Duration.ofSeconds(30));
        }
        assertThat(limiter.tryAcquire(IP).allowed()).isFalse();

        // 한국 시간 다음 날 00:00:01
        clock.set(Instant.parse("2026-12-06T15:00:01Z"));

        assertThat(limiter.tryAcquire(IP).allowed()).isTrue();
    }

    @Test
    void 한도는_1_이상이어야_한다() {
        assertThatThrownBy(() -> new Limits(0, 20, 200)).isInstanceOf(IllegalArgumentException.class);
    }

    /** 테스트에서 시간을 마음대로 움직이는 시계 */
    public static class MutableClock extends Clock {
        private Instant now;

        public MutableClock(Instant start) {
            this.now = start;
        }

        public void plus(Duration d) {
            now = now.plus(d);
        }

        public void set(Instant instant) {
            now = instant;
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }
}
