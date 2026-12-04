package com.bitanalyzer.domain.tradeSell.repository;

import com.bitanalyzer.domain.tradeSell.TradeSell;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;

/**
 * 매도 손익(trade_sell) 조회 + 통계 쿼리
 *
 * - 통계는 DB가 직접 계산하도록 SQL(GROUP BY)로 작성했다.
 * - sold_at은 UTC로 저장돼 있어서, 요일·시간·월을 뽑을 때는 한국 시간으로 바꿔줌. (AT TIME ZONE 'Asia/Seoul')
 * - 별칭에 큰따옴표("sellCount")를 붙인 이유: PostgreSQL은 따옴표가 없으면 별칭을 소문자(sellcount)로 바꿔서
 *   아래 인터페이스의 getSellCount()와 이름이 안 맞게 됨.
 */
public interface TradeSellRepository extends JpaRepository<TradeSell, Long> {

    /** 최근 매도 (최신순) */
    List<TradeSell> findAllByOrderBySoldAtDesc(Pageable pageable);

    /** 가장 처음 판 시각 ("전체" 기간의 시작일용). 데이터가 없으면 null */
    @Query("SELECT MIN(s.soldAt) FROM TradeSell s")
    OffsetDateTime findFirstSoldAt();

    /** end 직전까지 가장 최근에 판 시각 ("이 기간에는 매도가 없어요. 가장 최근 매도는 ○월 ○일" 안내용). 없으면 null */
    @Query("SELECT MAX(s.soldAt) FROM TradeSell s WHERE s.soldAt < :end")
    OffsetDateTime findLastSoldAtBefore(@Param("end") OffsetDateTime end);

    /**
     * 손익 계산에서 빠진 매도의 가장 최근 시각: 체결된 매도 주문인데 trade_sell에 줄이 없는 것.
     * 보유 수량 없이 판 기록(밖에서 입금한 코인)이라 원가를 몰라 계산기가 건너뛴 매도예요 (설계 결정 4번).
     */
    @Query("""
            SELECT MAX(o.orderedAt) FROM BithumbOrder o
            WHERE o.side = 'ask' AND o.executedVolume > 0 AND o.orderedAt < :end
              AND NOT EXISTS (SELECT s.id FROM TradeSell s WHERE s.sellOrderUuid = o.orderUuid)
            """)
    OffsetDateTime findLastExcludedSellAtBefore(@Param("end") OffsetDateTime end);

    /** 기간 안의 매도를 최근 순으로 (start 포함, end 미포함) */
    List<TradeSell> findBySoldAtGreaterThanEqualAndSoldAtLessThanOrderBySoldAtDesc(
            OffsetDateTime start, OffsetDateTime end, Pageable pageable);


    // ---------- 쿼리 결과를 받는 모양 ----------

    interface SummaryRow {
        Long getSellCount();
        Long getWinCount();
        BigDecimal getRealizedPnl();
        BigDecimal getCostAmount();
        BigDecimal getFeeKrw();
    }

    /** 코인별, 월별처럼 "글자"로 묶는 통계 */
    interface TextGroupRow {
        String getGroupKey();
        Long getSellCount();
        Long getWinCount();
        BigDecimal getRealizedPnl();
        BigDecimal getCostAmount();
    }

    /** 요일별, 시간대별처럼 "숫자"로 묶는 통계 */
    interface NumberGroupRow {
        Integer getGroupKey();
        Long getSellCount();
        Long getWinCount();
        BigDecimal getRealizedPnl();
        BigDecimal getCostAmount();
    }


    // ---------- 통계 쿼리 ----------

    /** 전체 요약: 매도 수, 이긴 수, 실현 손익, 원가 합계, 수수료 */
    @Query(value = """
            SELECT COUNT(*)                                        AS "sellCount",
                   COALESCE(SUM(CASE WHEN win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(realized_pnl), 0)                  AS "realizedPnl",
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount",
                   COALESCE(SUM(fee_krw), 0)                       AS "feeKrw"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            """, nativeQuery = true)
    SummaryRow summarize(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);

    /** 코인별 */
    @Query(value = """
            SELECT market                                          AS "groupKey",
                   COUNT(*)                                        AS "sellCount",
                   COALESCE(SUM(CASE WHEN win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(realized_pnl), 0)                  AS "realizedPnl",
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            GROUP BY market
            ORDER BY "realizedPnl" DESC
            """, nativeQuery = true)
    List<TextGroupRow> groupByMarket(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);

    /** 월별 (한국 시간 기준, 예: 2026-03) */
    @Query(value = """
            SELECT TO_CHAR(sold_at AT TIME ZONE 'Asia/Seoul', 'YYYY-MM') AS "groupKey",
                   COUNT(*)                                        AS "sellCount",
                   COALESCE(SUM(CASE WHEN win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(realized_pnl), 0)                  AS "realizedPnl",
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            GROUP BY 1
            ORDER BY 1
            """, nativeQuery = true)
    List<TextGroupRow> groupByMonth(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);

    /** 요일별 (한국 시간 기준, 1=월요일 ~ 7=일요일) */
    @Query(value = """
            SELECT CAST(EXTRACT(ISODOW FROM sold_at AT TIME ZONE 'Asia/Seoul') AS INTEGER) AS "groupKey",
                   COUNT(*)                                        AS "sellCount",
                   COALESCE(SUM(CASE WHEN win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(realized_pnl), 0)                  AS "realizedPnl",
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            GROUP BY 1
            ORDER BY 1
            """, nativeQuery = true)
    List<NumberGroupRow> groupByWeekday(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);

    /** 시간대별 (한국 시간 기준, 0 ~ 23시) */
    @Query(value = """
            SELECT CAST(EXTRACT(HOUR FROM sold_at AT TIME ZONE 'Asia/Seoul') AS INTEGER) AS "groupKey",
                   COUNT(*)                                        AS "sellCount",
                   COALESCE(SUM(CASE WHEN win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(realized_pnl), 0)                  AS "realizedPnl",
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            GROUP BY 1
            ORDER BY 1
            """, nativeQuery = true)
    List<NumberGroupRow> groupByHour(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);

}