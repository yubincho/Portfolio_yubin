package com.bitanalyzer.config.database;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.regex.Pattern;

/**
 * 로컬 DB에 "조회용 뷰" 2개를 만들어요 (서버 켤 때마다, 이미 있으면 다시 만들어요).
 *
 *   market_list   : 거래한 마켓 이름만 (KRW-BTC 등). 주문 ID·금액은 없어요.
 *   excluded_sell : 손익 계산에서 빠진 매도(밖에서 입금한 코인을 판 것)의 시각만.
 *
 * 왜 뷰인가요?
 *   배포용 DB(Neon)에는 원본 주문 표(bithumb_order)를 옮기지 않아요 (주문 ID 같은 정보가 들어 있어서).
 *   대신 옮기기 스크립트(analysis-service/scripts/migrate_to_neon.py)가 Neon에 같은 이름의 "표"를 만들어
 *   필요한 값만 넣어요. 로컬에서는 같은 이름의 "뷰"가 원본에서 바로 계산해 주니까,
 *   Spring과 FastAPI는 어디서나 같은 쿼리(SELECT ... FROM market_list)를 쓰면 돼요.
 *
 * prod(배포)에서는 돌지 않아요: 배포 서버는 읽기 전용 계정이라 뷰를 만들 수 없고, Neon에는 이미 표가 있어요.
 */
@Slf4j
@Component
@Profile("!prod")
public class LocalViewInitializer implements CommandLineRunner {

    static final String CREATE_MARKET_LIST = """
            CREATE OR REPLACE VIEW market_list AS
            SELECT DISTINCT market FROM bithumb_order WHERE market IS NOT NULL
            """;

    /** TradeSellRepository.findLastExcludedSellAtBefore가 읽어요. 체결된 매도인데 trade_sell에 줄이 없는 주문 (설계 결정 4번) */
    static final String CREATE_EXCLUDED_SELL = """
            CREATE OR REPLACE VIEW excluded_sell AS
            SELECT o.ordered_at AS sold_at
            FROM bithumb_order o
            WHERE o.side = 'ask' AND o.executed_volume > 0
              AND NOT EXISTS (SELECT 1 FROM trade_sell s WHERE s.sell_order_uuid = o.order_uuid)
            """;

    /** 역할 이름은 SQL에 그대로 들어가서, 영문·숫자·밑줄만 허용해요 (이상한 값이 SQL로 실행되지 않게) */
    private static final Pattern SAFE_ROLE_NAME = Pattern.compile("[A-Za-z_][A-Za-z0-9_]*");

    private final JdbcTemplate jdbcTemplate;
    private final String readerRole;

    public LocalViewInitializer(JdbcTemplate jdbcTemplate,
                                @Value("${app.local-views.reader-role:analyst}") String readerRole) {
        this.jdbcTemplate = jdbcTemplate;
        this.readerRole = readerRole.strip();
    }

    @Override
    public void run(String... args) {
        try {
            jdbcTemplate.execute(CREATE_MARKET_LIST);
            jdbcTemplate.execute(CREATE_EXCLUDED_SELL);
            grantToReader();
            log.info("로컬 조회용 뷰 준비 완료: market_list, excluded_sell");
        } catch (Exception e) {
            // 뷰가 없으면 코인 이름 찾기·"빠진 매도" 안내만 안 되고, 나머지 통계는 그대로 돼요
            log.error("로컬 조회용 뷰를 만들지 못했어요 (market_list, excluded_sell)", e);
        }
    }

    /** FastAPI가 쓰는 읽기 전용 계정(analyst)도 뷰를 읽을 수 있게. 그 계정이 없으면 건너뛰어요 */
    private void grantToReader() {
        if (!SAFE_ROLE_NAME.matcher(readerRole).matches()) {
            log.warn("app.local-views.reader-role 값이 역할 이름 모양이 아니라서 권한 주기를 건너뛰어요");
            return;
        }
        Integer exists = jdbcTemplate.queryForObject(
                "SELECT count(*) FROM pg_roles WHERE rolname = ?", Integer.class, readerRole);
        if (exists == null || exists == 0) {
            log.info("읽기 전용 계정 '{}'이 없어서 뷰 권한 주기를 건너뛰어요", readerRole);
            return;
        }
        jdbcTemplate.execute("GRANT SELECT ON market_list, excluded_sell TO " + readerRole);
    }
}
