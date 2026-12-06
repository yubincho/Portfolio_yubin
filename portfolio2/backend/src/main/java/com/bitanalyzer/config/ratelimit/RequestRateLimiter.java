package com.bitanalyzer.config.ratelimit;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;

/**
 * 사용량 제한 계산기 (Spring과 분리된 순수 클래스 → 단위 테스트)
 *
 * AI(Gemini)를 부르는 요청은 무료 한도가 있어서, 한 사람이 다 써 버리지 않게 세 가지로 막아요.
 *   1) IP 하나당 1분에 3번  (최근 60초 안에 받은 요청 수)
 *   2) IP 하나당 하루 20번
 *   3) 서버 전체 하루 200번  (IP를 속여도 이 한도는 못 넘어요 → 마지막 안전장치)
 * "하루"는 한국 시간 날짜 기준이에요 (자정에 다시 0부터).
 *
 * 막힌 요청은 세지 않아요 (계속 눌러도 한도가 더 줄지 않게).
 * 서버 메모리에만 기억해요: 서버가 다시 켜지면 0부터. 서버가 1대(Render 무료)라 이걸로 충분해요.
 */
public class RequestRateLimiter {

    public record Limits(int perIpPerMinute, int perIpPerDay, int globalPerDay) {
        public Limits {
            if (perIpPerMinute < 1 || perIpPerDay < 1 || globalPerDay < 1) {
                throw new IllegalArgumentException("사용량 제한 값은 1 이상이어야 해요");
            }
        }
    }

    /** 왜 막혔는지 (응답 detail 문구에 써요) */
    public enum Reason {
        PER_MINUTE("1분에 %d번까지 물어볼 수 있어요."),
        PER_DAY("하루에 %d번까지 물어볼 수 있어요."),
        GLOBAL_DAY("오늘 서버 전체 사용량(%d번)을 다 썼어요.");

        private final String template;

        Reason(String template) {
            this.template = template;
        }

        public String describe(int limit) {
            return template.formatted(limit);
        }
    }

    public record Decision(boolean allowed, Reason reason, int limit, long retryAfterSeconds) {
        static Decision allow() {
            return new Decision(true, null, 0, 0);
        }
    }

    private static final Duration WINDOW = Duration.ofMinutes(1);
    private static final ZoneId KOREA = ZoneId.of("Asia/Seoul");

    private final Limits limits;
    private final Clock clock;

    private final Map<String, Deque<Instant>> recentByIp = new HashMap<>();
    private final Map<String, Integer> todayByIp = new HashMap<>();
    private int todayTotal;
    private LocalDate today;

    public RequestRateLimiter(Limits limits, Clock clock) {
        this.limits = limits;
        this.clock = clock;
    }

    /** 요청 하나를 받아도 되는지. 받으면 센 다음 allowed=true */
    public synchronized Decision tryAcquire(String ip) {
        Instant now = clock.instant();
        resetIfNewDay(now);
        Deque<Instant> recent = recentByIp.computeIfAbsent(ip, k -> new ArrayDeque<>());
        Instant windowStart = now.minus(WINDOW);
        while (!recent.isEmpty() && !recent.peekFirst().isAfter(windowStart)) {
            recent.pollFirst();
        }

        // 오래 기다려야 하는 이유부터 알려 줘요 (하루 한도 → 1분 한도)
        if (todayTotal >= limits.globalPerDay()) {
            return reject(Reason.GLOBAL_DAY, limits.globalPerDay(), secondsUntilTomorrow(now));
        }
        if (todayByIp.getOrDefault(ip, 0) >= limits.perIpPerDay()) {
            return reject(Reason.PER_DAY, limits.perIpPerDay(), secondsUntilTomorrow(now));
        }
        if (recent.size() >= limits.perIpPerMinute()) {
            long wait = Duration.between(now, recent.peekFirst().plus(WINDOW)).toSeconds() + 1;
            return reject(Reason.PER_MINUTE, limits.perIpPerMinute(), wait);
        }

        recent.addLast(now);
        todayByIp.merge(ip, 1, Integer::sum);
        todayTotal++;
        return Decision.allow();
    }

    private Decision reject(Reason reason, int limit, long retryAfterSeconds) {
        return new Decision(false, reason, limit, Math.max(retryAfterSeconds, 1));
    }

    /** 날짜가 바뀌면 하루 숫자를 0으로. 1분 기록도 같이 비워서 메모리가 쌓이지 않게 해요 */
    private void resetIfNewDay(Instant now) {
        LocalDate date = now.atZone(KOREA).toLocalDate();
        if (!date.equals(today)) {
            today = date;
            todayTotal = 0;
            todayByIp.clear();
            recentByIp.clear();
        }
    }

    private static long secondsUntilTomorrow(Instant now) {
        ZonedDateTime midnight = now.atZone(KOREA).toLocalDate().plusDays(1).atStartOfDay(KOREA);
        return Duration.between(now, midnight).toSeconds();
    }
}
