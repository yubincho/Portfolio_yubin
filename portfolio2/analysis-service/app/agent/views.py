"""
도구 결과(Spring 응답) → LLM이 읽을 한국어 글자

프롬프트 v2(to_prompt_view)와 같은 방식이에요.
부호·단위·(이익/손실)·(표본 적음)을 코드가 미리 붙여서, LLM은 그대로 옮겨 쓰기만 하면 돼요.
검증(verify.py)도 이 글자를 기준으로 숫자를 대조해요.

이긴 횟수·진 횟수도 같이 넣어요. 답에 "11번 중 2번 이겼어요"처럼 쓰면
도구 결과에 그 숫자가 있어야 검증에서 "없는 숫자"로 잘못 걸리지 않아요.
"""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.services.trade_context import _fmt_count, _fmt_pnl, _fmt_rate, _fmt_return, _fmt_won

KST = ZoneInfo("Asia/Seoul")


def _won(value) -> int:
    return int(round(float(value)))


def _plain_number(value) -> str:
    """수량처럼 소수가 길 수 있는 숫자: 뒤쪽 0을 떼고 쉼표  예) 6.00000000 → 6, 1234.5 → 1,234.5"""
    d = Decimal(str(value)).normalize()
    text = f"{d:,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _price(value) -> str:
    """가격(원): 소수 둘째 자리까지, 필요 없는 0은 떼요  예) 1,234.5원"""
    return f"{_plain_number(round(Decimal(str(value)), 2))}원"


def _wins_losses(count: int, win_rate_pct) -> tuple[int, int]:
    """승률(%)과 횟수로 이긴·진 횟수를 되돌려요. 승률은 횟수로 계산한 값이라 반올림하면 정확히 돌아와요"""
    wins = int(round(count * float(win_rate_pct) / 100))
    return wins, count - wins


def _kst(iso: str | None) -> str:
    if not iso:
        return "없음"
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).strftime("%Y-%m-%d %H:%M")


def _coin(market: str) -> str:
    return market.replace("KRW-", "")


def _group(row: dict, label_name: str) -> dict:
    wins, losses = _wins_losses(row["sellCount"], row["winRatePct"])
    return {
        label_name: row["label"],
        "매도 횟수": _fmt_count(row["sellCount"]),
        "이긴 횟수": f"{wins}회",
        "진 횟수": f"{losses}회",
        "승률": _fmt_rate(float(row["winRatePct"])),
        "실현 손익": _fmt_pnl(_won(row["realizedPnl"])),
        "수익률": _fmt_return(float(row["returnRatePct"])),
    }


def summary_view(s: dict) -> dict:
    losses = s["sellCount"] - s["winCount"]
    return {
        "기간": f"{s['from']} ~ {s['to']}",
        "매도 횟수": _fmt_count(s["sellCount"]),
        "이긴 횟수": f"{s['winCount']}회",
        "진 횟수": f"{losses}회",
        "승률": _fmt_rate(float(s["winRatePct"])),
        "실현 손익": _fmt_pnl(_won(s["realizedPnl"])),
        "전체 수익률": _fmt_return(float(s["returnRatePct"])),
        "낸 수수료": _fmt_won(_won(s["feeKrw"])),
        "끝난 투자 횟수 (처음 사서 다 팔 때까지)": f"{s['closedCycleCount']}회",
        "평균 보유 시간": "없음" if s.get("avgHoldHours") is None else f"{_plain_number(s['avgHoldHours'])}시간",
    }


NO_SELLS = "이 기간에는 매도 기록이 없어요"


def by_market_view(rows: list[dict]) -> list[dict] | str:
    # 빈 목록을 그대로 주면 LLM이 "불러오지 못했다"로 오해해서, 매도가 없다는 걸 글자로 알려 줘요
    return [_group(r, "코인") for r in rows] if rows else NO_SELLS


def positions_view(rows: list[dict]) -> dict | list[dict]:
    if not rows:
        return {"보유 중인 코인": "없음"}
    return [
        {
            "코인": _coin(r["market"]),
            "보유 수량": f"{_plain_number(r['quantity'])}개",
            "평균 매수가": _price(r["avgBuyPrice"]),
            "처음 산 시각 (한국 시간)": _kst(r.get("startedAt")),
            "매수 횟수": f"{r['buyCount']}회",
        }
        for r in rows
    ]


def dashboard_view(d: dict) -> dict:
    return {
        "기간 요약": summary_view(d["summary"]),
        "코인별": by_market_view(d["byMarket"]),
        "월별": [_group(r, "월") for r in d["byMonth"]] or NO_SELLS,
        "요일별": [_group(r, "요일") for r in d["byWeekday"]] or NO_SELLS,
        "시간대별 (한국 시간)": [_group(r, "시간대") for r in d["byHour"]] or NO_SELLS,
        # 기간 안 매도를 그 매도가 속한 투자의 보유 기간으로 묶어요 (칸들의 손익 합 = 기간 실현 손익)
        "보유 기간별 (기간 안 매도를 그 투자의 보유 기간으로 묶음)": [
            {
                "보유 기간": r["label"],
                "매도 횟수": _fmt_count(r["sellCount"]),
                "투자 개수": f"{r['cycleCount']}개",
                "이긴 횟수": f"{_wins_losses(r['sellCount'], r['winRatePct'])[0]}회",
                "진 횟수": f"{_wins_losses(r['sellCount'], r['winRatePct'])[1]}회",
                "승률": _fmt_rate(float(r["winRatePct"])),
                "실현 손익": _fmt_pnl(_won(r["realizedPnl"])),
                "수익률": _fmt_return(float(r["returnRatePct"])),
            }
            for r in d["byHoldPeriod"]
        ] or NO_SELLS,
        "기간 안 최근 매도": [
            {
                "코인": _coin(t["market"]),
                "판 시각 (한국 시간)": _kst(t["soldAt"]),
                "판 수량": f"{_plain_number(t['quantity'])}개",
                "평균 매수가": _price(t["avgBuyPrice"]),
                "판 가격": _price(t["sellPrice"]),
                "실현 손익": _fmt_pnl(_won(t["realizedPnl"])),
                "수익률": _fmt_return(None if t["returnRatePct"] is None else float(t["returnRatePct"])),
            }
            for t in d["recentTrades"]
        ] or NO_SELLS,
    }
