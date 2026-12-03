"""
to_prompt_view() 단위 테스트 (DB·Gemini 없이 실행)

v1 리뷰에서 실제로 나온 실수 3가지를 코드가 미리 막는지 확인해요.
  1) 마이너스 부호 누락  2) "이긴 매매만의 평균 수익률"을 "평균 수익률"로 바꿔 부름  3) 표본 적음 판단 실수
숫자는 모두 테스트용 가짜 데이터예요.
"""

import pandas as pd

from app.services.trade_context import MIN_SAMPLE, build_context, to_prompt_view


def _context(**overrides) -> dict:
    """build_context()가 돌려주는 모양의 가짜 데이터"""
    base = {
        "sell_count": 10,
        "win_rate_pct": 40.0,
        "realized_pnl": -358247,
        "return_rate_pct": -2.22,
        "fee_krw": 12345,
        "avg_win_return_pct": 4.19,
        "avg_loss_return_pct": -5.1,
        "max_win_streak": 2,
        "max_loss_streak": 4,
        "best_trade": {"coin": "AAA", "realized_pnl": 50000, "return_rate_pct": 8.5},
        "worst_trade": {"coin": "BBB", "realized_pnl": -120000, "return_rate_pct": -12.3},
        "by_coin": [
            {"coin": "AAA", "sell_count": 8, "win_rate_pct": 50.0, "realized_pnl": 10000, "return_rate_pct": 1.5},
            {"coin": "BBB", "sell_count": 2, "win_rate_pct": 0.0, "realized_pnl": -368247, "return_rate_pct": -9.0},
        ],
        "by_weekday": [
            {"weekday": "월", "sell_count": 10, "win_rate_pct": 40.0, "realized_pnl": -358247, "return_rate_pct": -2.22},
        ],
        "by_hour": [
            {"hour": 9, "sell_count": 1, "win_rate_pct": 100.0, "realized_pnl": 0, "return_rate_pct": 0.0},
        ],
    }
    base.update(overrides)
    return base


def test_손실은_마이너스_부호와_손실_표시가_붙는다():
    view = to_prompt_view(_context())

    assert view["기간 전체"]["실현 손익"] == "-358,247원 (손실)"
    assert view["기간 전체"]["전체 수익률"] == "-2.22%"


def test_이익은_플러스_부호와_이익_표시가_붙는다():
    view = to_prompt_view(_context(realized_pnl=1234567, return_rate_pct=3.5))

    assert view["기간 전체"]["실현 손익"] == "+1,234,567원 (이익)"
    assert view["기간 전체"]["전체 수익률"] == "+3.50%"


def test_0원과_0퍼센트는_부호_없이_쓴다():
    view = to_prompt_view(_context())

    assert view["시간대별 (한국 시간)"][0]["실현 손익"] == "0원"
    assert view["시간대별 (한국 시간)"][0]["수익률"] == "0.00%"


def test_이긴_매매만의_평균_수익률은_이름을_그대로_드러낸다():
    view = to_prompt_view(_context())

    assert view["기간 전체"]["이긴 매매만의 평균 수익률"] == "+4.19%"
    assert view["기간 전체"]["진 매매만의 평균 수익률"] == "-5.10%"
    assert "평균 수익률" not in view["기간 전체"]   # 헷갈리는 짧은 이름은 아예 없음


def test_표본_적음은_3회_미만에만_붙는다():
    coins = to_prompt_view(_context())["코인별"]

    assert MIN_SAMPLE == 3
    assert coins[0]["매도 횟수"] == "8회"                 # 8회는 충분
    assert coins[1]["매도 횟수"] == "2회 (표본 적음)"


def test_표본_경계값_3회는_충분하다():
    view = to_prompt_view(_context(sell_count=3))

    assert view["기간 전체"]["매도 횟수"] == "3회"


def test_승률과_수수료에는_부호를_붙이지_않는다():
    view = to_prompt_view(_context())

    assert view["기간 전체"]["승률"] == "40.00%"
    assert view["기간 전체"]["낸 수수료"] == "12,345원"


def test_평균_수익률이_없으면_없음으로_쓴다():
    view = to_prompt_view(_context(avg_win_return_pct=None))

    assert view["기간 전체"]["이긴 매매만의 평균 수익률"] == "없음"


def test_매도가_없으면_0회만_돌려준다():
    assert to_prompt_view({"sell_count": 0}) == {"기간 전체": {"매도 횟수": "0회"}}


def test_build_context_결과를_그대로_넣어도_동작한다():
    """실제 흐름(build_context → to_prompt_view)이 키 이름까지 맞물리는지 확인"""
    sells = pd.DataFrame({
        "market": ["KRW-AAA", "KRW-AAA", "KRW-BBB"],
        "sold_at": pd.to_datetime(["2026-01-05T00:30:00Z", "2026-01-06T01:00:00Z", "2026-01-07T02:00:00Z"]),
        "realized_pnl": [3000, -1000, -5000],
        "cost_amount": [100000, 100000, 50000],
        "return_rate": [0.03, -0.01, -0.1],
        "fee_krw": [150, 150, 75],
        "win": [True, False, False],
    })
    cycles = pd.DataFrame({
        "market": ["KRW-AAA"],
        "hold_seconds": [3600],
        "realized_pnl": [2000],
        "return_rate": [0.02],
        "win": [True],
    })

    view = to_prompt_view(build_context(sells, cycles))

    assert view["기간 전체"]["실현 손익"] == "-3,000원 (손실)"
    assert view["기간 전체"]["매도 횟수"] == "3회"
    assert view["코인별"][0] == {
        "코인": "AAA", "매도 횟수": "2회 (표본 적음)", "승률": "50.00%",
        "실현 손익": "+2,000원 (이익)", "수익률": "+1.00%",
    }
    assert view["시간대별 (한국 시간)"][0]["시간대"] == "9시"   # UTC 0시 30분 = 한국 9시
    assert view["보유 기간별 (처음 사서 다 팔 때까지)"][0]["투자 횟수"] == "1회 (표본 적음)"
