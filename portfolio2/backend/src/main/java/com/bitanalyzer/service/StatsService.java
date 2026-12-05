package com.bitanalyzer.service;


import com.bitanalyzer.exception.BitAnalyzerException;
import com.bitanalyzer.exception.enums.ErrorCode;
import com.bitanalyzer.domain.tradeCycle.TradeCycle;
import com.bitanalyzer.domain.tradeCycle.repository.TradeCycleRepository;
import com.bitanalyzer.domain.tradeSell.TradeSell;
import com.bitanalyzer.domain.tradeSell.repository.TradeSellRepository;
import com.bitanalyzer.dto.StatsDto;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.List;

/**
 * 대시보드 통계
 *
 * 계산은 대부분 DB(SQL)가 하고, 여기서는
 *  1) 날짜를 한국 시간 기준 범위로 바꾸고
 *  2) 승률·수익률(%)을 계산하고 (0으로 나누기 방지)
 *  3) 화면 표시용 이름(월, 9시, XRP 등)을 붙여.
 */
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class StatsService {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");
    private static final String[] WEEKDAYS = {"", "월", "화", "수", "목", "금", "토", "일"};
    private static final String[] HOLD_LABELS = {"", "1일 미만", "1일~1주", "1주~1개월", "1개월 이상", "아직 보유 중"};
    private static final int MAX_RECENT = 100;
    private static final int DASHBOARD_RECENT = 20;

    private final TradeSellRepository tradeSellRepository;
    private final TradeCycleRepository tradeCycleRepository;

    public StatsDto.Summary summary(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        TradeSellRepository.SummaryRow s = tradeSellRepository.summarize(p.start(), p.end());
        TradeCycleRepository.CycleSummaryRow c = tradeCycleRepository.summarizeClosed(p.start(), p.end());

        BigDecimal avgHoldHours = c.getAvgHoldSeconds() == null ? null
                : c.getAvgHoldSeconds().divide(BigDecimal.valueOf(3600), 1, RoundingMode.HALF_UP);

        return new StatsDto.Summary(p.from(), p.to(),
                s.getSellCount(), s.getWinCount(),
                pct(BigDecimal.valueOf(s.getWinCount()), BigDecimal.valueOf(s.getSellCount())),
                s.getRealizedPnl(),
                pct(s.getRealizedPnl(), s.getCostAmount()),
                s.getFeeKrw(),
                c.getClosedCount(), avgHoldHours,
                kstDate(tradeSellRepository.findLastSoldAtBefore(p.end())),
                kstDate(tradeSellRepository.findLastExcludedSellAtBefore(p.end())));
    }

    /** 시각 → 한국 날짜. 기간 안에 매도가 없을 때 "가장 최근 매도는 ○월 ○일" 안내에 쓴다 */
    private static LocalDate kstDate(OffsetDateTime at) {
        return at == null ? null : at.atZoneSameInstant(KST).toLocalDate();
    }

    public List<StatsDto.GroupStat> byMarket(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        return tradeSellRepository.groupByMarket(p.start(), p.end()).stream()
                .map(r -> toGroupStat(r, r.getGroupKey().replace("KRW-", "")))
                .toList();
    }

    public List<StatsDto.GroupStat> byMonth(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        return tradeSellRepository.groupByMonth(p.start(), p.end()).stream()
                .map(r -> {
                    String[] ym = r.getGroupKey().split("-");   // 2026-03 → 2026년 3월
                    return toGroupStat(r, ym[0] + "년 " + Integer.parseInt(ym[1]) + "월");
                })
                .toList();
    }

    public List<StatsDto.GroupStat> byWeekday(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        return tradeSellRepository.groupByWeekday(p.start(), p.end()).stream()
                .map(r -> toGroupStat(r, WEEKDAYS[r.getGroupKey()]))
                .toList();
    }

    public List<StatsDto.GroupStat> byHour(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        return tradeSellRepository.groupByHour(p.start(), p.end()).stream()
                .map(r -> toGroupStat(r, r.getGroupKey() + "시"))
                .toList();
    }

    /** 보유 기간별: 기간 안 매도만 더해요 (기간 전에 판 손익이 섞이지 않게). 칸은 그 매도가 속한 투자의 보유 기간 */
    public List<StatsDto.HoldPeriodStat> byHoldPeriod(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        return tradeSellRepository.groupByHoldPeriod(p.start(), p.end()).stream()
                .map(r -> new StatsDto.HoldPeriodStat(
                        HOLD_LABELS[r.getBucket()],
                        r.getCycleCount(),
                        r.getSellCount(),
                        pct(BigDecimal.valueOf(r.getWinCount()), BigDecimal.valueOf(r.getSellCount())),
                        r.getRealizedPnl(),
                        pct(r.getRealizedPnl(), r.getCostAmount())))
                .toList();
    }

    public List<StatsDto.RecentTrade> recentTrades(int limit) {
        int size = Math.max(1, Math.min(limit, MAX_RECENT));   // 1 ~ 100건으로 제한
        return tradeSellRepository.findAllByOrderBySoldAtDesc(PageRequest.of(0, size)).stream()
                .map(this::toRecentTrade)
                .toList();
    }

    /** 대시보드용 통계 묶음. 각 통계는 위의 메서드를 그대로 써서 개별 API와 숫자가 같다. */
    public StatsDto.Dashboard dashboard(LocalDate from, LocalDate to) {
        Period p = period(from, to);
        List<StatsDto.RecentTrade> recent = tradeSellRepository
                .findBySoldAtGreaterThanEqualAndSoldAtLessThanOrderBySoldAtDesc(
                        p.start(), p.end(), PageRequest.of(0, DASHBOARD_RECENT))
                .stream()
                .map(this::toRecentTrade)
                .toList();

        return new StatsDto.Dashboard(p.from(), p.to(),
                summary(p.from(), p.to()),
                byMarket(p.from(), p.to()),
                byMonth(p.from(), p.to()),
                byWeekday(p.from(), p.to()),
                byHour(p.from(), p.to()),
                byHoldPeriod(p.from(), p.to()),
                recent);
    }

    public List<StatsDto.Position> positions() {
        return tradeCycleRepository.findByClosedFalseOrderByMarketAsc().stream()
                .map(this::toPosition)
                .toList();
    }


    // ---------- 도우미 ----------

    /** 조회 기간: from ~ to (둘 다 포함, 한국 시간 기준). from이 비어 있으면 실제 첫 거래 날짜부터 */
    private record Period(LocalDate from, LocalDate to, OffsetDateTime start, OffsetDateTime end) {}

    private Period period(LocalDate from, LocalDate to) {
        LocalDate t = (to != null) ? to : LocalDate.now(KST);
        LocalDate f = (from != null) ? from : firstTradeDate(t);
        if (f.isAfter(t)) {
            throw new BitAnalyzerException(ErrorCode.INVALID_INPUT_VALUE, "from은 to보다 늦을 수 없어요");
        }
        return new Period(f, t,
                f.atStartOfDay(KST).toOffsetDateTime(),
                t.plusDays(1).atStartOfDay(KST).toOffsetDateTime());   // to 날짜의 끝까지 포함
    }

    /**
     * 실제 첫 거래 날짜 (한국 시간). 첫 매수와 첫 매도 중 더 이른 쪽.
     * 화면에 "2000-01-01 ~" 같은 의미 없는 날짜 대신 실제 시작일을 보여주려고 써요.
     * 거래가 없거나 to보다 늦으면 to를 써서 from > to 오류가 나지 않게 해요.
     */
    private LocalDate firstTradeDate(LocalDate to) {
        OffsetDateTime firstBuy = tradeCycleRepository.findFirstStartedAt();
        OffsetDateTime firstSell = tradeSellRepository.findFirstSoldAt();
        OffsetDateTime first = (firstBuy == null) ? firstSell
                : (firstSell == null || firstBuy.isBefore(firstSell)) ? firstBuy : firstSell;
        if (first == null) return to;
        LocalDate date = first.atZoneSameInstant(KST).toLocalDate();
        return date.isAfter(to) ? to : date;
    }

    /** 퍼센트 계산 (분모가 0이면 0) */
    private static BigDecimal pct(BigDecimal numerator, BigDecimal denominator) {
        if (denominator == null || denominator.signum() == 0) return BigDecimal.ZERO;
        return numerator.multiply(BigDecimal.valueOf(100)).divide(denominator, 2, RoundingMode.HALF_UP);
    }

    private StatsDto.GroupStat toGroupStat(TradeSellRepository.TextGroupRow r, String label) {
        return new StatsDto.GroupStat(r.getGroupKey(), label, r.getSellCount(),
                pct(BigDecimal.valueOf(r.getWinCount()), BigDecimal.valueOf(r.getSellCount())),
                r.getRealizedPnl(), pct(r.getRealizedPnl(), r.getCostAmount()), r.getSellAmount());
    }

    private StatsDto.GroupStat toGroupStat(TradeSellRepository.NumberGroupRow r, String label) {
        return new StatsDto.GroupStat(String.valueOf(r.getGroupKey()), label, r.getSellCount(),
                pct(BigDecimal.valueOf(r.getWinCount()), BigDecimal.valueOf(r.getSellCount())),
                r.getRealizedPnl(), pct(r.getRealizedPnl(), r.getCostAmount()), r.getSellAmount());
    }

    private StatsDto.RecentTrade toRecentTrade(TradeSell s) {
        return new StatsDto.RecentTrade(s.getMarket(), s.getSoldAt(), s.getQuantity(),
                s.getAvgBuyPrice(), s.getSellPrice(), s.getRealizedPnl(),
                s.getReturnRate() == null ? null
                        : s.getReturnRate().multiply(BigDecimal.valueOf(100)).setScale(2, RoundingMode.HALF_UP),
                s.getWin());
    }

    private StatsDto.Position toPosition(TradeCycle c) {
        return new StatsDto.Position(c.getMarket(), c.getRemainingQuantity(), c.getAvgBuyPrice(),
                c.getStartedAt(), c.getBuyCount() == null ? 0 : c.getBuyCount());
    }

}
