package com.bitanalyzer.config.websocket;


import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

/** prod(배포)에서는 빗썸에 연결하지 않아요 (빗썸 키를 배포 서버에 넣지 않아요) */
@Slf4j
@Component
@Profile("!prod")
@RequiredArgsConstructor
public class BithumbWebSocketConfig implements CommandLineRunner {

    private final BithumbWebSocketClient bithumbWebSocketClient;

    @Override
    public void run(String... args) {
        try {
            log.info("=== Bithumb Private WebSocket 초기화 시작 ===");
            bithumbWebSocketClient.connect();
        } catch (Exception e) {
            log.error("Bithumb WebSocket 연결 실패", e);
        }
    }
}

