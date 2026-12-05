"""에이전트 도구 결과 → 글자 변환 (보유 기간별: 기간 안 매도를 그 투자의 보유 기간으로 묶음). 가짜 숫자예요."""

from app.agent.views import dashboard_view

HOLD_KEY = "보유 기간별 (기간 안 매도를 그 투자의 보유 기간으로 묶음)"


def _dashboard(hold_rows):
    summary = {"from": "2026-01-01", "to": "2026-12-05", "sellCount": 4, "winCount": 2, "winRatePct": 50,
               "realizedPnl": -250, "returnRatePct": -2.27, "feeKrw": 10, "closedCycleCount": 1, "avgHoldHours": 30}
    return {"summary": summary, "byMarket": [], "byMonth": [], "byWeekday": [], "byHour": [],
            "byHoldPeriod": hold_rows, "recentTrades": []}


def test_보유_기간별은_매도_횟수_투자_개수_수익률을_보여_준다():
    rows = [
        {"label": "1일 미만", "cycleCount": 2, "sellCount": 3, "winRatePct": 33.33, "realizedPnl": -300, "returnRatePct": -3.0},
        {"label": "아직 보유 중", "cycleCount": 1, "sellCount": 1, "winRatePct": 100, "realizedPnl": 50, "returnRatePct": 5.0},
    ]
    hold = dashboard_view(_dashboard(rows))[HOLD_KEY]

    assert [r["보유 기간"] for r in hold] == ["1일 미만", "아직 보유 중"]
    assert hold[0]["투자 개수"] == "2개"
    assert hold[0]["이긴 횟수"] == "1회" and hold[0]["진 횟수"] == "2회"   # 매도 3번 기준
    assert "수익률" in hold[0] and "평균 수익률" not in hold[0]


def test_보유_기간별에_매도가_없으면_글자로_알려_준다():
    assert isinstance(dashboard_view(_dashboard([]))[HOLD_KEY], str)
