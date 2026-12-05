"""
리뷰 재료 만들기 (pandas)

DB에서 기간 안의 매도(trade_sell)를 읽어서 LLM에게 줄 "요약 숫자"를 만들어.
매도마다 그 매도가 속한 투자(trade_cycle)의 보유 시간을 붙여서, 보유 기간별도 "기간 안 매도"만 더해요.
(예전에는 기간 안에 끝난 투자의 전체 손익을 더해서, 기간 전에 판 손익이 섞였어요. Spring 보유 기간별 API와 같은 기준)

Spring 통계 API와 겹치는 숫자(승률, 코인별 손익)도 있지만,
여기서는 SQL로 하기 번거로운 것들을 pandas로 더 계산.
  - 최대 연승 / 최대 연패
  - 가장 크게 번 매매 / 가장 크게 잃은 매매
  - 이긴 매매와 진 매매의 평균 수익률 차이
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from app.core.database import get_connection

KST = ZoneInfo("Asia/Seoul")
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
HOLD_BUCKETS = [(86400, "1일 미만"), (604800, "1일~1주"), (2592000, "1주~1개월"), (float("inf"), "1개월 이상")]
# 아직 다 팔지 않은 투자(일부만 판 매도)는 보유 기간이 정해지지 않아서 따로 묶어요 (Spring과 같은 이름)
HOLDING_LABEL = "아직 보유 중"


# ---------- DB 읽기 ----------

def _query(sql: str, params: tuple) -> pd.DataFrame:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        columns = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columns)


def load_trades(from_date: date, to_date: date) -> pd.DataFrame:
    """기간(한국 시간, 양 끝 포함) 안의 매도 + 그 매도가 속한 투자의 보유 시간(cycle_hold_seconds, 다 안 팔았으면 None)"""
    start = datetime.combine(from_date, time.min, tzinfo=KST)
    end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=KST)
    return _query(
        """
        SELECT s.market, s.cycle_no, s.sold_at, s.realized_pnl, s.cost_amount, s.return_rate, s.fee_krw, s.win,
               CASE WHEN c.closed THEN c.hold_seconds END AS cycle_hold_seconds
        FROM trade_sell s
        LEFT JOIN trade_cycle c ON c.market = s.market AND c.cycle_no = s.cycle_no
        WHERE s.sold_at >= %s AND s.sold_at < %s
        ORDER BY s.sold_at
        """,
        (start, end),
    )


# ---------- 계산 (DB 없이 테스트할 수 있게 분리) ----------

def _pct(numerator: float, denominator: float) -> float:
    return round(float(numerator) * 100 / float(denominator), 2) if denominator else 0.0


def _won(value) -> int:
    """원 단위 정수 (numpy 숫자를 일반 숫자로 바꿔서 JSON으로 보낼 수 있게)"""
    return int(round(float(value)))


def _plain(value):
    """numpy 숫자(np.int64 등) → 일반 파이썬 숫자"""
    return value.item() if hasattr(value, "item") else value


def _max_streak(wins: pd.Series, value: bool) -> int:
    """연속으로 이긴(또는 진) 최대 횟수"""
    best = current = 0
    for w in wins:
        current = current + 1 if w == value else 0
        best = max(best, current)
    return best


def _group(df: pd.DataFrame, key: str) -> list[dict]:
    g = df.groupby(key, sort=True).agg(
        sell_count=("win", "size"),
        win_count=("win", "sum"),
        pnl=("realized_pnl", "sum"),
        cost=("cost_amount", "sum"),
    )
    return [
        {
            key: _plain(idx),
            "sell_count": int(r.sell_count),
            "win_rate_pct": _pct(r.win_count, r.sell_count),
            "realized_pnl": _won(r.pnl),
            "return_rate_pct": _pct(float(r.pnl), float(r.cost)),
        }
        for idx, r in g.iterrows()
    ]


def build_context(sells: pd.DataFrame) -> dict:
    """LLM에게 줄 요약 숫자. 매도가 없으면 sell_count = 0 만 돌려줘."""
    if sells.empty:
        return {"sell_count": 0}

    sells = sells.copy()
    for col in ["realized_pnl", "cost_amount", "return_rate", "fee_krw"]:
        sells[col] = sells[col].astype(float)
    sells["win"] = sells["win"].astype(bool)

    local = pd.to_datetime(sells["sold_at"], utc=True).dt.tz_convert(KST)
    sells["coin"] = sells["market"].str.replace("KRW-", "", regex=False)
    sells["weekday"] = local.dt.dayofweek.map(lambda d: WEEKDAYS[d])
    sells["hour"] = local.dt.hour

    wins = sells[sells["win"]]
    losses = sells[~sells["win"]]
    best = sells.loc[sells["realized_pnl"].idxmax()]
    worst = sells.loc[sells["realized_pnl"].idxmin()]

    context = {
        "sell_count": int(len(sells)),
        "win_rate_pct": _pct(len(wins), len(sells)),
        "realized_pnl": _won(sells["realized_pnl"].sum()),
        "return_rate_pct": _pct(sells["realized_pnl"].sum(), sells["cost_amount"].sum()),
        "fee_krw": _won(sells["fee_krw"].sum()),
        "avg_win_return_pct": round(float(wins["return_rate"].mean()) * 100, 2) if len(wins) else None,
        "avg_loss_return_pct": round(float(losses["return_rate"].mean()) * 100, 2) if len(losses) else None,
        "max_win_streak": _max_streak(sells["win"], True),
        "max_loss_streak": _max_streak(sells["win"], False),
        "best_trade": {"coin": best["coin"], "realized_pnl": _won(best["realized_pnl"]),
                       "return_rate_pct": round(float(best["return_rate"]) * 100, 2)},
        "worst_trade": {"coin": worst["coin"], "realized_pnl": _won(worst["realized_pnl"]),
                        "return_rate_pct": round(float(worst["return_rate"]) * 100, 2)},
        "by_coin": sorted(_group(sells, "coin"), key=lambda r: r["realized_pnl"], reverse=True),
        "by_weekday": sorted(_group(sells, "weekday"), key=lambda r: WEEKDAYS.index(r["weekday"])),
        "by_hour": _group(sells, "hour"),
    }

    if "cycle_hold_seconds" in sells:
        context["by_hold_period"] = _by_hold_period(sells)

    return context


def _hold_label(seconds) -> str:
    if seconds is None or pd.isna(seconds):
        return HOLDING_LABEL
    return next(label for limit, label in HOLD_BUCKETS if float(seconds) < limit)


def _by_hold_period(sells: pd.DataFrame) -> list[dict]:
    """기간 안 매도를 그 매도가 속한 투자의 보유 기간으로 묶어요. 손익 합 = 기간 전체 손익"""
    hold = sells["cycle_hold_seconds"].map(_hold_label)
    order = [label for _, label in HOLD_BUCKETS] + [HOLDING_LABEL]
    rows = []
    for label in order:
        g = sells[hold == label]
        if g.empty:
            continue
        rows.append({
            "hold_period": label,
            "cycle_count": int(g[["market", "cycle_no"]].drop_duplicates().shape[0]),
            "sell_count": int(len(g)),
            "win_rate_pct": _pct(g["win"].sum(), len(g)),
            "realized_pnl": _won(g["realized_pnl"].sum()),
        })
    return rows


# ---------- 프롬프트용 보기 (v2부터 사용) ----------
#
# build_context()의 숫자를 LLM이 그대로 옮겨 쓸 수 있는 "글자"로 바꿔요.
# v1에서 LLM이 마이너스 부호를 빼먹거나, "이긴 매매만의 평균 수익률"을 "평균 수익률"로
# 바꿔 부르거나, 표본이 적은지 잘못 판단한 일이 있었어요.
# 그래서 부호·단위·표본 표시를 LLM에게 맡기지 않고 코드가 미리 붙여요.

MIN_SAMPLE = 3          # 이 횟수보다 적으면 "(표본 적음)"을 붙여요
SMALL_SAMPLE_MARK = " (표본 적음)"


def _fmt_pnl(won: int) -> str:
    """손익(원): 부호 + 쉼표 + (이익/손실)  예) -123,456원 (손실)"""
    if won > 0:
        return f"+{won:,}원 (이익)"
    if won < 0:
        return f"-{abs(won):,}원 (손실)"
    return "0원"


def _fmt_won(won: int) -> str:
    """부호가 필요 없는 금액(수수료 등)  예) 12,345원"""
    return f"{won:,}원"


def _fmt_return(pct: float | None) -> str:
    """수익률: 항상 부호를 붙여요  예) +4.56%, -1.23%"""
    if pct is None:
        return "없음"
    if pct == 0:
        return "0.00%"
    return f"{pct:+.2f}%"


def _fmt_rate(pct: float) -> str:
    """승률처럼 0~100 사이 비율: 부호 없이  예) 41.67%"""
    return f"{pct:.2f}%"


def _fmt_count(count: int) -> str:
    """표본 수(매도 횟수, 투자 횟수): 적으면 (표본 적음) 표시  예) 2회 (표본 적음)"""
    return f"{count}회" + (SMALL_SAMPLE_MARK if count < MIN_SAMPLE else "")


def _fmt_trade(trade: dict) -> dict:
    return {
        "코인": trade["coin"],
        "실현 손익": _fmt_pnl(trade["realized_pnl"]),
        "수익률": _fmt_return(trade["return_rate_pct"]),
    }


def _fmt_group(row: dict, label: str, value) -> dict:
    return {
        label: value,
        "매도 횟수": _fmt_count(row["sell_count"]),
        "승률": _fmt_rate(row["win_rate_pct"]),
        "실현 손익": _fmt_pnl(row["realized_pnl"]),
        "수익률": _fmt_return(row["return_rate_pct"]),
    }


def to_prompt_view(context: dict) -> dict:
    """build_context() 결과 → 한국어 이름 + 부호·단위가 붙은 글자"""
    if context.get("sell_count", 0) == 0:
        return {"기간 전체": {"매도 횟수": "0회"}}

    view = {
        "기간 전체": {
            "매도 횟수": _fmt_count(context["sell_count"]),
            "승률": _fmt_rate(context["win_rate_pct"]),
            "실현 손익": _fmt_pnl(context["realized_pnl"]),
            "전체 수익률": _fmt_return(context["return_rate_pct"]),
            "낸 수수료": _fmt_won(context["fee_krw"]),
            "이긴 매매만의 평균 수익률": _fmt_return(context["avg_win_return_pct"]),
            "진 매매만의 평균 수익률": _fmt_return(context["avg_loss_return_pct"]),
            "최대 연승": f"{context['max_win_streak']}회",
            "최대 연패": f"{context['max_loss_streak']}회",
        },
        # "가장 크게 잃은 매매"라고 부르면, 전부 이긴 기간에는 틀린 말이 돼서 "손익이 가장 작은"으로 불러요
        "손익이 가장 큰 매매": _fmt_trade(context["best_trade"]),
        "손익이 가장 작은 매매": _fmt_trade(context["worst_trade"]),
        "코인별": [_fmt_group(r, "코인", r["coin"]) for r in context["by_coin"]],
        "요일별": [_fmt_group(r, "요일", r["weekday"]) for r in context["by_weekday"]],
        "시간대별 (한국 시간)": [_fmt_group(r, "시간대", f"{r['hour']}시") for r in context["by_hour"]],
    }

    if "by_hold_period" in context:
        view["보유 기간별 (기간 안 매도를 그 투자의 보유 기간으로 묶음)"] = [
            {
                "보유 기간": r["hold_period"],
                "매도 횟수": _fmt_count(r["sell_count"]),
                "투자 개수": f"{r['cycle_count']}개",
                "승률": _fmt_rate(r["win_rate_pct"]),
                "실현 손익": _fmt_pnl(r["realized_pnl"]),
            }
            for r in context["by_hold_period"]
        ]

    return view
