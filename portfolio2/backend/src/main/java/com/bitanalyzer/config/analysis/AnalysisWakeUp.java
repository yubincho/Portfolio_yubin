package com.bitanalyzer.config.analysis;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicReference;

/**
 * FastAPI 미리 깨우기 (배포용, app.analysis-wake-up.enabled=true일 때만 일해요)
 *
 * Render 무료 서버는 15분 동안 요청이 없으면 잠들어요. Spring과 FastAPI가 따로 잠들어서,
 * 대시보드가 Spring을 깨워도 FastAPI는 첫 질문이 올 때에야 깨기 시작해요 (그만큼 첫 답이 늦어요).
 *
 * 그래서 대시보드가 Spring의 /actuator/health를 부를 때(= 누군가 대시보드를 열었을 때)
 * FastAPI의 /health도 "기다리지 않고" 한 번 불러서 같이 깨워요. 5분 안에 이미 불렀으면 다시 안 불러요.
 * health 응답은 이 일과 상관없이 바로 나가요 (항상 UP. 화면에 상태를 드러내지 않아요).
 *
 * 주기적으로 깨워 두는 ping은 하지 않아요 (무료 사용 시간을 아끼려고. 누가 대시보드를 열 때만).
 */
@Slf4j
@Component
public class AnalysisWakeUp implements HealthIndicator {

    private static final Duration MIN_INTERVAL = Duration.ofMinutes(5);
    // 잠든 서버가 깨는 데 1분 가까이 걸릴 수 있어서 길게 기다려요 (다른 요청을 막지 않는 별도 스레드)
    private static final Duration WAKE_TIMEOUT = Duration.ofSeconds(90);

    private final boolean enabled;
    private final RestClient restClient;
    private final Clock clock;
    private final AtomicReference<Instant> lastAttempt = new AtomicReference<>(Instant.EPOCH);

    @Autowired   // 생성자가 2개라 Spring이 쓸 쪽을 알려 줘요 (다른 하나는 테스트용)
    public AnalysisWakeUp(@Value("${app.analysis-wake-up.enabled:false}") boolean enabled,
                          @Value("${analysis.base-url:http://localhost:8000}") String baseUrl) {
        this(enabled, RestClient.builder().baseUrl(baseUrl).requestFactory(factory()).build(), Clock.systemUTC());
    }

    AnalysisWakeUp(boolean enabled, RestClient restClient, Clock clock) {
        this.enabled = enabled;
        this.restClient = restClient;
        this.clock = clock;
    }

    private static SimpleClientHttpRequestFactory factory() {
        SimpleClientHttpRequestFactory f = new SimpleClientHttpRequestFactory();
        f.setConnectTimeout(WAKE_TIMEOUT);
        f.setReadTimeout(WAKE_TIMEOUT);
        return f;
    }

    @Override
    public Health health() {
        wakeUpIfDue();
        return Health.up().build();
    }

    /** 5분 안에 안 불렀으면 FastAPI /health를 별도 스레드로 불러요. 불렀으면 true */
    boolean wakeUpIfDue() {
        if (!enabled) {
            return false;
        }
        Instant now = clock.instant();
        Instant previous = lastAttempt.get();
        if (Duration.between(previous, now).compareTo(MIN_INTERVAL) < 0 || !lastAttempt.compareAndSet(previous, now)) {
            return false;
        }
        Thread thread = new Thread(this::callHealth, "analysis-wake-up");
        thread.setDaemon(true);   // 서버를 끌 때 이 스레드를 기다리지 않게
        thread.start();
        return true;
    }

    private void callHealth() {
        try {
            restClient.get().uri("/health").retrieve().toBodilessEntity();
            log.info("analysis-service 깨우기: 응답 받음");
        } catch (Exception e) {
            log.warn("analysis-service 깨우기 실패 (질문할 때 다시 시도돼요): {}", e.getClass().getSimpleName());
        }
    }
}
