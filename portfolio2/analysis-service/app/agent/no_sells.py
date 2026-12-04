"""
기간 안에 매도가 0건일 때의 답 (LLM 없이 코드로)

매도가 0건이면 손익·수익률·수수료가 모두 0이라, LLM에게 맡기면 "실현 손익은 0원, 수익률 0%"처럼
의미 없는 숫자를 늘어놓거나 "표본 적음" 같은 엉뚱한 안내를 붙여요. 그래서 Gemini를 부르지 않고
"이 기간에는 매도 기록이 없어요. 가장 최근 매도는 ○월 ○일이에요."로 답해요.

판단은 도구의 Spring 원본 응답(raw)으로 해요. (LLM이 읽는 글자가 아니라 숫자로)
"""

from datetime import date

# 매도 횟수를 알려 주는 도구 → Spring 원본에서 매도 횟수 꺼내기
_SELL_COUNT = {
    "get_summary": lambda raw: raw["sellCount"],
    "get_by_market": lambda raw: sum(r["sellCount"] for r in raw),
    "get_dashboard": lambda raw: raw["summary"]["sellCount"],
}

# 원본 안에 lastSoldDate(가장 최근 매도 날짜)가 있는 도구
_LAST_SOLD = {
    "get_summary": lambda raw: raw.get("lastSoldDate"),
    "get_dashboard": lambda raw: raw["summary"].get("lastSoldDate"),
}


def no_sell_period(tool_results: list[dict]) -> tuple[str, str] | None:
    """부른 도구가 모두 매도 통계 도구이고, 같은 기간이고, 그 기간 매도가 0건이면 (from, to).
    아니면 None (보유 현황을 같이 물었거나, 도구가 실패했거나, 기간이 여러 개면 LLM이 답해요)"""
    if not tool_results:
        return None
    periods = set()
    for r in tool_results:
        count = _SELL_COUNT.get(r["tool"])
        if count is None or "raw" not in r or count(r["raw"]) != 0:
            return None
        periods.add((r["from"], r["to"]))
    return periods.pop() if len(periods) == 1 else None


UNKNOWN = "unknown"


def last_sold_date(tool_results: list[dict]) -> date | None | str:
    """도구 원본에 가장 최근 매도 날짜가 있으면 그 날짜(없던 적이면 None).
    원본에 그 정보가 아예 없으면(코인별 도구만 부름) "unknown" → Spring 요약 API로 따로 받아 와요"""
    for r in tool_results:
        getter = _LAST_SOLD.get(r["tool"])
        if getter and "raw" in r:
            value = getter(r["raw"])
            return date.fromisoformat(value) if value else None
    return UNKNOWN


def _day(d: date, today: date) -> str:
    return f"{d.month}/{d.day}" if d.year == today.year else f"{d.year}/{d.month}/{d.day}"


def _long_day(d: date, today: date) -> str:
    return f"{d.month}월 {d.day}일" if d.year == today.year else f"{d.year}년 {d.month}월 {d.day}일"


def no_sells_answer(from_date: date | None, to_date: date, last_sold: date | None | str, today: date) -> str:
    """예) 이 기간(9/5~12/5)에는 매도 기록이 없어요. 가장 최근 매도는 1월 30일이에요. 기간을 넓혀서 물어보시겠어요?

    last_sold: 가장 최근 매도 날짜 / None(to 날짜까지 판 적이 없음) / UNKNOWN(날짜를 받아 오지 못함)
    """
    if last_sold is None:
        # to 날짜까지 한 번도 판 적이 없으면 기간을 넓혀도 소용없어요
        return f"{_long_day(to_date, today)}까지는 아직 매도 기록이 없어요. 코인을 판 뒤에 다시 물어봐 주세요."

    period = ("처음부터 지금까지" if from_date is None
              else f"이 기간({_day(from_date, today)}~{_day(to_date, today)})")
    parts = [f"{period}에는 매도 기록이 없어요."]
    if last_sold != UNKNOWN:
        parts.append(f"가장 최근 매도는 {_long_day(last_sold, today)}이에요.")
    parts.append("기간을 넓혀서 물어보시겠어요?")
    return " ".join(parts)
