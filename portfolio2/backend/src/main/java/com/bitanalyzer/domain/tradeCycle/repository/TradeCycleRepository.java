package com.bitanalyzer.domain.tradeCycle.repository;

import com.bitanalyzer.domain.tradeCycle.TradeCycle;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;


/**
 * 투자 기간(trade_cycle) 조회 + 통계 쿼리
 */
public interface TradeCycleRepository extends JpaRepository<TradeCycle, Long> {

    /** 지금 보유 중인 코인 */
    List<TradeCycle> findByClosedFalseOrderByMarketAsc();

    /** 가장 처음 산 시각 ("전체" 기간의 시작일용). 데이터가 없으면 null */
    @Query("SELECT MIN(c.startedAt) FROM TradeCycle c")
    OffsetDateTime findFirstStartedAt();


    // ---------- 쿼리 결과를 받는 모양 ----------

    interface CycleSummaryRow {
        Long getClosedCount();
        BigDecimal getAvgHoldSeconds();
    }



    // ---------- 통계 쿼리 ----------
    // 승패가 있는(win IS NOT NULL) 끝난 투자 기간만 본다.
    // 출금만 하고 판 적이 없는 기간은 승패가 없으니까 뺀다.

    /** 끝난 투자 기간 수 + 평균 보유 시간(초) */
    @Query(value = """
            SELECT COUNT(*)          AS "closedCount",
                   AVG(hold_seconds) AS "avgHoldSeconds"
            FROM trade_cycle
            WHERE closed = true AND win IS NOT NULL
              AND ended_at >= :from AND ended_at < :to
            """, nativeQuery = true)
    CycleSummaryRow summarizeClosed(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);
}
