package com.bitanalyzer.service.stats;

import com.bitanalyzer.domain.tradeCycle.repository.TradeCycleRepository;
import com.bitanalyzer.domain.tradeSell.repository.TradeSellRepository;
import com.bitanalyzer.dto.StatsDto;
import com.bitanalyzer.service.StatsService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * 요약 통계의 lastSoldDate(손익을 계산한 가장 최근 매도 날짜)와 lastExcludedSellDate(손익에서 뺀 매도 날짜) 테스트. DB 없이 저장소를 가짜(Mockito)로 바꿔서 실행해요.
 * 기간 안에 매도가 0건일 때 에이전트가 "가장 최근 매도는 ○월 ○일이에요"라고 안내하는 데 쓰여요.
 */
class StatsServiceTest {

    private static final LocalDate FROM = LocalDate.of(2026, 9, 5);
    private static final LocalDate TO = LocalDate.of(2026, 12, 5);

    private TradeSellRepository sells;
    private StatsService service;

    @BeforeEach
    void setUp() {
        sells = mock(TradeSellRepository.class);
        TradeCycleRepository cycles = mock(TradeCycleRepository.class);
        service = new StatsService(sells, cycles);

        // 기간 안 매도 0건
        TradeSellRepository.SummaryRow zero = mock(TradeSellRepository.SummaryRow.class);
        when(zero.getSellCount()).thenReturn(0L);
        when(zero.getWinCount()).thenReturn(0L);
        when(zero.getRealizedPnl()).thenReturn(BigDecimal.ZERO);
        when(zero.getCostAmount()).thenReturn(BigDecimal.ZERO);
        when(zero.getFeeKrw()).thenReturn(BigDecimal.ZERO);
        when(sells.summarize(any(), any())).thenReturn(zero);

        TradeCycleRepository.CycleSummaryRow noCycle = mock(TradeCycleRepository.CycleSummaryRow.class);
        when(noCycle.getClosedCount()).thenReturn(0L);
        when(cycles.summarizeClosed(any(), any())).thenReturn(noCycle);
    }

    @Test
    void 가장_최근_매도_날짜는_한국_시간으로_바꾼다() {
        // UTC 1월 29일 16시 = 한국 1월 30일 새벽 1시
        when(sells.findLastSoldAtBefore(any()))
                .thenReturn(OffsetDateTime.of(2026, 1, 29, 16, 0, 0, 0, ZoneOffset.UTC));

        StatsDto.Summary s = service.summary(FROM, TO);

        assertThat(s.sellCount()).isZero();
        assertThat(s.lastSoldDate()).isEqualTo(LocalDate.of(2026, 1, 30));
    }

    @Test
    void 한_번도_판_적이_없으면_lastSoldDate는_null() {
        when(sells.findLastSoldAtBefore(any())).thenReturn(null);

        assertThat(service.summary(FROM, TO).lastSoldDate()).isNull();
    }

    @Test
    void 손익에서_뺀_매도_날짜도_한국_시간으로_따로_준다() {
        when(sells.findLastSoldAtBefore(any()))
                .thenReturn(OffsetDateTime.of(2026, 1, 29, 16, 0, 0, 0, ZoneOffset.UTC));
        // UTC 7월 27일 15시 30분 = 한국 7월 28일 0시 30분
        when(sells.findLastExcludedSellAtBefore(any()))
                .thenReturn(OffsetDateTime.of(2026, 7, 27, 15, 30, 0, 0, ZoneOffset.UTC));

        StatsDto.Summary s = service.summary(FROM, TO);

        assertThat(s.lastSoldDate()).isEqualTo(LocalDate.of(2026, 1, 30));
        assertThat(s.lastExcludedSellDate()).isEqualTo(LocalDate.of(2026, 7, 28));
    }

    @Test
    void 손익에서_뺀_매도가_없으면_lastExcludedSellDate는_null() {
        assertThat(service.summary(FROM, TO).lastExcludedSellDate()).isNull();
    }

    // ---------- 보유 기간별 (기간 안 매도만 더함) ----------

    private static TradeSellRepository.HoldPeriodRow holdRow(int bucket, long cycles, long sellCount, long wins,
                                                            String pnl, String cost) {
        TradeSellRepository.HoldPeriodRow r = mock(TradeSellRepository.HoldPeriodRow.class);
        when(r.getBucket()).thenReturn(bucket);
        when(r.getCycleCount()).thenReturn(cycles);
        when(r.getSellCount()).thenReturn(sellCount);
        when(r.getWinCount()).thenReturn(wins);
        when(r.getRealizedPnl()).thenReturn(new BigDecimal(pnl));
        when(r.getCostAmount()).thenReturn(new BigDecimal(cost));
        return r;
    }

    @Test
    void 보유_기간별은_매도_기준_승률과_원가_대비_수익률을_쓰고_아직_보유_중_칸도_있다() {
        // 가짜 줄은 when(...) 밖에서 먼저 만들어요 (안에서 만들면 Mockito가 "설정이 안 끝났다"고 실패해요)
        List<TradeSellRepository.HoldPeriodRow> rows0 = List.of(
                holdRow(1, 2, 3, 1, "-300", "10000"),
                holdRow(5, 1, 1, 1, "50", "1000"));
        when(sells.groupByHoldPeriod(any(), any())).thenReturn(rows0);

        List<StatsDto.HoldPeriodStat> rows = service.byHoldPeriod(FROM, TO);

        assertThat(rows).extracting(StatsDto.HoldPeriodStat::label).containsExactly("1일 미만", "아직 보유 중");
        StatsDto.HoldPeriodStat first = rows.get(0);
        assertThat(first.cycleCount()).isEqualTo(2);
        assertThat(first.sellCount()).isEqualTo(3);
        assertThat(first.winRatePct()).isEqualByComparingTo("33.33");     // 매도 3번 중 1번
        assertThat(first.returnRatePct()).isEqualByComparingTo("-3.00");  // -300 ÷ 10,000
    }

    @Test
    void 보유_기간별_손익_합은_기간_요약의_실현_손익과_같다() {
        // 요약과 보유 기간별이 같은 "기간 안 매도"를 더하는지: 저장소가 준 칸들의 합을 그대로 돌려주는지 확인
        TradeSellRepository.SummaryRow summary = mock(TradeSellRepository.SummaryRow.class);
        when(summary.getSellCount()).thenReturn(4L);
        when(summary.getWinCount()).thenReturn(2L);
        when(summary.getRealizedPnl()).thenReturn(new BigDecimal("-250"));
        when(summary.getCostAmount()).thenReturn(new BigDecimal("11000"));
        when(summary.getFeeKrw()).thenReturn(BigDecimal.ONE);
        when(sells.summarize(any(), any())).thenReturn(summary);
        List<TradeSellRepository.HoldPeriodRow> holdRows = List.of(
                holdRow(1, 2, 3, 1, "-300", "10000"),
                holdRow(4, 1, 1, 1, "50", "1000"));
        when(sells.groupByHoldPeriod(any(), any())).thenReturn(holdRows);

        BigDecimal holdSum = service.byHoldPeriod(FROM, TO).stream()
                .map(StatsDto.HoldPeriodStat::realizedPnl).reduce(BigDecimal.ZERO, BigDecimal::add);
        long sellSum = service.byHoldPeriod(FROM, TO).stream().mapToLong(StatsDto.HoldPeriodStat::sellCount).sum();

        assertThat(holdSum).isEqualByComparingTo(service.summary(FROM, TO).realizedPnl());
        assertThat(sellSum).isEqualTo(service.summary(FROM, TO).sellCount());
    }
}
