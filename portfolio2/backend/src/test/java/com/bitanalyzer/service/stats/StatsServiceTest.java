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
}
