package com.bitanalyzer.domain.tradeSell.repository;

import com.bitanalyzer.domain.tradeSell.TradeSell;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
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
     *
     * excluded_sell은 로컬에서는 뷰(LocalViewInitializer가 bithumb_order로 계산),
     * 배포 DB(Neon)에서는 옮기기 스크립트가 시각만 넣은 표예요. 그래서 원본 주문 표 없이도 같은 쿼리로 읽어요.
     */
    default OffsetDateTime findLastExcludedSellAtBefore(OffsetDateTime end) {
        Instant soldAt = findLastExcludedSellInstantBefore(end);
        return soldAt == null ? null : soldAt.atOffset(ZoneOffset.UTC);
    }

    /** native 쿼리는 timestamptz를 Instant로 돌려줘요 (OffsetDateTime으로 받으면 ClassCastException) */
    @Query(value = "SELECT MAX(sold_at) FROM excluded_sell WHERE sold_at < :end", nativeQuery = true)
    Instant findLastExcludedSellInstantBefore(@Param("end") OffsetDateTime end);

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
        BigDecimal getSellAmount();     // 판 금액 합 (거래 비중 도넛 차트용)
    }

    /** 요일별, 시간대별처럼 "숫자"로 묶는 통계 */
    interface NumberGroupRow {
        Integer getGroupKey();
        Long getSellCount();
        Long getWinCount();
        BigDecimal getRealizedPnl();
        BigDecimal getCostAmount();
        BigDecimal getSellAmount();     // 판 금액 합 (거래 비중 도넛 차트용)
    }


    /** 보유 기간별: 기간 안 매도를 그 매도가 속한 투자(trade_cycle)의 보유 기간으로 묶은 것 */
    interface HoldPeriodRow {
        Integer getBucket();          // 1: 1일 미만, 2: 1일~1주, 3: 1주~1개월, 4: 1개월 이상, 5: 아직 보유 중
        Long getCycleCount();         // 이 칸에 들어간 투자 개수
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
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount",
                   COALESCE(SUM(sell_amount), 0)                   AS "sellAmount"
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
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount",
                   COALESCE(SUM(sell_amount), 0)                   AS "sellAmount"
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
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount",
                   COALESCE(SUM(sell_amount), 0)                   AS "sellAmount"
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
                   COALESCE(SUM(cost_amount), 0)                   AS "costAmount",
                   COALESCE(SUM(sell_amount), 0)                   AS "sellAmount"
            FROM trade_sell
            WHERE sold_at >= :from AND sold_at < :to
            GROUP BY 1
            ORDER BY 1
            """, nativeQuery = true)
    List<NumberGroupRow> groupByHour(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);


    /**
     * 보유 기간별: 기간 안의 매도만 더해요 (그래서 칸들의 손익 합 = 기간 요약의 실현 손익).
     * 칸은 그 매도가 속한 투자(처음 사서 다 팔 때까지)의 보유 시간으로 정해요.
     * 예전에는 "기간 안에 끝난 투자의 전체 손익"을 더해서, 기간 전에 판 손익이 섞였어요.
     * 아직 다 팔지 않은 투자(일부만 판 매도)는 보유 기간이 정해지지 않아서 5번 칸에 따로 묶어요.
     */
    @Query(value = """
            SELECT CASE WHEN c.id IS NULL OR c.closed = false OR c.hold_seconds IS NULL THEN 5
                        WHEN c.hold_seconds < 86400   THEN 1
                        WHEN c.hold_seconds < 604800  THEN 2
                        WHEN c.hold_seconds < 2592000 THEN 3
                        ELSE 4 END                                     AS "bucket",
                   COUNT(DISTINCT (s.market, s.cycle_no))              AS "cycleCount",
                   COUNT(*)                                            AS "sellCount",
                   COALESCE(SUM(CASE WHEN s.win THEN 1 ELSE 0 END), 0) AS "winCount",
                   COALESCE(SUM(s.realized_pnl), 0)                    AS "realizedPnl",
                   COALESCE(SUM(s.cost_amount), 0)                     AS "costAmount"
            FROM trade_sell s
            LEFT JOIN trade_cycle c ON c.market = s.market AND c.cycle_no = s.cycle_no
            WHERE s.sold_at >= :from AND s.sold_at < :to
            GROUP BY 1
            ORDER BY 1
            """, nativeQuery = true)
    List<HoldPeriodRow> groupByHoldPeriod(@Param("from") OffsetDateTime from, @Param("to") OffsetDateTime to);
}
